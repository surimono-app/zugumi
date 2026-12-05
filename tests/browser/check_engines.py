"""Run offline adapter checks. Requires Python Playwright, Chromium and Bun."""

import argparse
import json
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

from playwright.sync_api import sync_playwright


def verify(page, root, bun="bun"):
    """Use a fresh, blank page. No other page or network resource is needed."""
    test_dir = root / "tests/browser"
    with tempfile.TemporaryDirectory() as temp:
        entry = Path(temp) / "normalize.ts"
        bundle = Path(temp) / "normalize.js"
        module = json.dumps(str(root / "src/engines/svg.ts"))
        output_module = json.dumps(str(root / "src/output.ts"))
        entry.write_text(
            f"import {{normalizeSvg}} from {module};"
            f"import {{prepareOutput}} from {output_module};"
            "Object.assign(globalThis,{TestSVG:{normalizeSvg,prepareOutput}});"
        )
        subprocess.run(
            [
                bun,
                "build",
                str(entry),
                "--target=browser",
                "--format=iife",
                f"--outfile={bundle}",
            ],
            check=True,
            capture_output=True,
        )
        page.add_script_tag(path=bundle)
    page.add_script_tag(
        content=(test_dir / "engine-svg.mjs")
        .read_text()
        .replace("export function", "function", 1)
    )
    count_static = page.evaluate("checkStaticSvg(TestSVG)")
    for script in [
        "comparison/vendor/mermaid-12.2.0.min.js",
        "dist/beautiful-1.1.3.js",
        "dist/zugumi.js",
    ]:
        page.add_script_tag(path=root / script)
    source = (root / "fixtures/field-notes.mmd").read_text()
    page.add_script_tag(
        content=(test_dir / "engine-gates.mjs")
        .read_text()
        .replace("export async function", "async function", 1)
    )
    count_gates = page.evaluate(
        "source=>checkEngineGates({source,mermaid,api:Zugumi})", source
    )
    return {"static_svg_assertions": count_static, "adapter_assertions": count_gates}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument(
        "--chromium",
        default=os.environ.get("ZUGUMI_CHROMIUM", os.environ.get("CHROMIUM_PATH")),
    )
    parser.add_argument("--report", type=Path)
    parser.add_argument("--bun", default=os.environ.get("BUN", "bun"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    with sync_playwright() as p:
        browser = (
            p.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
            if args.browser == "chromium"
            else p.webkit.launch(executable_path=os.environ.get("ZUGUMI_WEBKIT"))
        )
        context = browser.new_context(offline=True)
        page = context.new_page()
        external = []
        page.on(
            "request",
            lambda request: (
                external.append(request.url)
                if request.url.startswith(("http:", "https:"))
                else None
            ),
        )
        result = verify(page, root, args.bun)
        assert not external, external
        result.update(
            browser=args.browser,
            version=browser.version,
            external_requests=len(external),
        )
        result["sha256"] = {
            name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in (
                "dist/zugumi.js",
                "dist/beautiful-1.1.3.js",
                "comparison/vendor/mermaid-12.2.0.min.js",
                "fixtures/field-notes.mmd",
            )
        }
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n"
            )
        print(json.dumps(result, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
