"""Measure typing without layout, explicit A4/A5 renders, and delayed-file handling."""

import argparse
import json
import tempfile
from pathlib import Path
from statistics import median

from inspect_portable_preview import without_japanese_fonts
from inspect_workbench import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    open_page,
    write_json,
)

TRACK = """(() => {
  const stats = window.zgTest = {created:0, revoked:0, live:new Set()};
  const create = URL.createObjectURL.bind(URL), revoke = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = object => {
    const url = create(object);
    if (object.type.startsWith("image/svg+xml")) { stats.created++; stats.live.add(url); }
    return url;
  };
  URL.revokeObjectURL = url => {
    if (stats.live.delete(url)) stats.revoked++;
    revoke(url);
  };
})()"""

TYPE = """async () => {
  const el=document.querySelector('#draft'), papers=document.querySelector('#papers');
  let renders=0, announcements=0;
  const watch = new MutationObserver(entries=>renders+=entries.length);
  watch.observe(papers,{attributes:true,attributeFilter:['aria-busy']});
  const speech=new MutationObserver(entries=>announcements+=entries.length);
  speech.observe(document.querySelector('#draft-state'),{childList:true,subtree:true,characterData:true});
  const before=zgTest.created, burstMilliseconds=[];
  let text='flowchart TD\\nA --> B\\n%% ';
  // A paste near the source limit starts the test. Each later input event adds one character.
  text+='a'.repeat(15500);
  for (let burst=0;burst<5;burst++) {
    const start=performance.now();
    for (let key=0;key<80;key++) {
      text+='b';
      el.value=text;
      el.dispatchEvent(new Event('input',{bubbles:true}));
    }
    burstMilliseconds.push(performance.now()-start);
    await new Promise(requestAnimationFrame);
  }
  speech.disconnect();watch.disconnect();
  return {events:400, finalCodeUnits:text.length, burstSize:80, burstMilliseconds, renders,
    svgAllocations:zgTest.created-before, liveSVG:zgTest.live.size, statusMutations:announcements,
    unsent:document.querySelector('#pending').hidden===false};
}"""

APPLY = """async source => {
  const el=document.querySelector('#draft'), region=document.querySelector('#papers');
  el.value=source; el.dispatchEvent(new Event('input',{bubbles:true}));
  const ready=new Promise(resolve=>{
    const observer=new MutationObserver(()=>{
      if (region.getAttribute('aria-busy')==='false') {observer.disconnect();resolve();}
    });
    observer.observe(region,{attributes:true,attributeFilter:['aria-busy']});
  });
  const allocated=zgTest.created, freed=zgTest.revoked, start=performance.now();
  document.querySelector('#apply-draft').click();
  await ready;
  return {duration:performance.now()-start, allocated:zgTest.created-allocated, freed:zgTest.revoked-freed,
    live:zgTest.live.size, drawings:document.querySelectorAll('.drawing svg').length,
    matches:document.querySelector('#source').textContent===source};
}"""

DEFER_FILE = """() => {
  const original=File.prototype.arrayBuffer;
  File.prototype.arrayBuffer = async function() {
    if (this.name.startsWith('delayed')) {
      await new Promise(resolve => { window.zgResolveFile=resolve; });
      const data=await original.call(this);
      window.zgDelayedComplete=true;
      return data;
    }
    return original.call(this);
  };
}"""


def inspect(engine, project):
    with (
        tempfile.TemporaryDirectory() as directory,
        without_japanese_fonts(Path(directory)),
        browser_session(engine=engine) as (ctx, meta, network),
    ):
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.add_init_script(TRACK)
        open_page(page, project, "manuscript=proof-loop&mode=proof&theme=aizuri")
        page.locator("#open-editor").click()
        typed = page.evaluate(TYPE)
        assert (
            typed["renders"] == typed["svgAllocations"] == 0
            and typed["liveSVG"] == 2
            and typed["unsent"]
        ), typed
        assert typed["statusMutations"] == 1, typed
        output = []
        for i in range(12):
            source = f"flowchart TD\nA[観察] --> B[記録 {i + 1}]\nB -.->|校正| A"
            row = page.evaluate(APPLY, source)
            assert (
                row["allocated"] == row["freed"] == row["live"] == row["drawings"] == 2
                and row["matches"]
            ), row
            output.append(round(row["duration"], 2))
        # A Japanese IME's active composition must not submit a partial label.
        draft = page.locator("#draft")
        keyboard_source = "flowchart TD\nA[記録] --> B[確認]"
        draft.fill(keyboard_source)
        draft.evaluate("""el => el.dispatchEvent(new KeyboardEvent('keydown', {
          key:'Enter', metaKey:true, isComposing:true, bubbles:true, cancelable:true}))""")
        assert page.locator("#source").text_content() == source
        draft.press("Meta+Enter")
        page.wait_for_selector('#papers[aria-busy="false"]')
        assert page.locator("#source").text_content() == keyboard_source
        source = keyboard_source
        # A file opened before the next edit must never replace that newer draft.
        page.evaluate(DEFER_FILE)
        file_input = page.locator("#import-file")
        file_input.set_input_files(
            {
                "name": "delayed.mmd",
                "mimeType": "text/plain",
                "buffer": b"flowchart TD\nSlow --> Read",
            }
        )
        page.wait_for_function("() => typeof zgResolveFile === 'function'")
        next_draft = "flowchart TD\nNew --> Edit"
        page.locator("#draft").fill(next_draft)
        page.evaluate("() => zgResolveFile()")
        page.wait_for_function("() => window.zgDelayedComplete===true")
        page.evaluate("() => new Promise(requestAnimationFrame)")
        assert page.locator("#draft").input_value() == next_draft
        assert (
            page.locator("#source").text_content() == source
            and not page.locator("#undo-import").is_visible()
        )
        assert not errors and not network, (errors, network)
        return {
            "browser": engine,
            "version": meta[engine],
            "typing": typed,
            "render": {
                "samplesMs": output,
                "medianMs": round(median(output), 2),
                "maximumMs": max(output),
                "sheetsPerEdit": 2,
                "svgUrlsAliveAfterEveryEdit": 2,
                "urlsRevokedPerEdit": 2,
            },
            "delayedFileKeptNewerInput": True,
            "metaEnterAppliedAfterIMEComposition": True,
            "pageErrors": errors,
            "externalRequests": network,
            "environment": "Linux, no system Japanese faces, local files, warmed by one initial proof-loop render; instrumented in-page times. Not a device SLA.",
            "comparisonSHA256": comparison_hashes(project),
            "bundleSHA256": bundle_hashes(project),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--project", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.browser, args.project.resolve())
    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
