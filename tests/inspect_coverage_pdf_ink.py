"""Compare every printed node, frame, link and endpoint with the shipped SVG at physical size."""

import argparse
import json
import sys
from collections import Counter
from io import BytesIO
from math import ceil, floor
from pathlib import Path

import fitz
from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL
from print_layout_specimens import PAPER
from review_print_geometry import digest

OUT = ROOT / "evidence/rc6"
DPR = 3
DPI = 96 * DPR
# 2 printer dots at 288 dpi = 0.1764 mm. This covers rasterizer phase and
# Chromium's fractional CSS pixel rounding without searching for the drawing.
TOLERANCE = 2
# Keep the ink's opaque core. A looser colour tolerance would also count the
# lighter antialiased fringe of body text as frame ink in the Shiokaze palette.
RGB_EPSILON = 5
MIN_MATCH = 0.94

# Give each original SVG mark a distinct colour, keeping all fills, path widths,
# transforms, marker orientation and painting order. The browser resolves actual
# occlusion. A shared marker definition is copied separately for every endpoint.
TAG_INK = """() => {
  const root = document.querySelector("svg");
  const marks = [];
  const original = new Map();
  for (const m of root.querySelectorAll("marker")) original.set(m.id, m.cloneNode(true));
  for (const el of root.querySelectorAll("*")) {
    for (const key of ["fill","stroke"]) {
      const old = el.getAttribute(key);
      if (old && old !== "none") el.setAttribute(key, "#fff");
    }
  }
  const scale = root.getScreenCTM();
  const paper = root.getBoundingClientRect();
  function register(kind,id,box,pad) {
    const n=marks.length;
    // 216 distinct opaque colours on a 6×6×6 lattice.
    if(n >= 216) throw Error("too many colour identities on one manuscript page");
    const rgb=[n%6,Math.floor(n/6)%6,Math.floor(n/36)%6].map(x=>22+37*x);
    const bounds=[box.x-pad,box.y-pad,box.x+box.width+pad,box.y+box.height+pad];
    marks.push({kind,id,rgb,centre:[
      scale.a*(box.x+box.width/2)+scale.e,
      scale.d*(box.y+box.height/2)+scale.f
    ],bounds:[
      scale.a*bounds[0]+scale.e,scale.d*bounds[1]+scale.f,
      scale.a*bounds[2]+scale.e,scale.d*bounds[3]+scale.f
    ]});
    return "rgb("+rgb.join(",")+")";
  }
  for (const el of root.querySelectorAll("[data-zg-rule]")) {
    const kind = el.dataset.zgRule;
    const parent = el.parentElement;
    const id = parent.dataset.node || parent.dataset.group || parent.dataset.edge;
    const color=register(kind,id,el.getBBox(),Number.parseFloat(el.getAttribute("stroke-width"))*2+3);
    el.setAttribute("stroke",color);
    if (kind !== "edge") continue;
    for (const side of ["start","end"]) {
      const address=el.getAttribute("marker-"+side);
      if(!address || address==="none") continue;
      const ref=original.get(address.slice(5,-1));
      const instance=ref.cloneNode(true), form=instance.firstElementChild;
      const pt=el.getPointAtLength(side==="start"?0:el.getTotalLength());
      const shape=form.localName==="circle"?"circle":form.getAttribute("d").endsWith("Z")?"arrow":"cross";
      const size=Math.max(instance.markerWidth.baseVal.value,instance.markerHeight.baseVal.value);
      const color=register("marker-"+shape,id+"/"+side,{x:pt.x,y:pt.y,width:0,height:0},2*size+3);
      for (const key of ["fill","stroke"]) {
        const value=form.getAttribute(key)||"none";
        if(value!=="none" && value!=="rgb(255, 255, 255)" && value!=="#ffffff") form.setAttribute(key,color);
      }
      instance.id="ink-proof-"+marks.length;
      root.querySelector("defs").append(instance);
      el.setAttribute("marker-"+side,"url(#"+instance.id+")");
    }
  }
  return {marks,bounds:[paper.left,paper.top,paper.right,paper.bottom]};
}"""


class InkMismatch(ValueError):
    pass


def colour_mask(image, rgb, tolerance):
    channels = []
    for channel, target in zip(image.split(), rgb, strict=True):
        lut = [255 if abs(level - target) <= tolerance else 0 for level in range(256)]
        channels.append(channel.point(lut))
    return ImageChops.darker(ImageChops.darker(*channels[:2]), channels[2])


def count(mask):
    return mask.histogram()[255]


def expanded(mask):
    return mask.filter(ImageFilter.MaxFilter(TOLERANCE * 2 + 1))


def pixels(css, margin=0):
    return (
        floor(css[0] * DPR) - margin,
        floor(css[1] * DPR) - margin,
        ceil(css[2] * DPR) + margin,
        ceil(css[3] * DPR) + margin,
    )


def pdf_bitmap(page):
    pix = page.get_pixmap(
        matrix=fitz.Matrix(DPI / 72, DPI / 72), colorspace=fitz.csRGB, alpha=False
    )
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def reference_image(page, svg, size):
    width, height = PAPER[size]
    # The page dimensions and locator originate in the paper contract. Do not
    # register the PDF to its reference by searching for a best offset or scale.
    page.set_content(f"""<style>html,body{{margin:0;background:white}}
      body{{position:relative;width:{width}mm;height:{height}mm}}
      div{{position:absolute;left:15mm;right:15mm;top:15mm;display:flex;justify-content:center}}
      svg{{display:block;flex:none}}</style><div>{svg}</div>""")
    page.evaluate("document.fonts.ready")
    metadata = page.evaluate(TAG_INK)
    tagged = Image.open(BytesIO(page.locator("body").screenshot())).convert("RGB")
    return tagged, metadata


def source_mask(tagged, mark):
    bounds = pixels(mark["bounds"])
    # Only fully covered reference colours represent the definite interior of this
    # mark. Anti-aliased fringes would otherwise pick up neighbouring identities.
    mask = colour_mask(tagged.crop(bounds), mark["rgb"], 0)
    if not count(mask):
        raise InkMismatch(f"SVGの可視インクがない {mark['kind']}/{mark['id']}")
    return mask, bounds


def colour_hex(value):
    return tuple(bytes.fromhex(value.removeprefix("#")))


def evaluate_marks(tagged, metadata, pdf_image):
    bounds = pixels(metadata["bounds"], margin=2)
    pdf_crop = pdf_image.crop(bounds)
    palettes = {
        "rule": EXTERNAL["colors"]["rule"],
        "marker": EXTERNAL["colors"]["accent"],
    }
    physical = {
        r: colour_mask(pdf_crop, colour_hex(color), RGB_EPSILON)
        for r, color in palettes.items()
    }
    grown = {r: expanded(mask) for r, mask in physical.items()}
    union = {r: Image.new("L", pdf_crop.size) for r in palettes}
    checks = []
    for mark in metadata["marks"]:
        ref, where = source_mask(tagged, mark)
        box = (
            where[0] - bounds[0],
            where[1] - bounds[1],
            where[2] - bounds[0],
            where[3] - bounds[1],
        )
        role = "marker" if mark["kind"].startswith("marker-") else "rule"
        match = count(ImageChops.darker(ref, grown[role].crop(box))) / count(ref)
        # Collect every independently rendered role to detect surplus or grossly
        # widened PDF ink too. Padding can place a role box just outside the SVG.
        union[role].paste(255, box, ref)
        if match < MIN_MATCH:
            raise InkMismatch(
                f"{mark['kind']}/{mark['id']}: {match:.3f} of {count(ref)} expected ink pixels"
            )
        checks.append(
            {
                "kind": mark["kind"],
                "id": mark["id"],
                "expectedPixels": count(ref),
                "match": round(match, 5),
            }
        )
    precision = {}
    for role, actual in physical.items():
        total = count(actual)
        if not total:
            if count(union[role]):
                raise InkMismatch(f"PDF上のインクがない {role}")
            continue
        fraction = count(ImageChops.darker(actual, expanded(union[role]))) / total
        if fraction < MIN_MATCH:
            raise InkMismatch(f"PDF上の余分なインク {role}: {fraction:.3f}")
        precision[role] = round(fraction, 5)
    return checks, precision


def check_font_sizes(page, case):
    spans = [
        span
        for b in page.get_text("dict")["blocks"]
        for line in b.get("lines", [])
        for span in line["spans"]
    ]
    result = {}
    for node in case["nodes"]:
        size = case.get("fontSizes", {}).get(node["id"])
        if size is None:
            continue
        found = [s["size"] for s in spans if s["text"] == node["label"]]
        if not any(abs(f - size * 72 / 96) <= 0.03 for f in found):
            raise InkMismatch(
                f"{node['id']}: PDFの文字サイズ {found}, 想定 {size * 72 / 96} pt"
            )
        result[node["id"]] = round(min(found, key=lambda n: abs(n - size * 0.75)), 4)
    return result


def authored_widths(page, case, metadata):
    expected = case.get("rules", {})
    if not expected:
        return {}
    drawings = [
        d
        for d in page.get_drawings()
        if d.get("color")
        and tuple(round(c * 255) for c in d["color"])
        == colour_hex(EXTERNAL["colors"]["rule"])
    ]
    result = {}
    for mark in metadata["marks"]:
        name = mark["id"]
        if mark["kind"] not in ("node", "group") or name not in expected:
            continue
        x, y = (value * 72 / 96 for value in mark["centre"])
        nearby = [
            d["width"]
            for d in drawings
            if abs((d["rect"].x0 + d["rect"].x1) / 2 - x) < 0.6
            and abs((d["rect"].y0 + d["rect"].y1) / 2 - y) < 0.6
        ]
        target = expected[name] * 72 / 96
        if not nearby or min(abs(w - target) for w in nearby) > 0.03:
            raise InkMismatch(f"{name}: PDF上の著者指定罫幅 {nearby}, 想定 {target} pt")
        result[name] = round(min(nearby, key=lambda n: abs(n - target)), 4)
    if set(result) != set(expected):
        raise InkMismatch("著者指定の罫が見つからない")
    return result


def remove_vectors(book, page_no, rect=None):
    # Work on a one-page copy. PyMuPDF keeps searchable text and all images.
    # Option 2 removes graphics touched by the redaction, option 1 preserves text.
    with fitz.open() as damaged:
        damaged.insert_pdf(book, from_page=page_no, to_page=page_no)
        page = damaged[0]
        before = page.get_text()
        page.add_redact_annot(rect or page.rect, fill=False, cross_out=False)
        graphics = (
            fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED
            if rect is None
            else fitz.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED
        )
        page.apply_redactions(images=0, graphics=graphics, text=1)
        assert before == page.get_text(), "負例では文字を保持する"
        return pdf_bitmap(page)


def check(out):
    records = json.loads((out / "book.json").read_text())
    cases = {
        c["id"]: c
        for c in json.loads((ROOT / "fixtures/coverage/manifest.json").read_text())[
            "cases"
        ]
    }
    pdf = out / "specimen-book.pdf"
    core = digest(ROOT / "dist/zugumi.js")
    if records["pdfSHA256"] != digest(pdf) or (core != records["coreSHA256"]):
        raise ValueError("現在のPDF・配布JSと見本帳目録のSHAが異なります")
    expected_pages = {
        cid
        for cid, c in cases.items()
        if any(
            not c.get("expectDiagnosticByPaper", {}).get(
                size, c.get("expectDiagnostic")
            )
            for size in ("A4", "A5")
        )
    }
    printed = [r["id"] for r in records["pages"] if not r["diagnostic"]]
    if len(printed) != len(expected_pages) or set(printed) != expected_pages:
        raise InkMismatch("原稿の期待状態と見本帳の検査ページが一致しない")
    rows = []
    counts = Counter()
    negative = {}
    with (
        browser_session(
            engine="chromium",
            strict=True,
            dpr=DPR,
            viewport={"width": 1200, "height": 1250},
        ) as (ctx, env, net),
        clean_consumer(ctx) as host,
        fitz.open(pdf) as book,
    ):
        paper = ctx.new_page()
        for record in records["pages"]:
            if record["diagnostic"]:
                continue
            cid = record["id"]
            case = cases[cid]
            src = (ROOT / "fixtures/coverage" / (cid + ".mmd")).read_text()
            result = render(host, src, "print", EXTERNAL, record["size"], mode="proof")
            if not result["ok"]:
                raise InkMismatch(f"{cid}: {result['diagnostics']}")
            tagged, metadata = reference_image(paper, result["svg"], record["size"])
            pos = record["page"] - 1
            try:
                marks, precision = evaluate_marks(
                    tagged, metadata, pdf_bitmap(book[pos])
                )
            except InkMismatch as ex:
                raise InkMismatch(f"{cid}: {ex}") from ex
            actual_counts = Counter(m["kind"] for m in marks)
            expected_counts = Counter(
                node=len(case["nodes"]),
                group=len(case["groups"]),
                edge=len(case["edges"]),
            )
            for edge in case["edges"]:
                for key in ("arrowStart", "arrowEnd"):
                    arrow = edge[key]
                    if arrow != "none":
                        expected_counts[
                            {
                                "arrow_point": "marker-arrow",
                                "arrow_circle": "marker-circle",
                                "arrow_cross": "marker-cross",
                            }[arrow]
                        ] += 1
            if actual_counts != expected_counts:
                raise InkMismatch(f"{cid}: 印刷物の検査件数が原文と異なる")
            counts.update(actual_counts)
            rows.append(
                {
                    "case": cid,
                    "page": pos + 1,
                    "paper": record["size"],
                    "marks": marks,
                    "pdfInkPrecision": precision,
                    "authoredFontPt": check_font_sizes(book[pos], case),
                    "authoredRulePt": authored_widths(book[pos], case, metadata),
                }
            )
            if cid == "mark-ends":
                try:
                    evaluate_marks(tagged, metadata, remove_vectors(book, pos))
                except InkMismatch as ex:
                    negative = {
                        "case": cid,
                        "searchableTextPreserved": True,
                        "rejected": True,
                        "reason": str(ex),
                    }
                else:
                    raise AssertionError("全ベクター除去を検知できませんでした")
                # Erase only the entire path for one cross. All other
                # marks, node frames and selectable text remain on the page.
                target = next(
                    m
                    for m in metadata["marks"]
                    if m["kind"] == "marker-cross" and m["id"].endswith("/end")
                )
                ref, bounds = source_mask(tagged, target)
                x, y, r, b = ref.getbbox()
                to_pt = 72 / DPI
                # Redaction uses the complete PDF path's bounds, including
                # stroke joins. Only fully contained vector paths are removed.
                pad = ceil(4 / to_pt)
                rect = fitz.Rect(
                    (x + bounds[0] - pad) * to_pt,
                    (y + bounds[1] - pad) * to_pt,
                    (r + bounds[0] + pad) * to_pt,
                    (b + bounds[1] + pad) * to_pt,
                )
                damaged = remove_vectors(book, pos, rect)
                intact = metadata | {
                    "marks": [m for m in metadata["marks"] if m is not target]
                }
                remaining, _ = evaluate_marks(tagged, intact, damaged)
                try:
                    evaluate_marks(tagged, metadata, damaged)
                except InkMismatch as ex:
                    if f"marker-cross/{target['id']}:" not in str(ex):
                        raise
                    negative["singleEndpoint"] = {
                        "id": target["id"],
                        "kind": target["kind"],
                        "remainingMarksVerified": len(remaining),
                        "rejected": True,
                        "reason": str(ex),
                    }
                else:
                    raise AssertionError("単一の×印の消失を検知できませんでした")
        assert not net and negative.get("rejected")
    report = {
        "coreSHA256": core,
        "pdfSHA256": digest(pdf),
        "manifestSHA256": digest(ROOT / "fixtures/coverage/manifest.json"),
        "browser": env["chromium"],
        "rasterDpi": DPI,
        "positionToleranceDots": TOLERANCE,
        "minimumMatchedFraction": MIN_MATCH,
        "method": "公開SVGの各罫と各端点を個別に色分けした原寸画像を参照し、PDFを独立にラスター化して、対応する罫色・記号色の印刷画素の位置と余分なインクを照合。",
        "drawingPages": len(rows),
        "markCounts": dict(counts),
        "externalRequests": net,
        "negativeControl": negative,
        "pages": rows,
    }
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output-dir", type=Path, default=OUT)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    report = check(args.output_dir)
    write_json(args.output or args.output_dir / "pdf-drawing-ink.json", report)
    print(report["drawingPages"], report["markCounts"], report["negativeControl"])
