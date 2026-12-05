"""Plot measured end-to-end rendering times on two independently labelled axes."""

import json
import subprocess

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib import font_manager

from browser_env import ROOT


def draw():
    evidence = ROOT / "evidence"
    rows = json.loads((evidence / "performance.json").read_text())["measurements"]
    path = subprocess.check_output(
        ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
    )
    font_manager.fontManager.addfont(path)
    plt.rcParams.update(
        {
            "font.family": font_manager.FontProperties(fname=path).get_name(),
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.unicode_minus": False,
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(12.3, 4.15), dpi=130)
    fig.patch.set_facecolor("#f5f5ef")
    fig.subplots_adjust(left=0.11, right=0.97, bottom=0.21, top=0.70, wspace=0.48)
    fig.text(
        0.04,
        0.93,
        "A5フローチャートの描画時間",
        fontsize=19,
        weight="bold",
        color="#20352c",
    )
    fig.text(
        0.04,
        0.83,
        "同じ完成候補のブラウザー内計測　｜　● 中央値　 ◆ 95パーセンタイル",
        fontsize=10,
        color="#384b40",
    )
    for ax, data, labels, title in [
        (
            axes[0],
            rows[:3],
            ["印刷向け", "Mermaid 標準", "Beautiful"],
            f"代表原稿の3方式　各{rows[0]['samples']}回",
        ),
        (
            axes[1],
            rows[3:],
            ["50ノード", "100ノード", "300ノード"],
            f"印刷向けの直列図　各{rows[3]['samples']}回",
        ),
    ]:
        ax.set_facecolor("#f5f5ef")
        ax.set_title(title, loc="left", fontsize=12, pad=10)
        for y, item in enumerate(data):
            a = item["medianMs"]
            b = item["p95Ms"]
            ax.plot([a, b], [y, y], color="#809b8c", linewidth=2)
            ax.plot(a, y, "o", ms=6, color="#235c45")
            ax.plot(b, y, "D", ms=5, color="#a35d2b")
            ax.annotate(
                f"{a:g}",
                (a, y),
                xytext=(-2, 10),
                textcoords="offset points",
                ha="center",
                fontsize=9,
                color="#235c45",
            )
            ax.annotate(
                f"{b:g}",
                (b, y),
                xytext=(1, -17),
                textcoords="offset points",
                ha="center",
                fontsize=9,
                color="#8a4518",
            )
        ax.set_yticks(range(len(labels)), labels, fontsize=10)
        ax.set_ylim(2.53, -0.55)
        ax.set_xlim(0, max(item["p95Ms"] for item in data) * 1.14)
        ax.set_xlabel("描画時間（ms）", fontsize=9)
        ax.grid(axis="x", color="#c1c9bf", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.tick_params(axis="y", length=0, pad=6)
        ax.tick_params(axis="x", labelsize=8)
        ax.spines["bottom"].set_color("#9baa9f")
    fig.text(
        0.04,
        0.035,
        "Chromium 158、Noto CJK JP。各条件3ページで実行。初回描画を除く。左右で横軸の範囲が異なる。",
        fontsize=9,
        color="#486050",
    )
    fig.savefig(
        evidence / "review/render-performance.png", facecolor=fig.get_facecolor()
    )
    plt.close(fig)


if __name__ == "__main__":
    draw()
