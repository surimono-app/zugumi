"""A/B check of the ink protected by the print-only node geometry."""

import base64
import io
import subprocess
from pathlib import Path

import host_roundtrip_driver as driver
from host_roundtrip_pixels import measure
from PIL import Image, ImageDraw, ImageFont


def capture_ab(page, output=None):
    width, height = driver.PAPER["A5"]
    pages, index = driver.read_upstream()
    outcome = []
    crops = []
    region = None
    for protected in [False, True]:
        driver.reset_page(page, width)
        attempt = driver.mount(
            page, driver.chain(48), width, height, engine="beautiful"
        )
        assert attempt["ok"], attempt
        # Isolate the node-border regression at its original cut. Endpoint
        # guards have their own direct pixel test and would move this cut.
        page.locator(".mermaid-block [data-zugumi-marker-guard]").evaluate_all(
            "(guards) => guards.forEach(guard => guard.remove())"
        )
        guards = page.locator(".mermaid-block [data-zugumi-ink-guard]")
        assert guards.count() == 48, guards.count()
        if not protected:
            guards.evaluate_all("(nodes)=>nodes.forEach(node=>node.remove())")
        pieces = driver.fit(page, pages, width, height)
        assert driver.finish(page)[0]["ok"]
        actual = driver.source_index(page, index, width)
        assert len(actual) == 1 and "data-zugumi-ink-guard" not in actual[0]["svg"]
        comparison = measure(
            page, actual[0]["svg"], capture=bool(output), region=region
        )
        selected = comparison.pop("selected", None)
        if selected:
            region = selected["region"]
            crops.append(
                {
                    key: Image.open(
                        io.BytesIO(base64.b64decode(selected[key]))
                    ).convert("RGB")
                    for key in ("original", "control", "actual")
                }
            )
        outcome.append(
            {"protectionEnabled": protected, "strips": pieces[0], **comparison}
        )
    assert outcome[0]["pruneCount"] > 0, outcome
    assert outcome[1]["pruneCount"] == 0, outcome
    if output:
        draw_comparison(output / "ink-at-the-cut.png", crops, outcome)
    return outcome


def draw_comparison(path, images, result):
    width = 1150
    sheet = Image.new("RGB", (width, 512), "#f4f3ec")
    text = ImageDraw.Draw(sheet)
    fontpath = Path(
        subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Noto Sans CJK JP"], text=True
        )
    )
    font = lambda size: ImageFont.truetype(str(fontpath), size, index=0)
    text.text(
        (28, 20), "改ページ位置で、節点の上罫を保つ", font=font(32), fill="#20332a"
    )
    text.text(
        (30, 79),
        "Beautiful の48工程図。外枠上の同じ領域を拡大し、選択した帯を原図の位置に戻して比較。",
        font=font(17),
        fill="#4b6255",
    )
    specimens = [
        ("保存できる原図", images[0]["original"], "基準になる帯付近の原図"),
        ("保護前", images[0]["actual"], "節点の外に出た罫線を切る"),
        ("保護後", images[1]["actual"], "罫の外側にも余白を取って切る"),
    ]
    for i, (title, img, desc) in enumerate(specimens):
        x = 30 + i * 374
        text.text((x, 142), title, font=font(24), fill="#253c30")
        # Crop a central slice to make the thin antialiased border readable.
        x0 = max(0, (img.width - 87) // 2)
        crop = img.crop((x0, 0, x0 + 87, img.height))
        big = crop.resize((348, crop.height * 4), Image.Resampling.NEAREST)
        sheet.paste(big, (x, 190))
        text.rectangle(
            (x, 190, x + big.width - 1, 190 + big.height - 1), outline="#c6ccbf"
        )
        text.text((x, 393), desc, font=font(17), fill="#4b6255")
    delta = result[0]["pruneCount"]
    text.text(
        (30, 461),
        f"12帯の全体で、帯の不要要素を除去したことで変わった画素数　保護前 {delta:,} → 保護後 0",
        font=font(19),
        fill="#20332a",
    )
    sheet.save(path)
