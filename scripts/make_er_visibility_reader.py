"""Build the RC22 measured reader, preserving exact baseline and printed SVGs."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from browser_env import ROOT
from make_development_reader import portable
from make_paper_reader import CSS, JS, compare_link, paper_record
from make_readability_reader import TITLES
from make_routing_reader import EXTRA_CSS

BASELINE_CORE = 'd18d65609194276808168d1b627ebd3da0d09c0ca0ef52d2e4f16a3ead4f5b49'
REPORTED = {'er-audit-lr-preserve': ('paper-cases', '監査記録の関係名と背景を線の上下へ移し、「0件以上」の○と多重度の縦棒を読めるようにします。'), 'er-fulfillment-lr-preserve': ('paper-cases', '4つの表と属性の所属を保ち、A5本文幅118 mmと文字8 pt以上のまま、多重度を確かめます。'), 'er-fit-audit-rl': ('er-paper-fit-cases', '右から左へ読む原稿でも、関係名の背景が○と縦棒を覆わないことを確認します。'), 'er-fit-fulfillment-rl': ('er-paper-fit-cases', '配送の関係を反転し、作者の向きと多重度を保持します。'), 'er-fit-multiple-keys-lr': ('er-paper-fit-cases', '複数のキーの表記と属性の所属を保持し、関係名の退避が表の幅を増やさないことを確認します。'), 'er-fit-comments-lr': ('er-paper-fit-cases', '属性コメントを残した監査ERで、関係名と多重度を読み分けます。'), 'er-fit-styled-lr': ('er-paper-fit-cases', '作者の表の色を保ち、関係名と既存の背景を一緒に移します。'), 'er-fit-unbroken-lr': ('er-paper-fit-cases', '途中で切れない長い名前は文字を小さくせず、残る本文超過を診断します。')}
FOLDERS = ('er-visibility-cases',)
BASELINE_CASES = (*REPORTED, 'er-visible-long-label-lr', 'er-visible-parallel-lr')
WIDE_CSS = """
.card.feature.wide .art,.card.feature.wide .baseline-art{height:clamp(11rem,24vw,20rem);min-height:0}
.card.feature.wide .art p{margin:1rem 0}
"""


def manuscripts():
    rows, origins = [], {}

    def add(row, directory, focus=None):
        id_ = row['id']; path = directory / (id_ + '.mmd')
        assert path.is_file() and row['anchors'] and row['purpose'] and row['check'], ('incomplete manuscript', id_)
        if id_ in origins:
            # A reported case may also belong to the new corpus. A different
            # source reusing its ID is a catalogue error, not a duplicate card.
            assert origins[id_] == path.resolve(), ('conflicting manuscript id', id_)
            return
        origins[id_] = path.resolve()
        current = {**row, 'check': row['check'].replace('RC18', 'RC21')} if focus else row
        rows.append({**current, **({'focus': focus} if focus else {}), 'sourcePath': path})

    for id_, (folder, focus) in REPORTED.items():
        directory = ROOT / 'fixtures' / folder
        matches = [row for row in json.loads((directory / 'manifest.json').read_text())['cases'] if row['id'] == id_]
        assert len(matches) == 1, ('required reported manuscript', id_)
        add(matches[0], directory, focus)
    for folder in FOLDERS:
        directory = ROOT / 'fixtures' / folder
        for row in json.loads((directory / 'manifest.json').read_text())['cases']:
            add(row, directory)
    return rows



def build(record, artwork, baseline, baseline_artwork, output, dist):
    output.mkdir(parents=True,exist_ok=True); (output/'figures').mkdir(exist_ok=True)
    report=json.loads(record.read_text()); old_report=json.loads(baseline.read_text())
    assert report['coreSHA256']==sha256((dist/'zugumi.js').read_bytes()).hexdigest()
    assert old_report['coreSHA256']==BASELINE_CORE
    assert report['mode']=='proof' and old_report['mode']=='view'
    assert old_report['version']=='0.1.0-rc.21'
    for rec in (report,old_report): assert rec['theme']=='sumikei' and not rec['pageErrors'] and not rec['externalRequests']
    measured={r['id']:r for r in report['cases']}; old={r['id']:r for r in old_report['cases']}
    manifest=manuscripts(); cards=[]; payload={}
    for case in manifest:
        id_=case['id']; source=case['sourcePath'].read_text(); row=measured[id_]
        assert row['sourceSHA256']==sha256(source.encode()).hexdigest()
        papers={}; previous={}
        for size in ('A4','A5'):
            result=row['papers'][size]
            if result['ok']: assert sha256((artwork/result['svgFile']).read_bytes()).hexdigest()==result['svgSHA256']
            papers[size]=paper_record(id_,result,case.get('expectedDiagnostics',{}).get(size,[]),artwork,output,case.get('expectedWarnings',{}).get(size,[]))
            if id_ in BASELINE_CASES:
                before=old[id_]['papers'][size]; assert before['ok'] and old[id_]['sourceSHA256']==row['sourceSHA256']
                raw=(baseline_artwork/before['svgFile']).read_bytes(); assert sha256(raw).hexdigest()==before['svgSHA256']
                target=output/'figures'/('before-'+before['svgFile']); target.write_text(portable(raw.decode()))
                previous[size]={'image':'figures/'+target.name,'rawSHA256':sha256(raw).hexdigest(),'svgSHA256':sha256(target.read_bytes()).hexdigest(),'sourceSHA256':row['sourceSHA256'],'coreSHA256':BASELINE_CORE,'size':f"{before['reportedWidthPt']*25.4/72:.1f} × {before['reportedHeightPt']*25.4/72:.1f} mm",'font':f"最小文字 {before['minPt']:.1f} pt",'diagnostics':[d['message'] for d in before['diagnostics']]}
        selected=papers['A5']; payload[id_]={'type':case['type'],'title':case['title'],'search':' '.join([id_,case['title'],case['purpose'],source]),'papers':papers,'baseline':{},'baselineFigures':previous}
        image=f'<img src="{escape(selected["image"])}" loading="lazy" alt="{escape(case["title"])}">' if selected['image'] else f'<img hidden loading="lazy" alt="{escape(case["title"])}">'
        diagnostics=''.join(f'<p>{escape(t)}</p>' for t in selected['diagnostics'])
        comparison=''
        if previous:
            prev=previous['A5']
            comparison=f'''<details class="baseline"><summary>RC21と見比べる</summary><p class="baseline-note">同じ原稿・用紙・テーマで描いた修正前です。旧版が本文からはみ出す場合も、閲覧用として図を表示します。</p><div class="baseline-art"><img src="{escape(prev['image'])}" loading="lazy" alt="RC21の{escape(case['title'])}"></div><p class="baseline-measure">A5 ・ {escape(prev['size'])} ・ {escape(prev['font'])}</p><p class="baseline-diagnostics">{escape(' ／ '.join(prev['diagnostics']))}</p></details>'''
        focus=f'<p class="focus">{escape(case["focus"])}</p>' if case.get('focus') else ''
        measure=' ・ '.join(v for v in ['A5',selected['state'],selected.get('size'),selected.get('font')] if v)
        classes='card'+(' feature' if previous else '')+(' wide' if previous and case['type'] in ('stateDiagram-v2','erDiagram') else '')
        cards.append(f'''<article class="{classes}" id="{escape(id_)}"><div class="card-head"><p class="type">{escape(TITLES[case['type']])}</p><h2>{escape(case['title'])}</h2></div><p class="version-label">RC22</p><div class="art">{image}<p{(' hidden' if selected['image'] else '')}>{escape(selected['state'])}。下の診断を確認してください。</p></div><div class="body"><p class="measure">{escape(measure)}</p>{focus}<p>{escape(case['purpose'])}</p><p class="check">{escape(case['check'])}</p><p class="change changed" hidden></p><div class="note"{(' hidden' if not diagnostics else '')}>{diagnostics}</div><div class="actions"><a class="compare" href="{escape(compare_link(id_,'A5'))}">原稿と組版を比較</a><a class="save" href="{escape(selected['image'] or '#')}"{(' hidden' if not selected['image'] else '')}>単独SVG</a></div>{comparison}<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    script=JS.replace('const previous=record.baseline[paper.value];', '''const old=record.baselineFigures[paper.value], baseline=card.querySelector('.baseline');
    if (baseline && old) { baseline.querySelector('img').src=old.image; baseline.querySelector('.baseline-measure').textContent=[paper.value,old.size,old.font].join(' ・ '); baseline.querySelector('.baseline-diagnostics').textContent=old.diagnostics.join(' ／ '); }
    const previous=record.baseline[paper.value];''')
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c'); kinds=list(dict.fromkeys(c['type'] for c in manifest))
    options=''.join(f'<option value="{escape(k)}">{escape(TITLES[k])}</option>' for k in kinds)
    output.joinpath('index.html').write_text(f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ER図の関係名と多重度｜図組 Zugumi</title><style>{CSS}{EXTRA_CSS}{WIDE_CSS}</style></head><body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc21/index.html">前版のA5と文字の重なり</a></nav></header><main><div class="intro"><p class="release">Zugumi {escape(report['version'])}</p><h1>関係名と多重度を、重ねずに読む</h1><p>ER図の○・縦棒・多を示す枝と関係名の配置を確かめる{len(manifest)}原稿です。{len(BASELINE_CASES)}例はRC21との比較を開けます。</p><p>RC21では、マーカーがSVGに存在していても、関係名の白い背景が「0件以上」の○を隠す例がありました。今回は実際に採用したSVGを描き直し、背景が記号を覆わないことを確認します。文字幅より背景が狭く、先頭と末尾へ関係線が入り込む例も、関係名を移して改善しました。</p><p>自動組版では、安全に空きを確認できる水平な関係の名前と背景を上下へ移します。表・関係線・接続先・多重度・文字寸法を保持します。2本の水平な並行関係では、上の線の関係名は上側、下の線の関係名は下側に置きます。固定組版や対象外の構造には追加移動を行いません。用紙に収まらない原稿は診断を残します。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div><div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="多重度、左右の向き、関係名…" autocomplete="off"></label></div><p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。</p><div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。実寸PDFはブラウザーの印刷経路で作成し、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main><script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest),'manuscripts',len(BASELINE_CASES),'comparisons',output/'index.html')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name,default in [('record','evidence/rc22/cases/current-chromium.json'),('artwork','evidence/rc22/cases/current-svg'),('baseline','evidence/rc22/cases/before-chromium.json'),('baseline-artwork','evidence/rc22/cases/before-svg'),('output','evidence/rc22'),('dist','dist')]:p.add_argument('--'+name,type=Path,default=ROOT/default)
    a=p.parse_args();build(a.record,a.artwork,a.baseline,a.baseline_artwork,a.output,a.dist)
