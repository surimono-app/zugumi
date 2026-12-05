"""Plot complete public API call timings for RC3 and RC4 on the same measurements."""

import json
from pathlib import Path
import subprocess

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from review_print_geometry import EVIDENCE

CASES = [
    ("field-notes-A5", "自然観察通信　A5"),
    ("field-notes-A4", "自然観察通信　A4"),
    ("retry-48", "戻り線あり　48工程"),
    ("chain-120", "直列　120工程"),
]
COLORS = {"rc3": "#858c86", "rc4": "#175946"}


def draw():
    source = Path(
        subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
        )
    )
    font = font_manager.FontProperties(fname=source)
    plt.rcParams.update({"font.family": font.get_name(), "axes.unicode_minus": False})
    records = [
        json.loads((EVIDENCE / f"timing-{e}.json").read_text())
        for e in ("chromium", "webkit")
    ]
    assert (
        len(
            {
                (r["coreSHA256"], r["previousArchiveSHA256"], r["warmSamplesPerCase"])
                for r in records
            }
        )
        == 1
    )
    fig, axes = plt.subplots(
        1, 2, figsize=(13.4, 6.1), constrained_layout=False, sharex=True
    )
    fig.set_facecolor("#f5f5ef")
    ceiling = max(row["summary"]["p95Ms"] for r in records for row in r["rows"]) * 1.32
    for ax, r in zip(axes, records, strict=True):
        ax.set_facecolor("#fff")
        ax.set_xlim(0, ceiling)
        ax.set_ylim(-0.48, 4)
        ax.set_title(
            {"chromium": "Chromium", "webkit": "WebKit"}[r["browser"]],
            loc="left",
            fontweight="bold",
            color="#294536",
            fontsize=14,
        )
        rows = {(row["scenario"], row["version"]): row["summary"] for row in r["rows"]}
        for i, (key, label) in enumerate(CASES):
            for version, offset in (("rc3", 0.10), ("rc4", -0.17)):
                y = 3.35 - i + offset
                m, p95 = (rows[key, version][k] for k in ("medianMs", "p95Ms"))
                ax.hlines(y, m, p95, color=COLORS[version], lw=1.7)
                ax.plot(m, y, "o", ms=6, color=COLORS[version])
                ax.plot(p95, y, "|", ms=11, color=COLORS[version])
                ax.annotate(
                    f"{m:.0f} / {p95:.0f}",
                    (p95, y),
                    xytext=(5, 0),
                    textcoords="offset points",
                    va="center",
                    fontsize=9,
                    color=COLORS[version],
                )
            ax.text(
                0.018,
                3.72 - i,
                label,
                fontsize=10,
                transform=ax.get_yaxis_transform(),
                color="#2c3932",
            )
        ax.set_yticks([])
        ax.xaxis.grid(True, color="#d4dbd4", linewidth=0.65)
        ax.set_axisbelow(True)
        for side in ("top", "left", "right"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#abb4ac")
        ax.tick_params(axis="x", colors="#43534b", labelsize=9)
        ax.set_xlabel("描画時間（ms）", fontsize=10)
    fig.subplots_adjust(top=0.76, left=0.045, right=0.975, wspace=0.10, bottom=0.15)
    fig.text(
        0.043,
        0.94,
        "原稿からSVGまでの描画時間",
        color="#233c2f",
        fontsize=21,
        fontweight="bold",
    )
    fig.text(
        0.045,
        0.875,
        f"各条件 {records[0]['warmSamplesPerCase']} 回。丸は中央値、縦棒は95パーセンタイル。数値は中央値 / 95パーセンタイル（ms）。",
        fontsize=11,
        color="#425248",
    )
    legend = [
        Line2D([], [], marker="o", color=c, label=v.upper(), markersize=5, lw=1.7)
        for v, c in COLORS.items()
    ]
    fig.legend(
        handles=legend,
        ncol=2,
        loc="upper right",
        bbox_to_anchor=(0.975, 0.982),
        frameon=False,
    )
    fig.text(
        0.045,
        0.034,
        "同じブラウザー・用紙・テーマで交互に計測。各バッチ初回と検査用のSVG解析は計測値から除外。",
        fontsize=9,
        color="#46584d",
    )
    fig.savefig(EVIDENCE / "render-latency.png", dpi=135)
    plt.close(fig)


if __name__ == "__main__":
    draw()
