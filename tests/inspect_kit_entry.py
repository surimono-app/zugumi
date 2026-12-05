"""Open the expanded kit offline, inspect its linked print proofs and render both sheets."""

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import write_json
from inspect_portable_preview import ROOT, browser_session, without_japanese_fonts


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_entry_counts(text, *, documents, formats, manuscripts):
    """Check the numbers the reader sees, independently of link destinations."""
    assert re.search(rf'(?<!\d){formats}書式・{documents}原稿(?!\d)', text['catalogue']), (
        'Stale catalogue count in entry', text['catalogue'], documents, formats)
    assert re.search(rf'各{manuscripts}ページ', text['papers']), (
        'Stale PDF count in entry', text['papers'], manuscripts)
    for name in ('reader', 'a4', 'a5'):
        assert re.search(rf'(?<!\d){manuscripts}原稿', text[name]), (
            'Stale reader count in entry link', name, text[name], manuscripts)
        if name != 'reader':
            assert re.search(rf'(?<!\d){manuscripts}ページ', text[name]), (
                'Stale PDF count in entry link', name, text[name], manuscripts)


def paper_catalogue(project, reader):
    """Read the expected current catalogue from the extracted release only."""
    version = json.loads((project / "package.json").read_text())["version"]
    revision = "rc" + version.rsplit("-rc.", 1)[-1]
    manifests = {
        "rc27": (("sequence-typography-cases", ("seq-opt-two-short",)),
                 ("sequence-clearance-cases", ("seq-clearance-critical-both-six", "seq-clearance-critical-long-six", "seq-clearance-authored-active-six")),
                 ("sequence-identifier-cases", ("seq-identifier-nested-active", "seq-identifier-authored-blank", "seq-identifier-unbroken-control")),
                 ("sequence-lane-cases", None), ("sequence-height-cases", None), ("sequence-recovery-cases", None), ("sequence-message-cases", None), ("sequence-self-cases", None)),
        "rc26": (("sequence-typography-cases", ("seq-opt-two-short",)),
                 ("sequence-clearance-cases", ("seq-clearance-critical-both-six", "seq-clearance-critical-long-six", "seq-clearance-authored-active-six")),
                 ("sequence-identifier-cases", ("seq-identifier-nested-active", "seq-identifier-authored-blank", "seq-identifier-unbroken-control")),
                 ("sequence-lane-cases", None), ("sequence-height-cases", None), ("sequence-recovery-cases", None), ("sequence-message-cases", None)),
        "rc25": (("sequence-clearance-cases", ("seq-clearance-critical-both-six", "seq-clearance-critical-long-six", "seq-clearance-authored-active-six")),
                 ("sequence-identifier-cases", ("seq-identifier-nested-active", "seq-identifier-authored-blank", "seq-identifier-unbroken-control")),
                 ("sequence-lane-cases", None), ("sequence-height-cases", None), ("sequence-recovery-cases", None)),
        "rc24": (("sequence-clearance-cases", ("seq-clearance-critical-both-six", "seq-clearance-critical-long-six", "seq-clearance-authored-active-six")),
                 ("sequence-identifier-cases", ("seq-identifier-nested-active", "seq-identifier-authored-blank", "seq-identifier-unbroken-control")),
                 ("sequence-lane-cases", None), ("sequence-height-cases", None)),
        "rc23": (("er-visibility-cases", ("er-visible-parallel-lr",)),
                 ("er-paper-fit-cases", ("er-fit-comments-lr",)),
                 ("sequence-clearance-cases", ("seq-clearance-critical-both-six", "seq-clearance-critical-long-six", "seq-clearance-authored-active-six")),
                 ("er-spacing-cases", None), ("sequence-identifier-cases", None)),
        "rc22": (("paper-cases", ("er-audit-lr-preserve", "er-fulfillment-lr-preserve")),
                 ("er-paper-fit-cases", ("er-fit-audit-rl", "er-fit-fulfillment-rl", "er-fit-multiple-keys-lr",
                                         "er-fit-comments-lr", "er-fit-styled-lr", "er-fit-unbroken-lr")),
                 ("er-visibility-cases", None)),
        "rc21": (("state-refinement-cases", ("state-compact-identifiers",)),
                 ("state-identifier-fit-cases", ("state-fit-edge-lr",)),
                 ("paper-cases", ("er-audit-lr-preserve", "er-fulfillment-lr-preserve")),
                 ("sequence-caption-cases", ("seq-caption-critical-six", "seq-caption-authored-six")),
                 ("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("state-marker-clearance-cases", None), ("er-paper-fit-cases", None),
                 ("sequence-clearance-cases", None)),
        "rc20": (("state-refinement-cases", ("state-compact-identifiers",)),
                 ("state-typography-cases", ("state-identifier-rl", "state-identifier-auto")),
                 ("sequence-typography-cases", ("seq-english-six-caption",)),
                 ("paper-cases", ("er-audit-lr-preserve", "er-fulfillment-lr-preserve")),
                 ("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("state-identifier-fit-cases", None), ("sequence-caption-cases", None)),
        "rc19": (("state-typography-cases", ("state-identifier-auto",)),
                 ("state-refinement-cases", ("state-compact-identifiers",)),
                 ("sequence-refinement-cases", ("seq-self-six",)),
                 ("native-refinement-cases", ("native-twelve-fragments",)),
                 ("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("state-typography-cases", None), ("sequence-typography-cases", None)),
        "rc18": (("paper-cases", ("state-review-lr-preserve", "er-audit-lr-preserve", "er-fulfillment-lr-preserve")),
                 ("native-refinement-cases", ("native-twelve-fragments",)),
                 ("c4-refinement-cases", ("c4-colour-with-auto-caption",)),
                 ("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("state-refinement-cases", None), ("er-refinement-cases", None),
                 ("sequence-refinement-cases", None),
                 ("c4-refinement-cases", ("c4-one-authored-caption", "c4-safe-authored-caption", "c4-positional-colour"))),
        "rc14": (("paper-cases", None),),
        "rc15": (("readability-cases", None), ("chart-cases", None)),
        "rc17": (("routing-readability-cases", ("route-self-loops", "route-fold-lr")),
                 ("readability-cases", ("sequence-readable-twelve-limit",)),
                 ("paper-cases", ("state-review-lr-preserve", "state-inventory-rl-preserve")),
                 ("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("japanese-wrap-cases", None), ("self-loop-cases", None),
                 ("native-refinement-cases", None)),
        "rc16": (("system-design", ("request-path",)),
                 ("quality-cases", ("japanese-review-labels",)),
                 ("routing-readability-cases", None)),
    }
    assert revision in manifests, ("Unspecified paper catalogue release", version)
    expected = (project / "evidence" / revision / "index.html").resolve()
    assert reader.resolve() == expected, ("Paper reader release differs", reader, expected)
    rows, seen = [], set()
    for folder, selected in manifests[revision]:
        directory = project / "fixtures" / folder
        cases = json.loads((directory / "manifest.json").read_text())["cases"]
        assert cases, ("Empty paper catalogue manifest", folder)
        index = {case["id"]: case for case in cases}
        assert len(index) == len(cases), ("Duplicate source manifest ID", folder)
        if selected is not None:
            assert all(id_ in index for id_ in selected), ("Missing required source", folder, selected)
            cases = [index[id_] for id_ in selected]
        elif revision == "rc19" and folder == "state-typography-cases":
            # This case has already appeared in the six before/after examples.
            # All remaining source-manifest entries retain their print order.
            cases = [case for case in cases if case["id"] != "state-identifier-auto"]
        for case in cases:
            id_ = case["id"]
            assert id_ not in seen, ("Duplicate paper manuscript", id_)
            assert (directory / (id_ + ".mmd")).is_file(), ("Missing paper source", folder, id_)
            assert case["anchors"], ("Missing PDF text anchors", id_)
            seen.add(id_)
            rows.append(case)
    return rows


def validate_paper_catalogue(docs, wanted, article_ids):
    expected = [case["id"] for case in wanted]
    assert list(docs) == expected, (
        "Paper catalogue inventory/order differs",
        {"missing": sorted(set(expected) - set(docs)),
         "extra": sorted(set(docs) - set(expected)), "expected": expected,
         "observed": list(docs)},
    )
    assert article_ids == expected, ("Paper article inventory/order differs", article_ids, expected)


def validate_start_here_links(unpacked):
    """Check local inline and reference links against the received directory."""
    root = unpacked.resolve()
    document = root / "START-HERE.md"
    text = document.read_text(encoding="utf-8")
    targets = re.findall(
        r'''!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)''',
        text,
    )
    targets += re.findall(r"(?m)^\s{0,3}\[[^\]\n]+\]:\s*(?:<([^>\n]+)>|(\S+))", text)
    local = []
    for angle, plain in targets:
        href = angle or plain
        uri = urlsplit(href)
        if uri.scheme or uri.netloc:
            continue
        target = (root / unquote(uri.path)).resolve() if uri.path else document
        assert target.is_relative_to(root), ("START-HERE target outside kit", href)
        assert target.is_file(), ("Missing START-HERE target", href)
        relative = target.relative_to(root).as_posix()
        if relative not in local:
            local.append(relative)
    assert local, "START-HERE contains no local Markdown links"
    return local


def check(unpacked, engine, capture_directory=None):
    launch = unpacked / "OPEN.html"
    start_here_links = validate_start_here_links(unpacked)
    records = {}
    field_proof = {}
    with (
        tempfile.TemporaryDirectory(prefix="zugumi-opening-") as d,
        without_japanese_fonts(Path(d)),
        browser_session(engine=engine) as (ctx, meta, network),
    ):
        page = ctx.new_page()
        page.goto(launch.as_uri(), wait_until="domcontentloaded")

        def verify_japanese_ui():
            page.wait_for_function(
                "typeof globalThis.ZugumiReaderFontsReady?.then === 'function'"
            )
            page.evaluate("globalThis.ZugumiReaderFontsReady")
            loaded = page.evaluate(
                """() => [...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family)"""
            )
            assert {"Zugumi Reader Sans", "Zugumi Reader Serif"}.issubset(loaded), (
                loaded
            )
            missing = page.evaluate(r"""() => {
              const points=new Set(ZugumiPreviewFontData.codepoints);
              return Array.from(new Set(Array.from(document.body.innerText).filter(
                c=>c.codePointAt(0)>127 && !/\s/u.test(c) && !points.has(c.codePointAt(0)))));
            }""")
            assert not missing, missing

        verify_japanese_ui()
        image = page.locator("main img")
        page.wait_for_function("document.querySelector('main img')?.naturalWidth > 0")
        assert image.evaluate("i=>i.naturalWidth") >= 800
        if (unpacked / "zugumi/evidence/rc7").is_dir():
            project = unpacked / "zugumi"
            package = json.loads((project / "package.json").read_text())
            assert f"v{package['version']}" in page.locator("main").inner_text()
            assert (
                launch.read_bytes()
                == (project / "distribution/open-kit.html").read_bytes()
            )
            assert (unpacked / "START-HERE.md").read_bytes() == (
                project / "distribution/start-here.md"
            ).read_bytes()
            links = page.locator("main nav a").evaluate_all(
                "items => items.map(a => [a.id, a.href])"
            )
            for link_id, href in links:
                uri = urlsplit(href)
                target = Path(unquote(uri.path)).resolve()
                assert (
                    uri.scheme == "file"
                    and target.is_relative_to(unpacked)
                    and target.is_file()
                ), (link_id, href)

            if page.locator("#paper-cases").count():
                reader = Path(unquote(urlsplit(page.locator("#paper-cases").evaluate("a=>a.href")).path)).resolve()
                wanted = paper_catalogue(project, reader)
                version = json.loads((project / 'package.json').read_text())['version']
                if int(version.rsplit('-rc.', 1)[-1]) >= 24:
                    catalogue = json.loads((project / 'comparison/catalog.js').read_text()
                                           .removeprefix('globalThis.ZugumiCatalog = ').removesuffix(';\n'))
                    counts = {name: page.locator(selector).inner_text() for name, selector in (
                        ('catalogue', '#catalogue-summary'), ('papers', '#paper-summary'),
                        ('reader', '#paper-cases'), ('a4', '#paper-a4'), ('a5', '#paper-a5'))}
                    validate_entry_counts(counts,
                                          documents=sum(row['id'].startswith('dev-') for row in catalogue['manuscripts']),
                                          formats=len(catalogue['diagramNames']), manuscripts=len(wanted))
                    records['entryVisibleCounts'] = counts
                pdfs = {}
                for size in ("A4", "A5"):
                    file = Path(unquote(urlsplit(page.locator("#paper-" + size.lower()).evaluate("a=>a.href")).path)).resolve()
                    assert file == reader.parent / ("paper-" + size + ".pdf"), ("Paper PDF release differs", size, file)
                    pdfs[size] = file
                page.locator("#paper-cases").click()
                page.wait_for_function("""[...document.fonts].some(f=>
                    f.family.replace(/^["']|["']$/g, '')==='Zugumi Engineering Sans' && f.status==='loaded')""")
                docs = json.loads(page.locator("#records").text_content())
                validate_paper_catalogue(docs, wanted, page.locator("article").evaluate_all("cards=>cards.map(card=>card.id)"))
                books = {}
                for size in ("A4", "A5"):
                    page.locator("#paper").select_option(size)
                    for id_, doc in docs.items():
                        card = page.locator("#" + id_)
                        if doc["papers"][size]["image"]:
                            picture = card.locator(".art img")
                            picture.scroll_into_view_if_needed()
                            picture.evaluate("img=>img.decode()")
                            assert picture.evaluate("img=>img.naturalWidth>0")
                        else:
                            assert card.locator(".art p").is_visible()
                            assert not card.locator(".save").is_visible()
                    file = pdfs[size]
                    with fitz.open(file) as book:
                        assert len(book) == len(book.get_toc()) == len(wanted)
                        for index, spec in enumerate(wanted):
                            text = "".join(book[index].get_text().split())
                            result = docs[spec["id"]]["papers"][size]
                            if result["printable"]:
                                assert all("".join(anchor.split()) in text for anchor in spec["anchors"])
                            else:
                                assert "図の出力なし" in text
                                assert all("".join(message.split()) in text for message in result["diagnostics"])
                    books[size] = digest(file)
                records["paper-cases"] = {"manuscripts": len(wanted), "pdfs": books}
                page.goto(launch.as_uri())

            if page.locator("#quality-cases").count():
                page.locator("#quality-cases").click()
                page.wait_for_function("""[...document.fonts].some(f=>
                    f.family.replace(/^["']|["']$/g, '')==='Zugumi Engineering Sans' && f.status==='loaded')""")
                docs = json.loads(page.locator("#records").text_content())
                wanted = json.loads((project / "fixtures/quality-cases/manifest.json").read_text())["cases"]
                assert set(docs) == {doc["id"] for doc in wanted}
                assert page.locator("article").count() == len(wanted)
                for size in ("A4", "A5"):
                    page.locator("#paper").select_option(size)
                    for id_, doc in docs.items():
                        if doc["papers"][size]["image"]:
                            picture = page.locator("#" + id_ + " img")
                            picture.scroll_into_view_if_needed()
                            picture.evaluate("img=>img.decode()")
                            assert picture.evaluate("img=>img.naturalWidth>0")
                books = {}
                for size in ("A4", "A5"):
                    file = project / "evidence/rc13" / ("quality-" + size + ".pdf")
                    with fitz.open(file) as book:
                        expected = sum(bool(doc["papers"][size]["image"]) for doc in docs.values())
                        assert len(book) == len(book.get_toc()) == expected
                    books[size] = digest(file)
                records["quality-cases"] = {"manuscripts": len(wanted), "pdfs": books}
                page.goto(launch.as_uri())

            if page.locator("#development-print").count():
                page.locator("#development-print").click()
                verify_japanese_ui()
                assert page.locator("#formats article.card").count() == 20
                assert page.locator("#manuscripts li").count() == 67
                books = {}
                for size in ("A4", "A5"):
                    link = page.locator(f'a[href="development-{size}.pdf"]').first
                    file = Path(unquote(urlsplit(link.evaluate("el => el.href")).path))
                    assert file.is_relative_to(unpacked)
                    with fitz.open(file) as book:
                        assert len(book) == len(book.get_toc()) == 20
                        assert "注文サービス" in book[0].get_text()
                    books[size] = digest(file)
                records["development-print"] = {"manuscripts": 67, "pdfs": books}
                page.goto(launch.as_uri())

            if (project / "evidence/rc8").is_dir():
                current = "rc9" if (project / "evidence/rc9").is_dir() else "rc8"
                atlas = project / f"evidence/{current}/patterns/index.html"
                entry = page.locator("#reading-patterns")
                assert entry.evaluate("a => a.href") == atlas.as_uri()
                entry.click()
                page.wait_for_function("""() => {
                    const images = [...document.querySelectorAll("#boards img")];
                    return images.length === 2 && images.every(img => img.complete && img.naturalWidth > 0);
                }""")
                assert [page.locator("#" + key).input_value() for key in ("left", "right")] == ["snake", "return"]
                records["reading-patterns"] = {
                    "cases": page.locator("#case option").count(),
                    "readyImages": 2,
                    "sha256": digest(atlas),
                }
                assert records["reading-patterns"]["cases"] == (20 if current == "rc9" else 17)
                page.goto(launch.as_uri())

            for link_id, (sample, theme, mode, nodes, edges) in {
                "folded-demo": ("fold-branch", "shoseki", "branches", 25, 25),
                "routing-demo": ("bypass-routing", "wakaba", "off", 5, 6),
            }.items():
                page.locator("#" + link_id).click()
                page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
                settings = [
                    page.locator("#" + key).input_value()
                    for key in ("manuscript", "engine", "theme", "mode", "paper-fold")
                ]
                assert settings == [sample, "print", theme, "proof", mode]
                assert (
                    page.locator("#build-version").text_content()
                    == f"v{package['version']}"
                )
                assert (
                    page.locator(".drawing svg").count()
                    == page.locator(".save:visible").count()
                    == 2
                )
                for svg in page.locator(".drawing svg").all():
                    assert svg.locator("[data-node]").count() == nodes
                    assert svg.locator("[data-edge]").count() == edges
                a5 = page.locator('[data-size="A5"]')
                dimensions = a5.locator(".dimensions").inner_text()
                assert "追加縮小なし" in dimensions
                if link_id == "folded-demo":
                    assert "列に折り返し" in dimensions and "分岐 1" in dimensions
                else:
                    a5.locator(".inspect-svg").click()
                    page.locator("#route-edge").select_option("0")
                    assert "全長" in page.locator("#route-values").inner_text()
                    page.locator("#close-loupe").click()
                records[link_id] = {
                    "settings": settings,
                    "paperA5": dimensions,
                    "nodes": nodes,
                    "edges": edges,
                }
                page.goto(launch.as_uri())

            book_path = unpacked / "zugumi/evidence/rc7/examples/paper-examples.pdf"
            assert (
                page.locator("#folded-book").evaluate("a => a.href")
                == book_path.as_uri()
            )
            with fitz.open(book_path) as book:
                index = book.get_toc()
                assert len(book) == len(index) == 14
                titles = [row[1].split(maxsplit=1) for row in index]
                assert [title for _, title in titles[:7]] == [
                    title for _, title in titles[7:]
                ]
                for i, sheet in enumerate(book):
                    size, title = titles[i]
                    expected = "A5" if i < 7 else "A4"
                    dimensions = (148, 210) if i < 7 else (210, 297)
                    assert index[i][2] == i + 1 and size == expected
                    assert all(
                        abs(pt * 25.4 / 72 - mm) < 0.7
                        for pt, mm in zip(sheet.rect[2:], dimensions, strict=True)
                    )
                    text = "".join(sheet.get_text().split())
                    assert title in text and "原寸100%" in text, (i, title, text)
            records["folded-book"] = {"pages": len(index), "sha256": digest(book_path)}
            source_zip = unpacked / "zugumi/evidence/rc7/paper-manuscripts.zip"
            assert (
                page.locator("#paper-manuscripts").evaluate("a => a.href")
                == source_zip.as_uri()
            )
            records["paper-manuscripts"] = {"sha256": digest(source_zip)}
        if (unpacked / "zugumi/evidence/rc6").is_dir():
            corpus = unpacked / "zugumi/fixtures/coverage"
            count = len(list(corpus.glob("*.mmd")))
            gallery = page.locator("#coverage-library")
            gallery.click()
            assert page.locator("article a[data-case]").count() == count
            page.goto(launch.as_uri())
            target = Path(
                unquote(
                    urlsplit(page.locator("#coverage-book").evaluate("a=>a.href")).path
                )
            )
            with fitz.open(target) as book:
                assert len(book) == len(book.get_toc()) == count
            records["coverage-book"] = {"pages": count, "sha256": digest(target)}
            for link, filename in (
                ("generated-library", "generated-gallery.html"),
                ("all-manuscripts", "manuscripts.zip"),
                ("field-pages", "field-notes-a4-a5.pdf"),
            ):
                entry = page.locator("#" + link)
                evidence = Path(unquote(urlsplit(entry.evaluate("a=>a.href")).path))
                assert (
                    evidence == unpacked / "zugumi/evidence/rc6" / filename
                    and evidence.is_file()
                )
                records[link] = {"sha256": digest(evidence)}
                if link == "field-pages":
                    with fitz.open(evidence) as book:
                        assert len(book) == len(book.get_toc()) == 4
                        records[link]["pages"] = len(book)
        if (unpacked / "zugumi/evidence/rc4").is_dir():
            overlay = page.locator("#field-overlay")
            target = Path(unquote(urlsplit(overlay.evaluate("a=>a.href")).path))
            expected_revision = (
                "rc5" if (unpacked / "zugumi/evidence/rc5").is_dir() else "rc4"
            )
            assert (
                target
                == unpacked
                / f"zugumi/evidence/{expected_revision}/field-notes-overlay.html"
            )
            overlay.click()
            page.wait_for_function(
                "['before','after'].every(id => document.getElementById(id)?.naturalWidth > 0)"
            )
            assert page.locator('input[name="size"]:checked').input_value() == "A5"
            field_proof["fieldOverlaySHA256"] = digest(target)
            page.goto(launch.as_uri())
            link = page.locator("#field-book")
            proof_file = Path(unquote(urlsplit(link.evaluate("a=>a.href")).path))
            assert proof_file.is_relative_to(unpacked)
            with fitz.open(proof_file) as book:
                assert len(book) == 4
                for index, sheet in enumerate(book):
                    dimensions = (148, 210) if index < 2 else (210, 297)
                    assert all(
                        abs(pt * 25.4 / 72 - mm) < 0.7
                        for pt, mm in zip(sheet.rect[2:], dimensions)
                    )
                    text = "".join(sheet.get_text().split())
                    assert ("修正後" if index % 2 == 0 else "修正前") in text
                    assert "比較できる過去記事がある場合" in text
            records["field-book"] = {"pages": 4, "sha256": digest(proof_file)}
            engine_file = Path(
                unquote(
                    urlsplit(page.locator("#field-engines").evaluate("a=>a.href")).path
                )
            )
            assert engine_file.is_relative_to(unpacked)
            with fitz.open(engine_file) as book:
                assert len(book) == 2
                for sheet, label in zip(
                    book, ("Beautiful Mermaid", "図組 印刷向け"), strict=True
                ):
                    assert all(
                        abs(pt * 25.4 / 72 - mm) < 0.7
                        for pt, mm in zip(sheet.rect[2:], (148, 210))
                    )
                    assert label.replace(" ", "") in "".join(sheet.get_text().split())
            records["field-engines"] = {"pages": 2, "sha256": digest(engine_file)}
            page.locator("#field-proof").click()
            page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
            assert [
                page.locator("#" + key).input_value()
                for key in ("manuscript", "engine", "theme", "mode")
            ] == ["field-notes", "print", "shiokaze", "proof"]
            assert (
                page.locator(".drawing svg").count()
                == page.locator(".save:visible").count()
                == 2
            )
            for graph in page.locator(".drawing svg").all():
                assert graph.locator('[data-zg-rule="edge"]').count() == 14
                assert graph.locator('[data-node="outline"]').count() == 1
            field_proof["fieldProofSVGs"] = page.locator(".drawing svg").count()
            if engine == "chromium" and capture_directory is not None:
                capture_directory.mkdir(parents=True, exist_ok=True)
                capture = capture_directory / "kit-entry-chromium.png"
                page.evaluate("document.fonts.ready")
                page.screenshot(path=capture)
                field_proof["fieldProofScreenshotSHA256"] = digest(capture)
            page.goto(launch.as_uri())
        for link_id, page_count in (("paper-sample", 2), ("all-samples", 24)):
            uri = urlsplit(page.locator("#" + link_id).evaluate("a=>a.href"))
            pdf = Path(unquote(uri.path))
            assert uri.scheme == "file" and pdf.is_relative_to(unpacked)
            with fitz.open(pdf) as book:
                assert len(book) == page_count
                for i, sheet in enumerate(book):
                    target = (210, 297) if i % 2 == 0 else (148, 210)
                    assert all(
                        abs(pt * 25.4 / 72 - mm) < 0.7
                        for pt, mm in zip(sheet.rect[2:], target)
                    )
                    text = "".join(sheet.get_text().split())
                    assert "配布部数を記録する" in text and "閲覧見本" in text
            records[link_id] = {"pages": page_count, "sha256": digest(pdf)}
        cycle_pdf = Path(
            unquote(urlsplit(page.locator("#cycle-book").evaluate("a=>a.href")).path)
        )
        assert cycle_pdf.is_relative_to(unpacked)
        with fitz.open(cycle_pdf) as book:
            assert len(book) == 10 and len(book.get_toc()) == 10
            for sheet in book:
                text = "".join(sheet.get_text().split())
                assert all(
                    label in text
                    for label in (
                        "編集部",
                        "差し戻す",
                        "最終確認",
                        "再読",
                        "校了",
                        "出稿",
                    )
                )
        records["cycle-book"] = {"pages": 10, "sha256": digest(cycle_pdf)}
        page.locator("#theme-gallery").click()
        page.wait_for_function(
            "document.querySelectorAll('article img').length===10 && Array.from(document.querySelectorAll('article img')).every(i=>i.complete && i.naturalWidth>0)"
        )
        verify_japanese_ui()
        assert page.get_by_role("link", name="このテーマで編集").count() == 8
        page.goto(launch.as_uri())
        page.locator("#cycle-comparison").click()
        page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
        assert (
            page.locator(".drawing svg").count()
            == page.locator(".save:visible").count()
            == 2
        )
        assert [
            page.locator("#" + key).input_value()
            for key in ("manuscript", "engine", "theme", "mode")
        ] == ["proof-loop", "print", "aizuri", "proof"]
        for graph in page.locator(".drawing svg").all():
            assert graph.locator('[data-zg-rule="edge"]').count() == 5
            content = "".join(graph.locator("text").all_text_contents())
            assert all(label in content for label in ("再読", "差し戻す", "出稿"))
        page.goto(launch.as_uri())
        page.locator("#live-comparison").click()
        page.wait_for_selector('#papers[aria-busy="false"] .drawing svg')
        selected = page.evaluate("""Object.fromEntries(["manuscript","engine","theme","mode"].map(
          k=>[k,document.getElementById(k).value]))""")
        assert selected == {
            "manuscript": "field-notes",
            "engine": "beautiful",
            "theme": "shoseki",
            "mode": "view",
        }
        assert (
            page.locator(".drawing svg").count()
            == page.locator(".save:visible").count()
            == 2
        )
        assert not network
        return {
            **field_proof,
            "browserVersion": meta[engine],
            "localJapaneseFonts": 0,
            "paperLinks": records,
            "cycleProofSVGs": 2,
            "galleryCards": 10,
            "liveSelection": selected,
            "renderedSVGs": 2,
            "externalRequests": network,
            "entryFileSHA256": digest(launch),
            "startHereFileSHA256": digest(unpacked / "START-HERE.md"),
            "startHereLocalLinks": start_here_links,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="The expanded kit directory containing OPEN.html."
    )
    parser.add_argument("--report", type=Path, default=ROOT / "evidence/kit-entry.json")
    args = parser.parse_args()
    result = {
        engine: check(args.folder.resolve(), engine, args.report.parent)
        for engine in ("chromium", "webkit")
    }
    write_json(args.report, result)
    print("Both browsers opened the offline review and verified all linked proof PDFs.")
