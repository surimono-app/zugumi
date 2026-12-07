"""Reopen actual saved SVG files without inheriting the consumer's language.

The RC36 Benigara ER specimen exposes localized font metrics that changed on
save. The new normalizer must preserve the measured language, including empty
and namespaced declarations, while keeping nested author overrides intact.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import browser_session, clean_consumer, render, write_json

BASELINE_CORE = "3b8a685623ad9e2cae3b91ff49ed2460013e70b9ec5a58205dd64784b9d528b8"
SOURCE_FILE = "fixtures/rc37-er-single-table-cases/audit-table.mmd"
XML_NS = "http://www.w3.org/XML/1998/namespace"
MEASURE = r'''() => [...document.querySelectorAll('text')].map(text=>{
 const r=text.getBBox();return {text:text.textContent,width:r.width,height:r.height,x:r.x,y:r.y};
})'''
CONTEXT = r'''c => {
 for(const element of [document.documentElement,document.body]){
  element.removeAttribute('lang');element.removeAttributeNS('http://www.w3.org/XML/1998/namespace','lang');element.removeAttribute('xml:lang');
 }
 if(c.html!==null)document.documentElement.setAttribute('lang',c.html);
 if(c.body!==undefined)document.body.setAttribute('lang',c.body);
 if(c.bodyXml!==undefined)document.body.setAttributeNS('http://www.w3.org/XML/1998/namespace','xml:lang',c.bodyXml);
 if(c.literalXml!==undefined)document.body.setAttribute('xml:lang',c.literalXml);
}'''


def controls():
    return {
        "html-ja": dict(html="ja", expected="ja"),
        "body-ja-JP": dict(html="en", body="ja-JP", expected="ja-JP"),
        "body-empty": dict(html="ja", body="", expected=""),
        "root-en": dict(html="ja", attributes='lang="en"', expected="en"),
        "root-empty": dict(html="ja", attributes='lang=""', expected=""),
        "root-xml": dict(html="en", attributes='xml:lang="ja"', expectedXml="ja", expected=None),
        "root-xml-precedence": dict(html="en", attributes='lang="en" xml:lang="ja"', expected="en", expectedXml="ja"),
        "nested-lang": dict(html="ja", child='lang="en"', expected="ja"),
        "nested-xml": dict(html="en", child='xml:lang="ja"', expected="en"),
        "body-xml": dict(html="en", bodyXml="ja", expected="ja"),
        "literal-xml-ignored": dict(html="ja", literalXml="en", expected="ja"),
        "unspecified": dict(html=None, expected=None),
    }


def same_metrics(left, right, tolerance=.002):
    return len(left) == len(right) and all(
        a["text"] == b["text"] and all(abs(a[key] - b[key]) <= tolerance for key in ("width", "height", "x", "y"))
        for a, b in zip(left, right)
    )


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "svg").mkdir()
    before_hash = sha256((args.previous_dist / "zugumi.js").read_bytes()).hexdigest()
    if before_hash != BASELINE_CORE:
        raise ValueError("The final RC36 baseline is required")
    source = (ROOT / SOURCE_FILE).read_text()
    source_hash = sha256(source.encode()).hexdigest()
    cases, checks, failures, errors = {}, {}, [], []
    with tempfile.TemporaryDirectory(prefix="zugumi-language-") as temp:
        probe = Path(temp) / "probe.js"
        subprocess.run(["bun", "build", str(ROOT / "tests/browser_svg_language_context.ts"),
                        "--format", "iife", "--target", "browser", "--outfile", str(probe)], check=True, capture_output=True)
        with browser_session(engine=args.browser, strict=args.strict_environment) as (context, environment, network):
            context.on("page", lambda page: page.on("pageerror", lambda error: errors.append(str(error))))
            saved = context.new_page()
            for phase, dist in (("before", args.previous_dist), ("after", args.dist)):
                with clean_consumer(context, dist=dist, with_beautiful=False) as page:
                    expected_version = "0.1.0-rc.36" if phase == "before" else json.loads((ROOT / "package.json").read_text())["version"]
                    if page.evaluate("Zugumi.version") != expected_version:
                        raise ValueError("Executed language specimen version differs")
                    for paper in ("A4", "A5"):
                        result = render(page, source=source, engine="mermaid", theme="benigara", paper=paper,
                                        paperFit="auto", orientation="preserve", mode="view", allowOverflow=True,
                                        availableFonts=["Noto Sans CJK JP", "Noto Serif CJK JP"])
                        if not result.get("ok") or not result.get("svg"):
                            raise ValueError("Language specimen failed to render: " + json.dumps(result))
                        page.evaluate("markup=>{document.body.innerHTML=markup}", result["svg"])
                        live = page.evaluate(MEASURE)
                        path = args.output / "svg" / f"audit-{paper}-{phase}.svg"
                        path.write_text(result["svg"])
                        saved.goto(path.as_uri())
                        reopened = saved.evaluate(MEASURE)
                        row = dict(live=live, reopened=reopened, metricsMatch=same_metrics(live, reopened),
                                   language=saved.locator("svg").get_attribute("lang"),
                                   svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(path.read_bytes()).hexdigest(),
                                   sourcePreserved=result.get("source") == source)
                        pair = cases.setdefault(paper, dict(sourceFile=SOURCE_FILE, source=source,
                            sourceSHA256=source_hash, request=dict(paper=paper, theme="benigara", paperFit="auto")))
                        pair[phase] = row
                        if phase == "before" and (row["metricsMatch"] or row["language"] is not None):
                            failures.append([paper, "rc36-language-defect-not-reproduced"])
                        if phase == "after" and (not row["metricsMatch"] or row["language"] != "ja"):
                            failures.append([paper, "standalone-language-metrics"])
            with clean_consumer(context, dist=args.dist, with_beautiful=False) as page:
                page.add_script_tag(url=probe.as_uri())
                for name, spec in controls().items():
                    page.evaluate(CONTEXT, spec)
                    markup = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 100" {spec.get("attributes", "")}>'
                              '<text x="8" y="22" font-size="12.3334" font-family="Noto Serif CJK JP">attribute1 直骨令漢</text>'
                              f'<text {spec.get("child", "")} x="8" y="52" font-size="12.3334" font-family="Noto Serif CJK JP">attribute1 直骨令漢</text></svg>')
                    try:
                        result = page.evaluate("source=>ZugumiLanguageProbe.normalize(source)", markup)
                        path = args.output / "svg" / (name + ".svg")
                        path.write_text(result["svg"])
                        saved.goto(path.as_uri())
                        saved.evaluate(probe.read_text())
                        reopened = saved.evaluate("()=>ZugumiLanguageProbe.inspect(document.querySelector('svg'))")
                        passed = (reopened["language"] == spec["expected"]
                                  and reopened["xmlLanguage"] == spec.get("expectedXml")
                                  and same_metrics(result["live"]["texts"], reopened["texts"])
                                  and all(a["language"] == b["language"] and a["xmlLanguage"] == b["xmlLanguage"]
                                          for a, b in zip(result["live"]["texts"], reopened["texts"])))
                        checks[name] = dict(passed=passed, context=spec, live=result["live"], reopened=reopened,
                                           svgFile=path.relative_to(args.output).as_posix(), svgSHA256=sha256(path.read_bytes()).hexdigest())
                    except Exception as error:
                        checks[name] = dict(passed=False, error=str(error), context=spec)
                    if not checks[name]["passed"]:
                        failures.append([name, "language-context-control"])
    receipt = dict(version=json.loads((ROOT / "package.json").read_text())["version"],
                   coreSHA256=sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(), beforeSHA256=before_hash,
                   producerSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),
                   probeSHA256=sha256((ROOT / "tests/browser_svg_language_context.ts").read_bytes()).hexdigest(),
                   browser=environment, environment=environment, strictEnvironment=args.strict_environment,
                   cases=cases, controls=checks, failures=failures, pageErrors=errors, externalRequests=network,
                   passed=not failures and not errors and not network)
    write_json(args.output / f"svg-language-context-{args.browser}.json", receipt)
    print(json.dumps(dict(passed=receipt["passed"], cases=len(cases), controls=len(checks), failures=failures)))
    return 0 if receipt["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-dist", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    raise SystemExit(run(parser.parse_args()))
