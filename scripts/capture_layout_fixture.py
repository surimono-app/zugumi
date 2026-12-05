"""Regenerate the A5 replay fixture from the pinned browser, fonts and Mermaid build."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from browser_env import ROOT, FIELD, browser_session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="compare without modifying the fixture"
    )
    args = parser.parse_args()
    target = ROOT / "fixtures/layout/field-notes-a5.json"
    with (
        tempfile.TemporaryDirectory() as tmp,
        browser_session(strict=True) as (context, meta, network),
    ):
        bundle = Path(tmp) / "capture.js"
        subprocess.run(
            [
                "bun",
                "build",
                "tests/layout/browser-fixture.ts",
                "--target",
                "browser",
                "--format",
                "iife",
                "--outfile",
                str(bundle),
            ],
            cwd=ROOT,
            check=True,
        )
        page = context.new_page()
        page.set_content(
            '<!doctype html><html lang="ja"><meta charset="utf-8"><body></body></html>'
        )
        page.add_script_tag(path=ROOT / "comparison/vendor/mermaid-12.2.0.min.js")
        page.add_script_tag(path=bundle)
        sample = page.evaluate(
            "(source)=>window.captureZugumiMeasurements(mermaid,source)", FIELD
        )
        if network:
            raise ValueError("寸法記録中に外部通信が発生しました。")
        record = {
            "source": "fixtures/field-notes.mmd",
            "sourceSha256": hashlib.sha256(FIELD.encode()).hexdigest(),
            "upstream": "mermaid@12.2.0",
            "environment": meta,
            **sample,
        }
        # Keep the machine fixture compact enough for code review. Floating-point
        # measurements retain the browser's full round-trippable precision.
        content = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
        if args.check:
            if json.loads(target.read_text()) != json.loads(content):
                raise ValueError("ブラウザ実測値が保存済みの寸法・座標と一致しません。")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            formatted = subprocess.run(
                [
                    str(ROOT / "node_modules/.bin/biome"),
                    "format",
                    "--stdin-file-path",
                    str(target.relative_to(ROOT)),
                ],
                cwd=ROOT,
                input=content,
                text=True,
                capture_output=True,
                check=True,
            )
            target.write_text(formatted.stdout)
        print(
            f"{len(sample['measured']['nodes'])} nodes, {len(sample['measured']['edges'])} edges, {target.name}"
        )


if __name__ == "__main__":
    main()
