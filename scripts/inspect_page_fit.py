"""Measure the same 107 public manuscripts at both physical sizes with a pinned renderer."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from zipfile import ZipFile

from playwright.sync_api import Error as BrowserError

from browser_env import ROOT, browser_session, clean_consumer, write_json

CATALOG = ROOT / "evidence/rc10/paper-fit/catalog.json"
ARCHIVE = ROOT / "evidence/rc7/paper-manuscripts.zip"
MEASURE = """async ({source,theme,paper,mode,fit}) => {
  const started=performance.now();
  const a=Zugumi, selected=typeof theme==="string"?a.builtinThemes[theme]:theme;
  if(!selected) throw Error("見本のテーマが見つかりません: "+String(theme));
  const r=await a.renderDiagram({source, mermaid, engine:"print", theme:selected,
    mode:"view",allowOverflow:true,paper:a.paperPreset(paper),paperFold:mode, paperFit:fit, availableFonts:["Noto Serif CJK JP","Noto Sans CJK JP"]});
  const elapsedMs=Math.round((performance.now()-started)*10)/10;
  if(!r.ok) return {ok:false, elapsedMs, diagnostics:r.diagnostics.map(d=>[d.code,d.path])};
  if(r.theme.id!==selected.id) throw Error("指定したテーマと実際の描画テーマが一致しません");
  const l=r.layout, p=r.placement.after, b=r.paper, ptToMm=a.ptToMm;
  const minPt=Math.min(...r.appearance.text.map(t=>t.sizePt*r.placement.totalScale));
  const bodyPt=[...l.nodes.map(n=>n.label.font.size*.75*r.placement.totalScale)].sort((x,y)=>x-y);
  const scale=Math.min(1,b.widthPt/p.widthPt,b.heightPt/p.heightPt), f=l.printFit;
  return {ok:true,themeId:r.theme.id,fits:r.fits,widthMm:ptToMm(p.widthPt),heightMm:ptToMm(p.heightPt),scale,minPt,overviewMinPt:minPt*scale,
    bodyPt:bodyPt[Math.floor(bodyPt.length/2)],nodes:l.nodes.length,edges:l.edges.length,groups:l.groups.length,
    captions:l.edges.filter(e=>e.label).length,fold:l.fold||null,elapsedMs,quality:f||null,
    diagnostics:r.diagnostics.map(d=>[d.code,d.path])};
}"""


def theme_input(theme_id):
    """Built-ins are resolved by the measured renderer; external themes travel as full JSON."""
    if theme_id == "shiokaze":
        return json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())
    return theme_id


def measure_batch(args, docs):
    results = {}
    with browser_session(engine=args.browser, strict=True) as (ctx, env, network):
        with clean_consumer(ctx, dist=args.dist, with_beautiful=False) as page:
            for row, raw in docs:
                papers = {}
                for paper in ("A4", "A5"):
                    request = {
                        "source": raw.decode(),
                        "theme": theme_input(row["theme"]),
                        "paper": paper,
                        "mode": "auto" if args.auto_fold else row["mode"],
                        "fit": "fixed" if args.fixed else "auto",
                    }
                    papers[paper] = page.evaluate(MEASURE, request)
                results[row["id"]] = {
                    "themeId": row["theme"],
                    "sourceSHA256": hashlib.sha256(raw).hexdigest(),
                    "papers": papers,
                }
        assert not network, network
    return {"rows": results, "environment": env}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--fixed", action="store_true")
    p.add_argument("--auto-fold", action="store_true")
    p.add_argument("--theme", help="Measure only examples using this catalogue theme")
    p.add_argument("--batch-size", type=int, default=16,
                   help="Open a fresh offline browser after this many manuscripts")
    p.add_argument("--checkpoint-dir", type=Path,
                   help="Retain completed batches outside the release for resumable measurement")
    args = p.parse_args()
    if args.batch_size < 1:
        p.error("--batch-size must be at least 1")
    core = hashlib.sha256((args.dist / "zugumi.js").read_bytes()).hexdigest()
    catalogue = json.loads(CATALOG.read_text())
    if args.theme:
        catalogue = [r for r in catalogue if r["theme"] == args.theme]
    assert catalogue and (args.theme or len(catalogue) == 107)
    rows = {}
    env = None
    with ZipFile(ARCHIVE) as archive:
        for i in range(0, len(catalogue), args.batch_size):
            docs = [(r, archive.read(r["file"].removeprefix("manuscripts/")))
                    for r in catalogue[i:i + args.batch_size]]
            fingerprint = hashlib.sha256(
                json.dumps({
                    "browser": args.browser, "core": core, "fixed": args.fixed,
                    "auto": args.auto_fold,
                    "measurement": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "docs": [(r["id"], theme_input(r["theme"]), r["mode"], hashlib.sha256(raw).hexdigest())
                             for r, raw in docs],
                }, sort_keys=True).encode()
            ).hexdigest()
            saved = args.checkpoint_dir / f"{fingerprint}.json" if args.checkpoint_dir else None
            if saved and saved.is_file():
                batch = json.loads(saved.read_text())
            else:
                for attempt in range(3):
                    try:
                        batch = measure_batch(args, docs)
                        break
                    except BrowserError as error:
                        failed = str(error).lower()
                        if attempt == 2 or not any(token in failed for token in ("crash", "closed", "disconnect")):
                            raise
                        print(f"{args.browser} restarting batch at {i+1}: {type(error).__name__}", flush=True)
                        time.sleep(2 ** attempt)
                if saved:
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    temporary = saved.with_suffix(".tmp")
                    write_json(temporary, batch)
                    temporary.replace(saved)
            assert set(batch["rows"]) == {r["id"] for r, _ in docs}
            if env is not None:
                assert env == batch["environment"]
            env = batch["environment"]
            rows.update(batch["rows"])
            print(f"{args.browser}: {len(rows)}/{len(catalogue)}", flush=True)
    assert len(rows) == len(catalogue)
    for row in rows.values():
        for result in row["papers"].values():
            if result["ok"]:
                assert result["themeId"] == row["themeId"]
    write_json(args.output, {
        "foldPolicy": "auto" if args.auto_fold else "catalog", "browser": args.browser,
        "environment": env, "coreSHA256": core, "externalRequests": [], "rows": rows,
    })
    for paper in ("A4", "A5"):
        sheets = [r["papers"][paper] for r in rows.values()]
        print(paper, "rendered", sum(r["ok"] for r in sheets),
              "fit", sum(r.get("fits", False) for r in sheets), "of", len(sheets))


if __name__ == "__main__":
    main()
