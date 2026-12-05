"""Draw the paired browser medians recorded for an RC6 candidate."""

import argparse
import json
from pathlib import Path
import subprocess

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from browser_env import ROOT

CASES = {
    "field-notes-A5": "自然観察通信　A5",
    "field-notes-A4": "自然観察通信　A4",
    "museum-seal-review-A5": "所蔵印の照合　A5",
    "chain-4": "直列 4工程　A5",
    "retry-48": "循環を含む 48工程　A5",
    "chain-120": "直列 120工程　A4",
}
OLD = "#79867f"
NEW = "#00694e"
INK = "#263c33"


def draw(evidence: Path, output: Path):
    reports = [
        json.loads((evidence / f"timing-paired-{engine}.json").read_text())
        for engine in ("chromium", "webkit")
    ]
    assert reports[0]["packageCoreSHA256"] == reports[1]["packageCoreSHA256"]
    names = list(reports[0]["results"])
    assert set(names) == set(reports[1]["results"]) and set(names) <= set(CASES)
    names = [name for name in CASES if name in names]
    samples = reports[0]["batches"] * reports[0]["warmPairsPerBatch"]
    assert all(r["results"][n]["samples"] == samples for r in reports for n in names)
    for name in names:
        old, new = (r["results"][name] for r in reports)
        assert old["sourceSHA256"] == new["sourceSHA256"]
        assert old["paper"] == new["paper"] and old["mode"] == new["mode"]
    fontfile = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    face = FontProperties(fname=fontfile)
    plt.rcParams["font.family"] = face.get_name()
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), dpi=160, sharey=True)
    fig.subplots_adjust(left=0.205, right=0.97, top=0.72, bottom=0.22, wspace=0.40)
    fig.patch.set_facecolor("white")
    fig.text(0.035, 0.90, "フローチャートの描画時間", size=23, color=INK)
    fig.text(0.037, 0.82, "同じ原稿を交互に描画した公開APIの中央値　単位はミリ秒", size=11, color=INK)
    handles = [
        Line2D([], [], marker="o", color=OLD, markerfacecolor="white", ls="none", label="RC5"),
        Line2D([], [], marker="o", color=NEW, markerfacecolor=NEW, ls="none", label="RC6"),
    ]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.972,0.94), frameon=False, ncol=2)

    longest = max(r["results"][n][v]["medianMs"] for r in reports for n in names for v in ("rc5","rc6"))
    for axis, report in zip(axes, reports, strict=True):
        axis.set_title(report["browser"].replace("chromium", "Chromium").replace("webkit", "WebKit"),
                       loc="left", color=INK, pad=12, weight="bold", size=12)
        axis.spines[["top","right","left"]].set_visible(False)
        axis.spines["bottom"].set_color("#a1ada7")
        axis.set_axisbelow(True)
        axis.grid(axis="x", color="#e6ece8", linewidth=0.7)
        axis.set_yticks(range(len(names)), labels=[CASES[n] for n in names])
        axis.tick_params(axis="y", length=0, pad=10, labelsize=10, labelcolor=INK)
        axis.tick_params(axis="x", length=3, labelsize=9, colors="#657068")
        axis.xaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
        axis.set_ylim(len(names)-0.5,-0.5)
        for i,name in enumerate(names):
            row = report["results"][name]
            old,new = row["rc5"]["medianMs"],row["rc6"]["medianMs"]
            axis.plot([old,new],[i+0.09,i-0.09],color="#9caf9f",linewidth=1.2)
            axis.plot(old,i+0.09,"o",markerfacecolor="white",markeredgecolor=OLD,markersize=6)
            axis.plot(new,i-0.09,"o",color=NEW,markersize=5.5)
            axis.text(1.02,i,f"{old:g} → {new:g}",ha="left",va="center",
                      transform=axis.get_yaxis_transform(),color=INK,size=8,clip_on=False)
        axis.set_xlim(0,longest*1.08)
    # Leave the numeric columns inside the PNG even on machines with wider digits.
    fig.subplots_adjust(right=0.88)
    fig.text(0.037,0.08,f"各ブラウザー・各原稿で {samples} ペア。初回を除外。48・120工程は閲覧モード、ほかは原寸の校正モード。",size=9,color="#4f6257")
    fig.savefig(output, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--evidence", type=Path, default=ROOT / "evidence/rc6")
    cli.add_argument("--output", type=Path, default=ROOT / "evidence/rc6/browser-latency.png")
    args = cli.parse_args()
    draw(args.evidence, args.output)
