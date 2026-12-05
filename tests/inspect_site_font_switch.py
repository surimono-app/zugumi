"""A delayed file must not replace a newer font selection or clear its preview."""

import argparse
import hashlib
import http.server
import os
import sys
import threading
from functools import partial
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import write_json


class SiteFiles(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def verify(page, filename, data):
    page.locator("#box-font").select_option("file")
    page.locator("#box-file").set_input_files({"name": filename, "mimeType": "application/octet-stream", "buffer": data})
    page.wait_for_function("window.releaseRead !== null")
    page.locator("#box-font").select_option("serif")
    page.locator("#box-form button[type=submit]").click()
    status = page.locator("#box-status")
    status.get_by_text("2 枚のSVGを生成", exact=False).wait_for()
    before = status.inner_text()
    # First wait for the registered reader to complete, then for its caller's
    # success/failure handler to run on the next event-loop task.
    page.evaluate("""async () => {
      window.releaseRead();
      await window.readSettled;
      await new Promise(resolve=>setTimeout(resolve,0));
    }""")
    assert page.locator("#box-font").input_value() == "serif"
    assert page.locator("#box-pair > *").count() == 2
    assert status.inner_text() == before
    page.locator("#box-font").select_option("file")
    assert page.locator("#box-retry").is_visible()
    return {"lateFile":filename,"activeFontAfterSettlement":"serif","preservedDrawings":2,"retryVisibleOnReturn":True}


def run(args):
    site = args.site.resolve()
    sample = site / "evidence/rc8/fonts/surimono-font-demo.woff2"
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(SiteFiles, directory=site)) as server, sync_playwright() as playwright:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = getattr(playwright,args.browser).launch(
            executable_path=os.environ.get("ZUGUMI_" + args.browser.upper()),
            args=["--no-sandbox","--disable-gpu","--disable-dev-shm-usage"] if args.browser=="chromium" else [],
        )
        page = browser.new_page(viewport={"width":393,"height":851}, locale="ja-JP", has_touch=True)
        page.set_default_timeout(int(os.environ.get("ZUGUMI_BROWSER_TIMEOUT_MS","60000")))
        page.goto(f"http://127.0.0.1:{server.server_port}/paper-box.html?sample=residual-chohyo")
        page.locator("#box-status").get_by_text("2 枚のSVGを生成",exact=False).wait_for()
        page.evaluate("""() => {
          const reader=Blob.prototype.arrayBuffer;
          const preview=document.querySelector("#box-engine").contentWindow.ZugumiPreviewFonts;
          const openFile=preview.openFile.bind(preview);
          window.releaseRead=null;
          Blob.prototype.arrayBuffer=async function() {
            if(!window.retryNow && this.name?.startsWith("delayed-")){
              await new Promise(resolve=>window.releaseRead=resolve);
              window.releaseRead=null;
            }
            return reader.call(this);
          };
          preview.openFile=(file,...args)=>{
            const operation=openFile(file,...args);
            window.readSettled=operation.then(()=>{},()=>{});
            return operation;
          };
        }""")
        cases = [
            verify(page,"delayed-damaged.ttf",b"A damaged font file"),
            verify(page,"delayed-valid.woff2",sample.read_bytes()),
        ]
        # The valid pending file can now be retried and deliberately applied.
        page.evaluate("window.retryNow=true")
        page.locator("#box-retry").click()
        page.locator("#box-file-info").get_by_text("Noto Sans Mono CJK JP を使います。",exact=True).wait_for()
        page.locator("#box-status").get_by_text("2 枚のSVGを生成",exact=False).wait_for()
        write_json(args.output,{"browser":args.browser,"siteSHA256":{
            name:hashlib.sha256((site/name).read_bytes()).hexdigest()
            for name in ["paper-box.js","dist/zugumi.js","comparison/fonts.js","comparison/font-data.js"]
        },"cases":cases,"retryUsedActualFont":"Noto Sans Mono CJK JP"})
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium","webkit"), required=True)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())
