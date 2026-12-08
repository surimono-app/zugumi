"""Independent prototype evidence; never part of RC39 production acceptance."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from browser_env import browser_session, clean_consumer
from inspect_sequence_lanes import INK
from inspect_sequence_fragments import STRUCTURE
from inspect_sequence_participant_wrap import MEASURE as RENDER, TEXT_ROWS
from inspect_sequence_scaled_clearance import event_time_coordinates
from inspect_sequence_caption_replies import message_contacts

AUDIT = (ROOT / "tests/sequence_passive_header_audit.js").read_text()
NORMALIZE = r'''markup => {
 document.body.innerHTML=markup;const svg=document.querySelector('svg');
 const wrapper=[...svg.children].find(e=>e.localName==='g'&&/^scale\([\d.e+-]+\)$/u.test(e.getAttribute('transform')??''));
 if(wrapper){const scale=Number(wrapper.getAttribute('transform').slice(6,-1));if(!Number.isFinite(scale)||scale<=0)throw Error('unknown final scale');wrapper.removeAttribute('transform');svg.setAttribute('viewBox',svg.getAttribute('viewBox').split(/\s+/u).map(Number).map(n=>n/scale).join(' '));}
 return svg.outerHTML;
}'''
DIRECT = r'''({markup,source,request,kind}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceSelfLabelProbe;
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source,request);
 if(kind==='source-mismatch')source=source.replace('InventoryTransactionReady','DifferentTransactionReady');
 if(kind==='actor-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='active-donor')source+='\nP4->>P3: additional event\n';
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='header-transform')svg.querySelector('g[data-et="participant"][data-id="P4"]').setAttribute('transform','translate(1 0)');
 if(kind==='oversized-patch')svg.querySelector('[data-zg-sequence-caption-background]').setAttribute('width','500');
 if(kind==='unknown-theme')request.theme='unmeasured-custom-theme';
 if(kind==='tight-height')request.maximumHeightPt=svg.getBoundingClientRect().height*.75;
 if(kind==='namespace-rollback')svg.setAttributeNS('urn:zugumi:experiment','probe:state','retained');
 const inputSvg=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,writes=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||['late-measurement-failure','namespace-rollback'].includes(kind)&&writes>0){
   trips++;
   if(kind==='namespace-rollback')svg.setAttributeNS('urn:zugumi:experiment','probe:state','changed');
   throw Error('controlled experimental measurement failure');
  }
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){writes++;if(kind==='write-failure'&&writes>=4){trips++;throw Error('controlled experimental write failure');}return set.apply(this,args);};
 try{applied=probe.repair(svg,source,request);}finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 return {kind,source,request,firstApplied,applied,unchanged:svg.outerHTML===inputSvg,trips,writes,inputSvg,svg:svg.outerHTML};
}'''
CONTROLS = ("available", "idempotent", "source-mismatch", "actor-alias", "active-donor", "root-transform",
            "header-transform", "oversized-patch", "unknown-theme", "tight-height", "measurement-failure",
            "late-measurement-failure", "namespace-rollback", "write-failure")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit(page, path, source):
    page.goto(path.resolve().as_uri())
    page.evaluate((ROOT / "passive-header-probe.js").read_text())
    page.evaluate("document.fonts.ready")
    row = page.evaluate(AUDIT, source)
    row.update(page.evaluate(INK))
    row.update(page.evaluate(STRUCTURE))
    row.update(page.evaluate(TEXT_ROWS))
    row["actorRows"] = [dict(id=box["id"], lines=box["lines"]) for box in row["participantBoxes"]]
    row["eventTimeCoordinates"] = event_time_coordinates(row)
    row["messageInkContacts"] = message_contacts(row)
    return row


def compare(before, after):
    return dict(
        idsUnique=after["idsUnique"],
        sourceAndOwnedEvents=after["sourceAudit"]["signature"] == before["sourceAudit"]["signature"],
        contactReduction=len(after["sourceAudit"]["contacts"]) < len(before["sourceAudit"]["contacts"])
            and not after["sourceAudit"]["contacts"],
        noNewInkPairs=set(after["inkPairs"]) <= set(before["inkPairs"]),
        textAndAppearance=after["textIdentity"] == before["textIdentity"],
        eventTimes=after["eventTimeCoordinates"] == before["eventTimeCoordinates"],
        actorRows=after["actorRows"] == before["actorRows"],
        frameMembers=after["frameMembers"] == before["frameMembers"],
        fragmentRows=after["fragmentRows"] == before["fragmentRows"],
        outerWidth=abs(after["widthPt"] - before["widthPt"]) < .001,
        physicalType=len(after["textSizes"]) == len(before["textSizes"])
            and all(abs(a["sizePt"] - b["sizePt"]) < .001 for a, b in zip(after["textSizes"], before["textSizes"])),
        withinA5Height=after["heightPt"] < 510.2363,
    )


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    (args.output / "png").mkdir()
    host = ROOT / "passive-header-host.html"
    host.write_text('<!doctype html><meta charset="utf-8"><script src="passive-header-probe.js"></script><body></body>')
    source_file = ROOT / "fixtures/rc37-sequence-self-cases/self-tight.mmd"
    source = source_file.read_text()
    result = dict(developmentOnly=True, productionAcceptance=False, publicRendererIntegration=False,
                  coreSHA256=digest(ROOT / "baseline-dist/zugumi.js"), source=source,
                  sourceSHA256=digest(source_file), browser=args.browser, cases={}, directControls={}, failures=[],
                  savedSVGAuthority="standalone file URL reopened after serialization",
                  producerSHA256=digest(Path(__file__)), probeSHA256=digest(ROOT / "passive-header-probe.js"),
                  auditSHA256=digest(ROOT / "tests/sequence_passive_header_audit.js"))
    original_svg = {}
    with browser_session(engine=args.browser, strict=True) as (context, environment, network):
        result["environment"] = environment
        saved = context.new_page()
        saved.goto(host.as_uri())
        with clean_consumer(context, dist=ROOT / "baseline-dist", with_beautiful=False) as page:
            for theme in ("sumikei", "benigara"):
                for paper, scale, fit, appearance in (("A5", .75, "auto", None), ("A4", .75, "auto", None),
                                                     ("A5", 1, "auto", None), ("A5", 1.25, "auto", None),
                                                     ("A5", .75, "fixed", None), ("A5", .75, "auto", {"paddingPt": 8})):
                    key = f"{theme}-{paper}-{scale}-" + ("padding" if appearance else fit)
                    changes = {"appearance": appearance} if appearance else {}
                    public = page.evaluate(RENDER, dict(source=source, paper=paper, fit=fit, theme=theme, scale=scale, changes=changes))
                    original = public.pop("svg")
                    saved.goto(host.as_uri())
                    markup = saved.evaluate(NORMALIZE, original)
                    request = dict(paper=paper, plannedScale=scale, paperFit=fit, theme=theme, appearance=appearance,
                                   maximumHeightPt=510.23622047244095, paperWidthPx=334.488188976378 / .75)
                    row = saved.evaluate(DIRECT, dict(markup=markup, source=source, request=request, kind="available"))
                    expected = paper == "A5" and scale == .75 and fit == "auto" and appearance is None
                    row["expectedApplied"] = expected
                    if row["applied"] != expected or row["unchanged"] == expected:
                        result["failures"].append([key, "admission-or-restoration"])
                    for phase, svg in (("original", original), ("before", row.pop("inputSvg")), ("after", row.pop("svg"))):
                        path = args.output / "svg" / f"{key}-{phase}.svg"
                        path.write_text(svg)
                        row[phase + "SVGFile"] = path.relative_to(args.output).as_posix()
                        row[phase + "SVGSHA256"] = digest(path)
                        if expected:
                            measured = audit(saved, path, source)
                            png = args.output / "png" / f"{key}-{phase}.png"
                            saved.locator("svg").screenshot(path=str(png))
                            measured.update(pngFile=png.relative_to(args.output).as_posix(), pngSHA256=digest(png))
                            row[phase] = measured
                    if expected:
                        row["checks"] = compare(row["before"], row["after"])
                        original_row, normalized = row["original"], row["before"]
                        row["normalizationChecks"] = dict(
                            source=original_row["sourceAudit"]["signature"] == normalized["sourceAudit"]["signature"],
                            contacts=original_row["sourceAudit"]["contacts"] == normalized["sourceAudit"]["contacts"],
                            textAndAppearance=original_row["textIdentity"] == normalized["textIdentity"],
                            eventTimes=original_row["eventTimeCoordinates"] == normalized["eventTimeCoordinates"],
                            width=abs(original_row["widthPt"] - normalized["widthPt"]) < .001,
                            height=abs(original_row["heightPt"] - normalized["heightPt"]) < .001,
                            physicalType=all(abs(a["sizePt"] - b["sizePt"]) < .001 for a, b in zip(original_row["textSizes"], normalized["textSizes"])),
                        )
                        for check, passed in row["normalizationChecks"].items():
                            if not passed: result["failures"].append([key, "normalization:" + check])
                        for check, passed in row["checks"].items():
                            if not passed: result["failures"].append([key, check])
                        original_svg[theme] = markup
                    row["publicNative"] = public["native"]
                    result["cases"][key] = row
        saved.goto(host.as_uri())
        for theme, markup in original_svg.items():
            for kind in CONTROLS:
                request = dict(paper="A5", plannedScale=.75, paperFit="auto", theme=theme, appearance=None,
                               maximumHeightPt=510.23622047244095, paperWidthPx=334.488188976378 / .75)
                row = saved.evaluate(DIRECT, dict(markup=markup, source=source, request=request, kind=kind))
                expected = kind == "available"
                passed = row["applied"] == expected and row["unchanged"] != expected
                if kind == "idempotent": passed = passed and row["firstApplied"] is True
                if "failure" in kind or kind.endswith("rollback"): passed = passed and row["trips"] > 0
                row["passed"] = passed
                key = theme + "-" + kind
                for field, phase in (("inputSvg", "before"), ("svg", "after")):
                    path = args.output / "svg" / f"control-{key}-{phase}.svg"
                    path.write_text(row.pop(field))
                    row[phase + "SVGFile"] = path.relative_to(args.output).as_posix()
                    row[phase + "SVGSHA256"] = digest(path)
                if not passed: result["failures"].append([key, "direct-control"])
                result["directControls"][key] = row
        result["externalRequests"] = network
    result["passed"] = not result["failures"] and not result["externalRequests"]
    (args.output / "passive-header-experiment.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(dict(browser=args.browser, passed=result["passed"], cases=len(result["cases"]),
                         directControls=len(result["directControls"]), failures=result["failures"]), ensure_ascii=False))
    if not result["passed"]: raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
