"""Compare RC5 with the published RC4 ZIP, using pinned browsers in offline mode."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmark import summarize
from browser_env import (
    DIFFERENCES,
    FIELD,
    ROOT,
    browser_session,
    bundle_hashes,
    clean_consumer,
    comparison_hashes,
    write_json,
)
from compare_upstream_pixels import compare
from profile_print_revision import CALL, measure
from review_print_geometry import RC4_ZIP_SHA256, digest

CHECKS = ("api", "corpus", "cycles", "host", "portable-fonts", "upstream-pixels", "timing")


def measured_height_adjustments(browser):
    theme = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    rows = {
        "A5": {"requestedHeightMm": 172, "warmMs": []},
        "A4": {"requestedHeightMm": 220, "warmMs": []},
    }
    with browser_session(strict=True, engine=browser) as (context, _, network):
        for batch in range(4):
            with clean_consumer(context) as page:
                for size in (("A5", "A4") if batch % 2 == 0 else ("A4", "A5")):
                    row = rows[size]
                    sample = page.evaluate(
                        CALL,
                        dict(
                            source=FIELD,
                            paper=size,
                            theme=theme,
                            expected=[14, 14],
                            repeats=6,
                            allowed=DIFFERENCES,
                            proof=True,
                            heightMm=row["requestedHeightMm"],
                        ),
                    )
                    height = sample["renderedHeightMm"]
                    if sample["scale"] != 1 or abs(height - row["requestedHeightMm"]) > 0.05:
                        raise ValueError(f"{size}: requested {row['requestedHeightMm']} mm, got {height} mm")
                    row["renderedHeightMm"] = round(height, 3)
                    row["warmMs"].extend(sample["rest"])
        if network:
            raise ValueError("外部通信が発生しました。")
    for row in rows.values():
        row["summary"] = summarize(row["warmMs"])
    return rows


def execute(archive, browser, check, output):
    report = output / f"{check}-{browser}.json"
    if check == "timing":
        data = measure(
            archive, browser, 4, 6, expected_sha=RC4_ZIP_SHA256, versions=("rc4", "rc5")
        )
        data["customHeightRC5"] = measured_height_adjustments(browser)
        write_json(report, data)
    elif check == "upstream-pixels":
        write_json(report, compare(archive, browser, expected_sha=RC4_ZIP_SHA256))
    elif check == "portable-fonts":
        with TemporaryDirectory() as temp:
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tests/inspect_portable_preview.py"),
                    "--browser", browser,
                    "--output", temp,
                ],
                check=True,
            )
            report.write_bytes((Path(temp) / f"{browser}.json").read_bytes())
    else:
        if check == "cycles":
            script = "cycle_browser_checks.py"
            args = ["--engine", browser, "--output", str(output)]
        else:
            script = {
                "api": "browser_checks.py",
                "corpus": "corpus.py",
                "host": "host_roundtrip.py",
            }[check]
            args = ["--browser", browser, "--strict-environment", "--report", str(report)]
        subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], check=True)


def run(archive, browser, checks, output):
    if digest(archive) != RC4_ZIP_SHA256:
        raise ValueError("RC4の配布ZIPとハッシュが一致しません。")
    output.mkdir(exist_ok=True, parents=True)
    version = json.loads((ROOT / "package.json").read_text())["version"]
    with (ROOT / "dist/zugumi.js").open() as bundle:
        banner = bundle.readline()
    if version != "0.1.0-rc.5" or not banner.startswith(f"/* Zugumi {version}. "):
        raise ValueError("RC5をビルドしてから実行してください。")

    def frozen_inputs():
        return {
            **bundle_hashes(),
            **comparison_hashes(),
            "dist/surimono-bridge.js": digest(ROOT / "dist/surimono-bridge.js"),
        }

    assets = frozen_inputs()
    for check in checks:
        report = output / f"{check}-{browser}.json"
        print(f"{browser}: {check}", flush=True)
        with TemporaryDirectory(dir=output.parent, prefix=".browser-check-") as temp:
            stage = Path(temp)
            execute(archive, browser, check, stage)
            if frozen_inputs() != assets:
                raise RuntimeError("検証中に描画または比較画面が更新されました。再検証してください。")
            # Promote the JSON result after any image it describes.
            for artifact in sorted(stage.iterdir(), key=lambda path: path.suffix == ".json"):
                artifact.replace(output / artifact.name)
        print(f"{report.name}  SHA-256 {digest(report)}", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rc4_zip", type=Path)
    cli.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    cli.add_argument("--checks", choices=CHECKS, nargs="+", default=CHECKS)
    cli.add_argument("--output", type=Path, default=ROOT / "evidence/rc5")
    options = cli.parse_args()
    run(options.rc4_zip, options.browser, options.checks, options.output)
