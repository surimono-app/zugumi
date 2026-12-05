"""Replay 1,260 fixed-seed graph and page combinations against the published preceding source."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from browser_env import ROOT, write_json
from review_print_geometry import RC4_ZIP_SHA256, RC5_ZIP_SHA256, digest


def compare(archive, output, revision="rc5"):
    previous_name, previous_sha = {
        "rc5": ("RC4", RC4_ZIP_SHA256),
        "rc6": ("RC5", RC5_ZIP_SHA256),
    }[revision]
    if digest(archive) != previous_sha:
        raise ValueError(f"{previous_name}の配布ZIPとハッシュが一致しません。")
    with TemporaryDirectory() as temp:
        previous = Path(temp, "old")
        with ZipFile(archive) as package:
            for entry in package.namelist():
                if entry.startswith("zugumi/src/") and entry.endswith(".ts"):
                    target = previous / entry.removeprefix("zugumi/")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(package.read(entry))
        output.mkdir(parents=True, exist_ok=True)
        for suite in ("standard", "boundaries"):
            result = Path(temp, suite + ".json")
            subprocess.run(
                ["bun", "scripts/compare-routing-corpus.ts", previous, result, suite],
                cwd=ROOT,
                check=True,
            )
            data = json.loads(result.read_text())
            data["command"] = f"python3 scripts/check_rc5_layout_corpus.py <{previous_name} zip>"
            if revision != "rc5":
                data["command"] += f" --revision {revision}"
            data["previousArchiveSHA256"] = previous_sha
            data["coreSHA256"] = digest(ROOT / "dist/zugumi.js")
            if data["regressions"] or data["candidate"]["selfIntersectingEdges"]:
                raise ValueError(f"{suite}: {data['regressions']}, {data['candidate']}")
            write_json(output / f"routing-{suite}.json", data)
            print(suite, data["samples"], "配置・用紙内収容の後退なし")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous", type=Path)
    cli.add_argument("--revision", choices=("rc5", "rc6"), default="rc5")
    cli.add_argument("--output", type=Path)
    options = cli.parse_args()
    compare(options.previous, options.output or ROOT / "evidence" / options.revision, options.revision)
