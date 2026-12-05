"""Select the three RC27 self-message manuscripts through both local product editors."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_workbench import download, open_page, settled


# Observe the actual public SDK calls, returning each original result unchanged.
# The hook is installed before the product scripts capture their API reference.
OBSERVE = r"""(() => {
  globalThis.__catalogueCalls = [];
  Object.defineProperty(globalThis, 'Zugumi', {
    configurable: true,
    set(api) {
      const render = api.renderDiagram;
      const observedRender = async function(request) {
        const record = {source: request.source, paper: {...request.paper}, engine: request.engine};
        globalThis.__catalogueCalls.push(record);
        try {
          const result = await render.call(this, request);
          Object.assign(record, {
            complete: true, ok: result.ok, resultSource: result.source,
            viewBox: result.viewBox, svg: result.svg,
            diagnostics: result.diagnostics,
          });
          return result;
        } catch (error) {
          record.error = String(error);
          throw error;
        }
      };
      Object.defineProperty(api, 'renderDiagram', {
        value: observedRender, writable: true, configurable: true, enumerable: true,
      });
      Object.defineProperty(globalThis, 'Zugumi', {value: api, writable: true, configurable: true});
    },
  });
})();"""


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def labels(svg):
    root = ET.fromstring(svg)
    return ["".join(element.itertext()) for element in root.iter() if element.tag.endswith("}text")]


def anchors_present(texts, expected):
    joined = "".join("".join(texts).split())
    assert all("".join(anchor.split()) in joined for anchor in expected), (expected, texts)


def call_record(call, source, preset, anchors):
    assert call.get("complete") and call.get("ok") and not call.get("error"), call
    assert call["source"] == source and call["resultSource"] == source, "SDK manuscript bytes differ"
    assert call["paper"] == preset and call["engine"] == "print", call["paper"]
    assert len(call["viewBox"]) == 4 and min(call["viewBox"][2:]) > 0, call["viewBox"]
    anchors_present(labels(call["svg"]), anchors)
    return {
        "sourcePreserved": True,
        "requestSourceSHA256": sha(call["source"]),
        "resultSourceSHA256": sha(call["resultSource"]),
        "requestPaper": call["paper"],
        "ok": call["ok"],
        "viewBox": call["viewBox"],
        "resultSvgSHA256": sha(call["svg"]),
        "diagnostics": call["diagnostics"],
    }


def check(engine, destination):
    folder = ROOT / "fixtures/sequence-self-cases"
    cases = json.loads((folder / "manifest.json").read_text())["cases"]
    assert [case["id"] for case in cases] == [
        "seq-self-active-short", "seq-self-active-markers", "seq-self-tight-control",
    ]
    errors, outputs, counts = [], [], {}
    paths = [
        "tests/inspect_rc27_catalogue_selection.py", "tests/inspect_workbench.py",
        "scripts/browser_env.py", "scripts/browser-lock.json", "scripts/make-catalog.ts",
        "engineering/index.html", "engineering/editor.js", "engineering/editor.css",
        "evidence/rc10/systems/editor-font.js", "fixtures/sequence-self-cases/manifest.json",
        *[f"fixtures/sequence-self-cases/{case['id']}.mmd" for case in cases],
    ]
    hashes = {**bundle_hashes(), **comparison_hashes(), **{
        path: sha((ROOT / path).read_bytes()) for path in paths
    }}
    with tempfile.TemporaryDirectory(prefix="zugumi-catalogue-selection-") as temporary:
        with browser_session(engine=engine, strict=True) as (context, environment, network):
            context.add_init_script(OBSERVE)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            open_page(page, ROOT, urlencode({
                "manuscript": "dev-" + cases[-1]["id"], "engine": "print",
                "theme": "sumikei", "mode": "view",
            }))
            presets = page.evaluate("Object.fromEntries(['A4','A5'].map(p => [p,Zugumi.paperPreset(p)]))")
            counts["comparison"] = page.locator('#manuscript option[value^="dev-"]').count()
            assert counts["comparison"] == 360, counts
            for case in cases:
                source = (folder / (case["id"] + ".mmd")).read_text()
                key = "dev-" + case["id"]
                option = page.locator(f'#manuscript option[value="{key}"]')
                assert option.count() == 1 and option.text_content() == case["title"]
                page.evaluate("globalThis.__catalogueCalls = []")
                page.locator("#manuscript").select_option(key)
                settled(page)
                assert page.locator("#manuscript").input_value() == key
                assert page.locator("#source").text_content() == source
                calls = page.evaluate("globalThis.__catalogueCalls")
                assert len(calls) == 2, (key, len(calls))
                for paper in ("A4", "A5"):
                    panel = page.locator(f'.column[data-size="{paper}"]')
                    graphic = panel.locator(".drawing svg")
                    assert graphic.count() == 1 and graphic.is_visible(), (key, paper, panel.inner_text())
                    assert panel.locator(".save").is_visible(), (key, paper)
                    anchors_present(graphic.locator("text").all_text_contents(), case["anchors"])
                    matching = [call for call in calls if call["paper"] == presets[paper]]
                    assert len(matching) == 1, (key, paper)
                    outputs.append({
                        "entry": "comparison", "id": case["id"], "selectedValue": key,
                        "selectedTitle": option.text_content(), "paper": paper,
                        "displayed": True, "visibleSourceSHA256": sha(page.locator("#source").text_content()),
                        "displaySvgSHA256": sha(graphic.evaluate("svg => svg.outerHTML")),
                        "dimensions": panel.locator(".dimensions").inner_text(),
                        **call_record(matching[0], source, presets[paper], case["anchors"]),
                    })

            page.goto((ROOT / "engineering/index.html").as_uri() + "?" + urlencode({
                "sample": cases[-1]["id"], "paper": "A4", "engine": "print",
            }), wait_until="domcontentloaded")
            expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
            counts["engineering"] = page.locator("#sample option").count()
            assert counts["engineering"] == 360, counts
            for case in cases:
                source = (folder / (case["id"] + ".mmd")).read_text()
                option = page.locator(f'#sample option[value="{case["id"]}"]')
                assert option.count() == 1 and option.text_content() == case["title"]
                page.evaluate("globalThis.__catalogueCalls = []")
                page.locator("#sample").select_option(case["id"])
                expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
                # Choose both paper controls, regardless of the preceding manuscript's setting.
                for paper in ("A4", "A5"):
                    page.evaluate("globalThis.__catalogueCalls = []")
                    page.locator("#paper").select_option(paper)
                    expect(page.locator("#drawing")).to_be_visible(timeout=30_000)
                    assert page.locator("#sample").input_value() == case["id"]
                    assert page.locator("#paper").input_value() == paper
                    assert page.locator("#source").input_value() == source
                    assert page.locator("#print").is_enabled()
                    assert page.locator("#drawing").evaluate("img => img.complete && img.naturalWidth > 0 && img.naturalHeight > 0")
                    expect(page.locator("#measures")).to_contain_text(paper + "本文")
                    calls = page.evaluate("globalThis.__catalogueCalls")
                    assert len(calls) == 1, (case["id"], paper, len(calls))
                    exported = download(page, "#svg", Path(temporary))
                    assert exported.name == f"{case['id']}-{paper}.svg", exported.name
                    svg = exported.read_text()
                    assert labels(svg) == labels(calls[0]["svg"]), "Displayed/exported labels differ from SDK result"
                    anchors_present(labels(svg), case["anchors"])
                    outputs.append({
                        "entry": "engineering", "id": case["id"], "selectedValue": case["id"],
                        "selectedTitle": option.text_content(), "paper": paper,
                        "displayed": True, "visibleSourceSHA256": sha(page.locator("#source").input_value()),
                        "exportedSvgSHA256": sha(svg), "exportedFileName": exported.name,
                        "dimensions": page.locator("#measures").inner_text(),
                        **call_record(calls[0], source, presets[paper], case["anchors"]),
                    })
            assert len(outputs) == 12 and not errors and not network, (len(outputs), errors, network)
            version = page.evaluate("Zugumi.version")
            # Detect an input changing during this observation, before the receipt is committed.
            assert all(sha((ROOT / path).read_bytes()) == digest for path, digest in hashes.items())
            write_json(destination, {
                "schemaVersion": 1, "status": "pass", "engine": engine,
                "environment": environment, "zugumiVersion": version,
                "bundleSHA256": hashes["dist/zugumi.js"], "inputSHA256": hashes,
                "scope": "Local product comparison and engineering selectors; three RC27 manuscripts, A4 and A5",
                "catalogueCounts": counts, "manuscriptIds": [case["id"] for case in cases],
                "pageErrors": errors, "externalRequests": network, "outputs": outputs,
            })
    print(json.dumps({"engine": engine, "status": "pass", "outputs": len(outputs), "output": str(destination)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    check(arguments.browser, arguments.output)
