"""Exercise user-visible paper and download state across overlapping redraws."""

import argparse
from pathlib import Path

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)

# This observer records the actual blobs created by the page. Reading those blobs
# directly also works with the page's CSP, which disables fetch().
URL_PROBE = """(() => {
  const live = new Map();
  globalThis.svgBlobProbe = live;
  const create = URL.createObjectURL.bind(URL), revoke = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = blob => {
    const url = create(blob);
    if (blob.type === 'image/svg+xml') live.set(url, blob);
    return url;
  };
  URL.revokeObjectURL = url => { live.delete(url); revoke(url); };
})();"""

CASES = (
    "immediate-save",
    "started-save",
    "pending",
    "stale-rejection",
    "partial-rejection",
    "rapid-changes",
    "native-burst",
)


def immediate_save(page):
    """Activate the still-visible link in the same event as a real source change."""
    downloads = []
    page.on("download", lambda item: downloads.append(item))
    state = page.evaluate("""() => {
      const save=document.querySelector('a.save');
      const previous=save.download;
      document.getElementById('manuscript').value='decision';
      document.getElementById('manuscript').dispatchEvent(new Event('change',{bubbles:true}));
      const offered=!save.hidden && save.hasAttribute('href');
      if(offered) save.click();
      return {previous,offered,busy:document.querySelector('#papers').getAttribute('aria-busy')};
    }""")
    page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
    receipts = [item.suggested_filename for item in downloads]
    assert state["busy"] == "true" and not state["offered"] and not receipts, (
        state,
        receipts,
    )
    link = page.locator('section[data-size="A4"] a.save')
    with page.expect_download() as download:
        link.click()
    chosen = download.value
    assert (
        chosen.suggested_filename == "decision-print-sumikei-A4.svg"
        and not chosen.failure()
    )
    text = chosen.path().read_text()
    assert "受付へ差し戻す" in text and "配布部数を記録する" not in text
    return {
        "formerFile": state["previous"],
        "downloadsDuringChange": receipts,
        "currentFile": chosen.suggested_filename,
    }


def started_save(page):
    # Once the browser has accepted a click, changing the controls must not
    # cancel that download or silently substitute the new source's file.
    with page.expect_download(timeout=15000) as pending:
        page.evaluate("""() => {
          document.querySelector('section[data-size="A5"] a.save').click();
          const menu=document.getElementById('manuscript');
          menu.value='decision';
          menu.dispatchEvent(new Event('change',{bubbles:true}));
        }""")
    page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
    result = pending.value
    assert (
        result.suggested_filename == "field-notes-print-sumikei-A5.svg"
        and not result.failure()
    )
    assert "配布部数を記録する" in result.path().read_text()
    next_file = page.locator('section[data-size="A5"] a.save').get_attribute("download")
    assert next_file == "decision-print-sumikei-A5.svg"
    return {
        "clicked": result.suggested_filename,
        "nextLink": next_file,
        "previousDownloadCompleted": True,
    }


def check(project, engine, selected, strict, report):
    scenarios = {}
    with browser_session(strict=strict, engine=engine) as (ctx, meta, network):
        errors = []
        for case in selected:
            page = ctx.new_page()
            page.add_init_script(URL_PROBE)
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto((project / "comparison/index.html").resolve().as_uri())
                page.locator('#papers[aria-busy="false"]').wait_for(state="attached")
                exercise = ROOT / "tests/browser/comparison-races.mjs"
                if case == "immediate-save":
                    scenarios[case] = immediate_save(page)
                elif case == "started-save":
                    scenarios[case] = started_save(page)
                else:
                    scenarios[case] = page.evaluate(exercise.read_text(), case)
                print(f"{engine} {case}: passed", flush=True)
            finally:
                page.close()
        assert not errors and not network, (errors, network)
    result = {
        "browser": meta,
        "comparisonSHA256": comparison_hashes(project),
        "checks": scenarios,
        "pageErrors": errors,
        "externalRequests": network,
    }
    result["bundleSHA256"] = bundle_hashes(project)
    if report:
        write_json(report, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    check(
        args.project,
        args.browser,
        args.case or CASES,
        args.strict_environment,
        args.report,
    )
