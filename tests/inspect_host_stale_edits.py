"""Check real A4/A5 stale-band ownership in the pinned browser host.

Build the draft, then run with --browser chromium or --browser webkit.
Optionally pass --baseline-bridge PATH to prove the previous bridge loses only
the edited cases while keeping the same renderer, host and paper dimensions.
This is a focused DOM and SVG-index check, not macOS or release acceptance.
"""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import host_roundtrip_driver as host
from browser_env import DIFFERENCES, browser_session, clean_consumer

SOURCE = host.chain(64)
SIBLING = 'flowchart TD\nKeepA["Retained original"] -->|Review| KeepB["Retained result"]'
TEXT = "Independent host text"
COMMENT = "Independent host comment"


MOUNT_ORIGINAL = """async ({source, width, height, differences}) => {
  const block = document.createElement("div");
  block.className = "mermaid-block";
  const pre = document.createElement("pre");
  pre.className = "mermaid-source";
  pre.textContent = source;
  block.append(pre);
  document.body.append(block);
  const attempt = await ZugumiSurimono.renderBlock(pre, {
    widthPx: width, heightPx: height, plannedScale: 1,
    request: {
      engine: "print", mode: "proof", mermaid: globalThis.mermaid,
      theme: Zugumi.builtinThemes.sumikei, allowThemeDifferences: differences,
    },
  });
  globalThis.staleFixture = {attempt, block, pre};
  return {
    ok: attempt.ok,
    source: attempt.result?.source ?? attempt.source,
    fits: attempt.result?.fits,
    diagnostics: (attempt.result?.diagnostics ?? attempt.diagnostics).map(
      ({code, path}) => ({code, path})),
    originalDetached: !pre.isConnected,
    onlyMountedSvg: block.childNodes.length === 1 &&
      block.firstChild === attempt.svg && attempt.svg instanceof SVGSVGElement,
  };
}"""


LOSE_FIRST_AND_FINISH = """({edited, textValue, commentValue, source}) => {
  const {attempt, block, pre} = globalThis.staleFixture;
  const [sibling] = globalThis.attempts;
  const siblingReport = ZugumiSurimono.finishPlacement(sibling);
  const siblingBlock = sibling.svg.parentElement;
  const siblingSvg = sibling.svg.outerHTML;
  const siblingWhole = sibling.svg.surimonoWhole;
  const parts = [...block.childNodes];
  const whole = attempt.svg.surimonoWhole;
  const registries = [surimonoCheckedDiagrams, surimonoRenderedDiagrams];
  const realPartition = !!whole && parts[0] === attempt.svg &&
    parts.every(part => part instanceof SVGSVGElement &&
      part.surimonoWhole === whole &&
      registries.every(registry => registry.has(part))) &&
    registries.every(registry => registry.size === parts.length + 1 &&
      registry.has(sibling.svg));
  const distinctOriginals = !!siblingWhole && siblingWhole !== whole;

  const text = document.createTextNode(textValue);
  const comment = document.createComment(commentValue);
  attempt.svg.remove();
  if (edited) block.append(text, comment);
  const setupVerified = !attempt.svg.isConnected &&
    (!edited || (text.parentNode === block && comment.parentNode === block &&
      text.nodeType === Node.TEXT_NODE && comment.nodeType === Node.COMMENT_NODE));
  const first = ZugumiSurimono.finishPlacement(attempt);
  const retainedNodes = [...block.childNodes];
  const second = ZugumiSurimono.finishPlacement(attempt);

  return {
    first, second, setupVerified, realPartition, distinctOriginals,
    originalBandCount: parts.length,
    staleBandsRemoved: parts.every(part => !part.isConnected &&
      registries.every(registry => !registry.has(part))),
    hostEditsPreserved: retainedNodes.length === 2 &&
      retainedNodes[0] === text && retainedNodes[1] === comment &&
      text.data === textValue && comment.data === commentValue,
    exactSourceRestored: retainedNodes.length === 1 &&
      retainedNodes[0] === pre && pre.textContent === source,
    idempotent: retainedNodes.length === block.childNodes.length &&
      retainedNodes.every((node, i) => node === block.childNodes[i]),
    siblingReport,
    siblingUnchanged: sibling.svg.parentElement === siblingBlock &&
      sibling.svg.isConnected && sibling.svg.outerHTML === siblingSvg &&
      sibling.svg.surimonoWhole === siblingWhole &&
      registries.every(registry => registry.size === 1 && registry.has(sibling.svg)),
  };
}"""


def run_case(page, scripts, paper, edited, *, patched):
    width, height = host.PAPER[paper]
    host.reset_page(page, width)
    original = page.evaluate(
        MOUNT_ORIGINAL,
        {"source": SOURCE, "width": width, "height": height, "differences": DIFFERENCES},
    )
    assert original["ok"] and original["source"] == SOURCE, (paper, original)
    assert original["originalDetached"] and original["onlyMountedSvg"], original
    overflows = [
        diagnostic["path"] for diagnostic in original["diagnostics"]
        if diagnostic["code"] == "paper.overflow"
    ]
    assert original["fits"] is False and overflows == ["paper.heightPt"], (paper, original)

    sibling = host.mount(page, SIBLING, width, height)
    assert sibling["ok"] and sibling["fits"] and sibling["source"] == SIBLING, sibling
    partitions = host.fit(page, scripts[0], width, height)
    assert len(partitions) == 1 and partitions[0] >= 3, (paper, partitions)
    observed = page.evaluate(
        LOSE_FIRST_AND_FINISH,
        {"edited": edited, "textValue": TEXT, "commentValue": COMMENT, "source": SOURCE},
    )
    assert observed["setupVerified"] and observed["realPartition"], observed
    assert observed["distinctOriginals"], observed
    assert observed["originalBandCount"] == partitions[0], observed
    for key in ("first", "second"):
        report = observed[key]
        assert (
            not report["ok"]
            and report["source"] == SOURCE
            and report["strips"] == 0
            and report["additionalScale"] is None
            and report["widthsPx"] == report["heightsPx"] == []
            and [(d["code"], d["path"]) for d in report["diagnostics"]]
            == [("host.stale-placement", "svg")]
        ), (key, report)
    first = dict(observed["first"])
    assert first.pop("stalePlacementReconciled", None) is (True if patched else None), observed
    assert "stalePlacementReconciled" not in observed["second"], observed
    assert first == observed["second"] and observed["idempotent"], observed
    assert observed["staleBandsRemoved"] and observed["siblingUnchanged"], observed
    assert observed["siblingReport"]["ok"] and observed["siblingReport"]["strips"] == 1
    assert not observed["siblingReport"]["diagnostics"], observed["siblingReport"]

    preserve = edited and patched
    assert observed["hostEditsPreserved"] is preserve, (paper, observed)
    assert observed["exactSourceRestored"] is not preserve, (paper, observed)

    # Index only after identity checks: the real host inserts temporary link anchors.
    [saved] = host.source_index(page, scripts[1], width)
    exported = host.inspect_saved(page, saved["svg"])
    assert (
        exported["texts"] == sibling["expectedTexts"]
        and exported["nodes"] == sibling["originalNodes"]
        and not exported["brokenRefs"]
        and not exported["foreign"]
    ), (paper, exported)
    return {
        "paper": paper,
        "scenario": "text-and-comment" if edited else "unchanged-host",
        "bridge": "candidate" if patched else "baseline",
        "bodyCssPx": [width, height],
        "originalBands": partitions[0],
        "staleDiagnostic": observed["first"]["diagnostics"][0]["code"],
        "bridgeReconciledFirstStaleOnly": "stalePlacementReconciled" in observed["first"],
        "exactSourceRestored": observed["exactSourceRestored"],
        "sameTextAndCommentNodesRetained": observed["hostEditsPreserved"],
        "staleBandsAndRegistryCleared": observed["staleBandsRemoved"],
        "idempotent": observed["idempotent"],
        "trustedSiblingUnchanged": observed["siblingUnchanged"],
        "remainingExportedOriginals": 1,
    }


def verify(browser, dist, baseline_bridge):
    scripts = host.read_upstream()
    styles = "\n".join(
        (host.UPSTREAM / name).read_text() for name in ("common.css", "paper.css")
    )
    paths = {"candidate": dist / "surimono-bridge.js"}
    if baseline_bridge is not None:
        paths["baseline"] = baseline_bridge
    versions = {}
    for name, path in paths.items():
        payload = path.read_bytes()
        versions[name] = (payload.decode("utf-8"), sha256(payload).hexdigest())
    if baseline_bridge is not None:
        assert versions["baseline"][1] != versions["candidate"][1], (
            "comparison bridges are identical"
        )

    errors = []
    cases = []
    with browser_session(engine=browser, strict=True) as (context, environment, network):
        for name, (bridge, _digest) in versions.items():
            with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.emulate_media(media="print")
                page.add_style_tag(content=styles)
                page.evaluate(bridge)
                for paper in ("A4", "A5"):
                    for edited in (False, True):
                        case = run_case(
                            page, scripts, paper, edited, patched=name == "candidate"
                        )
                        cases.append(case)
                        print(name, paper, case["scenario"], case["originalBands"], flush=True)
        assert not errors and not network, (errors, network)
    if baseline_bridge is not None:
        ownership_fields = {
            "bridge", "exactSourceRestored", "sameTextAndCommentNodesRetained",
            "bridgeReconciledFirstStaleOnly",
        }
        for candidate, baseline in zip(cases[:4], cases[4:], strict=True):
            assert (
                {key: value for key, value in candidate.items() if key not in ownership_fields}
                == {key: value for key, value in baseline.items() if key not in ownership_fields}
            ), (candidate, baseline)
    return {
        "environment": environment,
        "hostCommit": host.UPSTREAM_SHA,
        "upstreamSHA256": host.UPSTREAM_FILES,
        "coreSHA256": sha256((dist / "zugumi.js").read_bytes()).hexdigest(),
        "bridgeSHA256": {name: digest for name, (_bridge, digest) in versions.items()},
        "cases": cases,
        "externalRequests": network,
        "pageErrors": errors,
        "completeReleaseAcceptance": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--baseline-bridge", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output is not None and args.output.exists():
        parser.error("--output must not replace an existing receipt")
    receipt = verify(args.browser, args.dist, args.baseline_bridge)
    if args.output is not None:
        with args.output.open("x", encoding="utf-8") as destination:
            destination.write(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
