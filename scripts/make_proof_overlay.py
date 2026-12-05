"""Build a self-contained before/after wipe from all four uncropped PDF proof pages.

Run from the project with Python, PyMuPDF, Pillow, fontTools and Poppler's pdftoppm.
All chart pixels come from the existing PDF. The control typeface is a smaller
subset of the Noto Sans CJK JP already shipped with the offline comparison.
"""

import argparse
import base64
import json
import subprocess
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import fitz
from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/rc4"
DPI = 180
PAGES = (("A5", "after"), ("A5", "before"), ("A4", "after"), ("A4", "before"))
SURFACE = """
<main>
  <aside class="tools" aria-labelledby="title">
    <div class="intro">
      <p class="publisher"><span class="mark" aria-hidden="true"></span>図組</p>
      <h1 id="title">紙面を重ねる</h1>
      <p class="source">自然観察通信の編集工程</p>
    </div>
    <div class="controls">
      <fieldset><legend>判型</legend><div class="buttons sizes">
        <label><input type="radio" name="size" value="A5" checked><span>A5</span></label>
        <label><input type="radio" name="size" value="A4"><span>A4</span></label>
      </div></fieldset>
      <fieldset><legend>表示</legend><div class="buttons modes">
        <label><input type="radio" name="mode" value="before"><span>修正前</span></label>
        <label><input type="radio" name="mode" value="wipe" checked><span>重ねる</span></label>
        <label><input type="radio" name="mode" value="after"><span>修正後</span></label>
      </div></fieldset>
      <div class="range">
        <label for="wipe">境界の位置</label><output for="wipe" id="position">50%</output>
        <input id="wipe" type="range" min="0" max="100" step="1" value="50" aria-describedby="help">
        <div class="sides" aria-hidden="true"><span>左　修正前</span><span>右　修正後</span></div>
        <p id="help">紙面を左右にドラッグできます。境界の位置を選ぶと、矢印キーでも動かせます。</p>
      </div>
    </div>
    <p class="note">用紙の左上をそろえて重ねています。画面の幅に合わせて表示します。</p>
  </aside>
  <section class="proof" aria-label="紙面">
    <div class="paper-column">
      <div class="caption"><strong id="paper-name">A5</strong><span>本文　<span id="body-size">118 × 180 mm</span></span></div>
      <div id="sheet" data-mode="wipe">
        <img id="after" alt="修正後の紙面" draggable="false">
        <img id="before" alt="修正前の紙面" draggable="false">
        <div class="divider" aria-hidden="true"></div>
      </div>
    </div>
  </section>
</main>
"""
STYLE = """
@font-face{font-family:ProofUI;src:url(data:font/woff;base64,__FONT__) format("woff");font-weight:normal;font-display:swap}
*{box-sizing:border-box}html{color-scheme:light}
body{margin:0;background:#ecefe9;color:#1b322c;font:15px/1.65 ProofUI,sans-serif}
main{max-width:1450px;margin:0 auto;display:grid;grid-template-columns:minmax(260px,330px) minmax(0,1fr);min-height:100vh}
.tools{padding:clamp(22px,3.8vw,58px) 28px;background:#fafaf6;border-inline:1px solid #d6ded5}
.publisher,.source,.note,#help{margin:0}
.publisher{display:flex;align-items:center;gap:9px;font-size:19px;font-weight:700;color:#205749}
.mark{display:inline-block;width:19px;height:21px;border:2px solid currentColor;background:linear-gradient(90deg,transparent 35%,currentColor 35% 45%,transparent 45%),linear-gradient(0deg,transparent 55%,currentColor 55% 65%,transparent 65%)}
h1{font-size:clamp(27px,2.5vw,37px);line-height:1.35;letter-spacing:.015em;margin:28px 0 7px}
.source{color:#485a52}.controls{margin-top:34px;border-top:1px solid #cbd4ca;padding-top:23px}
fieldset{margin:0 0 20px;padding:0;border:0;min-width:0}legend,.range>label{font-weight:700;letter-spacing:.03em;padding:0;font-size:14px}
.buttons{display:flex;gap:5px;margin-top:7px}
.buttons label{flex:1;position:relative;text-align:center;min-width:0}
.buttons span{display:flex;align-items:center;justify-content:center;gap:5px;min-height:41px;border:1px solid #abbab0;border-radius:4px;color:#244d40;background:white;white-space:nowrap}
.buttons span:before{content:"";width:8px;height:8px;flex:none;border-radius:50%;border:1px solid currentColor}
.buttons input{position:absolute;inset:0;opacity:0;margin:0;width:100%;height:100%;cursor:pointer}
.buttons input:checked+span{background:#205749;color:white;border:2px solid #143e32;font-weight:bold}
.buttons input:checked+span:before{background:currentColor;box-shadow:0 0 0 2px #205749,0 0 0 3px currentColor}
.buttons input:focus-visible+span,input[type=range]:focus-visible{outline:3px solid #ad552a;outline-offset:3px}
.range{display:grid;grid-template-columns:1fr auto;align-items:center}
#position{font-size:18px;color:#7c3d24;font-variant-numeric:tabular-nums}
input[type=range]{width:100%;margin:2px 0 0;height:34px;accent-color:#a64c26;cursor:ew-resize;grid-column:1/-1}
.sides{display:flex;justify-content:space-between;grid-column:1/-1;font-size:12px;color:#47564e}
#help,.note{font-size:13px;color:#52645b}.range #help{grid-column:1/-1;margin-top:14px}
.range:has(input:disabled){opacity:.6}
.note{margin-top:27px;border-top:1px solid #cbd4ca;padding-top:18px}
.proof{min-width:0;display:flex;justify-content:center;align-items:flex-start;padding:20px clamp(12px,3vw,52px) 28px}
.paper-column{width:min(100%, max(500px, calc((100vh - 75px) * .7072)));min-width:0}
.caption{display:flex;align-items:baseline;justify-content:space-between;gap:10px;color:#4e6158;margin-bottom:7px;font-size:13px}
.caption strong{font-size:21px;line-height:1.3;color:#234a3e}
#sheet{position:relative;--split:50%;background:#fff;box-shadow:0 1px 2px #173b2c25,0 6px 22px #173b2c19;line-height:0;user-select:none;-webkit-user-select:none;overflow:hidden}
#sheet img{width:100%;height:auto;display:block;pointer-events:none}
#before{position:absolute;inset:0;height:100%;clip-path:inset(0 calc(100% - var(--split)) 0 0)}
#sheet[data-mode=before] #before{clip-path:inset(0)}
#sheet[data-mode=after] #before{clip-path:inset(0 100% 0 0)}
.divider{position:absolute;inset-block:0;left:var(--split);margin-left:-1px;border-left:2px solid #a94d28;pointer-events:none}
#sheet:not([data-mode=wipe]) .divider{display:none}
#sheet[data-mode=wipe]{cursor:ew-resize;touch-action:pan-y}
@media(max-width:700px){
  main{display:block}.tools{border:0;border-bottom:1px solid #cbd4ca;padding:17px max(14px,4vw) 14px}
  .intro{display:grid;grid-template-columns:auto 1fr;column-gap:12px;align-items:baseline}.publisher{font-size:16px}.mark{width:15px;height:17px}
  h1{font-size:24px;margin:0}.source{grid-column:2;font-size:13px}.controls{margin-top:14px;padding-top:13px;display:grid;grid-template-columns:minmax(80px,2fr) minmax(180px,3.7fr);column-gap:13px}
  fieldset{margin:0 0 12px}.buttons{gap:3px}.buttons span{font-size:13px;gap:3px;min-height:37px}.buttons span:before{width:6px;height:6px}
  .range{grid-column:1/-1}.range #help{margin-top:4px;font-size:12px}.note{margin:7px 0 0;padding:0;border:0;font-size:12px}
  .proof{padding:11px max(10px,3vw) 24px}.paper-column{width:min(100%,560px)}
}
@media(max-width:325px){.controls{display:block}.buttons label{flex:none;min-width:52px}.buttons span{padding:0 7px}}
"""
JS = """
const data = JSON.parse(document.getElementById("proof-data").textContent);
const sheet = document.getElementById("sheet");
const wipe = document.getElementById("wipe");
function move(value){
  wipe.value = String(Math.max(0, Math.min(100, Math.round(value))));
  document.getElementById("position").textContent = wipe.value + "%";
  sheet.style.setProperty("--split", wipe.value + "%");
}
function setPaper(){
  const size = document.querySelector('input[name="size"]:checked').value;
  const paper = data.papers[size];
  for (const edition of ["before","after"]){
    const image = document.getElementById(edition);
    [image.width, image.height] = paper.pixels;
    image.src = paper[edition].src;
  }
  document.getElementById("paper-name").textContent = size;
  document.getElementById("body-size").textContent = size === "A5" ? "118 × 180 mm" : "180 × 267 mm";
}
function setMode(){
  const mode = document.querySelector('input[name="mode"]:checked').value;
  sheet.dataset.mode = mode;
  wipe.disabled = mode !== "wipe";
  document.getElementById("before").alt = mode === "after" ? "" : "修正前の紙面";
  document.getElementById("after").alt = mode === "before" ? "" : "修正後の紙面";
}
function drag(event){
  const box = sheet.getBoundingClientRect();
  move((event.clientX - box.left) * 100 / box.width);
}
document.querySelectorAll('input[name="size"]').forEach(input => input.addEventListener("change", setPaper));
document.querySelectorAll('input[name="mode"]').forEach(input => input.addEventListener("change", setMode));
wipe.addEventListener("input", () => move(wipe.value));
sheet.addEventListener("pointerdown", event => {
  if (wipe.disabled || event.button !== 0 || !event.isPrimary) return;
  sheet.setPointerCapture(event.pointerId);
  drag(event);
});
sheet.addEventListener("pointermove", event => {
  if (sheet.hasPointerCapture(event.pointerId)) drag(event);
});
setPaper();
setMode();
"""


class ControlText(HTMLParser):
    """Collect rendered labels and assistive text for an exact portable UI subset."""

    def __init__(self):
        super().__init__()
        self.all = []

    def handle_data(self, data):
        self.all.append(data)

    def handle_starttag(self, tag, attrs):
        self.all.extend(value for key, value in attrs if key in {"alt", "aria-label"})


def portable_font():
    source = (ROOT / "comparison/font-data.js").read_text()
    data = json.loads(source.split(" = ", 1)[1].rstrip(";\n"))
    selected = next(
        face for face in data["faces"] if face["family"] == "Noto Sans CJK JP"
    )
    face = TTFont(BytesIO(base64.b64decode(selected["woff"])), recalcTimestamp=False)
    ui = ControlText()
    ui.feed(SURFACE)
    points = {
        ord(char) for text in ui.all for char in text if not char.isspace()
    } | set(range(32, 127))
    missing = points - face.getBestCmap().keys()
    if missing:
        raise ValueError(
            "Missing control glyphs: " + "".join(map(chr, sorted(missing)))
        )
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=points)
    subsetter.subset(face)
    subset_bytes = BytesIO()
    face.save(subset_bytes)
    license_text = (ROOT / "licenses/preview-fonts-OFL.txt").read_text()
    assert data["license"].strip() == license_text.strip()
    return base64.b64encode(subset_bytes.getvalue()).decode(), license_text


def rasterize(pdf_path):
    proof = {
        "pdfSHA256": sha256(pdf_path.read_bytes()).hexdigest(),
        "dpi": DPI,
        "papers": {},
    }
    with fitz.open(pdf_path) as doc, TemporaryDirectory() as folder:
        if len(doc) != len(PAGES):
            raise ValueError("Expected A5 after/before followed by A4 after/before")
        prefix = Path(folder) / "page"
        subprocess.run(
            ["pdftoppm", "-r", str(DPI), "-png", str(pdf_path), str(prefix)], check=True
        )
        for index, (size, edition) in enumerate(PAGES, start=1):
            page = doc[index - 1]
            expected = "修正後" if edition == "after" else "修正前"
            text = "".join(page.get_text().split())
            if (
                expected not in text
                or size not in text
                or "自然観察通信の編集工程" not in text
            ):
                raise ValueError(f"Unexpected proof heading on page {index}")
            if page.rotation or page.cropbox != page.mediabox:
                raise ValueError(
                    "Rotated or cropped pages cannot be registered to the same physical origin"
                )
            image = prefix.with_name(f"page-{index}.png")
            with Image.open(image) as raster:
                dimensions = list(raster.size)
            extent = list(page.rect)
            if size not in proof["papers"]:
                proof["papers"][size] = {"pixels": dimensions, "boxPt": extent}
            pair = proof["papers"][size]
            if pair["pixels"] != dimensions or pair["boxPt"] != extent:
                raise ValueError(
                    f"PDF dimensions changed between the two {size} editions"
                )
            pair[edition] = {
                "page": index,
                "src": "data:image/png;base64,"
                + base64.b64encode(image.read_bytes()).decode(),
            }
    return proof


def build(pdf_path, destination):
    proof = rasterize(pdf_path)
    font, license_text = portable_font()
    style = STYLE.replace("__FONT__", font)
    page = f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>図組　紙面を重ねる</title><style>{style}</style></head><body>
{SURFACE}
<script id="proof-data" type="application/json">{json.dumps(proof, separators=(",", ":"))}</script>
<script id="font-license" type="text/plain">{license_text}</script>
<script>{JS}</script></body></html>
"""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(page)
    print(
        f"{destination.name}: {len(page.encode()):,} bytes · 4 full pages at {DPI} dpi"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pdf", type=Path, default=EVIDENCE / "specimens/field-notes-proof.pdf"
    )
    parser.add_argument(
        "--output", type=Path, default=EVIDENCE / "field-notes-overlay.html"
    )
    args = parser.parse_args()
    build(args.pdf, args.output)
