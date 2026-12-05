"""Inspect the actual single-file SVG on both browser engines. Save equal-scale visual specimens."""

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from hashlib import sha256
from html import escape
from pathlib import Path

from PIL import Image, ImageColor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import FIELD, browser_session, clean_consumer, render, write_json

SOURCE = (ROOT / "fixtures/themes/editorial-check.mmd").read_text()
LABELS = {
    "aizuri": ("藍摺", "技術資料", "タブ見出し"),
    "wakaba": ("若葉", "観察記録", "明朝見出しと帯"),
    "benigara": ("弁柄", "校閲", "明朝本文と下罫"),
    "senmei": ("鮮明", "白黒配布", "大きめの文字と太罫"),
}
FORM = {
    "標準": {},
    "細罫と小さな余白": {
        "rulePt": 0.5,
        "paddingPt": 3,
        "nodeFill": "#ffffff",
        "edgeFinish": "bevel",
    },
    "太罫と広い余白": {
        "rulePt": 1.1,
        "paddingPt": 7,
        "nodeFill": "#edf2e4",
        "edgeFinish": "round",
    },
}
DEFAULT = ROOT / "evidence/rc3"
SVG = "{http://www.w3.org/2000/svg}"


def rgb(hex_color):
    return ImageColor.getrgb(hex_color)


def luminance(color):
    channels = [v / 255 for v in rgb(color)]
    linear = [
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels
    ]
    return sum(v * w for v, w in zip(linear, [0.2126, 0.7152, 0.0722], strict=True))


def contrast(a, b):
    lo, hi = sorted([luminance(a), luminance(b)])
    return (hi + 0.05) / (lo + 0.05)


def inherited_paint(root):
    ancestry = {child: parent for parent in root.iter() for child in parent}

    def read(node, attr, default=""):
        while node is not None:
            if val := node.get(attr):
                return val
            node = ancestry.get(node)
        return default

    return read


def get_render(page, source, engine, theme, paper="A5", **changes):
    result = render(page, source, engine, theme, paper, mode="proof", **changes)
    assert result["ok"], (engine, theme, paper, result["diagnostics"])
    return result


def inspect(result, theme, appearance=None, author=False):
    appearance = appearance or {}
    palette = theme["colors"]
    fill = appearance.get("nodeFill", palette.get("nodeFill", palette["paper"]))
    finish = appearance.get("edgeFinish", theme["edgeFinish"])
    rule = appearance.get("rulePt", theme["sizes"]["rulePt"])
    root = ET.fromstring(result["svg"])
    painted = inherited_paint(root)
    nodes = {n.get("data-node"): n for n in root.iter() if n.get("data-node")}
    assert set(nodes) == {"draft", "proof", "press", "revise"}
    shapes = {
        key: group.find(".//*[@data-zg-rule='node']") for key, group in nodes.items()
    }
    assert all(shape is not None for shape in shapes.values())
    assert shapes["proof"].tag == SVG + "polygon"
    assert (
        shapes["draft"].tag == SVG + "rect"
        and float(shapes["draft"].get("rx", "0")) == 0
    )
    assert (
        shapes["revise"].tag == SVG + "rect"
        and float(shapes["revise"].get("rx", "0")) > 0
    )
    for key, shape in shapes.items():
        expected = "#fff1d4" if author and key == "draft" else fill
        assert rgb(painted(shape, "fill")) == rgb(expected), (
            key,
            result["engine"],
            expected,
        )
    group = root.find(".//*[@data-zg-rule='group']")
    assert group is not None and rgb(painted(group, "fill")) == rgb(palette["paper"])
    for role, expected in theme["fonts"].items():
        assert result["fonts"][role] == expected[0], (role, result["fonts"])
        runs = [r for r in result["appearance"]["text"] if r["role"] == role]
        assert runs and all(r["family"].strip('"') == expected[0] for r in runs), (
            role,
            runs,
        )
    if result["engine"] == "print":
        group_node = root.find(".//*[@data-group='desk']")
        assert group_node is not None
        elements = list(group_node)
        assert len(elements) == 3 and elements[0] is group
        header = elements[1]
        kind = theme["groupHeader"]
        if kind == "outline":
            assert header.tag == SVG + "path" and rgb(painted(header, "stroke")) == rgb(
                palette["rule"]
            )
        else:
            assert header.tag == SVG + "rect" and rgb(painted(header, "fill")) == rgb(
                palette["band"]
            )
            if kind == "tab":
                assert rgb(painted(header, "stroke")) == rgb(palette["accent"])
            else:
                assert painted(header, "stroke") == "none"
    edges = root.findall(".//*[@data-zg-rule='edge']")
    assert len(edges) == 3
    dash = [painted(edge, "stroke-dasharray", "none") for edge in edges]
    dotted = [
        i
        for i, value in enumerate(dash)
        if value != "none" and not re.fullmatch(r"0(?:px)?", value)
    ]
    assert len(dotted) == 1, (result["engine"], dash)
    widths = sorted(
        float(painted(edge, "stroke-width").removesuffix("px"))
        * 0.75
        * result["paper"]["plannedScale"]
        for edge in edges
    )
    assert all(
        abs(value - expected) < 0.00008
        for value, expected in zip(widths, [rule, rule, 2 * rule], strict=True)
    ), widths
    for edge in edges:
        target = re.search(r"#([^)'\"]+)", painted(edge, "marker-end"))
        assert target and root.find(f".//*[@id='{target[1]}']") is not None
        if finish != "native":
            assert painted(edge, "stroke-linejoin", "miter") == finish
            assert painted(edge, "stroke-linecap", "butt") == (
                "round" if finish == "round" else "butt"
            )
    assert result["fits"]
    return {
        "nodes": len(nodes),
        "edges": len(edges),
        "dottedEdges": len(dotted),
        "arrowheads": len(edges),
        "edgeFinish": finish,
        "nodeFill": fill,
        "finalEdgeWidthsPt": [round(v, 5) for v in widths],
    }


def diagram_card(title, detail, svg):
    return f'<section><h2>{escape(title)}</h2><p>{escape(detail)}</p><div class="diagram">{svg}</div></section>'


def capture(context, folder, name, heading, subheading, cards, columns):
    page = context.new_page()
    unit = 328 if columns == 2 else 296
    width = unit * columns + 70
    page.set_viewport_size({"width": width + 4, "height": 1200})
    style = f"""
    *{{box-sizing:border-box}} body{{margin:0;color:#242e2a;background:#fff;font-family:"Noto Sans CJK JP",sans-serif}}
    main{{width:{width}px;padding:24px 26px 26px;background:#f3f2ec}}
    h1,h2,p{{margin:0}}header{{padding-bottom:16px;border-bottom:2px solid #31463d}}
    h1,h2{{font-family:"Noto Serif CJK JP",serif;font-weight:700}}
    h1{{font-size:26px}}header p{{font-size:12px;margin-top:4px;color:#41564c}}
    article{{display:grid;grid-template-columns:repeat({columns},1fr);gap:14px;margin-top:16px}}
    section{{padding:12px 15px;background:#fff;border:1px solid #d1d5ce}}
    h2{{font-size:19px}}section p{{font-size:11px;color:#47544c;line-height:1.6;margin:3px 0 8px}}
    .diagram{{min-height:239px;display:grid;place-items:center;border-top:1px solid #dce0d9;padding-top:9px}}
    """
    page.set_content(
        f'<!doctype html><html lang="ja"><meta charset="UTF-8"><style>{style}</style><main><header><h1>{escape(heading)}</h1><p>{escape(subheading)}</p></header><article>{"".join(cards)}</article></main></html>'
    )
    page.evaluate("document.fonts.ready")
    path = folder / f"{name}.png"
    page.locator("main").screenshot(path=path)
    page.close()
    return path


def check_presets(page, rows):
    books = []
    for theme_id, (name, audience, heading) in LABELS.items():
        theme = page.evaluate(
            "key=>Zugumi.resolveTheme(Zugumi.builtinThemes[key]).value", theme_id
        )
        assert theme["id"] == theme_id
        colors = theme["colors"]
        metrics = {
            f"{ink}/{surface}": round(contrast(colors[ink], colors[surface]), 2)
            for ink in ["ink", "rule", "accent"]
            for surface in ["paper", "nodeFill", "band"]
        }
        assert min(v for k, v in metrics.items() if k.startswith("ink/")) >= 7
        assert min(metrics.values()) >= 3
        for engine in ["print", "mermaid", "beautiful"]:
            result = get_render(page, SOURCE, engine, theme_id)
            item = inspect(result, theme)
            rows.append({"theme": theme_id, "engine": engine, **item})
            if engine == "print":
                books.append(
                    diagram_card(
                        name,
                        f"{audience}　｜　{heading}　・　{theme['sizes']['rulePt']:g} pt",
                        result["svg"],
                    )
                )
        for size in ["A4", "A5"]:
            result = get_render(page, FIELD, "print", theme_id, size)
            assert (
                result["fits"]
                and len(result["layout"]["nodes"]) == 14
                and len(result["layout"]["edges"]) == 14
            )
            rows.append(
                {
                    "theme": theme_id,
                    "engine": "print",
                    "fixture": "field-notes",
                    "paper": size,
                    "widthPt": round(result["placement"]["after"]["widthPt"], 3),
                    "heightPt": round(result["placement"]["after"]["heightPt"], 3),
                    "contrast": metrics,
                }
            )
    return books


def check_controls(page, rows):
    captures, controls = [], []
    theme_id = "aizuri"
    theme = page.evaluate(
        "key=>Zugumi.resolveTheme(Zugumi.builtinThemes[key]).value", theme_id
    )
    for title, opts in FORM.items():
        result = get_render(page, SOURCE, "print", theme_id, appearance=opts)
        item = inspect(result, theme, opts)
        box = next(n for n in result["layout"]["nodes"] if n["id"] == "draft")
        controls.append((box["width"], box["height"]))
        width = opts.get("rulePt", theme["sizes"]["rulePt"])
        padding = opts.get("paddingPt", theme["sizes"]["paddingPt"])
        captures.append(
            diagram_card(
                title,
                f"罫 {width:g} pt　・　箱の余白 {padding:g} pt",
                result["svg"],
            )
        )
        rows.append(
            {
                "theme": theme_id,
                "engine": "print",
                "control": title,
                "draftBoxPx": list(controls[-1]),
                **item,
            }
        )
    assert controls[1][0] < controls[0][0] < controls[2][0]
    source = SOURCE + "\nstyle draft fill:#fff1d4,stroke:#80492b"
    for engine in ["print", "mermaid", "beautiful"]:
        overrides = {"nodeFill": "#e6f1eb", "rulePt": 1.1, "edgeFinish": "round"}
        result = get_render(page, source, engine, theme_id, appearance=overrides)
        rows.append(
            {
                "theme": theme_id,
                "engine": engine,
                "control": "author",
                **inspect(result, theme, overrides, author=True),
            }
        )
    # Thick, round caps extend into both sides of a gap. Inspect the
    # stored vector lengths, not just the presence of a dash attribute.
    for engine in ["print", "mermaid", "beautiful"]:
        too_heavy = {"edgeFinish": "round", "rulePt": 2.25}
        result = get_render(page, SOURCE, engine, theme_id, appearance=too_heavy)
        item = inspect(result, theme, too_heavy)
        root = ET.fromstring(result["svg"])
        painted = inherited_paint(root)
        for edge in root.findall(".//*[@data-zg-rule='edge']"):
            pattern = painted(edge, "stroke-dasharray", "none")
            lengths = [float(n) for n in re.findall(r"[\d.]+", pattern)]
            if not lengths or max(lengths) == 0:
                continue
            width = float(painted(edge, "stroke-width").removesuffix("px"))
            gap = (lengths[1] if len(lengths) > 1 else lengths[0]) - width
            assert gap >= width, (engine, pattern, width)
            rows.append(
                {
                    "theme": theme_id,
                    "engine": engine,
                    "control": "heavy-round-dashes",
                    "clearGapPx": round(gap, 4),
                    **item,
                }
            )
    return captures


def check_contrast(page, rows):
    low = "flowchart TD\n draft[暗い地] --> invert[白文字]\n invert --> light[白い地]\n style invert color:#fff\n style light fill:#fff"
    for engine in ["print", "mermaid", "beautiful"]:
        result = get_render(
            page, low, engine, "sumikei", appearance={"nodeFill": "#111"}
        )
        warnings = [
            d for d in result["diagnostics"] if d["code"] == "appearance.low-contrast"
        ]
        assert len(warnings) == 1 and warnings[0]["path"] == "nodes.draft.contrast", (
            warnings
        )
        assert 1 <= warnings[0]["actual"] < 4.5 and warnings[0]["expected"] == 4.5
        root = ET.fromstring(result["svg"])
        painted = inherited_paint(root)
        for key, fill in [("draft", "#111"), ("invert", "#111"), ("light", "#fff")]:
            shape = root.find(f".//*[@data-node='{key}']//*[@data-zg-rule='node']")
            assert shape is not None and rgb(painted(shape, "fill")) == rgb(fill)
        rows.append(
            {
                "theme": "sumikei",
                "engine": engine,
                "control": "dark-box",
                "warning": warnings[0],
            }
        )
    layered = """flowchart TD
        a[要確認] --> b[配布]
        classDef pale fill:#fff,color:#ddd
        class a,b pale
        style a fill:#333
        style a color:#fff
        style b color:#fafafa"""
    for engine in ["print", "mermaid", "beautiful"]:
        result = get_render(
            page,
            layered,
            engine,
            "senmei",
            appearance={"nodeFill": "#333"},
        )
        warnings = [
            d for d in result["diagnostics"] if d["code"] == "appearance.low-contrast"
        ]
        assert len(warnings) == 1 and warnings[0]["path"] == "nodes.b.contrast", (
            engine,
            warnings,
        )
        assert abs(warnings[0]["actual"] - contrast("#fafafa", "#fff")) < 1e-6, warnings
        rows.append(
            {
                "engine": engine,
                "control": "layered-author-styles",
                "warning": warnings[0],
            }
        )
    for ink, expected in [("#777777", True), ("#767676", False)]:
        theme = {
            "schemaVersion": 1,
            "id": "contrast-boundary",
            "version": "1",
            "colors": {"ink": ink, "paper": "#fff"},
        }
        result = get_render(page, "flowchart TD\n A[境界]", "print", theme)
        warnings = [
            d for d in result["diagnostics"] if d["code"] == "appearance.low-contrast"
        ]
        assert bool(warnings) == expected, (ink, warnings)
        rows.append(
            {
                "theme": theme["id"],
                "engine": "print",
                "control": ink,
                "actualRatio": round(contrast(ink, "#fff"), 5),
                "warning": bool(warnings),
            }
        )


def check_placement(page, rows):
    theme_id = "aizuri"
    scaled_paper = page.evaluate("() => Zugumi.paperPreset('A5',15,0.8)")
    compact = "flowchart TD\n A[原稿] -->|可| B[入稿]\n B ==> C[配布]"
    for engine in ["print", "mermaid", "beautiful"]:
        tuning = {"rulePt": 0.8, "edgeFinish": "round", "paddingPt": 4}
        result = get_render(
            page,
            compact,
            engine,
            theme_id,
            paper=scaled_paper,
            appearance=tuning,
        )
        rowsizes = result["placement"]["samples"]
        sizes = [s["effectivePt"] for s in rowsizes if s["kind"] == "edge"]
        assert sizes and min(sizes) >= 7.5
        edges = [r for r in result["appearance"]["rules"] if r["role"] == "edge"]
        widths = sorted(r["widthPt"] * 0.8 for r in edges)
        assert len(widths) == 2 and all(
            abs(v - e) < 0.00008 for v, e in zip(widths, [0.8, 1.6], strict=True)
        ), (engine, widths)
        rows.append(
            {
                "theme": theme_id,
                "engine": engine,
                "control": "80-percent-placement",
                "minimumEdgeLabelPt": min(sizes),
                "finalEdgeWidthsPt": widths,
            }
        )
    too_thin = render(
        page, SOURCE, "print", theme_id, appearance={"rulePt": 0.3}, mode="proof"
    )
    assert not too_thin["ok"] and any(
        "minimum" in d["code"] for d in too_thin["diagnostics"]
    ), too_thin["diagnostics"]
    return too_thin["diagnostics"]


def run(browser, out, dist, capture_png):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with (
        browser_session(engine=browser, strict=True, dpr=1.5) as (ctx, env, network),
        clean_consumer(ctx, dist=dist) as page,
    ):
        books = check_presets(page, rows)
        captures = check_controls(page, rows)
        check_contrast(page, rows)
        rejection = check_placement(page, rows)
        assert not network, network
        if capture_png:
            sheet = capture(
                ctx,
                out,
                "theme-specimens",
                "出版テーマを同じ図で比較",
                "A5本文幅118 mm・印刷向け描画。太線、実線、破線の意味は4テーマ共通。",
                books,
                2,
            )
            capture(
                ctx,
                out,
                "line-box-specimens",
                "線と箱の調整",
                "藍摺・A5本文幅118 mm。3枚の図を同じ倍率で表示。",
                captures,
                3,
            )
            with Image.open(sheet) as img:
                img.convert("L").save(out / "theme-specimens-gray.png")
    summary = {
        "browser": env["engine"],
        "version": env[browser],
        "sourceSha256": sha256(SOURCE.encode()).hexdigest(),
        "testedBundleSha256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "externalRequests": network,
        "cases": rows,
        "expectedProofRejection": {"requestedRulePt": 0.3, "diagnostics": rejection},
    }
    write_json(out / f"appearance-{browser}.json", summary)
    print(
        f"{browser}: {len(rows)} cases, 1 minimum rejection, {len(network)} network requests"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--out", type=Path, default=DEFAULT)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--captures", action="store_true")
    args = parser.parse_args()
    run(args.browser, args.out, args.dist, args.captures)
