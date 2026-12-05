"""Build the RC18 measured reader, preserving exact baseline and printed SVGs."""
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

BASELINE_CORE = 'fc19a5d282eb6f5f2f2395125bfb35ae6b8ce4b655c8607eadffcf0d3ec99a70'
REPORTED = {
    'state-review-lr-preserve': ('paper-cases', '指定した左右方向を保ち、状態名と遷移条件に使う幅を調整します。'),
    'er-audit-lr-preserve': ('paper-cases', '属性名・型・キーと接続の意味を保ち、説明列と関係線に使う幅を調整します。'),
    'er-fulfillment-lr-preserve': ('paper-cases', '指定方向を保つ長いER図で、表の列間隔と属性説明の改行を比較します。'),
    'native-twelve-fragments': ('native-refinement-cases', '12参加者の名前を二字ずつ保ち、短いメッセージと条件の見出しへ横幅を配分します。'),
    'c4-colour-with-auto-caption': ('c4-refinement-cases', '作者が指定した色を保ち、位置を指定していない接続名を箱から離して配置します。'),
    'request-path': ('system-design', '保存から分かれる線と、配送ワーカーから発送通知へ向かう線の直線性を維持します。'),
    'japanese-review-labels': ('quality-cases', '再調査から上段へ戻る線が、読み進む方向の下端から出ることを確認します。'),
}
FOLDERS = ('state-refinement-cases', 'er-refinement-cases', 'sequence-refinement-cases', 'c4-refinement-cases')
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
        rows.append({**row, **({'focus': focus} if focus else {}), 'sourcePath': path})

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
    assert old_report['version']=='0.1.0-rc.17'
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
            if id_ in REPORTED:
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
            comparison=f'''<details class="baseline"><summary>RC17と見比べる</summary><p class="baseline-note">同じ原稿・用紙・テーマで描いた修正前です。旧版が本文からはみ出す場合も、閲覧用として図を表示します。</p><div class="baseline-art"><img src="{escape(prev['image'])}" loading="lazy" alt="RC17の{escape(case['title'])}"></div><p class="baseline-measure">A5 ・ {escape(prev['size'])} ・ {escape(prev['font'])}</p><p class="baseline-diagnostics">{escape(' ／ '.join(prev['diagnostics']))}</p></details>'''
        focus=f'<p class="focus">{escape(case["focus"])}</p>' if case.get('focus') else ''
        measure=' ・ '.join(v for v in ['A5',selected['state'],selected.get('size'),selected.get('font')] if v)
        classes='card'+(' feature' if previous else '')+(' wide' if previous and case['type'] in ('stateDiagram-v2','erDiagram') else '')
        cards.append(f'''<article class="{classes}" id="{escape(id_)}"><div class="card-head"><p class="type">{escape(TITLES[case['type']])}</p><h2>{escape(case['title'])}</h2></div><p class="version-label">RC18</p><div class="art">{image}<p{(' hidden' if selected['image'] else '')}>{escape(selected['state'])}。下の診断を確認してください。</p></div><div class="body"><p class="measure">{escape(measure)}</p>{focus}<p>{escape(case['purpose'])}</p><p class="check">{escape(case['check'])}</p><p class="change changed" hidden></p><div class="note"{(' hidden' if not diagnostics else '')}>{diagnostics}</div><div class="actions"><a class="compare" href="{escape(compare_link(id_,'A5'))}">原稿と組版を比較</a><a class="save" href="{escape(selected['image'] or '#')}"{(' hidden' if not selected['image'] else '')}>単独SVG</a></div>{comparison}<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    script=JS.replace('const previous=record.baseline[paper.value];', '''const old=record.baselineFigures[paper.value], baseline=card.querySelector('.baseline');
    if (baseline && old) { baseline.querySelector('img').src=old.image; baseline.querySelector('.baseline-measure').textContent=[paper.value,old.size,old.font].join(' ・ '); baseline.querySelector('.baseline-diagnostics').textContent=old.diagnostics.join(' ／ '); }
    const previous=record.baseline[paper.value];''')
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c'); kinds=list(dict.fromkeys(c['type'] for c in manifest))
    options=''.join(f'<option value="{escape(k)}">{escape(TITLES[k])}</option>' for k in kinds)
    output.joinpath('index.html').write_text(f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>小さな紙面の設計図の見本帳｜図組 Zugumi</title><style>{CSS}{EXTRA_CSS}{WIDE_CSS}</style></head><body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc17/index.html">改行・循環・多人数</a></nav></header><main><div class="intro"><p class="release">Zugumi {escape(report['version'])}</p><h1>A5の設計図を整える</h1><p>状態遷移図、ER図、シーケンス図、C4図を中心に、本文幅・高さと文字の読みやすさを確かめる{len(manifest)}原稿です。先頭の{len(REPORTED)}例はRC17との比較を開けます。</p><p>原稿の意味、指定した向きと配置、文字の下限を保ち、表の列幅、条件の改行、区間の余白、接続名の位置を比較します。本文に収まらない条件や、作者指定の配置に残る重なりは診断として表示します。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div><div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="ER、12参加者、承認、C4…" autocomplete="off"></label></div><p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。</p><div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。実寸PDFはブラウザーの印刷経路で作成し、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main><script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest),'manuscripts',len(REPORTED),'comparisons',output/'index.html')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name,default in [('record','evidence/rc18/cases/current-chromium.json'),('artwork','evidence/rc18/cases/current-svg'),('baseline','evidence/rc18/cases/before-chromium.json'),('baseline-artwork','evidence/rc18/cases/before-svg'),('output','evidence/rc18'),('dist','dist')]:p.add_argument('--'+name,type=Path,default=ROOT/default)
    a=p.parse_args();build(a.record,a.artwork,a.baseline,a.baseline_artwork,a.output,a.dist)
