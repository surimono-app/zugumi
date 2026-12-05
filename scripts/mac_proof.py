"""Build and run the offline WKWebView proof, or recheck a saved native report."""

import argparse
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
    "fixtures/unsupported/sankey.mmd",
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
        and raw.get("schema") == 1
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
    negative = raw.get("rejection", {})
    require(
        isinstance(negative, dict)
        and negative.get("sourcePreserved") is True
        and type(negative.get("svgCount")) is int
        and negative["svgCount"] == 0
        and isinstance(negative.get("diagnostics"), list)
        and "source-unsupported" in negative["diagnostics"]
        and not any(
            (directory / f"rejected.{suffix}").exists() for suffix in ("pdf", "svg")
        ),
        "校正で拒否したサンキー図に期待する source-unsupported・元の原文・出力なしを確認できません",
    )
    return {
        "nativePdf": "passed",
        "physicalPaper": "pending",
        "surimonoApp": "pending",
        "systemVersion": raw["systemVersion"],
        "webKitVersion": raw["webKitVersion"],
        "cases": summary,
    }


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
        subprocess.run(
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
            check=True,
            timeout=300,
        )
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
