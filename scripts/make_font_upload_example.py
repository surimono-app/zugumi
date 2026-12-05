"""Build the OFL-licensed upload example using FontTools with Brotli support."""

import argparse
import hashlib
import json
import subprocess
from io import BytesIO
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
FAMILY = "Noto Sans Mono CJK JP"
OUTPUT = ROOT / "evidence/rc8/fonts"


def build():
    pinned = json.loads((ROOT / "scripts/browser-lock.json").read_text())["fonts"]
    filename, index = subprocess.check_output(
        ["fc-match", "-f", "%{file}|%{index}", FAMILY], text=True
    ).split("|")
    source = Path(filename)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == pinned["Noto Sans CJK JP"]

    points = set(range(32, 127)) | {ord("第")}
    for manuscript in (ROOT / "fixtures").rglob("*.mmd"):
        points.update(ord(c) for c in manuscript.read_text() if ord(c) >= 32)

    with TTFont(source, fontNumber=int(index), recalcTimestamp=False) as face:
        assert face["name"].getDebugName(1) == FAMILY
        # Some negative fixtures intentionally request glyphs missing in Noto.
        included = points & set(face.getBestCmap())
        options = subset.Options()
        options.name_IDs = ["*"]
        options.name_languages = ["*"]
        options.layout_features = ["*"]
        options.notdef_outline = True
        subsetter = subset.Subsetter(options=options)
        subsetter.populate(unicodes=sorted(included))
        subsetter.subset(face)
        face.flavor = "woff2"
        buffer = BytesIO()
        face.save(buffer)
        copyright_notice = face["name"].getDebugName(0)

    existing = (ROOT / "licenses/preview-fonts-OFL.txt").read_text()
    license_text = f"{FAMILY} — {copyright_notice}\n\n" + existing[existing.index("This Font Software"):]
    return {
        "surimono-font-demo.woff2": buffer.getvalue(),
        "surimono-font-demo-OFL.txt": license_text.encode(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    for name, content in build().items():
        path = OUTPUT / name
        if args.check:
            assert path.read_bytes() == content, name
        else:
            path.write_bytes(content)
        print(name, len(content), hashlib.sha256(content).hexdigest())
