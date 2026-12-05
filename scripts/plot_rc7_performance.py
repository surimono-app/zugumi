"""Format paired timing evidence into review tables and a compact Japanese print chart."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator


ENGINES = ("chromium", "webkit")
TAG = {"chromium": "Chromium", "webkit": "WebKit"}
ROUTES = {
    "chain-4": "直列4工程・A5",
    "museum-seal-review-A5": "博物館の校閲・4工程・A5",
    "field-notes-A4": "自然観察通信・14工程・A4",
    "field-notes-A5": "自然観察通信・14工程・A5",
    "retry-48": "戻り線付き48工程・A5",
    "chain-120": "直列120工程・A4",
}
FOLDS = {
    "短い3工程・A5": "短い3工程・A5",
    "横12・A4": "横12工程・A4",
    "分岐25・A5": "分岐25工程・A5",
    "縦26・A5": "縦26工程・A5",
    "長い120工程・A5": "長い120工程・A5",
}
SHOWCASE = {"routing": "申込から契約まで・A5", "framed": "取材から編集部へ・A5"}
COLORS = {"chromium": "#00665b", "webkit": "#9d4b27"}
font = FontProperties(fname="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
root = Path(__file__).resolve().parents[1]


def read(folder, prefix):
    return {e: json.loads((folder / f"{prefix}-{e}.json").read_text()) for e in ENGINES}


def block_deltas(record, per=8):
    pairs = record["pairsMs"]
    assert len(pairs) % per == 0
    return [
        median(b - a for a, b in pairs[start : start + per])
        for start in range(0, len(pairs), per)
    ]


def table(trial, names, previous, current, delta):
    rows = [
        "| 原稿 | Chromium 中央値 | Chromium P95 | ペア差 | WebKit 中央値 | WebKit P95 | ペア差 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, title in names.items():
        cols = [title]
        for e in ENGINES:
            r = trial[e]["results"][k]
            for stat in ("medianMs", "p95Ms"):
                cols.append(f"{r[previous][stat]:.1f} → {r[current][stat]:.1f}")
            cols.append(f"{r[delta]['medianMs']:+.1f}")
        rows.append("| " + " | ".join(cols) + " |")
    return "\n".join(rows)


def overview(comp, mode):
    for tests, first, second, pd, cases in (
        (comp, "rc6", "rc7", "pairedDeltaMs", ROUTES),
        (mode, "off", "enabled", "pairedDelta", FOLDS),
    ):
        for e in ENGINES:
            print(e)
            for key in cases:
                r = tests[e]["results"][key]
                blocks = block_deltas(r)
                print(
                    key,
                    "medians",
                    r[first]["medianMs"],
                    r[second]["medianMs"],
                    "p95",
                    r[first]["p95Ms"],
                    r[second]["p95Ms"],
                    "medianDelta",
                    r[pd]["medianMs"],
                    "slower/faster batch",
                    sum(x > 0 for x in blocks),
                    sum(x < 0 for x in blocks),
                    "batch range",
                    round(min(blocks), 1),
                    round(max(blocks), 1),
                    r.get("selected", ""),
                )


def chart(mode, path, hashes=None):
    plt.rcParams.update(
        {
            "svg.hashsalt": "zugumi-rc7-fold-costs",
            "svg.fonttype": "path",
            "font.family": "Noto Sans CJK JP",
        }
    )
    fig, ax = plt.subplots(figsize=(8.2, 4.0), dpi=144)
    fig.subplots_adjust(left=0.225, right=0.95, bottom=0.26, top=0.82)
    fig.patch.set_facecolor("#fbfbf8")
    ax.set_facecolor("#fbfbf8")
    fig.text(
        0.035,
        0.92,
        "折り返しを有効にしたときの描画時間の差",
        fontproperties=font,
        fontsize=18,
        color="#18332f",
    )
    fig.text(
        0.035,
        0.845,
        "点は32組の差の中央値。線は4バッチそれぞれの中央値が取った範囲。",
        fontproperties=font,
        fontsize=9.5,
        color="#4c5b59",
    )
    names = list(FOLDS)
    all_values = [0]
    for i, name in enumerate(names):
        for e, dy in (("chromium", 0.13), ("webkit", -0.13)):
            r = mode[e]["results"][name]
            y = len(names) - 1 - i + dy
            blocks = block_deltas(r)
            value = r["pairedDelta"]["medianMs"]
            all_values += blocks + [value]
            ax.plot(
                [min(blocks), max(blocks)],
                [y, y],
                color=COLORS[e],
                linewidth=1.6,
                alpha=0.8,
                zorder=1,
            )
            ax.scatter([value], [y], s=28, color=COLORS[e], zorder=2)
    pad = max(1.2, (max(all_values) - min(all_values)) * 0.07)
    ax.set(
        xlim=(min(all_values) - pad, max(all_values) + pad),
        ylim=(-0.55, len(names) - 0.45),
    )
    ax.set_yticks(
        list(reversed(range(len(names)))),
        labels=[FOLDS[k] for k in names],
        fontproperties=font,
        fontsize=10,
    )
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="y", length=0, pad=7, colors="#293b39")
    ax.tick_params(axis="x", length=0, labelsize=9, colors="#4c5b59")
    ax.xaxis.set_major_locator(MaxNLocator(nbins=8))
    for tick in ax.get_xticklabels():
        tick.set_fontproperties(font)
        tick.set_fontsize(9)
    ax.xaxis.grid(True, color="#d9e0dc", linewidth=0.65, zorder=0)
    ax.axvline(0, color="#647a73", linewidth=1, linestyle="--", zorder=0)
    ax.set_xlabel(
        "有効 − 無効（ms）。右側ほど描画に時間がかかる。",
        fontproperties=font,
        fontsize=9.5,
    )
    fig.legend(
        handles=[
            Line2D(
                [0],
                [0],
                color=COLORS[e],
                marker="o",
                linewidth=1.6,
                markersize=5,
                label=TAG[e],
            )
            for e in ENGINES
        ],
        loc="lower center",
        bbox_to_anchor=(0.57, 0.02),
        frameon=False,
        ncol=2,
        prop=font,
    )
    fig.savefig(
        path,
        metadata={
            "Date": None,
            "Title": "折り返し有効時の描画時間の差",
            "Description": "RC7のChromiumおよびWebKitで取得した、32組の公開API呼び出しの差の中央値と4バッチの中央値の範囲。",
            "Source": " ".join(
                f"{name} SHA-256 {h}" for name, h in (hashes or {}).items()
            ),
            "Rights": (root / "licenses/preview-fonts-OFL.txt").read_text(),
        },
        facecolor=fig.get_facecolor(),
    )
    plt.close(fig)
    desc = [
        "各条件32組の描画時間について、有効から無効を引いた差の中央値。単位はミリ秒。"
    ]
    for key, title in FOLDS.items():
        entries = [
            f"{TAG[e]} {mode[e]['results'][key]['pairedDelta']['medianMs']:+.2f}"
            for e in ENGINES
        ]
        desc.append(f"{title}は{'、'.join(entries)}。")
    svg = path.read_text().replace(
        "<svg ", '<svg role="img" aria-labelledby="chart-title chart-desc" ', 1
    )
    intro = (
        '<title id="chart-title">折り返し有効時の描画時間の差</title>\n<desc id="chart-desc">'
        + escape("".join(desc))
        + "</desc>\n"
    )
    svg = svg.replace("<metadata>", intro + "<metadata>", 1)
    path.write_text("\n".join(line.rstrip() for line in svg.splitlines()) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    comp = read(a.folder, "timing-paired")
    mode = read(a.folder, "mode-cost")
    for e in ENGINES:
        assert (
            comp[e]["packageCoreSHA256"] == mode[e]["coreSHA256"]
            and not comp[e]["externalRequests"]
            and not mode[e]["externalRequests"]
        )
        assert comp[e]["batches"] == mode[e]["batches"] == 4
        assert set(comp[e]["results"]) == set(ROUTES) and set(
            mode[e]["results"]
        ) == set(FOLDS)
    a.output.mkdir(parents=True, exist_ok=True)
    hashes = {
        f"mode-cost-{e}.json": sha256(
            (a.folder / f"mode-cost-{e}.json").read_bytes()
        ).hexdigest()
        for e in ENGINES
    }
    chart(mode, a.output / "performance.svg", hashes)
    (a.output / "comparison.md").write_text(
        table(comp, ROUTES, "rc6", "rc7", "pairedDeltaMs") + "\n"
    )
    (a.output / "modes.md").write_text(
        table(mode, FOLDS, "off", "enabled", "pairedDelta") + "\n"
    )
    overview(comp, mode)
    if all((a.folder / f"routing-cost-{e}.json").is_file() for e in ENGINES):
        examples = read(a.folder, "routing-cost")
        (a.output / "routing.md").write_text(
            table(examples, SHOWCASE, "rc6", "rc7", "pairedDeltaMs") + "\n"
        )
        for e in ENGINES:
            for name in SHOWCASE:
                r = examples[e]["results"][name]
                print(
                    e,
                    name,
                    "geometry",
                    r["svgGeometry"],
                    "medianDelta",
                    r["pairedDeltaMs"]["medianMs"],
                    "batch medians",
                    r["batchPairedMedianMs"],
                )


if __name__ == "__main__":
    main()
