"""Embed Japanese glyphs used by the engineering editor and its manuscripts."""
import base64
import json
import subprocess
from hashlib import sha256
from pathlib import Path

from fontTools.ttLib import TTFont

from browser_env import PIN, ROOT
from make_systems_fonts import FAMILY, LICENSE, OUT, cut_font


def build():
    # Keep the archived proofs and their shared font byte-identical. Use that
    # repertoire as the starting point for the current editor's standalone SVGs.
    with TTFont(OUT / "system-sans.woff") as original:
        glyphs = set(map(chr, original.getBestCmap()))
    for folder in [ROOT / "fixtures/development-formats", ROOT / "fixtures/architecture-levels", ROOT / "fixtures/quality-cases", ROOT / "fixtures/paper-cases", ROOT / "fixtures/readability-cases", ROOT / "fixtures/chart-cases", ROOT / "fixtures/routing-readability-cases", ROOT / "fixtures/japanese-wrap-cases", ROOT / "fixtures/self-loop-cases", ROOT / "fixtures/native-refinement-cases", ROOT / "fixtures/state-refinement-cases", ROOT / "fixtures/er-refinement-cases", ROOT / "fixtures/sequence-refinement-cases", ROOT / "fixtures/c4-refinement-cases", ROOT / "fixtures/state-typography-cases", ROOT / "fixtures/sequence-typography-cases", ROOT / "fixtures/state-identifier-fit-cases", ROOT / "fixtures/sequence-caption-cases", ROOT / "fixtures/state-marker-clearance-cases", ROOT / "fixtures/er-paper-fit-cases", ROOT / "fixtures/sequence-clearance-cases", ROOT / "fixtures/er-visibility-cases", ROOT / "fixtures/er-spacing-cases", ROOT / "fixtures/sequence-identifier-cases", ROOT / "fixtures/sequence-lane-cases", ROOT / "fixtures/sequence-height-cases", ROOT / "fixtures/sequence-recovery-cases", ROOT / "fixtures/sequence-message-cases", ROOT / "fixtures/sequence-self-cases", ROOT / "engineering"]:
        for path in folder.iterdir():
            if path.suffix in {".js", ".html", ".json", ".mmd"}:
                glyphs.update(c for c in path.read_text() if c.isprintable())
    catalogue = (ROOT / "scripts/make-catalog.ts").read_text()
    catalogue += (ROOT / "scripts/make_quality_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_paper_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_readability_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_routing_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_refinement_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_native_fit_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_typography_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_local_fit_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_native_clearance_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_er_visibility_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_compact_labels_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_sequence_layout_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_sequence_recovery_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_sequence_refinement_reader.py").read_text()
    catalogue += (ROOT / "scripts/make_sequence_self_reader.py").read_text()
    catalogue += (ROOT / "scripts/sequence_refinement_viewer.py").read_text()
    catalogue += (ROOT / "scripts/make_development_reader.py").read_text()
    catalogue += (ROOT / "comparison/paper-diagnostics.js").read_text()
    glyphs.update(c for c in catalogue if c.isprintable())
    for source_file in (ROOT / "src").rglob("*.ts"):
        glyphs.update(c for c in source_file.read_text() if c.isprintable())
    path = Path(subprocess.check_output(["fc-match", "-f", "%{file}", FAMILY], text=True))
    if sha256(path.read_bytes()).hexdigest() != PIN["fonts"][FAMILY]:
        raise ValueError(f"Unexpected source font for {FAMILY}")
    with TTFont(path, fontNumber=0, recalcTimestamp=False) as source:
        data = cut_font(source, "".join(sorted(glyphs)))
    payload = {
        "data": base64.b64encode(data).decode("ascii"),
        "codepoints": sorted(map(ord, glyphs)),
        "license": LICENSE,
    }
    (OUT / "editor-font.js").write_text(
        "globalThis.ZugumiEngineeringFont="
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    build()
