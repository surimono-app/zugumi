"""Measure a host-supplied face through Surimono, its saved SVG and A5 pagination."""

import argparse
import base64
import json
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from host_roundtrip_driver import PAPER, UPSTREAM, chain, mount, one_case, read_upstream, reset_page
from inspect_mobile_font_choices import bundled_face
from inspect_portable_preview import without_japanese_fonts
from inspect_surimono_font import pdf_evidence

FAMILY = "851.本紙 9"
CONTROL = "PaperProof"
SOURCE = "flowchart LR\nsubgraph G[工程確認]\n A[WWWiii] -->|校正| B[記録]\nend"
REGISTER = """async ([family,b64]) => {
  const bytes = Uint8Array.from(atob(b64), char => char.charCodeAt(0));
  window.hostFace = await Zugumi.registerDiagramFont({family, data: bytes});
}"""
MEASURE = """svg => Array.from(svg.querySelectorAll('text[data-zg-role]'), x=>({
  role: x.getAttribute('data-zg-role'),
  text: x.textContent,
  width: x.getComputedTextLength(),
  family: getComputedStyle(x).fontFamily.replace(/^"|"$/g, '')
}))"""


def host_theme(family):
    return {
        "schemaVersion": 1,
        "id": "publisher",
        "version": "1",
        "fonts": {role: [family] for role in ("node", "edge", "group")},
        "sizes": {"edgePt": 8.25, "rulePt": 0.65},
        "requiredProperties": ["fonts.node", "fonts.edge", "fonts.group"],
    }


def metrics(page, renderer, family):
    width, height = PAPER["A4"]
    reset_page(page, width)
    result = mount(page, SOURCE, width, height, engine=renderer, theme=host_theme(family),
                   request={"additionalFonts": [family]})
    assert result["ok"], result
    labels = page.locator(".mermaid-block svg").evaluate(MEASURE)
    assert {row["role"] for row in labels} == {"node", "edge", "group"}
    assert {row["text"] for row in labels} == {"工程確認", "WWWiii", "記録", "校正"}
    assert all(row["family"] == family and row["width"] > 0 for row in labels), labels
    return result["viewBox"], {row["text"]: row["width"] for row in labels}


def reopened_font(page, original, folder, face):
    # The host exports portable geometry with a local font reference.
    # The recipient has installed the same face independently of the editor.
    target = folder / "original.svg"
    target.write_text(original)
    opened = page.context.new_page()
    try:
        opened.goto(target.as_uri())
        opened.evaluate("""async ([family,b64])=>{
          const bytes=Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
          document.fonts.add(await new FontFace(family, bytes).load());
          await document.fonts.load('12px '+JSON.stringify(family),'工程確認');
          await document.fonts.ready;
        }""", [FAMILY, face])
        return opened.locator("svg").evaluate(MEASURE)
    finally:
        opened.close()


def inspect(engine, dist, out):
    font = bundled_face(ROOT)
    b64 = base64.b64encode(font).decode()
    geometry = {}
    same_widths = {}
    with tempfile.TemporaryDirectory(prefix="zugumi-host-font-names-") as tmp:
        folder = Path(tmp)
        with (
            without_japanese_fonts(folder),
            browser_session(engine=engine) as (ctx, env, network),
            clean_consumer(ctx, dist=dist) as page,
        ):
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.emulate_media(media="print")
            page.add_style_tag(content=(UPSTREAM/"common.css").read_text() + (UPSTREAM/"paper.css").read_text())
            page.evaluate((dist / "surimono-bridge.js").read_text())
            assert page.evaluate("() => typeof ZugumiPreviewFonts") == "undefined"
            for family in (CONTROL, FAMILY):
                page.evaluate(REGISTER, [family, b64])
                for renderer in ("print", "mermaid", "beautiful"):
                    box, widths = metrics(page, renderer, family)
                    if family == CONTROL:
                        geometry[renderer] = (box, widths)
                    else:
                        expected_box, expected_widths = geometry[renderer]
                        box_delta = max(abs(a-b) for a,b in zip(box, expected_box))
                        label_delta = max(abs(w-expected_widths[label]) for label,w in widths.items())
                        assert max(label_delta, box_delta) < 0.05, (renderer, box, widths, geometry)
                        same_widths[renderer] = {
                            "sameFileUnderBothNames": True,
                            "maxViewBoxDeltaPx": round(box_delta, 4),
                            "maxLabelDeltaPx": round(label_delta, 4),
                            "roles": ["node", "edge", "group"],
                        }
                if family == CONTROL:
                    page.evaluate("hostFace.dispose()")

            reopened = {}
            def verify_pages(page, svg, paper, case, labels):
                entries = reopened_font(page, svg, folder, b64)
                assert [row["text"] for row in entries] == labels
                assert all(row["family"] == FAMILY and row["width"] > 0 for row in entries)
                reopened.update({"labels": len(labels), "actualFamily": FAMILY})
                if engine == "chromium":
                    return pdf_evidence(out, page, svg, paper, case, labels)
                return None

            pages = one_case(
                page, read_upstream(), "numeric-publisher-name", chain(48),
                theme=host_theme(FAMILY), request={"additionalFonts": [FAMILY]},
                expect="split", visual=verify_pages,
            )
            page.evaluate("hostFace.dispose()")
            assert not errors and not network, (errors, network)
    return {
        "browser": engine,
        "version": env[engine],
        "coreSHA256": sha256((dist/"zugumi.js").read_bytes()).hexdigest(),
        "bridgeSHA256": sha256((dist/"surimono-bridge.js").read_bytes()).hexdigest(),
        "fontSHA256": sha256(font).hexdigest(),
        "registeredFamily": FAMILY,
        "controlFamily": CONTROL,
        "renderers": same_widths,
        "reopenedFullSVG": reopened,
        "placement": pages,
        "comparisonUILoaded": False,
        "externalRequests": network,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--dist", type=Path, default=ROOT/"dist")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = inspect(args.browser, args.dist.resolve(), args.output.parent)
    write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
