"""Copy the offline reader and its measurements to the release directory."""

import base64
import json
from html import escape
from pathlib import Path
from shutil import copy2

from make_systems_fonts import FIXTURES, OUT, ROOT


def build_dimensions(template, cases):
    catalogue = json.loads((FIXTURES / "manifest.json").read_text())["cases"]
    titles = {doc["id"]: doc["title"] for doc in catalogue}
    rows = []
    for case in cases:
        key = case["id"]
        for method in case["papers"]["A4"]:
            values = {paper: case["papers"][paper][method] for paper in ("A4", "A5")}
            cells = []
            for paper, result in values.items():
                url = f"index.html?sample={key}&amp;paper={paper}&amp;renderer={method}"
                pt = result["minTextPt"]
                mark = ' class="small-type"' if pt < 7.5 else ""
                warning = " ※" if pt < 7.5 else ""
                cells.append(
                    f'<td{mark}><a href="{url}"><strong>{pt:.2f} pt{warning}</strong></a>'
                    f'<span class="dimension">{result["widthMm"]:.1f} × {result["heightMm"]:.1f}</span></td>'
                )
            renderer = "Mermaid標準" if method == "standard" else "図組"
            rows.append(
                f'<tr data-method="{method}" data-source="{len(rows)}" '
                f'data-a4="{values["A4"]["minTextPt"]}" data-a5="{values["A5"]["minTextPt"]}" '
                f'data-loss="{values["A5"]["minTextPt"] - values["A4"]["minTextPt"]:.4f}">'
                f'<th scope="row">{escape(titles[key])}</th><td>{renderer}</td>{"".join(cells)}</tr>'
            )
    trials = [
        art
        for case in cases
        for variants in case["papers"].values()
        for art in variants.values()
    ]
    outside = sum(bool(art["outsideLabels"]) for art in trials)
    minimum = min(art["minTextPt"] for art in trials)
    summary = f"{len(cases)}原稿・{len(trials)}条件を計測しました。最も小さな文字は{minimum:.2f} pt、図の外枠を文字が超えた条件は{outside}件です。"
    html = (
        (template / "sizes.html")
        .read_text()
        .replace("{{summary}}", summary)
        .replace("{{rows}}", "\n".join(rows))
    )
    (OUT / "sizes.html").write_text(html)


def build():
    template = Path(__file__).parent / "systems_reader"
    version = json.loads((ROOT / "package.json").read_text())["version"]
    (OUT / "index.html").write_text((template / "index.html").read_text().replace("{{version}}", f"Zugumi {version}"))
    for name in ("sizes.js", "reader.js"):
        copy2(template / name, OUT / name)
    # Embedded CSS also loads from file:// when local cross-file fonts are blocked.
    css = (template / "reader.css").read_text()
    encoded = base64.b64encode((OUT / "system-sans.woff").read_bytes()).decode()
    (OUT / "reader.css").write_text(
        css.replace('url("system-sans.woff")', f"url(data:font/woff;base64,{encoded})")
    )
    cases = json.loads((OUT / "measurements-chromium.json").read_text())["cases"]
    build_dimensions(template, cases)
    (OUT / "proofs.js").write_text(
        "globalThis.ZugumiSystemMeasurements="
        + json.dumps(cases, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )


if __name__ == "__main__":
    build()
