"""Create comparison-only Japanese WOFF subsets for all bundled manuscripts."""

import argparse
import base64
import hashlib
import json
import subprocess
from io import BytesIO
from pathlib import Path

from check_large_manuscripts import paper_sources
from fontTools import subset
from fontTools.ttLib import TTFont
from generate_route_manuscripts import cases as generated_cases

ROOT = Path(__file__).resolve().parents[1]


def build():
    pinned = json.loads((ROOT / "scripts/browser-lock.json").read_text())
    corpus = [
        ROOT / "fixtures/field-notes.mmd",
        *(ROOT / "fixtures/coverage").glob("*.mmd"),
        ROOT / "fixtures/coverage/manifest.json",
        *(ROOT / "fixtures/folding").glob("*.mmd"),
        *(ROOT / "fixtures/complex").glob("*.mmd"),
        *(ROOT / "fixtures/reading").glob("*.mmd"),
        *(ROOT / "fixtures/page-fit").glob("*.mmd"),
        *(ROOT / "fixtures/compound-runs").glob("*.mmd"),
        *(ROOT / "fixtures/system-design").glob("*.mmd"),
        ROOT / "fixtures/system-design/manifest.json",
        *(ROOT / "fixtures/development-formats").glob("*.mmd"),
        ROOT / "fixtures/development-formats/manifest.json",
        *(ROOT / "fixtures/architecture-levels").glob("*.mmd"),
        ROOT / "fixtures/architecture-levels/manifest.json",
        *(ROOT / "fixtures/quality-cases").glob("*.mmd"),
        ROOT / "fixtures/quality-cases/manifest.json",
        *(ROOT / "fixtures/paper-cases").glob("*.mmd"),
        ROOT / "fixtures/paper-cases/manifest.json",
        *(ROOT / "fixtures/readability-cases").glob("*.mmd"),
        ROOT / "fixtures/readability-cases/manifest.json",
        *(ROOT / "fixtures/chart-cases").glob("*.mmd"),
        ROOT / "fixtures/chart-cases/manifest.json",
        *(ROOT / "fixtures/routing-readability-cases").glob("*.mmd"),
        ROOT / "fixtures/routing-readability-cases/manifest.json",
        *(ROOT / "fixtures/japanese-wrap-cases").glob("*.mmd"),
        ROOT / "fixtures/japanese-wrap-cases/manifest.json",
        *(ROOT / "fixtures/self-loop-cases").glob("*.mmd"),
        ROOT / "fixtures/self-loop-cases/manifest.json",
        *(ROOT / "fixtures/native-refinement-cases").glob("*.mmd"),
        ROOT / "fixtures/native-refinement-cases/manifest.json",
        *(ROOT / "fixtures/state-refinement-cases").glob("*.mmd"),
        ROOT / "fixtures/state-refinement-cases/manifest.json",
        *(ROOT / "fixtures/er-refinement-cases").glob("*.mmd"),
        ROOT / "fixtures/er-refinement-cases/manifest.json",
        *(ROOT / "fixtures/sequence-refinement-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-refinement-cases/manifest.json",
        *(ROOT / "fixtures/c4-refinement-cases").glob("*.mmd"),
        ROOT / "fixtures/c4-refinement-cases/manifest.json",
        *(ROOT / "fixtures/state-typography-cases").glob("*.mmd"),
        ROOT / "fixtures/state-typography-cases/manifest.json",
        *(ROOT / "fixtures/sequence-typography-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-typography-cases/manifest.json",
        *(ROOT / "fixtures/state-identifier-fit-cases").glob("*.mmd"),
        ROOT / "fixtures/state-identifier-fit-cases/manifest.json",
        *(ROOT / "fixtures/sequence-caption-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-caption-cases/manifest.json",
        *(ROOT / "fixtures/state-marker-clearance-cases").glob("*.mmd"),
        ROOT / "fixtures/state-marker-clearance-cases/manifest.json",
        *(ROOT / "fixtures/er-paper-fit-cases").glob("*.mmd"),
        ROOT / "fixtures/er-paper-fit-cases/manifest.json",
        *(ROOT / "fixtures/sequence-clearance-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-clearance-cases/manifest.json",
        *(ROOT / "fixtures/er-visibility-cases").glob("*.mmd"),
        ROOT / "fixtures/er-visibility-cases/manifest.json",
        *(ROOT / "fixtures/er-spacing-cases").glob("*.mmd"),
        ROOT / "fixtures/er-spacing-cases/manifest.json",
        *(ROOT / "fixtures/sequence-identifier-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-identifier-cases/manifest.json",
        *(ROOT / "fixtures/sequence-lane-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-lane-cases/manifest.json",
        *(ROOT / "fixtures/sequence-height-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-height-cases/manifest.json",
        *(ROOT / "fixtures/sequence-recovery-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-recovery-cases/manifest.json",
        *(ROOT / "fixtures/sequence-message-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-message-cases/manifest.json",
        *(ROOT / "fixtures/sequence-self-cases").glob("*.mmd"),
        ROOT / "fixtures/sequence-self-cases/manifest.json",
        ROOT / "comparison/paper-diagnostics.js",
        *(ROOT / "fixtures/proofreading").glob("*.mmd"),
        *(ROOT / "fixtures/typesetting").glob("*.mmd"),
        *(ROOT / "fixtures/page-fit").glob("*.mmd"),
        *(ROOT / "fixtures/compound-runs").glob("*.mmd"),
        *(ROOT / "fixtures/system-design").glob("*.mmd"),
        ROOT / "fixtures/system-design/manifest.json",
        ROOT / "fixtures/complex/manifest.json",
        *(ROOT / "fixtures/corpus").glob("*.mmd"),
        *(ROOT / "fixtures/manuscripts").glob("*.mmd"),
        ROOT / "comparison/index.html",
        ROOT / "distribution/open-kit.html",
        ROOT / "scripts/theme_gallery.py",
        ROOT / "scripts/host_roundtrip_driver.py",
        ROOT / "evidence/rc8/patterns/index.html",
        ROOT / "evidence/rc8/patterns/atlas.js",
        ROOT / "scripts/make_coverage_book.py",
        ROOT / "comparison/app.js",
        ROOT / "comparison/editor.js",
        ROOT / "comparison/route-meter.js",
        ROOT / "comparison/font-controls.js",
        ROOT / "comparison/fonts.js",
        ROOT / "scripts/make-catalog.ts",
        *(ROOT / "src").rglob("*.ts"),
    ]
    text = "".join(p.read_text() for p in corpus) + "Wmi 観察日誌、。「漢字」あア（）—…"
    # Mermaid inserts these glyphs for stereotypes, relations and generated labels.
    text += "«»→←⇒─…‐–—※©±≥≤◎○●★"
    text += "".join(case.source for case in generated_cases())
    text += "".join(paper_sources().values())
    # Script punctuation, UI strings and diagnostics are visible too. The
    # generated probe payload only contains ASCII and contributes no new glyphs.
    points = {ord(c) for c in text if ord(c) >= 32} | set(range(32, 127))
    fonts = []
    for family, expected in pinned["fonts"].items():
        path = Path(
            subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
        )
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Unexpected Japanese source face for {family}")
        face = TTFont(path, fontNumber=0, recalcTimestamp=False)
        if face["name"].getDebugName(1) != family:
            raise ValueError(f"Japanese TTC face 0 does not match {family}")
        options = subset.Options()
        options.name_IDs = ["*"]
        options.name_languages = ["*"]
        options.layout_features = ["*"]
        options.notdef_outline = True
        subsetter = subset.Subsetter(options=options)
        subsetter.populate(unicodes=sorted(points))
        missing = points - face.getBestCmap().keys()
        if missing:
            raise ValueError(f"Missing source glyphs in {family}: {sorted(missing)}")
        subsetter.subset(face)
        face.flavor = "woff"
        output = BytesIO()
        face.save(output)
        binary = output.getvalue()
        fonts.append(
            {
                "family": family,
                "copyright": face["name"].getDebugName(0),
                "sourceSHA256": expected,
                "sha256": hashlib.sha256(binary).hexdigest(),
                "woff": base64.b64encode(binary).decode("ascii"),
            }
        )
        face.close()
    license_path = ROOT / "licenses/preview-fonts-OFL.txt"
    result = {
        "license": license_path.read_text(),
        "codepoints": sorted(points),
        "faces": fonts,
        "uploadExample": {
            "family": "Noto Sans Mono CJK JP",
            "sha256": hashlib.sha256((ROOT / "evidence/rc8/fonts/surimono-font-demo.woff2").read_bytes()).hexdigest(),
            "license": (ROOT / "evidence/rc8/fonts/surimono-font-demo-OFL.txt").read_text(),
        },
    }
    return (
        "globalThis.ZugumiPreviewFontData = "
        + json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = ROOT / "comparison/font-data.js"
    content = build()
    if args.check:
        if content != target.read_text():
            raise SystemExit(
                "The comparison WOFF subsets differ from the pinned fonts and shipped manuscripts."
            )
    else:
        target.write_text(content)
    print(len(content.encode()), "bytes, two Japanese faces")
