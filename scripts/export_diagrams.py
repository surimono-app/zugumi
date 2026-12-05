"""複数のMermaid原稿をオフラインで組み、全判型のSVGを一つのZIPに保存する。"""

import argparse
from hashlib import sha256
from html import escape
import json
from math import ceil, isfinite
import os
import string
import struct
from pathlib import Path
import sys
from tempfile import TemporaryDirectory, NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PNG_SCALE = 2
PNG_MAX_PIXELS = 32_000_000
PNG_MAX_SIDE = 16_384

RENDER = """async a => {
  const api = globalThis.Zugumi;
  const preview = globalThis.ZugumiPreviewFonts;
  const additionalFonts = await preview.ready;
  let theme = a.themeDocument ?? undefined;
  if (a.explicitTheme && !theme) {
    if (a.theme === 'shiokaze') theme = ZugumiCatalog.external;
    else if (Object.hasOwn(api.builtinThemes, a.theme)) theme = api.builtinThemes[a.theme];
    else throw Error('指定したテーマがありません: ' + a.theme);
  }
  let fold = a.paperFold;
  const foldDetails = [a.paperFoldLanes, a.paperFoldStyle, a.paperFoldWhen];
  if (fold === undefined && foldDetails.some(value => value !== undefined)) {
    const author = a.useManuscriptOptions === false ? undefined : api.readManuscriptOptions(a.source,api.paperPreset(a.size));
    if (author?.ok) fold = author.value.options.paperFold;
    fold ??= a.paperFoldLanes === undefined ? 'auto' : 'branches';
  }
  const r = await api.renderDiagram({
    source: a.source, engine: a.engine, theme, appearance: a.appearance,
    paper: api.paperPreset(a.size), mode: a.mode, mermaid: globalThis.mermaid,
    paperFit: a.paperFit, minFontSizePt: a.minFontSizePt,
    useManuscriptOptions: a.useManuscriptOptions,
    paperFold: fold, paperFoldWhen: a.paperFoldWhen,
    paperFoldStyle: a.paperFoldStyle, paperFoldLanes: a.paperFoldLanes,
    additionalFonts, checkGlyphs: preview.checkGlyphs, allowFontFallback: true,
    allowOverflow: a.mode === 'view', allowThemeDifferences: [
      'groupHeader','colors.band','colors.accent','sizes.paddingPt','sizes.edgePaddingPt'
    ]
  });
  if (!r.ok) return {ok:false,diagnostics:r.diagnostics};
  const root = new DOMParser().parseFromString(r.svg,'image/svg+xml').documentElement;
  const fontAssets = preview.exportFonts(root,r.fonts);
  return {
    ok:true, svg:preview.standalone(r.svg,r.fonts,root,fontAssets), fits:r.fits, fontAssets,
    engine:r.engine, theme:r.theme, fonts:r.fonts,
    ...(r.layout?.printFit ? {printFit: r.layout.printFit} : {}),
    ...(r.layout?.fold ? {fold:r.layout.fold} : {}),
    ...(r.nativeLayout ? {nativeLayout:r.nativeLayout} : {}),
    widthPt:r.placement.after.widthPt, heightPt:r.placement.after.heightPt,
    diagnostics:r.diagnostics
  };
}"""


class ExportFailure(ValueError):
    pass


def png_size_error(width_pt, height_pt):
    # Playwright encloses the element in integer CSS pixels, then captures
    # at device scale. Rounding once at the very end can underestimate a side.
    css_size = (width_pt * (96 / 72), height_pt * (96 / 72))
    if not all(isfinite(side) and side > 0 for side in css_size):
        return {"code": "png-size-limit", "path": "png", "message": "PNGの正の寸法を計算できません。--png を外してSVGを書き出してください。"}
    width, height = (ceil(side) * PNG_SCALE for side in css_size)
    if max(width, height) <= PNG_MAX_SIDE and width * height <= PNG_MAX_PIXELS:
        return None
    return {
        "code": "png-size-limit",
        "path": "png",
        "message": (
            f"2倍PNGの予定寸法は {width:,} × {height:,} px（{width * height:,}画素）です。"
            f"上限は長辺 {PNG_MAX_SIDE:,} px、総画素数 {PNG_MAX_PIXELS:,} です。"
            "--png を外してSVGを書き出すか、原稿を複数の図に分けてください。"
        ),
    }


def add_png(page, result):
    error = png_size_error(result["widthPt"], result["heightPt"])
    if error:
        return {"ok": False, "diagnostics": [error]}
    page.evaluate(
        """svg => {
      let holder=document.getElementById('export-image');
      if(!holder) {
        holder=document.createElement('div');
        holder.id='export-image';
        holder.style.cssText='width:max-content;height:max-content;line-height:0;background:white';
        document.body.append(holder);
      }
      const parsed = new DOMParser().parseFromString(svg,'image/svg+xml').documentElement;
      holder.replaceChildren(document.importNode(parsed,true));
    }""",
        result["svg"],
    )
    page.evaluate("document.fonts.ready")
    png = page.locator("#export-image").screenshot(
        animations="disabled", timeout=120000
    )
    result["pngBytes"] = png
    result["pngPixels"] = list(struct.unpack(">II", png[16:24]))
    return result


def write_markdown(package, documents, papers):
    # File names are manuscript titles. Escape Markdown punctuation so a title
    # containing brackets or a newline cannot introduce another image or link.
    punctuation = {ord(c): "\\" + c for c in string.punctuation}
    for paper in papers:
        lines = [f"# {paper} 工程図集", ""]
        for index, doc in enumerate(documents, 1):
            name = " ".join(Path(doc["name"]).stem.split()).translate(punctuation)
            drawing = next(page for page in doc["pages"] if page["paper"] == paper)
            lines.extend([f"## {name}", "", f"![工程図 {index}]({drawing['file']})", ""])
        package.writestr(f"paper-{paper}.md", "\n".join(lines))


def batch_index(documents, settings, papers=()):
    cards = []
    for doc in documents:
        links = []
        for page in doc["pages"]:
            size = page["paper"]
            state = "本文領域内" if page["fits"] else "本文領域を超過"
            png = (
                f'　<a href="{page["pngFile"]}">PNG</a>' if page.get("pngFile") else ""
            )
            links.append(
                f'<li><a href="{page["file"]}">{size}のSVG</a>{png}　{state}</li>'
            )
        cards.append(
            f"<section><h2>{escape(doc['name'])}</h2><ul>{''.join(links)}</ul></section>"
        )
    markdown = ""
    if settings.get("markdown"):
        links = [f'<a href="paper-{p}.md">{p}のMarkdown</a>' for p in papers]
        markdown = "<p>配置済みの図を参照する原稿　" + "　".join(links) + "</p>"
    policy = "校正" if settings.get("mode") == "proof" else "閲覧"
    return f"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>図組｜一括出力した紙面</title>
<style>:root{{font:16px/1.65 system-ui,'Hiragino Sans','Yu Gothic',sans-serif;color:#17332b;background:#f5f5ef}}
body{{max-width:54rem;margin:2rem auto;padding:0 1rem}}h1{{font-family:'Hiragino Mincho ProN',serif}}
h2{{font-size:1.16rem;overflow-wrap:anywhere}}section{{background:white;border-block-start:2px solid #294f41;padding:0 1rem .7rem;margin:1rem 0}}
a{{color:#17553d;text-underline-offset:.18em}}li{{margin:.4rem 0}}</style>
<main><h1>一括出力した紙面</h1><p>{policy}　／　{len(documents)}原稿</p>{markdown}{"".join(cards)}</main>
<footer><a href="manifest.json">出力寸法・使用書体・診断を確認する（JSON）</a></footer></html>"""


def write_batch(inputs, papers, output, settings, render):
    if any(p.resolve() == output.resolve() for p in inputs):
        raise ValueError("入力原稿と出力ZIPに同じファイルを指定できません。")
    documents = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as handle:
        tmp = Path(handle.name)
    try:
        with ZipFile(tmp, "w", compression=ZIP_DEFLATED) as package:
            for index, path in enumerate(inputs, 1):
                raw = path.read_bytes()
                source = raw.decode("utf-8-sig")
                pages = []
                for paper in papers:
                    result = render(source, paper)
                    if not result["ok"]:
                        messages = "\n".join(
                            f"{d['code']} [{d['path']}] {d['message']}"
                            for d in result["diagnostics"]
                        )
                        raise ExportFailure(f"{path.name} ({paper}) {messages}")
                    target = f"diagrams/{index:03}/{paper}.svg"
                    image = result["svg"].encode("utf-8")
                    package.writestr(target, image)
                    png_record = {}
                    if "pngBytes" in result:
                        png_name = f"diagrams/{index:03}/{paper}.png"
                        png = result["pngBytes"]
                        package.writestr(png_name, png)
                        png_record = {
                            "pngFile": png_name,
                            "pngSHA256": sha256(png).hexdigest(),
                        }
                    pages.append(
                        {
                            **{
                                k: v
                                for k, v in result.items()
                                if k not in ("ok", "svg", "pngBytes")
                            },
                            **png_record,
                            "paper": paper,
                            "file": target,
                            "svgSHA256": sha256(image).hexdigest(),
                        }
                    )
                documents.append(
                    {
                        "name": path.name,
                        "sourceSHA256": sha256(raw).hexdigest(),
                        "pages": pages,
                    }
                )
            if settings.get("markdown"):
                write_markdown(package, documents, papers)
            package.writestr("index.html", batch_index(documents, settings, papers))
            manifest = {**settings, "documents": documents}
            package.writestr(
                "manifest.json",
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            )
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    return documents


def export(args):
    from playwright.sync_api import sync_playwright

    if args.theme_json and args.theme_json.resolve() == args.output.resolve():
        raise ValueError("外部テーマ原本と出力ZIPに同じファイルを指定できません。")
    appearance = json.loads(args.appearance) if args.appearance else {}
    if not isinstance(appearance, dict):
        raise ValueError("--appearance にはJSONオブジェクトを指定してください。")
    theme_bytes = args.theme_json.read_bytes() if args.theme_json else None
    theme_doc = (
        json.loads(theme_bytes.decode("utf-8-sig")) if theme_bytes is not None else None
    )
    if args.theme_json and not isinstance(theme_doc, dict):
        raise ValueError("外部テーマにはJSONオブジェクトを指定してください。")
    scripts = [
        "comparison/vendor/mermaid-12.2.0.min.js",
        "dist/beautiful-1.1.3.js",
        "dist/zugumi.js",
        "comparison/catalog.js",
        "comparison/font-data.js",
        "comparison/fonts.js",
    ]
    papers = ("A4", "A5") if args.paper == "both" else (args.paper,)
    settings = {
        "engine": args.engine,
        "mode": args.mode,
        "theme": theme_doc.get("id") if args.theme_json else (args.theme or "sumikei"),
        "appearance": appearance,
    }
    if args.paper_fit is not None:
        settings["paperFit"] = args.paper_fit
    if args.min_font_pt is not None:
        if not (7 <= args.min_font_pt <= 12):
            raise ValueError("--min-font-pt には7〜12 ptの値を指定してください。")
        settings["minFontSizePt"] = args.min_font_pt
    if args.paper_fold_lanes is not None and not (
        2 <= args.paper_fold_lanes <= 2**53 - 1
    ):
        raise ValueError("--paper-fold-lanes には2以上の安全な整数を指定してください。")
    if args.ignore_manuscript_options:
        settings["useManuscriptOptions"] = False
    fold_options = {
        "paperFoldWhen": args.paper_fold_when,
        "paperFoldStyle": args.paper_fold_style,
        "paperFoldLanes": args.paper_fold_lanes,
    }
    specified = {key: value for key, value in fold_options.items() if value is not None}
    if specified and args.paper_fold == "off":
        raise ValueError(
            "--paper-fold off と段数・読み順・折り返し条件は併用できません。"
        )
    if args.engine != "print" and (specified or args.paper_fold not in (None, "off")):
        raise ValueError("折り返しを指定する場合は --engine print を指定してください。")
    if args.paper_fold is not None:
        settings["paperFold"] = args.paper_fold
    settings.update(specified)
    if args.markdown:
        settings["markdown"] = True
    if theme_bytes is not None:
        settings["externalThemeSHA256"] = sha256(theme_bytes).hexdigest()
    with (
        TemporaryDirectory(prefix="zugumi-export-") as directory,
        sync_playwright() as runtime,
    ):
        local = Path(directory) / "render.html"
        script_tags = []
        for name in scripts:
            path = ROOT / name
            if not path.is_file():
                raise FileNotFoundError(
                    f"描画資材が見つかりません。配布ZIPを展開するか、bun run build を実行してください。 {name}"
                )
            script_tags.append(f'<script src="{path.as_uri()}"></script>')
        local.write_text(
            '<!doctype html><html lang="ja"><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src file:; '
            "style-src 'unsafe-inline'; font-src data:; img-src data: blob:; connect-src 'none'\">"
            + "".join(script_tags)
            + "<body></body></html>",
            encoding="utf-8",
        )
        browser = runtime.chromium.launch(executable_path=args.browser_executable)
        context = browser.new_context(
            offline=True,
            locale="ja-JP",
            service_workers="block",
            device_scale_factor=PNG_SCALE if args.png else 1,
        )
        try:
            page = context.new_page()
            page.goto(local.as_uri(), wait_until="load")
            version = page.evaluate("globalThis.Zugumi.version")

            def render(source, size):
                result = page.evaluate(
                    RENDER,
                    {
                        **settings,
                        "themeDocument": theme_doc,
                        "explicitTheme": args.theme_json is not None or args.theme is not None,
                        "source": source,
                        "size": size,
                    },
                )

                if args.png and result["ok"]:
                    return add_png(page, result)
                return result

            return write_batch(
                args.inputs,
                papers,
                args.output,
                {"version": version, **settings},
                render,
            )
        finally:
            context.close()
            browser.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "inputs", type=Path, nargs="+", help="UTF-8 の .mmd 原稿。入力順に収録"
    )
    p.add_argument(
        "-o", "--output", type=Path, required=True, help="全件成功時に更新するZIP"
    )
    p.add_argument(
        "--png",
        action="store_true",
        help=f"原寸SVGに加えて白背景・2倍のPNGを同梱（長辺{PNG_MAX_SIDE:,}px・{PNG_MAX_PIXELS:,}画素まで）",
    )
    p.add_argument("--paper", choices=("A4", "A5", "both"), default="both")
    p.add_argument(
        "--engine", choices=("print", "mermaid", "beautiful"), default="print"
    )
    p.add_argument("--mode", choices=("proof", "view"), default="proof")
    p.add_argument("--ignore-manuscript-options",action="store_true",help="原稿内の組版指定を外してコマンドの条件で出力")
    p.add_argument("--paper-fit", choices=("auto","fixed"), help="紙面に合わせて自動調整するか、指定寸法を維持するか")
    p.add_argument("--min-font-pt",type=float,help="自動調整時の工程名・見出し文字の下限（7〜12 pt）")
    p.add_argument("--paper-fold", choices=("off", "auto", "linear", "branches"),
                   help="印刷図の折り返し。auto は実寸から判断、linear は一本道、branches は分岐も対象")
    p.add_argument("--paper-fold-when", choices=("overflow", "elongated"),
                   help="用紙超過時、または原寸で収まる細長い図も対象")
    p.add_argument("--paper-fold-style", choices=("auto", "snake", "return"),
                   help="先頭に戻る（既定）、自動選択、蛇行から選択")
    p.add_argument("--paper-fold-lanes", type=int,
                   help="手動で正確な行数・列数を指定（2以上）。成立しない場合は診断を記録")
    p.add_argument("--markdown", action="store_true",
                   help="用紙ごとに同梱SVGを参照するMarkdown原稿を追加")
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--theme", help="原稿に指定したテーマを上書き。両方を省略した場合は sumikei"
    )
    group.add_argument("--theme-json", type=Path, help="外部テーマJSONファイル")
    p.add_argument("--appearance", help='例: \'{"rulePt":0.8,"edgeFinish":"round"}\'')
    p.add_argument(
        "--browser-executable",
        default=os.environ.get("ZUGUMI_CHROMIUM"),
        help="使用するローカルのChromium実行ファイル",
    )
    args = p.parse_args()
    try:
        if args.output.suffix.lower() != ".zip":
            raise ValueError("出力ファイル名には .zip を指定してください。")
        result = export(args)
    except Exception as err:
        # Playwright is an optional authoring tool. Its own error includes the
        # installation or launch details needed on the reader's platform.
        p.exit(1, str(err) + "\n")
    print(
        f"{len(result)} 原稿、{sum(len(d['pages']) for d in result)} 枚のSVGを保存しました。 {args.output}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
