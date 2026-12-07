"""Verify inline activation layouts against the actual final RC34 distribution.

Saved SVGs are reopened for typography checks. Provider events, final SVG
semantics, fixed output and physical type are checked independently from the
new analysis-only shorthand expansion.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from verify_rc24 import compare_sequence_semantics
from inspect_sequence_participant_wrap import capture

BASELINE_CORE = "bc9f30ba9a27162600997cba304b6e76cf78aa182bf240e839a4057f3beb83b0"
NAMES = (
    "inline-active-short", "inline-active-markers", "inline-tight-control",
    "inline-nested-self", "inline-marker-families", "inline-authored-condition",
    "inline-hyphenated", "inline-branches",
)
PROVIDER = r'''async source => {
 const d=await mermaid.mermaidAPI.getDiagramFromText(source);
 return d.db.getMessages().map((m,index)=>({id:'i'+index,from:m.from,to:m.to,type:m.type,text:m.message,activate:m.activate}));
}'''
SVG_EVENTS = r'''() => {
 const svg=document.querySelector('svg');
 return {messages:[...svg.querySelectorAll('[data-et="message"]')].map(e=>({id:e.getAttribute('data-id'),from:e.getAttribute('data-from'),to:e.getAttribute('data-to')})),
  frames:[...svg.querySelectorAll('g[data-et="control-structure"]')].map(e=>e.getAttribute('data-id')),
  activations:svg.querySelectorAll('rect[class^="activation"]').length};
}'''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manuscripts():
    rows = []
    for name in NAMES:
        path = ROOT / "fixtures/rc35-sequence-cases" / (name + ".mmd")
        rows.append(dict(id=name, source=path.read_text(), sourceFile=path.relative_to(ROOT).as_posix()))
    base = rows[0]
    for scale in (.75, 1.25):
        rows.append({**base, "id": base["id"] + "-scale-" + str(scale).replace(".", ""), "scale": scale,
                     "conditions": [("A5", "auto", None), ("A5", "fixed", None)]})
    for theme in ("benigara", "shiokaze"):
        value = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text()) if theme == "shiokaze" else theme
        rows.append({**base, "id": base["id"] + "-theme-" + theme, "theme": value,
                     "conditions": [("A5", "auto", None), ("A5", "fixed", None)]})
    return rows


def verify_events(events, observed, label):
    messages = [dict(id=e["id"], from_=e["from"], to=e["to"]) for e in events if e["to"] is not None]
    actual = [dict(id=e["id"], from_=e["from"], to=e["to"]) for e in observed["messages"]]
    assert actual == messages, (label, "message event ownership")
    assert observed["activations"] == sum(e["type"] == 17 for e in events), (label, "activation count")
    assert set(observed["frames"]) == {e["id"] for e in events if e["type"] in (11, 14, 16, 21, 29, 31)}, (label, "frame event ownership")


def compare(pair, key, output):
    before, after = pair["before"], pair["after"]
    assert before["sourcePreserved"] and after["sourcePreserved"], (key, "original source")
    compare_sequence_semantics((output / before["svgFile"]).read_text(), (output / after["svgFile"]).read_text(), key)
    for field in ("text", "messages", "actors", "fragments", "activations", "actorNames", "frameMembers", "blankRows", "providerEvents", "svgEvents"):
        assert before[field] == after[field], (key, field)
    assert not before["fits"] or after["fits"], (key, "lost fit")
    assert after["minPaintPt"] >= before["minPaintPt"] - .01, (key, "smaller physical type")
    assert after["minPaintPt"] >= min(8, before["minPaintPt"]) - .01, (key, "physical type floor")
    for field in ("outsideLabels", "overfullLabels", "overlappingLabels"):
        assert after["native"][field] <= before["native"][field], (key, field)
    old, new = before["savedAudit"], after["savedAudit"]
    assert new["complete"] and new["signature"] == old["signature"], (key, "saved source audit")
    for field in ("wordSplits", "stackedLabels"):
        assert new[field] <= old[field], (key, field)
    if pair["request"]["paperFit"] == "fixed" or pair["request"].get("appearance"):
        assert after["canonicalSHA256"] == before["canonicalSHA256"], (key, "explicit layout changed")
    pair["changed"] = after["canonicalSHA256"] != before["canonicalSHA256"]


def run(args):
    if args.output.exists():
        raise ValueError("Use a fresh output directory for every attempt")
    assert digest(args.previous_dist / "zugumi.js") == BASELINE_CORE, "Expected the final RC34 core"
    args.output.mkdir(parents=True)
    (args.output / "svg").mkdir()
    records, proofs, errors, failures = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-inline-activation-") as tmp:
        temp = Path(tmp)
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_native_readability.ts"), "--target", "browser", "--outfile", str(temp / "audit.js")], check=True, capture_output=True)
        (temp / "host.html").write_text('<!doctype html><meta charset="utf-8"><script src="audit.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved = ctx.new_page()
            saved.goto((temp / "host.html").as_uri())
            saved.on("pageerror", lambda error: errors.append(str(error)))
            for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    for case in manuscripts():
                        conditions = case.get("conditions", [(paper, fit, padding) for paper in ("A4", "A5")
                                              for fit, padding in (("auto", None), ("fixed", None), ("auto", 8))])
                        for paper, fit, padding in conditions:
                            suffix = "padding" if padding is not None else fit
                            key = f'{case["id"]}-{paper}-{suffix}'
                            changes = {} if padding is None else {"appearance": {"paddingPt": padding}}
                            theme, scale = case.get("theme", "sumikei"), case.get("scale", 1)
                            row, svg = capture(page, saved, case["source"], paper, fit, theme, scale, changes, args.output / "svg" / f"{key}-{phase}.svg", args.output)
                            row["svgEvents"] = page.evaluate(SVG_EVENTS)
                            row["providerEvents"] = page.evaluate(PROVIDER, case["source"])
                            verify_events(row["providerEvents"], row["svgEvents"], key)
                            if suffix == "auto" and case["id"] in NAMES[:3]:
                                png = args.output / f"{key}-{phase}.png"
                                page.locator("svg").screenshot(path=str(png))
                                row.update(pngFile=png.name, pngSHA256=digest(png))
                            pair = records.setdefault(key, dict(source=case["source"], sourceFile=case["sourceFile"], sourceSHA256=sha256(case["source"].encode()).hexdigest(), request=dict(paper=paper, paperFit=fit, theme=theme, plannedScale=scale, appearance=changes.get("appearance"))))
                            pair[phase] = row
                            if phase == "after":
                                try:
                                    compare(pair, key, args.output)
                                except (AssertionError, ValueError) as error:
                                    failures.append([key, str(error)])
                            print(args.browser, phase, key, "captured", flush=True)
                    # A strict proof must actually recover the original overflow.
                    source = manuscripts()[1]["source"]
                    result = render(page, source, paper="A5", paperFit="auto", mode="proof")
                    proofs[phase] = {k: result.get(k) for k in ("ok", "fits", "source", "diagnostics", "placement")}
                    if result.get("ok"):
                        target = args.output / "svg" / f"inline-active-markers-A5-proof-{phase}.svg"
                        target.write_text(result["svg"])
                        proofs[phase].update(svgFile=target.relative_to(args.output).as_posix(), svgSHA256=digest(target))
            saved.close()
            if proofs["before"]["ok"] or not proofs["after"]["ok"] or not proofs["after"]["fits"]:
                failures.append(["A5 strict proof did not recover its recorded overflow"])
            short = records["inline-active-short-A5-auto"]
            if short["after"]["heightPt"] > short["before"]["heightPt"] - 80:
                failures.append(["short A5 layout did not recover meaningful vertical space"])
            if errors or network:
                failures.append(["environment", errors, network])
            write_json(args.output / f"sequence-inline-activation-{args.browser}.json", dict(kind="sequence-inline-activation", passed=not failures, environment=environment, coreSHA256=digest(args.dist / "zugumi.js"), beforeSHA256=BASELINE_CORE, producerSHA256=digest(Path(__file__)), cases=records, strictProofs=proofs, externalRequests=network, pageErrors=errors, failures=failures))
    assert not failures, failures
    print(args.browser, len(records), "inline activation conditions passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
