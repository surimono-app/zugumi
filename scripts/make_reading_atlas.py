"""Render the reading-order atlas from the shipped print engine; use actual SVG geometry."""

import argparse
import base64
import hashlib
import json
import re
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools import subset
from fontTools.ttLib import TTFont

from browser_env import ROOT, browser_session, clean_consumer, render
from theme_gallery import standalone_svg

MODES = {
    "off": {"paperFold": "off"},
    "auto": {"paperFold": "auto", "paperFoldStyle": "auto"},
    "snake": {"paperFold": "branches", "paperFoldStyle": "snake", "paperFoldLanes": 3},
    "return": {
        "paperFold": "branches",
        "paperFoldStyle": "return",
        "paperFoldLanes": 3,
    },
    "manual": {"paperFold": "branches", "paperFoldStyle": "auto", "paperFoldLanes": 3},
}
DIRECTIONS = {"tb": "上から下", "lr": "左から右", "rl": "右から左", "bt": "下から上"}


def manuscripts(include_review=False):
    rows = []
    for direction, name in DIRECTIONS.items():
        rows.append(
            dict(
                id=f"proof-{direction}",
                title=f"校正刷りを回す（{name}）",
                purpose="AからIまでの九工程です。三つに分けたときは、CからD、FからGを結ぶ矢印を追うと次の読み始めが分かります。",
                path=f"reading/proof-{direction}.mmd",
                direction=direction.upper(),
                tags=["九工程", "読み順の比較"],
            )
        )
    rows.extend(
        [
            dict(
                id="six-steps",
                title="六工程の横組",
                purpose="二行の境目で、次の行を右端から読む蛇行と左端へ戻る経路を比較します。短い直列工程で自動モードの選択を確かめられます。",
                path="reading/six-steps.mmd",
                direction="LR",
                tags=["短い工程", "自動判定"],
            ),
            dict(
                id="revision-loop",
                title="差し戻しのある長い編集工程",
                purpose="中央の校正で本文編集に戻る経路と、校了後に続く工程を追います。折り返した図でも、戻り線と条件が同じ場所を指すかを確認できます。",
                path="reading/revision-loop.mmd",
                direction="TB",
                tags=["循環と直列", "校了"],
            ),
        ]
    )
    rows.append(
        dict(
            id="two-kanji",
            title="二字の判定と七つの分岐",
            purpose="受付が七つの判定に分かれる原稿です。書籍テーマでは中央の「例示」をA4は一行、A5は「例」「示」の二行で組みます。",
            path="typesetting/two-kanji.mmd",
            direction="TB",
            tags=["七分岐", "二字の判定"],
        )
    )
    rows.append(
        dict(
            id="independent-desks",
            title="音声と写真の独立した受付",
            purpose="枠をまたぐ線がない二つの工程です。自動では、枠内の文字や線を保って枠ごと次の行へ移せます。",
            theme="senmei",
            path="reading/independent-desks.mmd",
            direction="BT",
            tags=["独立した枠", "太罫", "A5"],
        )
    )
    fixture = ROOT / "fixtures/complex/manifest.json"
    for row in json.loads(fixture.read_text())["cases"]:
        rows.append(dict(row, path=f"complex/{row['id']}.mmd"))
    rows.append(
        dict(
            id="fold-branch",
            title="海辺と林で分かれる編集工程",
            path="folding/edition-branch-tb.mmd",
            purpose="スマートフォンで27件の書体診断が出た原稿。明朝の書籍テーマで、海辺と林の記録が合流するまでを追えます。",
            direction="TB",
            tags=["書籍", "スマートフォン"],
        )
    )
    if include_review:
        review = json.loads((ROOT / "fixtures/proofreading/manifest.json").read_text())
        for item in review["cases"]:
            rows.append(dict(item, path=f"proofreading/{item['id']}.mmd"))
    return rows


class EmbeddedFaces:
    """Subset the shipped OFL faces to exactly the glyphs in each standalone figure."""

    def __init__(self):
        path = ROOT / "comparison/font-data.js"
        self.data = json.loads(path.read_text().split(" = ", 1)[1].rstrip(";\n"))
        self.cache = {}

    def include(self, svg):
        faces = []
        text_by_family = {}
        for el in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text"):
            family = el.attrib["font-family"].strip('"')
            text_by_family.setdefault(family, set()).update("".join(el.itertext()))
        for item in self.data["faces"]:
            family = item["family"]
            if family not in text_by_family:
                continue
            chars = "".join(sorted(text_by_family[family]))
            key = (family, chars)
            if key not in self.cache:
                font = TTFont(
                    BytesIO(base64.b64decode(item["woff"])), recalcTimestamp=False
                )
                missing = set(map(ord, chars)) - font.getBestCmap().keys()
                if missing:
                    raise ValueError((family, [hex(p) for p in sorted(missing)]))
                options = subset.Options()
                options.name_IDs = ["*"]
                options.name_languages = ["*"]
                sub = subset.Subsetter(options=options)
                sub.populate(text=chars)
                sub.subset(font)
                buf = BytesIO()
                font.save(buf)
                font.close()
                self.cache[key] = dict(
                    item, woff=base64.b64encode(buf.getvalue()).decode()
                )
            faces.append(self.cache[key])
        if len(faces) != len(text_by_family):
            raise ValueError(f"Missing static font for {list(text_by_family)}")
        return standalone_svg(svg, dict(self.data, faces=faces))[0]


def summarize(result, proof, svg):
    tree = ET.fromstring(svg)
    roles = {}
    for el in tree.iter("{http://www.w3.org/2000/svg}text"):
        role = el.attrib.get("data-zg-role", "other")
        point = (
            float(el.attrib["font-size"].removesuffix("px"))
            * 72
            / 96
            * result["placement"]["totalScale"]
        )
        roles[role] = round(min(point, roles.get(role, point)), 2)
    layout = result["layout"]
    fold = layout.get("fold")
    bounds = result["placement"]["after"]
    return {
        "proof": proof["ok"],
        "fits": result["fits"],
        "size": [round(bounds[k] * 25.4 / 72, 2) for k in ("widthPt", "heightPt")],
        "textPt": min(roles.values()),
        "roleTextPt": roles,
        "nodes": len(layout["nodes"]),
        "edges": len(layout["edges"]),
        "style": fold["style"] if fold else "off",
        "lanes": fold["lanes"] if fold else 1,
        "cycleBlocks": fold.get("cycleBlocks", 0) if fold else 0,
        "axis": fold["axis"] if fold else None,
        "frameArrangement": layout.get("frameArrangement"),
        "reason": list(
            dict.fromkeys(
                d["message"]
                for d in (proof["diagnostics"] + result["diagnostics"])
                if d["code"].startswith(("paper.", "paper-fold"))
            )
        ),
    }


def generate(out, include_review=False):
    out.mkdir(parents=True, exist_ok=True)
    (out / "svg").mkdir(exist_ok=True)
    (out / "sources").mkdir(exist_ok=True)

    def digest_file(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    core_hash = digest_file(ROOT / "dist/zugumi.js")
    font_hash = digest_file(ROOT / "comparison/font-data.js")
    fonts = EmbeddedFaces()
    data = []
    with (
        browser_session(engine="chromium") as (ctx, meta, network),
        clean_consumer(ctx) as page,
    ):
        for doc in manuscripts(include_review):
            source = (ROOT / "fixtures" / doc["path"]).read_text()
            (out / "sources" / (doc["id"] + ".mmd")).write_text(source)
            row = {**doc, "source": source, "samples": {}}
            for paper in ["A5", "A4"]:
                records = row["samples"][paper] = {}
                for mode, options in MODES.items():
                    proof = render(
                        page,
                        source,
                        "print",
                        doc.get("theme", "shoseki"),
                        paper,
                        mode="proof",
                        **options,
                    )
                    result = (
                        proof
                        if proof["ok"]
                        else render(
                            page,
                            source,
                            "print",
                            doc.get("theme", "shoseki"),
                            paper,
                            mode="view",
                            allowOverflow=True,
                            **options,
                        )
                    )
                    if not result["ok"]:
                        raise ValueError(
                            (doc["id"], paper, mode, result["diagnostics"])
                        )
                    record = summarize(result, proof, result["svg"])
                    drawing = fonts.include(result["svg"])
                    digest = hashlib.sha256(drawing.encode()).hexdigest()[:24]
                    file = f"svg/{digest}.svg"
                    if not (out / file).exists():
                        (out / file).write_text(drawing)
                    records[mode] = {**record, "file": file}
                counts = {(r["nodes"], r["edges"]) for r in records.values()}
                assert len(counts) == 1, (doc["id"], paper, counts)
            data.append(row)
            print(
                doc["id"],
                [(p, row["samples"][p]["auto"]["style"]) for p in ["A5", "A4"]],
                flush=True,
            )
    assert digest_file(ROOT / "dist/zugumi.js") == core_hash
    assert digest_file(ROOT / "comparison/font-data.js") == font_hash
    payload = {
        "engine": meta["chromium"],
        "coreSHA256": core_hash,
        "fontDataSHA256": font_hash,
        "cases": data,
    }
    (out / "samples.js").write_text(
        "globalThis.ReadingAtlas = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    current = {
        r["file"]
        for doc in data
        for paper in doc["samples"].values()
        for r in paper.values()
    }
    for generated in (out / "svg").glob("*.svg"):
        if str(generated.relative_to(out)) not in current and re.fullmatch(
            r"[0-9a-f]{24}", generated.stem
        ):
            generated.unlink()
    from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

    with ZipFile(out / "manuscripts.zip", "w") as archive:
        for item in sorted((out / "sources").glob("*.mmd")):
            info = ZipInfo(item.name, (2026, 1, 1, 0, 0, 0))
            archive.writestr(info, item.read_bytes(), compress_type=ZIP_DEFLATED)
    print(
        dict(
            Counter(
                r["style"]
                for doc in data
                for paper in doc["samples"].values()
                for r in paper.values()
            )
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/rc8/patterns")
    parser.add_argument("--include-review", action="store_true")
    args = parser.parse_args()
    generate(args.output, args.include_review)
