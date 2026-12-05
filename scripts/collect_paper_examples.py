"""Record the source, actual-size data and standalone SVG of the paper-routing reader."""

import argparse
import json
import re
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

import fitz
from browser_env import FIELD, ROOT, browser_session, clean_consumer, render, write_json
from check_crossing_changes import intersect
from check_crossing_options import measure
from field_notes_revision import geometry
from generate_route_manuscripts import cases
from print_layout_specimens import physical_page
from review_print_geometry import RC6_ZIP_SHA256, NS, baseline_dist, digest, inspect, number, route
from theme_gallery import standalone_svg


TITLES = {
    "routing": "申込から契約まで",
    "framed": "取材から編集部へ",
    "branch": "海辺と林の編集工程",
    "vertical": "春号の制作と保管",
    "horizontal": "春号の制作と発送",
    "reverse": "右から始まる制作工程",
    "field": "自然観察通信の編集工程",
}


def selections():
    bypass = next(c for c in cases() if c.key == "bypass-LR-01")
    horizontal = (ROOT / "fixtures/folding/edition-long-lr.mmd").read_text()
    return {
        "routing": (bypass.source, bypass.theme),
        "framed": (
            (ROOT / "fixtures/folding/framed-junction.mmd").read_text(),
            "benigara",
        ),
        "branch": (
            (ROOT / "fixtures/folding/edition-branch-tb.mmd").read_text(),
            "shoseki",
        ),
        "vertical": ((ROOT / "fixtures/corpus/long-chain.mmd").read_text(), "sumikei"),
        "horizontal": (horizontal, "aizuri"),
        "reverse": (horizontal.replace("flowchart LR", "flowchart RL", 1), "benigara"),
        "field": (
            FIELD,
            json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()),
        ),
    }


def stats(result):
    root = ET.fromstring(result["svg"])
    shape = lambda selector: root.findall(".//" + NS + "g[@" + selector + "]")
    edges = shape("data-edge")
    bends = sum(len(route(e.find(NS + "path"))[1]) - 1 for e in edges)
    return {
        "widthMm": round(number(root, "width") * 25.4 / 72, 3),
        "heightMm": round(number(root, "height") * 25.4 / 72, 3),
        "fits": result["fits"],
        "fold": result["layout"].get("fold"),
        "crossings": len(intersect(result["svg"])),
        "crossingPoints": [r["point"] for r in intersect(result["svg"])],
        "bends": bends,
        "nodes": len(shape("data-node")),
        "edges": len(edges),
        "nodeTextLines": sum(
            len(list(n.iter(NS + "tspan"))) for n in shape("data-node")
        ),
        "groups": len(shape("data-group")),
        "diagnostics": [d["code"] for d in result["diagnostics"]],
        "scale": result["placement"]["totalScale"],
    }


def unchanged_meaning(svg):
    root = ET.fromstring(svg)
    from coverage_geometry import markers_of

    markers = {m.get("id"): m for m in root.iter(NS + "marker")}
    text = lambda e: "".join(n.text or "" for n in e.iter(NS + "tspan"))
    pairs = []
    for e in root.findall(f".//{NS}g[@data-edge]"):
        p = e.find(NS + "path")
        pairs.append(
            (
                e.get("data-start"),
                e.get("data-end"),
                markers_of(p, markers),
                p.get("stroke-dasharray"),
                p.get("stroke-width"),
            )
        )
    return {
        "nodes": {
            e.get("data-node"): (text(e), e.get("data-parent"), e.find("*").tag)
            for e in root.findall(f".//{NS}g[@data-node]")
        },
        "captions": {
            e.get("data-edge-label"): text(e)
            for e in root.findall(f".//{NS}g[@data-edge-label]")
        },
        "edges": sorted(pairs),
    }


def collect(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    drawings = out / "drawings"
    drawings.mkdir(exist_ok=True)
    sources = selections()
    assets = json.loads(
        (ROOT / "comparison/font-data.js").read_text().split(" = ", 1)[1].rstrip(";\n")
    )
    records = {}
    with (
        tempfile.TemporaryDirectory() as tmp,
        browser_session(strict=True) as (ctx, env, network),
        fitz.open() as book,
    ):
        prior = Path(tmp)
        baseline_dist(args.baseline, prior, RC6_ZIP_SHA256)
        with (
            clean_consumer(ctx, dist=prior) as old,
            clean_consumer(ctx, dist=args.dist) as now,
        ):
            assert old.evaluate("Zugumi.version") == "0.1.0-rc.6"
            assert now.evaluate("Zugumi.version") == "0.1.0-rc.7"
            proof = ctx.new_page()
            toc = []
            for paper in ("A5", "A4"):
                for cid, (source, theme) in sources.items():
                    variants = {}
                    reference = None
                    keys = (
                        ("rc6", "off")
                        if cid in ("routing", "field", "framed")
                        else (
                            "off",
                            "linear",
                            "branches",
                            "linear-elongated",
                            "branches-elongated",
                        )
                    )
                    for key in keys:
                        host = old if key == "rc6" else now
                        mode, _, when = key.partition("-")
                        kwargs = (
                            {}
                            if key == "rc6"
                            else {
                                "paperFold": mode,
                                "paperFoldWhen": when or "overflow",
                            }
                        )
                        request = dict(theme=theme, paper=paper, **kwargs)
                        r = render(host, source, mode="proof", **request)
                        if not r["ok"]:
                            assert all(
                                d["code"] == "paper.overflow" for d in r["diagnostics"]
                            ), r["diagnostics"]
                            r = render(
                                host, source, mode="view", allowOverflow=True, **request
                            )
                            assert not r["fits"]
                        assert r["ok"] and r["source"] == source
                        svg = r["svg"]
                        semantic = unchanged_meaning(svg)
                        if reference is None:
                            reference = semantic
                        else:
                            assert semantic == reference, (paper, cid, key)
                        row = stats(r)
                        if cid == "routing":
                            row["thickLengthMm"] = measure(
                                svg, next(c for c in cases() if c.key == "bypass-LR-01")
                            )["thickEdgeLengthMm"]
                        if cid == "field":
                            row["frame"] = geometry(svg)
                            field = inspect(r)
                            assert row["crossings"] == 0 and field["totalBends"] == 4
                        filename = f"{cid}-{paper.lower()}-{key}.svg"
                        (drawings / filename).write_text(svg)
                        row["svg"] = filename
                        variants[key] = row
                        if key == keys[-1] and row["fits"]:
                            face_svg, _ = standalone_svg(svg, assets)
                            page_bytes, margins = physical_page(
                                proof,
                                face_svg,
                                paper,
                                TITLES[cid],
                                "図組 RC7　印刷向け",
                            )
                            with fitz.open(stream=page_bytes, filetype="pdf") as page:
                                assert len(page) == 1
                                text = "".join(page[0].get_text().split())
                                for name, _, _ in semantic["nodes"].values():
                                    assert re.sub(r"\s+", "", name) in text, (
                                        paper,
                                        cid,
                                        name,
                                    )
                                book.insert_pdf(page)
                            toc.append([1, f"{paper}　{TITLES[cid]}", len(book)])
                            row["pdfPage"] = len(book)
                            row["marginsMm"] = [round(v, 2) for v in margins]
                    record = records.setdefault(
                        cid,
                        {
                            "title": TITLES[cid],
                            "theme": theme if isinstance(theme, str) else theme["id"],
                            "source": source,
                            "papers": {},
                        },
                    )
                    record["papers"][paper] = variants
            book.set_toc(toc)
            book.save(out / "paper-examples.pdf", garbage=4, deflate=True)
            assert not network
    r = records["routing"]["papers"]["A5"]
    assert r["off"]["crossings"] < r["rc6"]["crossings"] == 6
    for cid, key in (
        ("vertical", "linear"),
        ("horizontal", "linear"),
        ("reverse", "linear"),
        ("branch", "branches"),
    ):
        v = records[cid]["papers"]["A5"]
        assert not v["off"]["fits"] and v[key]["fold"] and v[key]["fits"], (cid, v)
    assert not records["branch"]["papers"]["A5"]["linear"]["fits"]
    for cid, key in (
        ("vertical", "linear"),
        ("horizontal", "linear"),
        ("reverse", "linear"),
        ("branch", "branches"),
    ):
        v = records[cid]["papers"]["A4"]
        assert v["off"]["fits"] and not v[key]["fold"] and v[key + "-elongated"]["fold"]
    write_json(
        out / "examples.json",
        {
            "coreSHA256": digest(args.dist / "zugumi.js"),
            "previousArchiveSHA256": RC6_ZIP_SHA256,
            "environment": env,
            "externalRequests": network,
            "examples": records,
            "pdfSHA256": digest(out / "paper-examples.pdf"),
        },
    )
    print(
        "Verified", len(records), "documents;", len(toc), "full-size sheets", flush=True
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    collect(parser.parse_args())
