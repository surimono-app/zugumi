"""Build the offline Japanese proof font and per-figure subsets from the pinned Noto face."""

import base64
import json
import subprocess
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from browser_env import PIN, ROOT
from fontTools import subset
from fontTools.ttLib import TTFont

FAMILY = "Noto Sans CJK JP"
LICENSE = (ROOT / "licenses/preview-fonts-OFL.txt").read_text()
OUT = ROOT / "evidence/rc10/systems"
FIXTURES = ROOT / "fixtures/system-design"


def cut_font(font, chars):
    missing = {ord(c) for c in chars} - font.getBestCmap().keys()
    if missing:
        raise ValueError(
            f"Missing Japanese glyphs {''.join(map(chr, sorted(missing)))}"
        )
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.layout_features = ["*"]
    options.notdef_outline = True
    worker = subset.Subsetter(options=options)
    worker.populate(text=chars)
    worker.subset(font)
    font.flavor = "woff"
    buffer = BytesIO()
    font.save(buffer)
    return buffer.getvalue()


def build_shared():
    path = Path(
        subprocess.check_output(["fc-match", "-f", "%{file}", FAMILY], text=True)
    )
    assert sha256(path.read_bytes()).hexdigest() == PIN["fonts"][FAMILY]
    data = json.loads((FIXTURES / "manifest.json").read_text())["cases"]
    for row in data:
        row["source"] = (FIXTURES / (row["id"] + ".mmd")).read_text()
    OUT.mkdir(parents=True, exist_ok=True)
    library = (
        "globalThis.ZugumiSystemCases="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    (OUT / "manuscripts.js").write_text(library)
    templates = Path(__file__).parent / "systems_reader"
    visible_text = library + "".join(
        (templates / file).read_text()
        for file in ("index.html", "reader.js", "sizes.html")
    )
    visible_text += "".join(
        (ROOT / "engineering" / file).read_text()
        for file in ("index.html", "editor.js")
    )
    visible_text += (Path(__file__).parent / "make_systems_reader.py").read_text()
    chars = {c for c in visible_text if c.isprintable()} | {
        chr(i) for i in range(32, 127)
    }
    chars.update("→←・〜、。％（）×／「」⇒─…‐–—※©±≥≤◎○●★«»")
    with TTFont(path, fontNumber=0, recalcTimestamp=False) as font:
        assert font["name"].getDebugName(1) == FAMILY
        (OUT / "system-sans.woff").write_bytes(cut_font(font, "".join(sorted(chars))))
    (OUT / "fonts-OFL.txt").write_text(LICENSE)
    return data


@lru_cache(maxsize=192)
def glyph_woff(chars):
    with TTFont(OUT / "system-sans.woff", recalcTimestamp=False) as font:
        return base64.b64encode(cut_font(font, chars)).decode()


if __name__ == "__main__":
    print(len(build_shared()), "manuscripts")
