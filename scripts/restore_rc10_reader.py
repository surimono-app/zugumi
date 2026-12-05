"""Build the RC10 comparison index from the measurements preserved with the development snapshot."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence/rc10/paper-fit"


def build():
    catalogue = json.loads((OUT / "catalog.json").read_text())
    counts, timing = {}, {}
    rows = {r["id"]: {k: r[k] for k in ("id", "name", "theme")} for r in catalogue}
    with ZipFile(ROOT / "evidence/rc7/paper-manuscripts.zip") as z:
        source_folder = OUT / "sources"
        source_folder.mkdir(exist_ok=True)
        for row in catalogue:
            (source_folder / f"{row['id']}.mmd").write_bytes(
                z.read(row["file"].removeprefix("manuscripts/"))
            )
    for browser in ("chromium", "webkit"):
        measures = {
            key: json.loads((OUT / f"{key}-{browser}.json").read_text())["rows"]
            for key in ("previous", "previous-auto", "current")
        }
        counts[browser] = {}
        for size in ("A4", "A5"):
            counts[browser][size] = {
                out: sum(r["papers"][size]["fits"] for r in measures[key].values())
                for key, out in (
                    ("previous", "legacy"),
                    ("previous-auto", "old"),
                    ("current", "current"),
                )
            }
            for key, row in rows.items():
                current = measures["current"][key]["papers"][size]
                old = measures["previous-auto"][key]["papers"][size]
                fold = current["fold"]
                assert (
                    hashlib.sha256(
                        (OUT / "sources" / (key + ".mmd")).read_bytes()
                    ).hexdigest()
                    == measures["current"][key]["sourceSHA256"]
                )
                row.setdefault(browser, {})[size] = dict(
                    oldFits=old["fits"],
                    fits=current["fits"],
                    oldMin=old["overviewMinPt"],
                    min=current["overviewMinPt"],
                    body=current["bodyPt"],
                    fold=(
                        str(fold["lanes"]) + ("行" if fold["axis"] == "rows" else "列")
                    )
                    if fold
                    else "通常",
                    crossings=current["quality"]["crossings"],
                    bends=current["quality"]["bends"],
                )
    data = dict(
        plates=json.loads((OUT / "plates/measurements.json").read_text()),
        counts=counts,
        rows=list(rows.values()),
        timing=timing,
    )
    (OUT / "results.js").write_text(
        "globalThis.ZugumiPaperReview="
        + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    build()
