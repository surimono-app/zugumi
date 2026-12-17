"""Build and run the offline WKWebView proof, or recheck a saved native report."""

import argparse
import csv
from collections import Counter
import hashlib
import json
import math
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import mac_proof_calibration as calibration

ROOT = Path(__file__).resolve().parents[1]
NATIVE = Path("integration/macos")
SANKEY = "fixtures/unsupported/sankey.mmd"
REJECTED = "fixtures/unsupported/multi-target-style.mmd"
INPUTS = (
    "dist/zugumi.js",
    "comparison/vendor/mermaid-12.2.0.min.js",
    "dist/surimono-bridge.js",
    "integration/surimono/upstream/DiagramGeometry.swift",
    "integration/macos/upstream/RenderedDiagram.swift",
    "integration/macos/proof.js",
    "integration/macos/Proof.swift",
    "integration/macos/PDFMetrics.c",
    "integration/macos/PDFMetrics.h",
    "scripts/mac_proof_calibration.py",
    "fixtures/field-notes.mmd",
    SANKEY,
    REJECTED,
)
PAPERS = {
    key: tuple(mm * 72 / 25.4 for mm in pair)
    for key, pair in {
        "A4": (210, 297),
        "A5": (148, 210),
    }.items()
}
CASES = {
    f"{paper.lower()}-{percent}": (paper, percent / 100)
    for paper in PAPERS
    for percent in (100, 80)
}
LABELS = (
    "取材と資料集め",
    "編集と配布",
    "観察記録を募る",
    "届いた記録を整理する",
    "観察した場所は？",
    "過去の通信を開く",
    "海辺の記録を選ぶ",
    "林の記録を選ぶ",
    "季節の比較記事を探す",
    "特集の構成を決める",
    "誌面を組む",
    "図と本文を校正する",
    "表紙を添える",
    "冊子を綴じる",
    "観察会で配る",
    "配布部数を記録する",
    "海辺",
    "林",
    "比較できる過去記事がある場合",
)
SVG = "{http://www.w3.org/2000/svg}"


class ProofError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise ProofError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hashes(root):
    values = {name: digest(root / name) for name in INPUTS}
    originals = {
        "integration/macos/upstream/RenderedDiagram.swift": "b1a82a47425157350495e658393536fe76e7afed5aca0b7ed3b63ed45ae5425e",
        "integration/surimono/upstream/DiagramGeometry.swift": "a66f3b07357ee50c9608a6278ad98874713666e8a030e72a02eea76b40c1736f",
    }
    require(
        all(values[k] == v for k, v in originals.items()),
        "実機検証に使用する上流ソースが固定版と違います",
    )
    return values


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def inspect_original(path):
    svg = ET.parse(path).getroot()
    require(svg.tag == SVG + "svg", "原図がSVGではありません")
    parts = list(svg.iter())
    for name, count in (("node", 14), ("edgePath", 14), ("cluster", 2)):
        actual = sum(name in p.get("class", "").split() for p in parts)
        require(actual == count, f"原図の {name} は{count}件必要です（実測{actual}件）")
    # Preserve explicit wraps while matching phrases, including one split over two <tspan>s.
    labels = ["".join("".join(p.itertext()).split()) for p in svg.iter(SVG + "text")]
    require(all(label in labels for label in LABELS), "原図の日本語が欠けています")
    try:
        viewbox = [float(x) for x in svg.get("viewBox", "").split()]
    except ValueError as error:
        raise ProofError("原図のviewBoxを読めません") from error
    require(
        len(viewbox) == 4
        and all(math.isfinite(x) for x in viewbox)
        and min(viewbox[2:]) > 0,
        "原図のviewBoxが正の幅と高さを持ちません",
    )
    points = []
    for axis in ("width", "height"):
        length = re.fullmatch(
            r"([+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(pt|px)?", svg.get(axis, "")
        )
        require(length is not None, f"原図の{axis}に絶対寸法がありません")
        value = float(length[1]) * (1 if length[2] == "pt" else 0.75)
        require(
            math.isfinite(value) and value > 0, f"原図の{axis}が正の寸法ではありません"
        )
        points.append(value)
    require(
        abs((points[0] / points[1]) / (viewbox[2] / viewbox[3]) - 1) < 0.001,
        "原図の物理寸法とviewBoxの縦横比が違います",
    )
    ids = [element.get("id") for element in parts if element.get("id")]
    require(len(ids) == len(set(ids)), "原図のIDに重複があります")
    refs = [
        v
        for element in parts
        for k, v in element.attrib.items()
        if k in ("marker-start", "marker-end") and v != "none"
    ]
    require(
        len(refs) >= 14
        and all(
            v.startswith("url(#") and v.endswith(")") and v[5:-1] in ids for v in refs
        ),
        "原図の矢頭の参照を解決できません",
    )
    require(
        not any(
            el.tag in (SVG + "script", SVG + "image", SVG + "foreignObject")
            for el in parts
        ),
        "原図に静的なベクター以外の要素があります",
    )
    return points


def inspect_sankey(path, source):
    """Read both topology and quantities back from a serialized Mermaid Sankey."""
    rows = csv.reader(line for line in source.splitlines()[1:] if line.strip())
    links = {}
    incoming, outgoing = Counter(), Counter()
    for start, end, quantity in rows:
        value = int(quantity)
        outgoing[start] += value
        incoming[end] += value
        links[start, end] = value
    names = list(dict.fromkeys(name for pair in links for name in pair))
    expected = [name + str(max(incoming[name], outgoing[name])) for name in names]
    svg = ET.parse(path).getroot()
    require(svg.tag == SVG + "svg", "サンキー図がSVGではありません")
    labels = svg.findall(f".//{SVG}g[@class='node-labels']/{SVG}text")
    require(["".join("".join(x.itertext()).split()) for x in labels] == expected,
            "サンキー図のラベルまたは数量が原文と違います")

    number = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
    nodes = svg.findall(f".//{SVG}g[@class='nodes']/{SVG}g[@class='node']")
    require(len(nodes) == len(names), "サンキー図のノード数が違います")
    boxes = []
    for node in nodes:
        origin = re.fullmatch(rf"translate\(\s*({number})[, ]+({number})\s*\)",
                              node.get("transform", ""))
        rect = node.find(SVG + "rect")
        require(origin and rect is not None, "サンキー図のノード矩形を確認できません")
        x, y = map(float, origin.groups())
        width, height = (float(rect.get(k, "nan")) for k in ("width", "height"))
        require(all(math.isfinite(v) for v in (x, y, width, height)) and min(width, height) > 0,
                "サンキー図の矩形寸法が不正です")
        boxes.append((x + float(rect.get("x", 0)), y + float(rect.get("y", 0)), width, height))

    def endpoint(x, y, right):
        hits = [name for name, (left, top, w, h) in zip(names, boxes)
                if abs(x - (left + w if right else left)) < 0.1 and top - 0.1 <= y <= top + h + 0.1]
        require(len(hits) == 1, "サンキー図の結線端がノードに一致しません")
        return hits[0]

    # An ID collision anywhere in the same SVG makes a paint reference ambiguous.
    ids = Counter(node.get("id") for node in svg.iter() if node.get("id"))
    gradients = {
        node.get("id") for node in svg.iter()
        if node.tag in (SVG + "linearGradient", SVG + "radialGradient")
        and node.find(SVG + "stop") is not None
    }
    ratios = {}
    pair = rf"({number})[, ]+({number})"
    for edge in svg.findall(f".//{SVG}g[@class='links']/{SVG}g[@class='link']/{SVG}path"):
        paint = edge.get("stroke", "").strip()
        require(bool(paint) and paint != "none", "サンキー図の線色がありません")
        if paint.lower().startswith("url("):
            reference = re.fullmatch(r"url\(#([^\s()]+)\)", paint)
            require(reference and ids[reference[1]] == 1 and reference[1] in gradients,
                    "サンキー図の線のグラデーションを一意に解決できません")
        curve = re.fullmatch(rf"M{pair}C{pair}[, ]+{pair}[, ]+{pair}", edge.get("d", ""))
        stroke = re.fullmatch(rf"({number})(?:px)?", edge.get("stroke-width", ""))
        require(curve and stroke, "サンキー図の結線または線幅が不正です")
        coords = list(map(float, curve.groups()))
        key = endpoint(*coords[:2], right=True), endpoint(*coords[-2:], right=False)
        require(key in links and key not in ratios, "サンキー図の結線が原文と違います")
        ratio = float(stroke[1]) / links[key]
        require(math.isfinite(ratio) and ratio > 0, "サンキー図の線幅が不正です")
        ratios[key] = ratio
    require(ratios.keys() == links.keys() and max(ratios.values()) - min(ratios.values()) < 0.001,
            "サンキー図の結線数または数量比が原文と違います")


def check_rejection(row, source_hash):
    require(isinstance(row, dict) and "failure" not in row and row.get("ok") is False
            and row.get("sourcePreserved") is True and row.get("sourceSHA256") == source_hash
            and type(row.get("svgCount")) is int and row["svgCount"] == 0
            and isinstance(row.get("diagnostics"), list)
            and any(isinstance(d, dict) and d.get("code") == "source-unsupported"
                    and d.get("path") == "source.line[3]" for d in row["diagnostics"]),
            "拒否原稿の source-unsupported・行番号・原文保存・出力なしを確認できません")


def check_index(directory, row, expected_pt):
    name = row["id"]
    index = row.get("hostIndex")
    require(
        isinstance(index, dict)
        and all(
            index.get(key) is True
            for key in ("centerHit", "outsideMiss", "cleanFinalPdf")
        )
        and index.get("number") == 1
        and index.get("pageIndex") == 0,
        f"{name} のPDF索引と原図を対応付けられません",
    )
    expected_labels = {"観察記録を募る", "誌面を組む", "冊子を綴じる", "観察会で配る"}
    offsets = index.get("labelOffsetsPt")
    require(
        isinstance(offsets, list)
        and len(offsets) == 4
        and all(isinstance(o, dict) for o in offsets)
        and {o.get("label") for o in offsets} == expected_labels
        and all(
            finite_number(o.get(axis)) and abs(o[axis]) <= 3.0
            for o in offsets
            for axis in ("dx", "dy")
        ),
        f"{name} の紙面上の日本語と索引の座標が3 ptを超えて異なります",
    )
    index_pdf = directory / "index" / (name + ".pdf")
    require(
        index.get("pdfSHA256") == digest(index_pdf),
        f"{name} の索引用PDFのSHA-256が違います",
    )
    measured = index.get("pointSize")
    require(
        isinstance(measured, list)
        and len(measured) == 2
        and all(
            finite_number(a) and abs(a - b) <= 1 for a, b in zip(measured, expected_pt)
        ),
        f"{name} の索引用PDFと書き出した原図で仕上がり寸法が違います",
    )
    rect = index.get("rectPt")
    require(
        isinstance(rect, list)
        and len(rect) == 4
        and all(finite_number(x) for x in rect)
        and min(rect[2:]) > 0,
        f"{name} の索引のページ上の位置が不明です",
    )


def verify(directory, root):
    raw = json.loads((directory / "native.json").read_text(encoding="utf-8"))
    calibration.validate(
        json.loads((directory / "scanner-check.json").read_text(encoding="utf-8"))
    )
    require(
        isinstance(raw, dict)
        and raw.get("schema") == 2
        and raw.get("platform") == "macOS"
        and raw.get("route") == "WKWebView.printOperation"
        and all(
            isinstance(raw.get(k), str) and raw[k]
            for k in ("systemVersion", "webKitVersion")
        ),
        "macOSの実行環境・印刷経路の記録がありません",
    )
    require(
        raw.get("inputSHA256") == input_hashes(root),
        "入力SHA-256が現在の配布物と一致しません",
    )
    rows = raw.get("cases", [])
    require(
        isinstance(rows, list)
        and len(rows) == len(CASES)
        and all(
            isinstance(row, dict) and isinstance(row.get("id"), str) for row in rows
        )
        and {row["id"] for row in rows} == set(CASES),
        "A4/A5 × 100/80%の4条件が揃っていません",
    )
    summary = []
    failures = [
        f"{r['id']} {r.get('failure', '')}".strip()
        for r in rows
        if r.get("ok") is not True
    ]
    require(not failures, "実機の校正または印刷が失敗しました。" + "／".join(failures))
    for row in rows:
        name = row["id"]
        paper, scale = CASES[name]
        require(
            row.get("paper") == paper and row.get("scale") == scale,
            f"{name} の紙面条件が違います",
        )
        require(
            all(
                row.get(key) is True
                for key in ("ok", "fits", "sourcePreserved", "jsPageIsolated")
            ),
            f"{name} の校正・原文保存・隔離ワールドを確認できません",
        )
        timings = row.get("timingsMs")
        require(
            isinstance(timings, dict)
            and all(
                finite_number(timings.get(stage)) and timings[stage] >= 0
                for stage in (
                    "load",
                    "render",
                    "savePdf",
                    "inspectAndRasterize",
                    "exportIndex",
                )
            ),
            f"{name} の計測時間がありません",
        )
        fonts = row.get("fonts")
        require(
            isinstance(fonts, dict)
            and all(
                isinstance(fonts.get(role), str) and fonts[role]
                for role in ("node", "edge", "group")
            ),
            f"{name} の実書体の記録がありません",
        )
        pdf, svg, png = (
            directory / (name + suffix) for suffix in (".pdf", ".svg", ".png")
        )
        require(
            row.get("sourceSHA256") == raw["inputSHA256"]["fixtures/field-notes.mmd"]
            and row.get("pdfSHA256") == digest(pdf)
            and row.get("svgSHA256") == digest(svg)
            and row.get("pngSHA256") == digest(png),
            f"{name} 原文・成果物のSHA-256が一致しません",
        )
        require(pdf.read_bytes()[:5] == b"%PDF-", f"{name} がPDFではありません")
        require(
            png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n",
            f"{name} の紙面プレビューがPNGではありません",
        )
        svg_pt = inspect_original(svg)
        check_index(directory, row, svg_pt)
        size = row.get("pageSizePt")
        require(
            row.get("nativePageCount") == 1
            and isinstance(size, list)
            and len(size) == 2
            and all(
                finite_number(a) and abs(a - b) <= 0.75
                for a, b in zip(size, PAPERS[paper])
            ),
            f"{name} の実ページ数またはMediaBox寸法が一致しません",
        )
        require(
            type(row.get("glyphsMeasured")) is int
            and row["glyphsMeasured"] >= 50
            and row.get("glyphsOutsidePaper") == 0
            and row.get("glyphsOutsideMargins") == 0,
            f"{name} の日本語の文字枠が本文領域内に収まりません",
        )
        words = (
            "".join(row.get("extractedText", "").split())
            if isinstance(row.get("extractedText"), str)
            else ""
        )
        require(
            all(label in words for label in LABELS)
            and all(words.count(label) >= 2 for label in ("海辺", "林")),
            f"{name} のPDFから対象の日本語を抽出できません",
        )
        require(
            finite_number(row.get("minimumTextPt"))
            and row["minimumTextPt"] >= 7.5
            and finite_number(row.get("minimumStrokePt"))
            and row["minimumStrokePt"] >= 0.5,
            f"{name} はPDFの文字7.5 pt／罫0.5 ptの下限を満たしません",
        )
        require(
            type(row.get("paintedStrokes")) is int
            and row["paintedStrokes"] >= 14
            and type(row.get("shownTextOperations")) is int
            and row["shownTextOperations"] >= 7
            and row.get("unmeasuredOperations") == 0,
            f"{name} のPDF描画命令を測定できません",
        )
        summary.append(
            {
                key: row[key]
                for key in (
                    "id",
                    "pageSizePt",
                    "fonts",
                    "minimumTextPt",
                    "minimumStrokePt",
                    "timingsMs",
                    "hostIndex",
                    "paintedStrokes",
                    "shownTextOperations",
                    "glyphsMeasured",
                    "pdfSHA256",
                    "svgSHA256",
                    "pngSHA256",
                )
            }
        )
    sankey = raw.get("sankey")
    require(isinstance(sankey, dict) and "failure" not in sankey
            and all(sankey.get(key) is True for key in ("ok", "fits", "sourcePreserved"))
            and sankey.get("sourceSHA256") == raw["inputSHA256"][SANKEY],
            "サンキー図の描画・収まり・原文保存を確認できません")
    for variant in ("whole", "paper"):
        path = directory / f"sankey-{variant}.svg"
        require(digest(path) == sankey.get(variant + "SHA256"), "サンキー図のSHA-256が違います")
        inspect_sankey(path, (root / SANKEY).read_text(encoding="utf-8"))
    check_rejection(raw.get("rejection"), raw["inputSHA256"][REJECTED])
    allowed = {"native.json", "scanner-check.json", "report.json", "index",
               "sankey-whole.svg", "sankey-paper.svg"}
    for name in CASES:
        allowed.update((name + ".pdf", name + ".svg", name + ".png", "index/" + name + ".pdf"))
    for path in directory.rglob("*"):
        relative = path.relative_to(directory).as_posix()
        finder_metadata = relative in (".DS_Store", "index/.DS_Store") and path.is_file()
        require(not path.is_symlink() and (relative in allowed or finder_metadata),
                f"拒否検査で予期しない出力が見つかりました。{relative}")
    return {
        "nativePdf": "passed",
        "physicalPaper": "pending",
        "surimonoApp": "pending",
        "systemVersion": raw["systemVersion"],
        "webKitVersion": raw["webKitVersion"],
        "cases": summary,
        "sankey": sankey,
        "rejection": raw["rejection"],
    }


def check_driver_diagnostics(stderr):
    for line in stderr.splitlines():
        if re.search(r"(?:^|/)Proof\.swift:\d+:\d+: (?:warning|error):", line):
            require(not any(fragment in line for fragment in (
                "no 'async' operations occur within 'await'", "inferred to have type '()'", "cast from '()'"
            )), "Proof.swift の非同期JavaScript呼び出しをコンパイラが拒否しました。")


def run_native(output):
    require(
        platform.system() == "Darwin",
        "この検証の実行にはmacOSのGUIセッションが必要です。",
    )
    require(
        shutil.which("xcrun") is not None, "macOSのXcode Command Line Toolsが必要です。"
    )
    require(int(platform.mac_ver()[0].split(".")[0]) >= 15, "macOS 15以降が必要です。")
    require(
        not output.exists(),
        f"出力先がすでに存在します。新しいディレクトリを指定してください。{output}",
    )
    inputs = input_hashes(ROOT)
    with tempfile.TemporaryDirectory(prefix="zugumi-mac-proof-") as temp:
        build = Path(temp)
        obj, binary = build / "PDFMetrics.o", build / "ZugumiProof"
        subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "clang",
                "-std=c11",
                "-O2",
                "-mmacosx-version-min=15.0",
                "-c",
                ROOT / NATIVE / "PDFMetrics.c",
                "-o",
                obj,
            ],
            check=True,
            timeout=180,
        )
        # The fixed host extractor imports this small value type. Build its
        # original module locally without a package resolver or the full app.
        subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "swiftc",
                "-swift-version",
                "5",
                "-parse-as-library",
                "-emit-library",
                "-static",
                "-emit-module",
                "-module-name",
                "SurimonoCore",
                "-emit-module-path",
                build / "SurimonoCore.swiftmodule",
                ROOT / NATIVE / "upstream/RenderedDiagram.swift",
                "-o",
                build / "libSurimonoCore.a",
            ],
            check=True,
            timeout=180,
        )
        compiled = subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "swiftc",
                "-swift-version",
                "5",
                "-parse-as-library",
                "-import-objc-header",
                ROOT / NATIVE / "PDFMetrics.h",
                "-I",
                build,
                "-L",
                build,
                "-lSurimonoCore",
                ROOT / NATIVE / "Proof.swift",
                ROOT / "integration/surimono/upstream/DiagramGeometry.swift",
                obj,
                "-framework",
                "AppKit",
                "-framework",
                "WebKit",
                "-framework",
                "PDFKit",
                "-framework",
                "CoreGraphics",
                "-o",
                binary,
            ],
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=300,
        )
        sys.stderr.write(compiled.stderr)
        check_driver_diagnostics(compiled.stderr)
        compiled.check_returncode()
        fixture = build / "calibration.pdf"
        fixture.write_bytes(calibration.build_pdf())
        measured = subprocess.run(
            [binary, "--measure", fixture],
            stdout=subprocess.PIPE,
            text=True,
            check=True,
            timeout=30,
        )
        scanner_check = {
            "fixtureSHA256": digest(fixture),
            "pages": json.loads(measured.stdout),
        }
        calibration.validate(scanner_check)
        manifest = build / "inputs.json"
        manifest.write_text(json.dumps(inputs), encoding="utf-8")
        output.mkdir(parents=True, exist_ok=False)
        (output / "scanner-check.json").write_text(
            json.dumps(scanner_check, indent=2) + "\n", encoding="utf-8"
        )
        subprocess.run([binary, ROOT, output, manifest], check=True, timeout=360)
    report = verify(output, ROOT)
    (output / "report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return report


def main():
    parser = argparse.ArgumentParser(
        description="macOS WKWebViewの印刷PDFと元SVGを検査します。"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="新規作成する出力先")
    group.add_argument(
        "--verify",
        type=Path,
        help="保存済みPDF・SVGのハッシュ、日本語、印刷実測記録を照合",
    )
    args = parser.parse_args()
    target = (
        args.verify
        or args.output
        or Path("mac-proof-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    ).resolve()
    try:
        report = verify(target, ROOT) if args.verify else run_native(target)
    except (
        ProofError,
        OSError,
        ValueError,
        ET.ParseError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"実機検証を完了できませんでした。{exc}", file=sys.stderr)
        return 1
    print(f"{len(report['cases'])}条件のWKWebView PDFと元SVGを照合しました。{target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
