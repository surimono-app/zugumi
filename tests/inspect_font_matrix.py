"""Check every packaged comparison selection with and without system Japanese fonts."""

import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager, nullcontext
from itertools import product
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from browser_env import (
    ROOT,
    browser_session,
    bundle_hashes,
    comparison_hashes,
    write_json,
)
from comparison_walkthrough import SELECT
from corpus import CASES
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from inspect_portable_preview import without_japanese_fonts

TOTAL_SELECTIONS = 480
MENU_IDS = ("manuscript", "engine", "theme", "mode")

# Preserve the browser-generated object URL and observe its actual backing
# file. Revocation releases it, exactly as it does in the comparison page.
TRACK_FILES = """(() => {
  const files = new Map();
  const create = URL.createObjectURL.bind(URL), revoke = URL.revokeObjectURL.bind(URL);
  URL.createObjectURL = blob => {
    const url = create(blob);
    if (blob.type.startsWith('image/svg+xml')) files.set(url,blob);
    return url;
  };
  URL.revokeObjectURL = url => { files.delete(url); revoke(url); };
  window.comparisonSaveFiles = files;
})()"""

# Read both the actual mounted text and the file behind the active save link.
# The diagram's original SVG contains style/metadata outside the text elements.
SNAPSHOT = r"""async () => {
  const read = svg => [...svg.querySelectorAll('text')].map(t => t.textContent.replace(/\s+/gu, '')).filter(Boolean);
  const columns = [...document.querySelectorAll('section.column')];
  const sheets = [];
  for (const col of columns) {
    const svg = col.querySelector('.drawing svg'), link = col.querySelector('a.save');
    const downloadable = !link.hidden && link.hasAttribute('href') && link.href.startsWith('blob:');
    const row = {size:col.dataset.size, accepted:!!svg, canSave:downloadable,
      refusal:col.querySelector('.failure')?.textContent ?? null,
      proofHelp:col.querySelector('.proof-help').hidden ? null : col.querySelector('.proof-reason').textContent,
      diagnostics:[...col.querySelectorAll('.diagnostics li')].map(el => el.textContent)};
    if (svg) {
      row.labels = read(svg);
      row.emptyBoxes = [...svg.querySelectorAll('text')].filter(t => {
        if (!t.textContent.trim()) return false;
        const b = t.getBBox();
        return !b.width || !b.height;
      }).map(t => t.textContent);
      row.counts = ['[data-zg-role="node"]','[data-zg-rule="edge"]','[data-zg-role="group"]']
        .map(selector => svg.querySelectorAll(selector).length);
    }
    if (downloadable) {
      row.filename = link.download;
      const file = window.comparisonSaveFiles.get(link.href);
      if (file) {
        const root = new DOMParser().parseFromString(await file.text(), 'image/svg+xml').documentElement;
        row.fileMatches = root.localName === 'svg' && JSON.stringify(read(root)) === JSON.stringify(row.labels);
      }
    }
    sheets.push(row);
  }
  return sheets;
}"""


def expected_labels(manuscripts):
    """Extract labels from the packaged manuscript corpus, independently of SVG."""
    result = {}
    for entry in manuscripts:
        labels = set(CASES[entry["id"]][3])
        for found in re.finditer(
            r"\[([^\[\]\n]+)\]|\(([^()\n]+)\)|\{([^{}\n]+)\}|\|([^|\n]+)\|",
            entry["source"],
        ):
            label = next(group for group in found.groups() if group)
            labels.add(re.sub(r"<br\s*/?>|\s+", "", label))
        result[entry["id"]] = sorted(labels)
    return result


def glyph_shape(glyphs, name):
    glyph = glyphs[name]
    pen = DecomposingRecordingPen(glyphs)
    glyph.draw(pen)
    return (glyph.width, glyph.lsb, pen.value)


def fonts_in_file():
    """Compare all bundled shapes and horizontal metrics with the pinned source faces."""
    data = (ROOT / "comparison/font-data.js").read_text()
    data = json.loads(data.split(" = ", 1)[1].strip().removesuffix(";"))
    coverage = {}
    comparisons = {}
    for face in data["faces"]:
        name = face["family"]
        original = Path(
            subprocess.check_output(["fc-match", "-f", "%{file}", name], text=True)
        )
        binary = base64.b64decode(face["woff"])
        assert hashlib.sha256(original.read_bytes()).hexdigest() == face["sourceSHA256"]
        assert hashlib.sha256(binary).hexdigest() == face["sha256"]
        with (
            TTFont(original, fontNumber=0) as source,
            TTFont(io.BytesIO(binary)) as subset,
        ):
            chars = {
                char
                for char, glyph in subset.getBestCmap().items()
                if subset.getGlyphID(glyph) != 0
            }
            assert chars == set(data["codepoints"])
            coverage[name] = chars
            original_glyphs, subset_glyphs = source.getGlyphSet(), subset.getGlyphSet()
            original_map, subset_map = source.getBestCmap(), subset.getBestCmap()
            differences = [
                f"U+{char:04X}"
                for char in sorted(chars)
                if glyph_shape(original_glyphs, original_map[char])
                != glyph_shape(subset_glyphs, subset_map[char])
            ]
        comparisons[name] = {
            "checkedCodepoints": len(chars),
            "digits": sum(0x30 <= c <= 0x39 for c in chars),
            "latinLetters": sum(0x41 <= c <= 0x5A or 0x61 <= c <= 0x7A for c in chars),
            "kana": sum(0x3040 <= c <= 0x30FF for c in chars),
            "cjkIdeographs": sum(0x3400 <= c <= 0x9FFF for c in chars),
            "outlineOrAdvanceDifferences": differences,
            "sourceSHA256": face["sourceSHA256"],
            "subsetSHA256": face["sha256"],
        }
    return coverage, comparisons


def inspect_one(
    browser, no_fonts, folder, offset, limit, coverage, downloaded_manuscripts
):
    issues = []
    records = {}
    tally = Counter()
    with (
        without_japanese_fonts(folder) if no_fonts else nullcontext(),
        browser_session(strict=not no_fonts, engine=browser) as (ctx, meta, network),
    ):
        inventory = subprocess.check_output(
            ["fc-list", ":lang=ja", "-f", "%{file}:%{index}\\n"], text=True
        ).splitlines()
        if bool(inventory) == no_fonts:
            raise AssertionError(
                f"Unexpected Fontconfig Japanese inventory: {inventory}"
            )
        page = ctx.new_page()
        page.add_init_script(TRACK_FILES)
        page.on("pageerror", lambda error: issues.append({"pageError": str(error)}))
        ctx.set_default_timeout(90000)
        ctx.set_default_navigation_timeout(90000)
        page.goto((ROOT / "comparison/index.html").as_uri())

        def wait_ready():
            # Release the element handle just as the continuous-use test does.
            ready = page.wait_for_selector(
                '#papers[aria-busy="false"]', strict=True, state="attached"
            )
            ready.dispose()

        wait_ready()
        ready_fonts = page.evaluate(
            """async () => {
                const bundled = await ZugumiPreviewFonts.ready;
                return {availableFromBundle: bundled ?? [], registered:
                  [...document.fonts].map(f => ({family:f.family,status:f.status}))};
            }"""
        )
        if no_fonts:
            registered = {
                f["family"]
                for f in ready_fonts["registered"]
                if f["status"] == "loaded"
            }
            assert set(coverage).issubset(registered), ready_fonts
        expected = expected_labels(page.evaluate("ZugumiCatalog.manuscripts"))
        menus = page.evaluate(
            "ids => ids.map(id => [...document.getElementById(id).options].map(o=>o.value))",
            list(MENU_IDS),
        )
        assert [len(v) for v in menus] == [10, 3, 8, 2]
        choices = list(product(*menus))[offset : offset + limit]
        for i, choice in enumerate(choices):
            if i % 36 == 0:
                print(
                    browser,
                    "fontless" if no_fonts else "installed",
                    offset + i,
                    flush=True,
                )
            page.evaluate(SELECT, dict(zip(MENU_IDS, choice)))
            wait_ready()
            sheets = page.evaluate(SNAPSHOT)
            assert [s["size"] for s in sheets] == ["A4", "A5"]
            for sheet in sheets:
                size = sheet.pop("size")
                key = "/".join((*choice, size))
                labels = sheet.pop("labels", [])
                if not sheet["accepted"] and choice[-1] == "proof":
                    if sheet["proofHelp"] != sheet["refusal"]:
                        issues.append(
                            {
                                "case": key,
                                "proofHelpDiffersFromRefusal": sheet["proofHelp"],
                            }
                        )
                    physical = [
                        d
                        for d in sheet["diagnostics"]
                        if d.partition(" — ")[0] in ("paper.widthPt", "paper.heightPt")
                    ]
                    if physical:
                        tally["paperRefusals"] += 1
                        if physical[0] != sheet["diagnostics"][0]:
                            tally["paperRefusalsAfterEarlierDiagnostics"] += 1
                        reason = physical[0].partition(" — ")[2]
                        if sheet["refusal"] == reason and sheet["proofHelp"] == reason:
                            tally["paperRefusalsWithPhysicalReasonInBothPlaces"] += 1
                        else:
                            issues.append(
                                {
                                    "case": key,
                                    "physicalReasonExpected": reason,
                                    "actualRefusal": sheet["refusal"],
                                    "proofHelp": sheet["proofHelp"],
                                }
                            )
                if sheet["canSave"] and (
                    browser == "webkit" or choice[0] not in downloaded_manuscripts
                ):
                    try:
                        with page.expect_download(timeout=90000) as pending:
                            link = page.locator(f'[data-size="{size}"] a.save')
                            if browser == "webkit":
                                link.evaluate("el=>el.click()")
                            else:
                                link.click()
                    except Exception as error:
                        raise RuntimeError(f"Download failed at {key}") from error
                    download = pending.value
                    doc = ET.parse(download.path()).getroot()
                    namespace = "{http://www.w3.org/2000/svg}"
                    saved = [
                        "".join("".join(el.itertext()).split())
                        for el in doc.iter(namespace + "text")
                    ]
                    downloaded_manuscripts.add(choice[0])
                    native_matches = (
                        download.suggested_filename == sheet["filename"]
                        and doc.tag == namespace + "svg"
                        and [label for label in saved if label] == labels
                    )
                    tally["nativeDownloads"] += int(native_matches)
                    if not native_matches:
                        issues.append({"case": key, "nativeDownloadMismatch": True})
                    download.delete()
                if sheet["accepted"]:
                    missing = [
                        label
                        for label in expected[choice[0]]
                        if label not in "".join(labels)
                    ]
                    empties = sheet.pop("emptyBoxes")
                    counts = sheet.pop("counts")
                    checked_chars = {
                        ord(ch) for text in labels for ch in text if not ch.isspace()
                    }
                    # Both fonts must have non-.notdef mappings for every actual visible character.
                    uncovered = {
                        name: sorted(f"U+{c:04X}" for c in checked_chars - mapped)
                        for name, mapped in coverage.items()
                        if checked_chars - mapped
                    }
                    if (
                        missing
                        or empties
                        or uncovered
                        or counts != list(CASES[choice[0]][:3])
                    ):
                        issues.append(
                            {
                                "case": key,
                                "missingLabels": missing,
                                "zeroSizeText": empties,
                                "missingFontGlyphs": uncovered,
                                "structure": counts,
                            }
                        )
                    if not sheet.get("fileMatches") or not sheet.get(
                        "filename", ""
                    ).endswith(".svg"):
                        issues.append(
                            {"case": key, "downloadMismatch": sheet.get("fileMatches")}
                        )
                    sheet["textRuns"] = len(labels)
                    sheet["textSHA256"] = hashlib.sha256(
                        json.dumps(labels, ensure_ascii=False).encode()
                    ).hexdigest()
                    tally["acceptedSheets"] += 1
                    tally["textRuns"] += len(labels)
                    tally["sourceLabelChecks"] += len(expected[choice[0]])
                    tally["verifiedSavePayloads"] += int(bool(sheet.get("fileMatches")))
                else:
                    tally["refusedSheets"] += 1
                if sheet["accepted"] != sheet["canSave"] or sheet["accepted"] == bool(
                    sheet["refusal"]
                ):
                    issues.append({"case": key, "saveOrRefusalInconsistent": sheet})
                records[key] = sheet
        if network:
            issues.append({"externalRequests": network})
        return {
            "environment": meta,
            "systemJapaneseFontconfigFaces": len(set(inventory)),
            "previewFonts": ready_fonts,
            "totals": dict(tally),
            "externalRequests": network,
            "issues": issues,
        }, records


@contextmanager
def browser_slot(path):
    """Coordinate with other memory-intensive tests only on request."""
    if path is None:
        yield
        return
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def inspect_environment(
    browser, no_fonts, folder, limit, coverage, batch_size, lock, cache
):
    # Font parity is a comparison of individual selections. Keep this test
    # independent of the separate continuous-use browser endurance test.
    combined = None
    all_records = {}
    totals = Counter()
    downloaded_manuscripts = set()
    for offset in range(0, limit, batch_size):
        count = min(batch_size, limit - offset)
        kind = "fontless" if no_fonts else "installed"
        checkpoint = cache / f"{kind}-{offset:04}.json" if cache else None
        if checkpoint and checkpoint.is_file():
            report, rows = json.loads(checkpoint.read_text())
            print(browser, kind, offset, "resumed", flush=True)
            downloaded_manuscripts.update(
                key.split("/", 1)[0] for key, sheet in rows.items() if sheet["canSave"]
            )
        else:
            with (
                browser_slot(lock),
                tempfile.TemporaryDirectory(dir=folder) as run_folder,
            ):
                report, rows = inspect_one(
                    browser,
                    no_fonts,
                    Path(run_folder),
                    offset,
                    count,
                    coverage,
                    downloaded_manuscripts,
                )
            # Commit only whole batches. A failure during a download leaves
            # that batch to replay after the next launch.
            if checkpoint:
                with tempfile.NamedTemporaryFile(
                    dir=cache, delete=False, mode="w"
                ) as tmp:
                    json.dump([report, rows], tmp, ensure_ascii=False)
                Path(tmp.name).replace(checkpoint)
        assert len(rows) == 2 * count
        if combined is None:
            combined = {
                key: report[key]
                for key in (
                    "environment",
                    "systemJapaneseFontconfigFaces",
                    "previewFonts",
                )
            }
            combined.update(issues=[], externalRequests=[], sessions=0)
        assert all(
            combined[key] == report[key]
            for key in ("environment", "systemJapaneseFontconfigFaces", "previewFonts")
        )
        assert all_records.keys().isdisjoint(rows)
        all_records.update(rows)
        totals.update(report["totals"])
        combined["issues"].extend(report["issues"])
        combined["externalRequests"].extend(report["externalRequests"])
        combined["sessions"] += 1
    combined["totals"] = dict(totals)
    return combined, all_records


def native_ink_width_only(browser, difference):
    # Pinned Chromium paints the rightmost glyph 探 one pixel farther in the
    # equivalent WOFF subset at this size. Official Mermaid measures that ink.
    # Only the two measured width messages may differ. Keep both raw readings.
    allowed = {f"field-notes/mermaid/senmei/{mode}/A5" for mode in ("view", "proof")}
    if browser != "chromium" or difference["selection"] not in allowed:
        return False
    if set(difference["changed"]) - {"diagnostics", "proofHelp", "refusal"}:
        return False
    local = json.dumps(difference["installed"], ensure_ascii=False, sort_keys=True)
    portable = json.dumps(difference["portable"], ensure_ascii=False, sort_keys=True)
    original = "配置には470.788 pt必要です（本文の幅 334.488 pt）。"
    subset = "配置には471.139 pt必要です（本文の幅 334.488 pt）。"
    return (
        original in local
        and subset in portable
        and portable.replace(subset, original) == local
    )


def run(
    browser,
    limit,
    report,
    strict_metrics=False,
    batch_size=96,
    lock=None,
    checkpoint_dir=None,
):
    bundled_before, ui_before = bundle_hashes(), comparison_hashes()
    coverage, shapes = fonts_in_file()
    cache = None
    if checkpoint_dir:
        files = [
            Path(__file__),
            ROOT / "tests/inspect_portable_preview.py",
            ROOT / "scripts/browser_env.py",
            ROOT / "scripts/browser-lock.json",
            ROOT / "scripts/comparison_walkthrough.py",
            ROOT / "scripts/corpus.py",
        ]
        context = [
            browser,
            limit,
            batch_size,
            bundled_before,
            ui_before,
            [hashlib.sha256(path.read_bytes()).hexdigest() for path in files],
        ]
        signature = hashlib.sha256(
            json.dumps(context, sort_keys=True).encode()
        ).hexdigest()
        cache = checkpoint_dir / signature
        cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="zugumi-font-matrix-") as tmp:
        baseline, local = inspect_environment(
            browser, False, Path(tmp), limit, coverage, batch_size, lock, cache
        )
        portable, fallback = inspect_environment(
            browser, True, Path(tmp), limit, coverage, batch_size, lock, cache
        )
    if bundled_before != bundle_hashes() or ui_before != comparison_hashes():
        raise RuntimeError("The comparison page or bundles changed during the test")
    assert local.keys() == fallback.keys()
    if limit == TOTAL_SELECTIONS:
        for rows in (local, fallback):
            for size in ("A4", "A5"):
                assert rows[f"field-notes/beautiful/shoseki/view/{size}"]["accepted"]
                assert not rows[f"field-notes/beautiful/shoseki/proof/{size}"][
                    "accepted"
                ]
                assert rows[f"proof-loop/print/aizuri/proof/{size}"]["accepted"]
        for observed in [baseline, portable]:
            summary = observed["totals"]
            if not (
                0
                < summary.get("paperRefusalsAfterEarlierDiagnostics", 0)
                <= summary.get("paperRefusals", 0)
            ):
                observed["issues"].append(
                    {
                        "missingRegressionCase": "A paper refusal after an advisory diagnostic",
                        "actual": summary,
                    }
                )
    inventory = {}
    rows = []
    differences = []
    fields = Counter()
    for key, before in local.items():
        after = fallback[key]
        changed = [
            field
            for field in before.keys() | after.keys()
            if before.get(field) != after.get(field)
        ]
        if changed:
            fields.update(changed)
            differences.append(
                {
                    "selection": key,
                    "changed": sorted(changed),
                    "installed": before,
                    "portable": after,
                }
            )
        outcome_ids = []
        for outcome in (before, after):
            signature = json.dumps(outcome, ensure_ascii=False, sort_keys=True)
            if signature not in inventory:
                inventory[signature] = len(inventory)
            outcome_ids.append(inventory[signature])
        rows.append(
            {"selection": key, "installed": outcome_ids[0], "portable": outcome_ids[1]}
        )
    result = {
        "maximumSelectionsPerSession": batch_size,
        "fontShapes": shapes,
        "bundleSHA256": bundled_before,
        "comparisonSHA256": ui_before,
        "selections": len(rows) // 2,
        "sheetsPerEnvironment": len(rows),
        "systemFontsInstalled": baseline,
        "systemJapaneseFontsAbsent": portable,
        "differentSheets": len(differences),
        "nativeInkWidthOnly": [
            d["selection"] for d in differences if native_ink_width_only(browser, d)
        ],
        "otherDifferences": [
            d["selection"] for d in differences if not native_ink_width_only(browser, d)
        ],
        "differencesByField": dict(fields),
        "differences": differences,
        "outcomes": [json.loads(signature) for signature in inventory],
        "matrix": rows,
    }
    write_json(report, result)
    print(
        browser,
        baseline["totals"],
        portable["totals"],
        dict(fields),
        "issues:",
        len(baseline["issues"]),
        len(portable["issues"]),
        flush=True,
    )
    return (
        (not differences if strict_metrics else not result["otherDifferences"])
        and not baseline["issues"]
        and not portable["issues"]
        and all(not f["outlineOrAdvanceDifferences"] for f in shapes.values())
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    cli.add_argument("--limit", type=int, default=TOTAL_SELECTIONS)
    cli.add_argument(
        "--batch-size",
        type=int,
        default=96,
        help="Release the browser after this many selections. Both font environments still cover the entire requested range.",
    )
    cli.add_argument(
        "--strict-metrics",
        action="store_true",
        help="公式Mermaidが文字の実インクから算出した幅の差も不一致として終了する",
    )
    cli.add_argument(
        "--browser-lock",
        type=Path,
        help="Optional POSIX flock path shared with other browser tests; released after each batch.",
    )
    cli.add_argument(
        "--checkpoint-dir",
        type=Path,
        help="Resume complete batches for identical bundles, UI, test sources, browser and selection range.",
    )
    cli.add_argument("--report", type=Path, required=True)
    args = cli.parse_args()
    if not 1 <= args.limit <= TOTAL_SELECTIONS:
        cli.error(f"--limit must be between 1 and {TOTAL_SELECTIONS}")
    if not 1 <= args.batch_size <= TOTAL_SELECTIONS:
        cli.error(f"--batch-size must be between 1 and {TOTAL_SELECTIONS}")
    raise SystemExit(
        0
        if run(
            args.browser,
            args.limit,
            args.report,
            args.strict_metrics,
            args.batch_size,
            args.browser_lock,
            args.checkpoint_dir,
        )
        else 1
    )
