"""Produce paired, same-scale paper proofs of physical page fitting and typography."""

import argparse
import base64
import json
import subprocess
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import PIN, ROOT, browser_session, clean_consumer, render, write_json
from fontTools.ttLib import TTFont
from make_systems_fonts import FAMILY, LICENSE, cut_font
from theme_gallery import standalone_svg

SOURCES = ROOT / "fixtures/page-fit"
CASES = (
    (
        "service-responsibilities",
        "独立した12サービスの責務",
        "12組のサービスと処理には、組同士を結ぶ矢印がありません。同じ向きの工程をひと組のまま、本文の幅と高さの中に並べます。",
    ),
    (
        "service-identifiers",
        "サービス名とイベント名",
        "長い識別子を工程、枠の見出し、矢印のラベルに置きます。本文に余白があれば、英単語の途中で改行せずに読めます。",
    ),
    (
        "column-note",
        "差し込み欄で指定した2列を守る",
        "本文内の細い挿入欄に6工程を載せます。通常の1列でも紙には入りますが、原稿には2列と書かれています。",
    ),
    (
        "release-height",
        "折り返さずに載せるリリース確認の22工程",
        "上から下へ読む22工程を、折り返さずに載せる指定です。A5では上下の内余白を縮めて、工程名の文字寸法を守ります。",
    ),
    (
        "literal-linebreaks",
        "著者が改行したラベル",
        "原稿で3行に分けた A・B・C はそのまま出力します。この3行は組版が生んだ1字行として数えません。",
    ),
    (
        "publisher-type",
        "テーマが必須にした18 pt",
        "外部テーマで工程名を18 ptに固定した例です。紙面自動調整でもこの指定を再現します。",
    ),
)


def signature(layout):
    def lines(label):
        return "".join(label["lines"]) if label else None

    nodes = sorted(
        (p["id"], p.get("parent"), p["shape"], lines(p["label"]))
        for p in layout["nodes"]
    )
    groups = sorted(
        (g["id"], g.get("parent"), g["direction"], lines(g["label"]))
        for g in layout["groups"]
    )
    edges = sorted(
        (
            e["id"],
            e["start"],
            e["end"],
            e["stroke"],
            e["arrowStart"],
            e["arrowEnd"],
            lines(e.get("label")),
        )
        for e in layout["edges"]
    )
    return sha256(
        json.dumps([nodes, groups, edges], ensure_ascii=False).encode()
    ).hexdigest()


def describe(result):
    layout = result["layout"]
    paper = result["paper"]
    after = result["placement"]["after"]
    mm = lambda pt: pt * 25.4 / 72
    scale = min(
        1, paper["widthPt"] / after["widthPt"], paper["heightPt"] / after["heightPt"]
    )
    q = layout["printFit"]
    return {
        "ok": result["ok"],
        "fits": result["fits"],
        "widthMm": mm(after["widthPt"]),
        "heightMm": mm(after["heightPt"]),
        "paperWidthMm": mm(paper["widthPt"]),
        "paperHeightMm": mm(paper["heightPt"]),
        "scale": scale,
        "bodyPt": q["bodyPt"],
        "displayBodyPt": q["bodyPt"] * scale,
        "smallestTextPt": q["smallestTextPt"],
        "diagnostics": [
            {"code": d["code"], "path": d["path"]} for d in result["diagnostics"]
        ],
        "fold": layout.get("fold"),
        "componentArrangement": layout.get("componentArrangement"),
        "nodes": len(layout["nodes"]),
        "edges": len(layout["edges"]),
        "groups": len(layout["groups"]),
        "signature": signature(layout),
        "labels": [n["label"]["lines"] for n in layout["nodes"]],
        "groupLabels": [n["label"]["lines"] for n in layout["groups"]],
        "edgeLabels": [e["label"]["lines"] for e in layout["edges"] if e.get("label")],
        "quality": q,
    }


def collect(args):
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    (output / "sources").mkdir(exist_ok=True)
    (output / "svg").mkdir(exist_ok=True)
    faces = Path(
        subprocess.check_output(["fc-match", "-f", "%{file}", FAMILY], text=True)
    )
    assert sha256(faces.read_bytes()).hexdigest() == PIN["fonts"][FAMILY]
    results = []
    pairs = []
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, env, requests),
        clean_consumer(ctx, dist=args.previous_dist, with_beautiful=False) as old,
        clean_consumer(ctx, dist=args.dist, with_beautiful=False) as new,
    ):
        for key, title, description in CASES:
            source = (SOURCES / f"{key}.mmd").read_text()
            documents = {}
            for size in ("A4", "A5") if key != "column-note" else ("挿入欄",):
                paper = (
                    {"widthPt": 73, "heightPt": 151, "plannedScale": 1}
                    if key == "column-note"
                    else size
                )
                options = {"paper": paper, "mode": "view", "allowOverflow": True}
                if key == "publisher-type":
                    options["theme"] = {
                        "schemaVersion": 1,
                        "id": "fixed-publisher",
                        "version": "1.0.0",
                        "sizes": {"nodePt": 18},
                        "requiredProperties": ["sizes.nodePt"],
                    }
                records = {}
                for version, page in [("rc10", old), ("rc11", new)]:
                    result = render(page, source, **options)
                    assert result["ok"], (key, size, result["diagnostics"])
                    record = describe(result)
                    records[version] = record
                    pairs.append((key, size, version, result["svg"]))
                    if version == "rc11":
                        fit = record["quality"]
                        assert (
                            abs(sum(fit["scoreParts"].values()) - fit["score"]) < 1e-6
                        )
                        assert len([t for t in fit["trials"] if t["selected"]]) == 1
                        assert fit["fits"] == result["fits"] and record["fits"], (
                            key,
                            size,
                            record,
                        )
                assert records["rc10"]["signature"] == records["rc11"]["signature"], (
                    key,
                    size,
                )
                documents[size] = records
            if key == "service-responsibilities":
                assert (
                    documents["A5"]["rc11"]["componentArrangement"]["components"] == 12
                )
            if key == "service-identifiers":
                assert (
                    documents["A5"]["rc11"]["quality"]["wordSplits"]
                    < documents["A5"]["rc11"]["quality"]["trials"][0]["wordSplits"]
                )
            if key == "column-note":
                assert (
                    documents["挿入欄"]["rc11"]["fold"]["lanes"] == 2
                    and documents["挿入欄"]["rc10"]["fold"] is None
                )
            if key == "release-height":
                older, newer = (documents["A5"][v] for v in ("rc10", "rc11"))
                assert not older["fold"] and not newer["fold"]
                assert newer["quality"]["strategy"] == "compact-height"
                assert newer["bodyPt"] == 9 and newer["bodyPt"] > older["bodyPt"] + 0.9
                assert abs(newer["heightMm"] - newer["paperHeightMm"]) < 0.01
            if key == "literal-linebreaks":
                assert documents["A5"]["rc11"]["quality"]["candidates"] == 1
            if key == "publisher-type":
                assert abs(documents["A5"]["rc11"]["bodyPt"] - 18) < 0.001
            results.append(
                {
                    "id": key,
                    "title": title,
                    "description": description,
                    "sourceSHA256": sha256(source.encode()).hexdigest(),
                    "papers": documents,
                }
            )
            (output / "sources" / f"{key}.mmd").write_text(source)
        assert not requests
    if args.browser == "chromium":
        chars = set()
        for *_, svg in pairs:
            chars.update(
                c
                for t in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")
                for c in "".join(t.itertext())
                if c.isprintable()
            )
        with TTFont(faces, fontNumber=0, recalcTimestamp=False) as font:
            woff = base64.b64encode(cut_font(font, "".join(sorted(chars)))).decode()
        assets = {"faces": [{"family": FAMILY, "woff": woff}], "license": LICENSE}
        for key, size, version, svg in pairs:
            (
                output
                / "svg"
                / f"{key}-{'box' if size == '挿入欄' else size}-{version}.svg"
            ).write_text(standalone_svg(svg, assets)[0])
        (output / "examples.js").write_text(
            "globalThis.ZugumiFitProofs="
            + json.dumps(results, ensure_ascii=False, separators=(",", ":"))
            + ";\n"
        )
    write_json(
        output / f"examples-{args.browser}.json",
        {
            "browser": env[args.browser],
            "fonts": env["fonts"],
            "bundles": {
                k: sha256((d / "zugumi.js").read_bytes()).hexdigest()
                for k, d in [("rc10", args.previous_dist), ("rc11", args.dist)]
            },
            "externalRequests": requests,
            "cases": results,
        },
    )
    print(args.browser, len(results), "原稿", len(pairs), "描画", flush=True)
    for r in results:
        p = next(reversed(r["papers"].values()))
        a, b = p["rc10"], p["rc11"]
        print(
            r["id"],
            round(a["displayBodyPt"], 2),
            round(b["displayBodyPt"], 2),
            b["componentArrangement"] or b["fold"] or b["quality"]["strategy"],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc11/paper-fit")
    collect(parser.parse_args())
