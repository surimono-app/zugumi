"""Exercise the English playground through its real offline browser page.

Checks actual downloads, proof failures, engine choices, local Japanese fonts,
responsive layout and an out-of-order completed SDK response. The observation
hook returns the original SDK result unchanged; only the explicit race control
holds a completed response until a newer manuscript has been accepted.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, write_json


TIMEOUT = 120_000
SVG = "{http://www.w3.org/2000/svg}"
# A vertical reference chart fits A5 in every engine without allowing overflow.
FLOW = "flowchart TD\n  A[Draft] --> B[Review]\n  B --> C[Print]\n"
OVERFLOW = FLOW.replace("flowchart TD", "flowchart LR", 1)
OLD = "flowchart LR\n  A[Earlier request] --> B[Superseded output]\n"
CURRENT = (
    "flowchart LR\n"
    "  A[Current draft] --> B[Review current]\n"
    "  %% Keep this authored comment and its trailing spaces.  \n\n"
)
INVALID = "flowchart LR\n  A[Broken -->\n"
JAPANESE = (
    "%% Keep this authored note and spacing.  \n"
    "flowchart LR\n"
    "  %% zugumi: fit=auto\n"
    "  A[受付] -->|確認| B[校正<br/>確認]\n"
    "  B --> C[印刷]\n\n"
)
JAPANESE_FONTS = {
    "Noto Sans CJK JP", "Noto Sans JP", "Hiragino Sans", "Yu Gothic", "BIZ UDPGothic",
}

OBSERVE = r"""(() => {
  const releases = [];
  const state = globalThis.__exampleProbe = {
    calls: [], holdNext: false,
    releaseHeld() { for (const release of releases.splice(0)) release(); },
  };
  Object.defineProperty(globalThis, 'Zugumi', {
    configurable: true,
    set(api) {
      const original = api.renderDiagram;
      Object.defineProperty(api, 'renderDiagram', {
        configurable: true, enumerable: true, writable: true,
        value: async function(request) {
          const hold = state.holdNext;
          state.holdNext = false;
          const record = {
            source: request.source, engine: request.engine, mode: request.mode,
            paper: {...request.paper}, fonts: request.theme.fonts,
          };
          state.calls.push(record);
          try {
            const result = await original.call(api, request);
            record.result = {
              ok: result.ok, source: result.source, svg: result.svg,
              engine: result.engine, fits: result.fits, fonts: result.fonts,
              placement: result.placement, diagnostics: result.diagnostics,
            };
            record.complete = true;
            if (hold) {
              record.held = true;
              await new Promise(resolve => releases.push(resolve));
              record.released = true;
            }
            record.returned = true;
            return result;
          } catch (error) {
            record.error = String(error);
            throw error;
          }
        },
      });
      Object.defineProperty(globalThis, 'Zugumi', {
        value: api, configurable: true, writable: true,
      });
    },
  });
})();"""

STATE = """() => ({
  source: document.getElementById('source').value,
  status: document.getElementById('status').textContent,
  tone: document.getElementById('status').dataset.tone,
  busy: document.getElementById('preview-stage').getAttribute('aria-busy'),
  saveDisabled: document.getElementById('save-svg').disabled,
  renderDisabled: document.getElementById('render').disabled,
  svg: document.querySelector('#drawing > svg')?.outerHTML ?? null,
  dimensions: document.getElementById('diagram-size').textContent,
  paperFit: document.getElementById('paper-fit').textContent,
  diagnostics: document.getElementById('diagnostic-list').textContent,
})"""


def digest(value):
    return sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def settled(page, index):
    try:
        page.wait_for_function(
            """index => globalThis.__exampleProbe?.calls[index]?.returned &&
              document.getElementById('preview-stage').getAttribute('aria-busy') === 'false'""",
            arg=index, timeout=TIMEOUT,
        )
    except Exception as error:
        raise AssertionError(("render did not settle", index, page.evaluate(STATE))) from error
    return page.evaluate("index => __exampleProbe.calls[index]", index)


def render(page):
    index = page.evaluate("__exampleProbe.calls.length")
    page.locator("#render").click()
    return settled(page, index)


def assert_current(page, call, source, success=True):
    result = call.get("result", {})
    state = page.evaluate(STATE)
    assert call.get("returned") and not call.get("error"), call
    assert call["source"] == result.get("source") == state["source"] == source, "manuscript changed"
    assert result.get("ok") is success, (call["engine"], result.get("diagnostics"), state)
    assert state["busy"] == "false" and not state["renderDisabled"], state
    assert state["saveDisabled"] is not success and bool(state["svg"]) is success, state
    if success:
        assert result["fits"] and result["engine"] == call["engine"], result
        assert state["paperFit"] == "Within the usable area" and "mm" in state["dimensions"], state
    else:
        assert state["tone"] == "error" and "failed" in state["status"].lower(), state
        assert result["diagnostics"] and state["diagnostics"].strip(), state
        for diagnostic in result["diagnostics"]:
            assert diagnostic["code"] in state["diagnostics"], diagnostic
    return {
        "sourceSHA256": digest(source), "sourcePreserved": True,
        "engine": call["engine"], "mode": call["mode"], "paper": call["paper"],
        "ok": result["ok"], "fits": result.get("fits"), "fonts": result.get("fonts"),
        "diagnostics": result["diagnostics"], "displayedDimensions": state["dimensions"],
    }


def download(page, selector, output, name):
    with page.expect_download(timeout=TIMEOUT) as event:
        page.locator(selector).click()
    downloaded = event.value
    path = output / name
    downloaded.save_as(path)
    assert downloaded.failure() is None, downloaded.failure()
    return path, downloaded.suggested_filename


def verify_downloads(page, call, output, name):
    manuscript, source_name = download(page, "#save-source", output, name + ".mmd")
    assert source_name.endswith(".mmd")
    assert manuscript.read_bytes() == call["source"].encode("utf-8"), "source download bytes differ"
    graphic, svg_name = download(page, "#save-svg", output, name + ".svg")
    result = call["result"]
    assert svg_name.endswith(f"-{call['engine']}-{call['mode']}.svg"), svg_name
    assert graphic.read_bytes() == result["svg"].encode("utf-8"), "SVG download differs from current SDK output"
    xml = ET.parse(graphic).getroot()
    assert xml.tag == SVG + "svg"
    assert xml.find(".//" + SVG + "script") is None and xml.find(".//" + SVG + "foreignObject") is None
    for name, key in (("width", "widthPt"), ("height", "heightPt")):
        value = xml.get(name, "")
        assert re.fullmatch(r"[0-9]+(?:\.[0-9]+)?pt", value), (name, value)
        assert abs(float(value[:-2]) - result["placement"]["after"][key]) < .0001
    return {
        "sourceFile": manuscript.name, "svgFile": graphic.name,
        "sourceSHA256": digest(manuscript.read_bytes()), "svgSHA256": digest(graphic.read_bytes()),
        "matchesCurrentInputAndResult": True,
    }


def responsive(page, width, height, output, browser):
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    measured = page.evaluate("""() => ({
      viewport: innerWidth, scrollWidth: document.documentElement.scrollWidth,
      controls: [...document.querySelectorAll('button,select,textarea')].map(element => {
        const box = element.getBoundingClientRect();
        return {id: element.id, fontSize: parseFloat(getComputedStyle(element).fontSize),
          left: box.left, right: box.right, height: box.height};
      }),
      columns: getComputedStyle(document.querySelector('.workbench')).gridTemplateColumns,
    })""")
    assert measured["scrollWidth"] <= width + 1, measured
    for control in measured["controls"]:
        assert control["fontSize"] >= 16 and control["height"] >= 44, control
        assert control["left"] >= 0 and control["right"] <= width + 1, control
    path = output / f"example-{width}-{browser}.png"
    page.screenshot(path=path, full_page=True)
    return {**measured, "screenshot": path.name}


def inspect(browser, output, strict=False):
    output.mkdir(parents=True, exist_ok=True)
    paths = (
        "examples/browser.html", "examples/browser.css", "examples/browser.js",
        "dist/zugumi.js", "dist/beautiful-1.1.3.js", "comparison/vendor/mermaid-12.2.0.min.js",
        "tests/inspect_browser_example.py", "scripts/browser_env.py", "scripts/browser-lock.json",
    )
    assets = {path: digest((ROOT / path).read_bytes()) for path in paths}
    errors, cases = [], {}
    with browser_session(engine=browser, strict=strict, viewport={"width": 1440, "height": 1050}) as (context, environment, network):
        context.add_init_script(OBSERVE)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((ROOT / "examples/browser.html").as_uri(), wait_until="domcontentloaded")
        first = settled(page, 0)
        original = page.locator("#source").input_value()
        assert first["mode"] == "proof" and first["engine"] == "print"
        cases["initial-proof"] = assert_current(page, first, original)
        cases["initial-downloads"] = verify_downloads(page, first, output, f"initial-{browser}")
        cases["desktop"] = responsive(page, 1440, 1050, output, browser)

        # Only hold the completed response; the real renderer still runs.
        page.locator("#source").fill(OLD)
        assert page.locator("#save-svg").is_disabled() and page.locator("#drawing > svg").count() == 0
        held_index = page.evaluate("() => { __exampleProbe.holdNext = true; return __exampleProbe.calls.length; }")
        page.locator("#render").click()
        page.wait_for_function("index => __exampleProbe.calls[index]?.held", arg=held_index, timeout=TIMEOUT)
        assert page.evaluate("index => __exampleProbe.calls[index].result.ok", held_index)
        page.locator("#source").fill(CURRENT)
        invalidated = page.evaluate(STATE)
        assert invalidated["saveDisabled"] and invalidated["svg"] is None and invalidated["source"] == CURRENT
        current = render(page)
        cases["edited-proof"] = assert_current(page, current, CURRENT)
        displayed = page.evaluate(STATE)
        page.evaluate("__exampleProbe.releaseHeld()")
        page.wait_for_function("index => __exampleProbe.calls[index].returned", arg=held_index, timeout=TIMEOUT)
        page.evaluate("() => new Promise(resolve => requestAnimationFrame(resolve))")
        assert page.evaluate(STATE) == displayed, "late completed result replaced the current manuscript's output"
        cases["late-response"] = {
            "oldCompletedSuccessfully": True, "editingDisabledDownload": True,
            "currentOutputSurvivedLateResponse": True,
            **verify_downloads(page, current, output, f"current-{browser}"),
        }

        page.locator("#paper").select_option("A4")
        assert page.locator("#save-svg").is_disabled() and page.locator("#drawing > svg").count() == 0
        a4 = render(page)
        cases["A4-proof"] = assert_current(page, a4, CURRENT)
        assert page.locator("#area-size").inner_text() == "180 × 267 mm"
        assert abs(a4["paper"]["widthPt"] * 25.4 / 72 - 180) < .0001

        page.locator("#source").fill(INVALID)
        failed = render(page)
        cases["invalid-source"] = assert_current(page, failed, INVALID, success=False)
        invalid_download, _ = download(page, "#save-source", output, f"invalid-{browser}.mmd")
        assert invalid_download.read_bytes() == INVALID.encode("utf-8")
        cases["invalid-source"]["sourceDownloadPreserved"] = True

        page.locator("#paper").select_option("A5")
        page.locator("#mode").select_option("view")
        page.locator("#source").fill(FLOW)
        for engine in ("print", "mermaid", "beautiful"):
            page.locator("#engine").select_option(engine)
            call = render(page)
            cases[f"view-{engine}"] = assert_current(page, call, FLOW)
            assert "not a print proof" in page.locator("#status").inner_text()
            assert "not a print proof" in page.locator("#policy-help").inner_text()
            texts = "".join(page.locator("#drawing svg text").all_text_contents())
            assert all(label in texts for label in ("Draft", "Review", "Print")), texts
            cases[f"view-{engine}"]["downloads"] = verify_downloads(page, call, output, f"view-{engine}-{browser}")

        # The official LR layout is wider than A5. Viewing mode must not
        # silently allow overflow just because theme differences are permitted.
        page.locator("#engine").select_option("mermaid")
        page.locator("#source").fill(OVERFLOW)
        overflowing = render(page)
        cases["view-overflow-refused"] = assert_current(page, overflowing, OVERFLOW, success=False)
        assert any(item["code"] == "paper.overflow" for item in overflowing["result"]["diagnostics"])
        overflow_source, _ = download(page, "#save-source", output, f"overflow-{browser}.mmd")
        assert overflow_source.read_bytes() == OVERFLOW.encode("utf-8")
        cases["view-overflow-refused"]["sourceDownloadPreserved"] = True

        page.locator("#engine").select_option("print")
        page.locator("#mode").select_option("proof")
        page.locator("#font").select_option("japanese")
        page.locator("#source").fill(JAPANESE)
        japanese = render(page)
        cases["japanese-authored-source"] = assert_current(page, japanese, JAPANESE)
        assert set(japanese["result"]["fonts"].values()) <= JAPANESE_FONTS
        visible = "".join(page.locator("#drawing svg text").all_text_contents())
        assert all(label in visible for label in ("受付", "確認", "校正", "印刷")), visible
        cases["japanese-authored-source"]["downloads"] = verify_downloads(page, japanese, output, f"japanese-{browser}")

        page.locator("#font").select_option("auto")
        page.locator("#source").fill(original)
        restored = render(page)
        assert_current(page, restored, original)
        cases["mobile"] = responsive(page, 390, 844, output, browser)
        assert not errors and not network, (errors, network)
        call_count = page.evaluate("__exampleProbe.calls.length")
    receipt = {
        "kind": "english-browser-example", "environment": environment,
        "strictEnvironment": strict, "assetSHA256": assets, "cases": cases,
        "sdkCalls": call_count, "pageErrors": errors, "externalRequests": network, "passed": True,
    }
    write_json(output / f"browser-example-{browser}.json", receipt)
    print(json.dumps({"browser": browser, "cases": len(cases), "sdkCalls": call_count, "passed": True}))
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--strict-environment", action="store_true")
    args = parser.parse_args()
    inspect(args.browser, args.output, args.strict_environment)
