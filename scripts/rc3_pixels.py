"""Verify unchanged non-cyclic specimens against pixels taken from the actual RC2 ZIP."""

import argparse
import hashlib
import io
from pathlib import Path
import tempfile
from zipfile import ZipFile

from PIL import Image, ImageChops

from browser_env import ROOT, bundle_hashes, write_json
from capture import capture

RC2 = "fecad19491df64a92532f0115e32373d19e4b4ab3b8766ecaa680ec36eb1f51e"


def compare(archive, candidate):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != RC2:
        raise ValueError("The previous ZIP does not match the delivered RC2.")
    with ZipFile(archive) as z:
        prefix = "zugumi/evidence/specimens/"
        names = sorted(
            name[len(prefix) :]
            for name in z.namelist()
            if name.startswith(prefix) and name.endswith(".png")
        )
        files = sorted(p.name for p in (candidate / "specimens").glob("*.png"))
        assert files == names and len(names) == 32, (files, names)
        rows = []
        for name in names:
            with (
                Image.open(io.BytesIO(z.read(prefix + name))) as previous,
                Image.open(candidate / "specimens" / name) as current,
            ):
                assert current.size == previous.size, name
                diff = ImageChops.difference(
                    previous.convert("RGB"), current.convert("RGB")
                )
                bounds = diff.getbbox()
                pixels = (
                    0
                    if bounds is None
                    else sum(
                        value[:3] != (0, 0, 0) for value in diff.crop(bounds).getdata()
                    )
                )
                rows.append(
                    {"image": name, "pixelDifferences": pixels, "changedBounds": bounds}
                )
    checked = {
        "bundleSHA256": bundle_hashes(),
        "previousArchiveSHA256": RC2,
        "images": rows,
        "identical": sum(r["pixelDifferences"] == 0 for r in rows),
    }
    return checked


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rc2", type=Path)
    p.add_argument(
        "--report", type=Path, default=ROOT / "evidence/rc3/legacy-pixels.json"
    )
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="zugumi-noncyclic-") as tmp:
        target = Path(tmp)
        capture(target, True)
        result = compare(args.rc2, target)
    write_json(args.report, result)
    print(
        f"{result['identical']} / {len(result['images'])} previous images exactly match"
    )
    for row in result["images"]:
        if row["pixelDifferences"]:
            print(row)
    raise SystemExit(int(result["identical"] != len(result["images"])))
