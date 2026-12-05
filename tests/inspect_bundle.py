"""Rebuild the shipping entries with Bun's dependency metadata and compare bytes."""

from pathlib import Path
import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile

import fontTools
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_probe_fonts(temporary, shipped):
    """Rebuild from geometric coordinates and match the font payloads in the JS."""
    generator = ROOT / "src/theme/make_probe_fonts.py"
    shutil.copy(generator, temporary / generator.name)
    subprocess.run([sys.executable, temporary / generator.name], check=True)
    expected = ROOT / "src/theme/probe-font-data.ts"
    generated = temporary / expected.name
    assert expected.read_bytes() == generated.read_bytes()
    rows = []
    for payload in re.findall(r'^  "([^"]+)",', generated.read_text(), re.MULTILINE):
        assert shipped.count(payload.encode("ascii")) == 1
        binary = base64.b64decode(payload, validate=True)
        with TTFont(io.BytesIO(binary), lazy=True) as font:
            assert font.sfntVersion == "\x00\x01\x00\x00"
            assert font.getGlyphOrder() == [".notdef", "box"]
            outlines = font["glyf"]
            points, *_ = outlines["box"].getCoordinates(outlines)
            assert list(points) == [(0, 0), (80, 0), (80, 500), (0, 500)]
            rows.append(
                {
                    "family": font["name"].getDebugName(1),
                    "format": "TrueType",
                    "glyphs": font.getGlyphOrder(),
                    "unitsPerEm": font["head"].unitsPerEm,
                    "advance": font["hmtx"]["box"][0],
                    "bytes": len(binary),
                    "sha256": hashlib.sha256(binary).hexdigest(),
                }
            )
    assert {r["family"]: r["advance"] for r in rows} == {
        "Zugumi Probe Tight": 350,
        "Zugumi Probe Wide": 1700,
    }
    return {
        "generator": generator.relative_to(ROOT).as_posix(),
        "generatorSHA256": sha256(generator),
        "fontToolsBuildVersion": fontTools.version,
        "inputs": "Two empty .notdef glyphs and two rectangles defined by the generator; no external font files.",
        "scope": "In-memory coverage measurement. Serialized SVG text uses resolved host font families.",
        "fonts": rows,
    }


def inspect():
    bun = shutil.which("bun")
    if not bun:
        raise RuntimeError("Bun 1.3.14 must be on PATH")
    data = {}
    with tempfile.TemporaryDirectory(prefix="zugumi-bundle-audit-") as target:
        output = Path(target)
        subprocess.run(
            [bun, "run", "scripts/build.ts", "--metafile", "--output", str(output)],
            check=True,
            cwd=ROOT,
            capture_output=True,
        )
        for name in ["zugumi.js", "index.js", "beautiful-1.1.3.js", "surimono-bridge.js"]:
            observed = output / name
            expected = ROOT / "dist" / name
            assert sha256(observed) == sha256(expected), (
                f"{name} is stale; run bun run build before this check"
            )
            meta = json.loads((output / (name + ".meta.json")).read_text())
            # Metafile inputs enumerate the build graph. System-specific absolute
            # prefixes for node_modules symlinks are irrelevant to the identities.
            normalized = [
                p[p.rfind("node_modules/") :] if "node_modules/" in p else p
                for p in meta["inputs"]
            ]
            packages = sorted(
                {p.split("/")[1] for p in normalized if p.startswith("node_modules/")}
            )
            runtime = [
                p
                for p in normalized
                if not p.startswith(("src/", "scripts/", "node_modules/"))
            ]
            if name in ("zugumi.js", "index.js"):
                assert not packages, packages
                assert runtime == ["zugumi-vendor:api"], runtime
                assert all(
                    p.startswith("src/") or p == "zugumi-vendor:api" for p in normalized
                ), normalized
            elif name == "surimono-bridge.js":
                assert not packages, packages
                assert normalized == ["integration/surimono/bridge.js"], normalized
            else:
                assert packages == ["beautiful-mermaid", "elkjs", "entities"], packages
                assert not runtime, runtime
            data[name] = {
                "sha256": sha256(expected),
                "bytes": expected.stat().st_size,
                "buildInputs": sorted(normalized),
                "npmPackages": packages,
            }
        probes = inspect_probe_fonts(output, (output / "zugumi.js").read_bytes())
    result = {
        "bun": subprocess.check_output([bun, "--version"], text=True).strip(),
        "buildScriptSHA256": sha256(ROOT / "scripts/build.ts"),
        "originalProbeFonts": probes,
        "files": data,
    }
    (ROOT / "evidence").mkdir(exist_ok=True)
    (ROOT / "evidence/bundle-contents.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        "Identical shipping bytes, core inputs isolated, vendor packages:",
        data["beautiful-1.1.3.js"]["npmPackages"],
    )


if __name__ == "__main__":
    inspect()
