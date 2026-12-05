"""Exercise an uninterrupted offline workbench session, including transitions into and out of rejected proofs."""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from browser_env import browser_session, bundle_hashes, comparison_hashes, write_json
from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import ROOT, open_page
from review_print_geometry import digest

WATCH = """(() => {
  const urls = new Set(), create = URL.createObjectURL.bind(URL), revoke = URL.revokeObjectURL.bind(URL);
  let created=0, revoked=0;
  URL.createObjectURL = blob => {const u=create(blob);if(blob.type.startsWith('image/svg+xml')){urls.add(u);created++}return u};
  URL.revokeObjectURL = u => {if(urls.delete(u))revoked++;return revoke(u)};
  window.inspectSheetFiles=()=>({live:[...urls],created,revoked});
})()"""
SELECT = """([id,theme,mode])=>{
   for(const [name,value] of [['theme',theme],['mode',mode],['manuscript','case-'+id]]){
     const el=document.getElementById(name);
     if(el.value!==value){el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));}
   }
}"""
CHECK = """() => {
 const files=inspectSheetFiles(), sheets=[...document.querySelectorAll('section.column')].map(s=>{
   const svg=s.querySelector('.drawing svg'), link=s.querySelector('a.save');
   if(!!svg !== !link.hidden)throw Error('保存リンクが紙面の状態と一致しません');
   if(svg && (!files.live.includes(link.href)||!svg.querySelector('[data-zg-role="node"]')))throw Error('表示中の図と保存先が一致しません');
   const reason=s.querySelector('.proof-reason').textContent;
   if(!svg && !reason.trim() && !s.querySelector('.failure')?.textContent.trim())throw Error('未生成の理由が空です');
   return {size:s.dataset.size,ok:!!svg,visibleUrl:svg?link.href:null};
 });
 if(files.live.length!==sheets.filter(s=>s.ok).length || files.created-files.revoked!==files.live.length)throw Error('解放されていないSVGの保存先があります');
 return {sheets,created:files.created,revoked:files.revoked,live:files.live.length,
         nodes:document.getElementsByTagName('*').length,loadedFonts:document.fonts.size,
         source:document.querySelector('#source').textContent,version:Zugumi.version};
}"""


def cases(manifest, themes, round_no):
    # A different permutation of sources on every pass prevents an accidental dependency on the previous selection.
    # Rotate the theme for successive specimens so most state changes also invalidate the previous theme.
    count = len(manifest)
    order = list(range(count))
    if round_no % 2:
        order.reverse()
    for mode in ("proof", "view"):
        for shift in range(len(themes)):
            for j, idx in enumerate(order):
                case = manifest[(idx + round_no * 5) % count]
                yield case, themes[(j + shift + round_no) % len(themes)], mode


def run(browser, project, out, minutes, loops):
    directory = project / "evidence/rc6"
    assets = bundle_hashes(project)
    interface = comparison_hashes(project)
    manifest_sha = digest(project / "fixtures/coverage/manifest.json")
    inputs = json.loads((project / "fixtures/coverage/manifest.json").read_text())[
        "cases"
    ]
    texts = {
        c["id"]: (project / "fixtures/coverage" / (c["id"] + ".mmd")).read_text()
        for c in inputs
    }
    oracle = json.loads((directory / ("coverage-" + browser + ".json")).read_text())
    expected = {
        (r["case"], r["theme"], r["paper"]): r["status"] == "fit"
        for r in oracle["results"]
    }
    signatures = []
    errors = []
    reports = []
    aggregate = Counter()
    deadline = minutes * 60
    with (
        TemporaryDirectory() as tmp,
        without_japanese_fonts(Path(tmp)),
        browser_session(engine=browser) as (ctx, meta, net),
    ):
        page = ctx.new_page()
        page.on("pageerror", lambda ex: errors.append(str(ex)))
        page.add_init_script(WATCH)
        open_page(
            page,
            project,
            "manuscript=case-archive-handoff&engine=print&theme=shiokaze&mode=proof",
        )
        started = monotonic()
        while len(reports) < loops or monotonic() - started < deadline:
            index = len(reports)
            ok = Counter()
            times = []
            seen = set()
            peak_dom = peak_fonts = 0
            for i, (c, theme, mode) in enumerate(
                cases(inputs, oracle["themes"], index)
            ):
                if i % len(inputs) == 0:
                    narrow = (index + i // len(inputs)) % 2 == 1
                    page.set_viewport_size(
                        {
                            "width": 390 if narrow else 1280,
                            "height": 820 if narrow else 900,
                        }
                    )
                t = monotonic()
                page.evaluate(SELECT, [c["id"], theme, mode])
                try:
                    page.wait_for_function(
                        "() => document.getElementById('papers').getAttribute('aria-busy') === 'false'",
                        polling=50,
                        timeout=30_000,
                    )
                except Exception as exc:
                    snapshot = page.evaluate(
                        "() => ({status: document.getElementById('status').textContent, "
                        "visibility: document.visibilityState, ready: document.fonts.status})"
                    )
                    raise RuntimeError(
                        (index, i, c["id"], theme, mode, snapshot, errors)
                    ) from exc
                display = page.evaluate(CHECK)
                times.append((monotonic() - t) * 1000)
                assert display["source"] == texts[c["id"]], (c["id"], theme, mode)
                assert display["version"] == oracle["version"]
                for sheet in display["sheets"]:
                    key = (c["id"], theme, sheet["size"])
                    blocking = c.get("expectDiagnosticByPaper", {}).get(
                        sheet["size"], c.get("expectDiagnostic")
                    )
                    fit = expected[key] or (
                        mode == "view" and blocking == "paper.overflow"
                    )
                    assert sheet["ok"] == fit, (key, mode, fit, sheet)
                    seen.add((*key, mode))
                    ok["drawn" if fit else "diagnosed"] += 1
                peak_dom = max(peak_dom, display["nodes"])
                peak_fonts = max(peak_fonts, display["loadedFonts"])
                assert not errors and not net
            assert len(seen) == len(inputs) * len(oracle["themes"]) * 2 * 2
            fingerprint = (ok["drawn"], ok["diagnosed"])
            assert not signatures or fingerprint == signatures[0]
            signatures.append(fingerprint)
            aggregate.update(ok)
            reports.append(
                {
                    "round": index + 1,
                    "sheets": len(seen),
                    "drawn": ok["drawn"],
                    "diagnosed": ok["diagnosed"],
                    "medianSwitchMs": round(median(times), 1),
                    "maximumSwitchMs": round(max(times), 1),
                    "p95SwitchMs": round(sorted(times)[int(len(times) * 0.95)], 1),
                    "peakDOMElements": peak_dom,
                    "peakFontFaces": peak_fonts,
                    "createdSvgURLs": display["created"],
                    "revokedSvgURLs": display["revoked"],
                    "liveSvgURLs": display["live"],
                }
            )
            print(
                f"{browser}: {index + 1} passes, {sum(aggregate.values())} sheets, {(monotonic() - started) / 60:.1f} minutes",
                flush=True,
            )
        duration = monotonic() - started
        assert (
            bundle_hashes(project) == assets and comparison_hashes(project) == interface
        )
        assert digest(project / "fixtures/coverage/manifest.json") == manifest_sha
        write_json(
            out,
            {
                "browser": meta[browser],
                "bundleSHA256": assets,
                "comparisonSHA256": interface,
                "manifestSHA256": manifest_sha,
                "expectedPaperOutcomesSHA256": sha256(
                    json.dumps(
                        sorted((*key, value) for key, value in expected.items())
                    ).encode()
                ).hexdigest(),
                "minimumMinutes": minutes,
                "durationSeconds": round(duration, 2),
                "sheets": sum(aggregate.values()),
                "outcomes": dict(aggregate),
                "rounds": reports,
                "pageErrors": errors,
                "externalRequests": net,
                "withoutJapaneseSystemFonts": True,
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    p.add_argument("--project", type=Path, default=ROOT)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--minutes", type=float, default=0)
    p.add_argument("--loops", type=int, default=1)
    a = p.parse_args()
    if a.loops < 1 or a.minutes < 0:
        p.error("ループ数は1以上、時間は0以上にしてください。")
    run(a.browser, a.project.resolve(), a.output, a.minutes, a.loops)
