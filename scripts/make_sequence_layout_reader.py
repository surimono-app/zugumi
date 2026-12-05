"""Build the RC24 measured reader, preserving exact baseline and printed SVGs."""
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

BASELINE_CORE = 'a2a8a70abbe5a907ca2c5ef0a8b1013ce133b7dd4086d36cf50a925a53061ea1'
REPORTED = {
    'seq-clearance-critical-both-six': ('sequence-clearance-cases', '両側が活性中の条件名について、参加者の並びとメッセージの接続を保ちながら安全な幅を比較します。'),
    'seq-clearance-critical-long-six': ('sequence-clearance-cases', 'A5では長い条件名を単語の境目で読み分けます。A4は従来の12ptを保ち、条件名の診断を残す対照です。'),
    'seq-clearance-authored-active-six': ('sequence-clearance-cases', '作者が指定した改行と空行を保ち、条件名と活性区間の対応を確認します。'),
    'seq-identifier-nested-active': ('sequence-identifier-cases', '入れ子の条件枠とメッセージの順序を保ったまま、A5本文の高さに収められる範囲を確認します。'),
    'seq-identifier-authored-blank': ('sequence-identifier-cases', '作者が指定した長い行と空行を残し、両側の活性区間との空きを確認します。'),
    'seq-identifier-unbroken-control': ('sequence-identifier-cases', 'A5では大文字の条件を語全体のまま置き、本文内に収めます。A4では既存の文字寸法と可読性の診断を保ちます。'),
}
FOLDERS = ('sequence-lane-cases', 'sequence-height-cases')
BASELINE_CASES = tuple(REPORTED)
READER_NOTES = {
    'seq-lane-japanese-control': (
        '既存の日本語条件と罫の接触を残す対照です。今回の列配分を適用せず、元の配置を保持することを確認します。',
        '配置を保持・接触あり',
    ),
}
WIDE_CSS = """
.intro{overflow-wrap:anywhere}
.card.feature.wide .art,.card.feature.wide .baseline-art{height:clamp(11rem,24vw,20rem);min-height:0}
.card.feature.wide .art p{margin:1rem 0}
@media(max-width:30rem){.controls{grid-template-columns:minmax(0,1fr)}.controls label:last-child{grid-column:auto}.controls select{padding-left:.4rem;padding-right:1.25rem}}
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
        note = READER_NOTES.get(id_)
        check = row['check'].replace('RC20', 'RC23') if id_ in REPORTED else row['check']
        current = {**row, 'check': check + (' ' + note[0] if note else '')}
        if id_ == 'seq-height-par-branches':
            current['printNote'] = '配置を保持・接触あり'
        focus = focus or (note[0] if note else None)
        rows.append({**current, **({'focus': focus} if focus else {}),
                     **({'printNote': note[1]} if note else {}), 'sourcePath': path})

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
    assert old_report['version']=='0.1.0-rc.23'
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
            if any(d.get('code') == 'native-label-readability' for d in result.get('diagnostics', [])):
                papers[size]['state'] = '既存の可読性制約'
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
            comparison=f'''<details class="baseline"><summary>RC23と見比べる</summary><p class="baseline-note">同じ原稿・用紙・テーマで描いた修正前です。旧版が本文からはみ出す場合も、閲覧用として図を表示します。</p><div class="baseline-art"><img src="{escape(prev['image'])}" loading="lazy" alt="RC23の{escape(case['title'])}"></div><p class="baseline-measure">A5 ・ {escape(prev['size'])} ・ {escape(prev['font'])}</p><p class="baseline-diagnostics">{escape(' ／ '.join(prev['diagnostics']))}</p></details>'''
        focus=f'<p class="focus">{escape(case["focus"])}</p>' if case.get('focus') else ''
        measure=' ・ '.join(v for v in ['A5',selected['state'],selected.get('size'),selected.get('font')] if v)
        classes='card'+(' feature' if previous else '')+(' wide' if previous and case['type'] in ('stateDiagram-v2','erDiagram') else '')
        cards.append(f'''<article class="{classes}" id="{escape(id_)}"><div class="card-head"><p class="type">{escape(TITLES[case['type']])}</p><h2>{escape(case['title'])}</h2></div><p class="version-label">RC24</p><div class="art">{image}<p{(' hidden' if selected['image'] else '')}>{escape(selected['state'])}。下の診断を確認してください。</p></div><div class="body"><p class="measure">{escape(measure)}</p>{focus}<p>{escape(case['purpose'])}</p><p class="check">{escape(case['check'])}</p><p class="change changed" hidden></p><div class="note"{(' hidden' if not diagnostics else '')}>{diagnostics}</div><div class="actions"><a class="compare" href="{escape(compare_link(id_,'A5'))}">原稿と組版を比較</a><a class="save" href="{escape(selected['image'] or '#')}"{(' hidden' if not selected['image'] else '')}>単独SVG</a></div>{comparison}<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    script=JS.replace('const previous=record.baseline[paper.value];', '''const old=record.baselineFigures[paper.value], baseline=card.querySelector('.baseline');
    if (baseline && old) { baseline.querySelector('img').src=old.image; baseline.querySelector('.baseline-measure').textContent=[paper.value,old.size,old.font].join(' ・ '); baseline.querySelector('.baseline-diagnostics').textContent=old.diagnostics.join(' ／ '); }
    const previous=record.baseline[paper.value];''')
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c'); kinds=list(dict.fromkeys(c['type'] for c in manifest))
    options=''.join(f'<option value="{escape(k)}">{escape(TITLES[k])}</option>' for k in kinds)
    output.joinpath('index.html').write_text(f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>条件名の幅とシーケンス図の高さ｜図組 Zugumi</title><style>{CSS}{EXTRA_CSS}{WIDE_CSS}</style></head><body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc23/index.html">前版の表と条件名</a></nav></header><main><div class="intro"><p class="release">Zugumi {escape(report['version'])}</p><h1>条件の文字と、処理の順序を追いやすく</h1><p>シーケンス図の条件名を置く幅と、図全体の高さを確かめる{len(manifest)}原稿です。{len(BASELINE_CASES)}例はRC23との比較を開けます。</p><p>条件名が活性区間に近づく原稿と、A5本文の高さを超える原稿を収録しています。参加者とメッセージの接続、条件枠の所属、作者が指定した改行を保って配置を比較します。</p><p>HTTP<wbr>Request<wbr>Readyのような複合識別子は、原文の文字を保ちながら自然な境目で折り返します。本文超過・可読性の診断を残します。自動診断が出ない日本語・並行区間の既存接触は保持対照として注記し、18原稿すべてを接触の解消例とは扱いません。作者改行を含む図は高さ調整の対象外です。</p><p>外部テーマでも同じ配置と検証の規則を使います。<a href="../../comparison/index.html?sample=seq-identifier-acronym-both&amp;engine=print&amp;theme=shiokaze&amp;view=figure">潮風テーマで試す</a>。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div><div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="条件名、活性区間、入れ子…" autocomplete="off"></label></div><p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。</p><div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。実寸PDFはブラウザーの印刷経路で作成し、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main><script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest),'manuscripts',len(BASELINE_CASES),'comparisons',output/'index.html')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name,default in [('record','evidence/rc24/cases/current-chromium.json'),('artwork','evidence/rc24/cases/current-svg'),('baseline','evidence/rc24/cases/before-chromium.json'),('baseline-artwork','evidence/rc24/cases/before-svg'),('output','evidence/rc24'),('dist','dist')]:p.add_argument('--'+name,type=Path,default=ROOT/default)
    a=p.parse_args();build(a.record,a.artwork,a.baseline,a.baseline_artwork,a.output,a.dist)
