"""Measure the additional Surimono preparation stages with frozen local assets."""

import argparse
import hashlib
import math
import statistics
from pathlib import Path

from browser_env import (
    FIELD,
    ROOT,
    browser_session,
    bundle_hashes,
    clean_consumer,
    write_json,
)
from host_roundtrip_driver import PAPER, UPSTREAM, UPSTREAM_SHA, chain, read_upstream


def timing_script():
    fit, export = read_upstream()
    return (
        """async ({source, printWidth, pageHeight}) => {
          document.body.className='surimono format-markdown';
          document.documentElement.style.width=printWidth+'px';
          const section=document.createElement('div');section.className='mermaid-block';
          const pre=document.createElement('pre');pre.className='mermaid-source';pre.textContent=source;
          section.append(pre);document.body.replaceChildren(section);
          globalThis.surimonoCheckedDiagrams=new Set();
          globalThis.surimonoRenderedDiagrams=new Set();
          const start=performance.now();
          const attempt=await ZugumiSurimono.renderBlock(pre,{widthPx:printWidth,heightPx:pageHeight,
            request:{mermaid,engine:'print',mode:'proof',availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']}});
          const mounted=performance.now();
          if(!attempt.ok)throw new Error(JSON.stringify(attempt.diagnostics));
          const copyBudget=150000,slices=true,keepsLeads=false;
          (()=>{\n"""
        + fit
        + """\n})();
          const fitted=performance.now();
          const result=ZugumiSurimono.finishPlacement(attempt);
          const verified=performance.now();
          if(!result.ok)throw new Error(JSON.stringify(result.diagnostics));
          const index=JSON.parse((()=>{\n"""
        + export
        + """\n})());
          const indexed=performance.now();
          if(index.length!==1)throw new Error('Original diagram was not indexed once');
          return {renderAndMountMs:mounted-start,fitPagesMs:fitted-mounted,
            verifyPlacementMs:verified-fitted,collectExportMs:indexed-verified,
            hostAfterMountMs:indexed-mounted,totalMs:indexed-start,strips:result.strips};
        }"""
    )


def summarize(records):
    keys = [key for key in records[0] if key.endswith("Ms")]
    metrics = {}
    for key in keys:
        values = sorted(sample[key] for sample in records)
        metrics[key] = {
            "median": round(statistics.median(values), 3),
            "p95": round(values[math.ceil(0.95 * len(values)) - 1], 3),
        }
    return metrics


def draw_chart(destination):
    import json
    import subprocess

    from PIL import Image, ImageDraw, ImageFont

    records = {
        name: json.loads(
            (ROOT / f"evidence/host-roundtrip-performance-{name}.json").read_text()
        )
        for name in ("chromium", "webkit")
    }
    paper = Image.new("RGB", (1170, 505), "#f3f3ec")
    draw = ImageDraw.Draw(paper)
    face = Path(
        subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
        )
    )

    def font(size):
        return ImageFont.truetype(str(face), size, index=0)

    draw.text(
        (30, 17),
        "描画後、改ページと原図の保存準備にかかる時間",
        font=font(30),
        fill="#23382e",
    )
    draw.text(
        (32, 73),
        "A5・印刷向け。図を配置してから、帯分割・実寸の検査・保存索引の作成まで。各30標本、共有Linux環境。",
        font=font(16),
        fill="#465c50",
    )
    plot_left, plot_right = 303, 866

    def xpos(ms):
        return plot_left + math.log10(ms / 2) / math.log10(1500 / 2) * (
            plot_right - plot_left
        )

    for ms in [2, 10, 50, 200, 1000]:
        x = xpos(ms)
        draw.line((x, 145, x, 427), fill="#d4dacd", width=1)
        draw.text((x, 112), f"{ms:,} ms", font=font(14), fill="#526358", anchor="ma")
    draw.text((919, 111), "中央値    /    95%点", font=font(16), fill="#526358")
    for group, (key, title) in enumerate(
        [
            ("field-notes-14", "14ノード・1帯"),
            ("chain-48", "48ノード・5帯"),
            ("chain-120", "120ノード・11帯"),
        ]
    ):
        y = 168 + group * 94
        draw.text((32, y + 8), title, font=font(19), fill="#253b31")
        for index, (name, color, label) in enumerate(
            [("chromium", "#14765f", "Chromium"), ("webkit", "#8c5828", "WebKit")]
        ):
            pos = y + index * 32
            value = records[name]["cases"][key]["warm"]["hostAfterMountMs"]
            median, p95 = value["median"], value["p95"]
            start, end = xpos(median), xpos(p95)
            draw.text((180, pos - 10), label, font=font(15), fill=color)
            draw.line((start, pos, end, pos), fill=color, width=4)
            draw.ellipse((start - 5, pos - 5, start + 5, pos + 5), fill=color)
            draw.line((end, pos - 6, end, pos + 6), fill=color, width=2)
            draw.text(
                (919, pos - 12),
                f"{median:,.2f}  /  {p95:,.1f} ms",
                font=font(16),
                fill=color,
            )
    draw.text(
        (32, 455),
        "対数目盛。丸は中央値、縦線は95%点。PDF生成とスクリーンショットは計測対象外。",
        font=font(15),
        fill="#526358",
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    paper.save(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--sessions", type=int, default=3)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--chart", type=Path, help="Draw the comparison from both saved reports"
    )
    args = parser.parse_args()
    if args.chart:
        draw_chart(args.chart)
        return
    if not args.report:
        parser.error("--report is required when measuring")
    if min(args.repeats, args.sessions) < 1:
        parser.error("sessions and repeats must be positive")
    bridge = ROOT / "dist/surimono-bridge.js"
    scripts = timing_script()
    paper_width, paper_height = PAPER["A5"]
    cases = {"field-notes-14": FIELD, "chain-48": chain(48), "chain-120": chain(120)}
    output = {}
    with browser_session(strict=args.strict_environment, engine=args.browser) as (
        context,
        env,
        network,
    ):
        context.set_default_navigation_timeout(90_000)
        for name, source in cases.items():
            sessions = []
            for _ in range(args.sessions):
                with clean_consumer(context) as page:
                    page.emulate_media(media="print")
                    page.add_style_tag(
                        content=(UPSTREAM / "common.css").read_text()
                        + "\n"
                        + (UPSTREAM / "paper.css").read_text()
                    )
                    page.evaluate(bridge.read_text())
                    errors = []
                    page.on(
                        "pageerror",
                        lambda error, errors=errors: errors.append(str(error)),
                    )
                    spec = {
                        "source": source,
                        "printWidth": paper_width,
                        "pageHeight": paper_height,
                    }
                    cold = page.evaluate(scripts, spec)
                    samples = [
                        page.evaluate(scripts, spec) for _ in range(args.repeats)
                    ]
                    assert not errors, errors
                    assert {sample["strips"] for sample in [cold, *samples]} == {
                        cold["strips"]
                    }
                    sessions.append({"cold": cold, "warm": samples})
            all_warm = [sample for session in sessions for sample in session["warm"]]
            output[name] = {
                "strips": all_warm[0]["strips"],
                "warmSamples": len(all_warm),
                "warm": summarize(all_warm),
                "sessions": sessions,
            }
            print(name, output[name]["warm"], flush=True)
        assert not network, network
    write_json(
        args.report,
        {
            "upstreamCommit": UPSTREAM_SHA,
            "environment": env,
            "bundleSHA256": bundle_hashes(),
            "bridgeSHA256": hashlib.sha256(bridge.read_bytes()).hexdigest(),
            "measurement": "Browser performance.now inside the retained page. The first sample of each fresh page is recorded as cold and excluded from warm results. The host-after-mount interval includes fixed Surimono fitPages, physical-size checks and serialization of its export index. PDF generation and screen captures are excluded.",
            "sessionsPerCase": args.sessions,
            "warmPerSession": args.repeats,
            "cases": output,
            "externalRequests": network,
        },
    )


if __name__ == "__main__":
    main()
