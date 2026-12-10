"""Shared offline browser setup for acceptance, captures and performance samples."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PIN = json.loads((ROOT / "scripts/browser-lock.json").read_text())
DIFFERENCES = [
    "groupHeader",
    "colors.band",
    "colors.accent",
    "sizes.paddingPt",
    "sizes.edgePaddingPt",
]
FIELD = (ROOT / "fixtures/field-notes.mmd").read_text()
CONSUMER = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' file:; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src data: blob:; connect-src 'none'">
<script src="mermaid.js"></script><script src="beautiful.js"></script><script src="zugumi.js"></script><body></body></html>"""


def bundle_hashes(root=ROOT):
    paths = [
        "dist/zugumi.js",
        "dist/beautiful-1.1.3.js",
        "comparison/vendor/mermaid-12.2.0.min.js",
    ]
    return {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in paths
    }


def comparison_hashes(root=ROOT):
    paths = [
        "comparison/index.html",
        "comparison/app.js",
        "comparison/editor.js",
        "comparison/route-meter.js",
        "comparison/catalog.js",
        "comparison/font-data.js",
        "comparison/fonts.js",
        "comparison/style.css",
    ]
    if (root / "comparison/paper-diagnostics.js").is_file():
        paths.append("comparison/paper-diagnostics.js")
    if (root / "comparison/font-controls.js").exists():
        paths.append("comparison/font-controls.js")
    if (root / "comparison/manuscript-drafts.js").is_file():
        paths.append("comparison/manuscript-drafts.js")
    return {
        path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in paths
    }


def environment(browser, engine="chromium"):
    records = {}
    for family in PIN["fonts"]:
        path = Path(
            subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True)
        )
        actual, index, postscript = subprocess.check_output(
            ["fc-match", "-f", "%{family[0]}|%{index}|%{postscriptname}", family],
            text=True,
        ).split("|")
        records[family] = {
            "family": actual,
            "index": int(index),
            "postScriptName": postscript,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "filename": path.name,
        }
    return {
        "engine": engine,
        engine: browser.version,
        "fonts": records,
        "playwrightPython": version("playwright"),
        "pillowPython": version("Pillow"),
    }


@contextmanager
def _closing_resource(resource, label, close_method="close"):
    """Close acquired resources without replacing the operation that failed."""
    try:
        yield resource
    except BaseException as failure:
        try:
            getattr(resource, close_method)()
        except BaseException as cleanup_failure:
            failure.add_note(
                f"Failed to close {label}: {type(cleanup_failure).__name__}: {cleanup_failure}"
            )
        raise
    else:
        # A cleanup failure is itself a failed run when no earlier error exists.
        getattr(resource, close_method)()


@contextmanager
def browser_session(
    *, strict=False, dpr=1, viewport=None, engine="chromium", touch=False
):
    with _closing_resource(sync_playwright().start(), "Playwright driver", "stop") as runtime:
        executable = os.environ.get("ZUGUMI_" + engine.upper())
        args = (
            [
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--font-render-hinting=none",
            ]
            if engine == "chromium"
            else []
        )
        browser = getattr(runtime, engine).launch(executable_path=executable, args=args)
        with _closing_resource(browser, "browser"):
            metadata = environment(browser, engine)
            if strict:
                if metadata[engine] != PIN[engine]:
                    raise RuntimeError(f"{engine} {metadata[engine]} != {PIN[engine]}")
                for key in ("playwrightPython", "pillowPython"):
                    if metadata[key] != PIN[key]:
                        raise RuntimeError(f"{key} differs: {metadata[key]}")
                for name, checksum in PIN["fonts"].items():
                    face = metadata["fonts"][name]
                    if face["family"] != name or any(
                        face[key] != value for key, value in PIN["fontFaces"][name].items()
                    ):
                        raise RuntimeError(f"Japanese font face differs: {face}")
                    if metadata["fonts"][name]["sha256"] != checksum:
                        raise RuntimeError(f"Japanese font differs: {name}")
            context = browser.new_context(
                viewport=viewport or {"width": 1440, "height": 1050},
                device_scale_factor=dpr,
                is_mobile=touch,
                has_touch=touch,
                locale="ja-JP",
                color_scheme="light",
            )
            with _closing_resource(context, "browser context"):
                # Functional checks can tolerate a busy shared runner. Latency and
                # endurance tests carry their own explicit per-selection deadline.
                timeout = os.environ.get("ZUGUMI_BROWSER_TIMEOUT_MS")
                if timeout:
                    context.set_default_timeout(int(timeout))
                    context.set_default_navigation_timeout(int(timeout))
                network = []
                context.on(
                    "request",
                    lambda req: (
                        network.append(req.url)
                        if req.url.startswith(("http:", "https:", "ws:", "wss:"))
                        else None
                    ),
                )
                if engine == "webkit":
                    # Playwright WebKit also blocks file: in offline emulation. Block
                    # external protocols explicitly while allowing local package files.
                    context.route(re.compile(r"^(?:https?|wss?):"), lambda route: route.abort())
                else:
                    context.set_offline(True)
                yield context, metadata, network


@contextmanager
def clean_consumer(context, *, with_beautiful=True, with_mermaid=True, dist=None):
    """Copy only the host assets, with no source tree or package manager visible."""
    with _closing_resource(
        tempfile.TemporaryDirectory(prefix="zugumi-consumer-"),
        "consumer directory",
        "cleanup",
    ) as tmp:
        directory = Path(tmp.name)
        html = CONSUMER
        dist = ROOT / "dist" if dist is None else Path(dist)
        for source, name, enabled in [
            (
                ROOT / "comparison/vendor/mermaid-12.2.0.min.js",
                "mermaid.js",
                with_mermaid,
            ),
            (dist / "beautiful-1.1.3.js", "beautiful.js", with_beautiful),
            (dist / "zugumi.js", "zugumi.js", True),
        ]:
            if enabled:
                shutil.copyfile(source, directory / name)
            else:
                html = html.replace(f'<script src="{name}"></script>', "")
        (directory / "host.html").write_text(html)
        with _closing_resource(context.new_page(), "consumer page") as page:
            page.goto((directory / "host.html").as_uri())
            yield page


def render(page, source=FIELD, engine="print", theme="sumikei", paper="A5", **changes):
    return page.evaluate(
        """async a => {
       const api = globalThis.Zugumi;
       const t = typeof a.theme === 'string' ? api.builtinThemes[a.theme] : a.theme;
       return api.renderDiagram({ source:a.source,engine:a.engine,mermaid:globalThis.mermaid,theme:t,
          paper:typeof a.paper==='string'?api.paperPreset(a.paper):a.paper,allowThemeDifferences:a.differences,...a.changes });
    }""",
        {
            "source": source,
            "engine": engine,
            "theme": theme,
            "paper": paper,
            "differences": DIFFERENCES,
            "changes": changes,
        },
    )


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
