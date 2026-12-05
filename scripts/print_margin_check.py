"""Measure explicit host-supplied print reserves through Chromium's real PDF output."""

import argparse
import fitz
from browser_env import (
    ROOT,
    FIELD,
    bundle_hashes,
    browser_session,
    clean_consumer,
    write_json,
)
from pdf_checks import inspect_page

PAPER = """<!doctype html><meta charset="utf-8"><html lang="ja"><style>
@page{size:WIDTHmm HEIGHTmm;margin:0}*{box-sizing:border-box}html,body{margin:0;background:white}
article{position:relative;width:WIDTHmm;height:HEIGHTmm;overflow:hidden}section{position:absolute;inset:15mm}
svg{display:block;margin:0 auto} @media print{article{print-color-adjust:exact}}
</style><article><section></section></article>"""


def run(strict):
    records = []
    with (
        browser_session(strict=strict) as (ctx, meta, net),
        clean_consumer(ctx) as consumer,
    ):
        page = ctx.new_page()
        for edge, rule in ((7.5, 0.5), (7.51, 0.501), (7.52, 0.505), (7.55, 0.51)):
            for size, w, h in (("A4", 210, 297), ("A5", 148, 210)):
                for planned in (1, 0.8):
                    drawing = consumer.evaluate(
                        """async a=>Zugumi.renderDiagram({source:a.source, mermaid, engine:'print',
                    theme:{schemaVersion:1,id:'print-margin-evaluation',version:'1',sizes:{edgePt:a.edge,rulePt:a.rule}},
                    mode:'proof',paper:Zugumi.paperPreset(a.size,15,a.planned)})""",
                        {
                            "source": FIELD,
                            "edge": edge,
                            "rule": rule,
                            "size": size,
                            "planned": planned,
                        },
                    )
                    if not drawing["ok"]:
                        raise ValueError(drawing["diagnostics"])
                    page.set_content(
                        PAPER.replace("WIDTH", str(w)).replace("HEIGHT", str(h))
                    )
                    page.evaluate(
                        """svg=>document.querySelector('section').append(document.importNode(new DOMParser().parseFromString(svg,'image/svg+xml').documentElement,true))""",
                        drawing["svg"],
                    )
                    page.evaluate("document.fonts.ready")
                    data = page.pdf(print_background=True, prefer_css_page_size=True)
                    with fitz.open(stream=data, filetype="pdf") as pdf:
                        assert len(pdf) == 1
                        observed = inspect_page(pdf[0], size)
                    row = {
                        "paper": size,
                        "plannedScale": planned,
                        "themeEdgePt": edge,
                        "themeRulePt": rule,
                        "minimumPdfEdgePt": min(observed["edgeSamplesPt"]),
                        "minimumPdfRulePt": observed["normalRulePt"],
                        "strictPdfMinimum": all(observed["strictPdfMinimum"].values()),
                    }
                    records.append(row)
                    if (edge, size, planned) == (7.55, "A5", 1):
                        (ROOT / "evidence/print-margin-example.pdf").write_bytes(data)
        assert not net, net
    passing = [r for r in records if r["themeEdgePt"] == 7.55]
    assert len(passing) == 4 and all(r["strictPdfMinimum"] for r in passing), passing
    write_json(
        ROOT / "evidence/print-margin.json",
        {
            "bundleSHA256": bundle_hashes(),
            "environment": meta,
            "scope": "Chromium/Linux PDF only. Caller explicitly supplies finished sizes. Same manuscript, A4/A5, planned scales 1 and .8, default minimums 7.5 pt / .5 pt. Reports the two short edge-label runs and all observed ordinary strokes.",
            "comparisons": records,
            "externalRequests": net,
        },
    )
    print(
        f"{len(records)} measured PDFs; explicit 7.55/0.51 pt setting clears both thresholds in all four conditions."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--strict-environment", action="store_true")
    a = p.parse_args()
    run(a.strict_environment)
