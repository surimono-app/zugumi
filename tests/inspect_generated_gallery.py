"""Open the generated gallery as a single isolated file and verify every selectable proof and download."""

import argparse
import base64
import hashlib
import json
import re
import sys
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import PIN, ROOT, browser_session, write_json
from generate_route_manuscripts import cases, write_sources
from inspect_portable_preview import without_japanese_fonts

OUT = ROOT / "evidence/rc6"


def sha(value):
    return hashlib.sha256(
        value if isinstance(value, bytes) else value.encode()
    ).hexdigest()


def verify_original_mmd_files(records):
    with TemporaryDirectory(prefix="zugumi-original-mmd-") as tmp:
        folder = Path(tmp)
        assert write_sources(folder) == len(records)
        originals = json.loads((folder / "manifest.json").read_text())["documents"]
        assert {r["case"] for r in originals} == set(records)
        for original in originals:
            expected = records[original["case"]]["sourceSHA256"]
            assert (
                original["sha256"]
                == expected
                == sha((folder / original["path"]).read_bytes())
            )


def verify_embedded_fonts(content, receipt, all_cases):
    expected_points = {
        ord(c) for case in all_cases for c in case.source if ord(c) >= 32
    }
    fonts = re.findall(
        r'@font-face\{font-family:"([^"]+)";src:url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)',
        content,
    )
    assert {f for f, _ in fonts} == set(receipt["embeddedFontSHA256"]) == set(
        PIN["fonts"]
    ) and len(fonts) == 2
    for family, encoded in fonts:
        binary = base64.b64decode(encoded, validate=True)
        assert sha(binary) == receipt["embeddedFontSHA256"][family]
        with TTFont(BytesIO(binary)) as font:
            assert expected_points <= font.getBestCmap().keys()


def check_static(html, receipt, out):
    content = html.read_text()
    assert (
        receipt["htmlSHA256"] == sha(html.read_bytes())
        and receipt["htmlBytes"] == html.stat().st_size
    )
    assert receipt["coreSHA256"] == sha((ROOT / "dist/zugumi.js").read_bytes())
    matches = re.findall(
        r'<script id="catalogue" type="application/json">(.*?)</script>',
        content,
        re.DOTALL,
    )
    assert len(matches) == 1
    data = json.loads(matches[0])
    all_cases = list(cases())
    evidence = out if (out / "generated-chromium.json").is_file() else OUT
    oracle = json.loads((evidence / "generated-chromium.json").read_text())
    other = json.loads((evidence / "generated-webkit.json").read_text())
    assert (
        receipt["sourceConfigurationSHA256"]
        == oracle["sourceConfigurationSHA256"]
        == other["sourceConfigurationSHA256"]
    )
    assert (
        oracle["versions"]["rc6"]["bundleSHA256"]
        == other["versions"]["rc6"]["bundleSHA256"]
        == receipt["coreSHA256"]
    )
    assert len(data["rows"]) == len(all_cases) == 480
    records = {r["id"]: r for r in receipt["rows"]}
    proofs = [{r["case"]: r for r in engine["rows"]} for engine in (oracle, other)]
    assert len(records) == len(proofs[0]) == len(proofs[1]) == 480
    assert len({item["sourceSHA256"] for item in records.values()}) == 480
    for stored, source in zip(data["rows"], all_cases, strict=True):
        cid = source.key
        r = records[cid]
        assert stored["id"] == cid and stored["source"] == source.source
        assert stored["sourceSHA256"] == sha(source.source) == r["sourceSHA256"]
        for expected in proofs:
            row = expected[cid]
            assert (
                row["sourceSHA256"] == r["sourceSHA256"]
                and row["rc6"]["fits"] == r["fits"]
            )
            assert (row["theme"], row["paper"]) == (r["theme"], r["paper"])
        assert [(a["paper"], a["mode"]) for a in stored["assets"]] == (
            [(source.paper, "proof")]
            if r["fits"]
            else [("A5", "view"), ("A4", "proof")]
        )
        for asset, expected in zip(stored["assets"], r["assets"], strict=True):
            assert asset["sha256"] == sha(asset["svg"]) == expected["sha256"]
            root = ET.fromstring(asset["svg"])
            assert {
                e.get("data-node") for e in root.iter() if "data-node" in e.attrib
            } == set(source.labels)
            assert sum("data-edge" in e.attrib for e in root.iter()) == len(
                source.edges
            )
            for element in root.iter():
                assert element.tag.split("}")[-1] not in (
                    "script",
                    "image",
                    "foreignObject",
                )
                for k, value in element.attrib.items():
                    if k.split("}")[-1] == "href":
                        assert value.startswith("#")
            if not r["fits"] and asset["mode"] == "proof":
                assert asset["sha256"] == sha(
                    (evidence / "a4-proofs" / (cid + ".svg")).read_bytes()
                )
    verify_original_mmd_files(records)
    verify_embedded_fonts(content, receipt, all_cases)
    assert 483 == receipt["artworks"] == sum(len(r["assets"]) for r in data["rows"])
    return records


BLOB_OBSERVER = r"""
const saved = new Map();
const create = URL.createObjectURL.bind(URL),
  discard = URL.revokeObjectURL.bind(URL);
URL.createObjectURL = (b) => {
  const u = create(b);
  saved.set(u, b);
  return u;
};
URL.revokeObjectURL = (u) => {
  saved.delete(u);
  discard(u);
};
globalThis.galleryDownloads = saved;
"""

EXERCISE = r"""
async () => {
  const catalog = JSON.parse(document.getElementById("catalogue").textContent);
  const $ = (id) => document.getElementById(id);
  const signal = (id, val, ev) => {
    const el = $(id);
    el.value = val;
    el.dispatchEvent(new Event(ev, { bubbles: true }));
  };
  const selected = () =>
    document.querySelector("#list [aria-current=true]")?.dataset.case;
  const expect = (ok, reason) => {
    if (!ok) throw Error(reason);
  };
  const count = () => Number($("count").textContent.split("/")[0].trim());
  const check = (id, val, ev, n) => {
    signal(id, val, ev);
    expect(
      count() === n,
      id + "=" + val + " expected " + n + ", got " + count(),
    );
  };
  let maximumList = 0,
    views = 0,
    blobs = 0,
    textBlocks = 0;
  expect(count() === 480, "initial count");
  $("next").click();
  expect(selected() === catalog.rows[10].id, "next 10");
  $("previous").click();
  expect(selected() === catalog.rows[0].id, "previous 10");
  for (const id of Object.keys(catalog.motifs))
    check("motif", id, "change", 48);
  check("motif", "", "change", 480);
  for (const direction of Object.keys(catalog.directions))
    check("direction", direction, "change", 120);
  check("direction", "", "change", 480);
  check("fit", "yes", "change", 477);
  check("fit", "no", "change", 3);
  check("motif", "nested-exit", "change", 2);
  check("direction", "LR", "change", 1);
  expect(selected() === "nested-exit-LR-05", "combined filters");
  check("direction", "", "change", 2);
  check("motif", "", "change", 3);
  check("fit", "", "change", 480);
  check("query", "海辺を取材", "input", 48);
  check("query", "対象がない原稿ｚｘｃ", "input", 0);
  expect(
    $("none").checkVisibility() &&
      $("detail").hidden &&
      !$("art").querySelector("svg"),
    "empty state",
  );
  check("query", "", "input", 480);
  for (const r of catalog.rows) {
    signal("query", r.id, "input");
    expect(
      count() === 1 &&
        selected() === r.id &&
        $("identifier").textContent === r.id,
      r.id + ": selected recipe",
    );
    expect($("source").textContent === r.source, r.id + ": source");
    const blob = galleryDownloads.get($("save").href);
    expect(
      blob &&
        (await blob.text()) === r.source &&
        $("save").download === r.id + ".mmd",
      r.id + ": download bytes",
    );
    expect(galleryDownloads.size === 1, "obsolete data URLs retained");
    blobs++;
    expect($("viewLabel").hidden === r.fits, r.id + ": alternative visibility");
    expect(
      $("view").options.length === r.assets.length,
      r.id + ": number of assets",
    );
    for (let i = 0; i < r.assets.length; i++) {
      signal("view", String(i), "change");
      const asset = r.assets[i];
      const els = $("art").querySelectorAll("svg");
      const expected = new DOMParser().parseFromString(
        asset.svg,
        "image/svg+xml",
      ).documentElement;
      expect(
        els.length === 1 &&
          document.querySelectorAll("svg").length === 1 &&
          els[0].isEqualNode(expected),
        r.id + ": visible proof differs from verified SVG",
      );
      for (const text of els[0].querySelectorAll("text[data-zg-role]")) {
        if (!text.textContent.trim()) continue;
        const box = text.getBBox(),
          family = getComputedStyle(text).fontFamily;
        expect(
          box.width > 0 &&
            box.height > 0 &&
            /Noto (Sans|Serif) CJK JP/.test(family),
          r.id + ": unreadable label",
        );
        textBlocks++;
      }
      expect(
        $("measure").textContent.includes(asset.widthMm.toFixed(1)) &&
          $("measure").textContent.includes(asset.heightMm.toFixed(1)),
        r.id + ": dimensions",
      );
      views++;
    }
    maximumList = Math.max(maximumList, $("list").childElementCount);
  }
  check("query", "", "input", 480);
  maximumList = Math.max(maximumList, $("list").childElementCount);
  expect(maximumList === 10 && views === 483, "lazy preview count");
  return {
    documents: catalog.rows.length,
    renderedViews: views,
    downloadPayloads: blobs,
    visibleTextBlocks: textBlocks,
    maximumListItems: maximumList,
  };
}
"""


def inspect(browser, out, screenshot=None):
    html = out / "generated-gallery.html"
    result = out / "generated-gallery.json"
    receipt = json.loads(result.read_text())
    records = check_static(html, receipt, out)
    with TemporaryDirectory(prefix="zugumi-gallery-") as temporary:
        temp = Path(temporary)
        isolated = temp / "single"
        isolated.mkdir()
        portable = isolated / html.name
        copyfile(html, portable)
        font_dir = temp / "fonts"
        font_dir.mkdir()
        with (
            without_japanese_fonts(font_dir),
            browser_session(
                engine=browser, viewport={"width": 1320, "height": 920}
            ) as (context, env, net),
        ):
            assert env[browser] == PIN[browser]
            context.add_init_script(BLOB_OBSERVER)
            page = context.new_page()
            errors = []
            files = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on(
                "request",
                lambda req: (
                    files.append(req.url) if req.url.startswith("file:") else None
                ),
            )
            page.goto(portable.as_uri(), wait_until="load")
            page.evaluate("document.fonts.ready")
            assert set(
                page.evaluate(
                    "() => [...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family.replaceAll('\"',''))"
                )
            ) == set(PIN["fonts"])
            assert (
                page.locator(".license pre").text_content()
                == (ROOT / "licenses/preview-fonts-OFL.txt").read_text()
            )
            statistics = page.evaluate(EXERCISE)
            actual_downloads = []
            for cid in ["returns-TB-00", *receipt["a5OverflowA4Fits"]]:
                page.locator("#query").fill(cid)
                with page.expect_download() as dl:
                    page.locator("#save").click()
                entry = dl.value
                assert entry.suggested_filename == cid + ".mmd"
                saved = temp / entry.suggested_filename
                entry.save_as(saved)
                assert sha(saved.read_bytes()) == records[cid]["sourceSHA256"]
                actual_downloads.append(cid)
            page.locator("#query").fill("")
            page.locator("#fit").select_option("no")
            page.locator("button[data-case='nested-exit-LR-05']").click()
            page.locator("#view").select_option("1")
            page.locator("details.source summary").click()
            assert page.locator("#source").is_visible()
            if screenshot:
                page.screenshot(path=screenshot)
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator("#zoom").check()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            page.locator("#zoom").uncheck()
            assert page.evaluate("location.hash") == "#nested-exit-LR-05"
            page.reload()
            assert page.locator("#identifier").text_content() == "nested-exit-LR-05"
            assert (
                not errors
                and not net
                and {url.split("#")[0] for url in files} == {portable.as_uri()}
            ), (
                errors,
                net,
                files,
            )
            assert [p.name for p in isolated.iterdir()] == [html.name]
        stats = statistics | {
            "browser": env[browser],
            "withoutJapaneseSystemFonts": True,
            "embeddedFacesLoaded": 2,
            "mobileWidth": 390,
            "savedFiles": actual_downloads,
            "standaloneFiles": 1,
            "externalRequests": 0,
            "pageErrors": errors,
            "htmlSHA256": receipt["htmlSHA256"],
        }
    # Run browser inspections sequentially. Never attach results to regenerated content.
    current = json.loads(result.read_text())
    assert current["htmlSHA256"] == receipt["htmlSHA256"] == sha(html.read_bytes())
    current["verifiedOriginalMmdFiles"] = len(records)
    current.setdefault("browsers", {})[browser] = stats
    fresh = result.with_suffix(".tmp")
    write_json(fresh, current)
    fresh.replace(result)
    return stats


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    cli.add_argument("--output-dir", type=Path, default=OUT)
    cli.add_argument("--screenshot", type=Path)
    args = cli.parse_args()
    print(inspect(args.browser, args.output_dir, args.screenshot))
