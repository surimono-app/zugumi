"""Build the RC23 measured reader, preserving exact baseline and printed SVGs."""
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

BASELINE_CORE = '1ee2ecf34a3a02fd7ddbfb2ad75f921e26316ccb25609618a16309f9ba80ad94'
REPORTED = {
    'er-visible-parallel-lr': ('er-visibility-cases', '同じ二表を結ぶ並行関係で、属性と列罫の間に空きを確保します。関係名・多重度・端点は保持します。'),
    'er-fit-comments-lr': ('er-paper-fit-cases', '既存の直列ERを対照に、属性の説明と所属、関係名と多重度を保持することを確認します。'),
    'seq-clearance-critical-both-six': ('sequence-clearance-cases', '活性区間の間に一語分の幅を確保できない例です。文字の接触を避けるため追加整形を見送り、可読性の診断を残します。'),
    'seq-clearance-critical-long-six': ('sequence-clearance-cases', '長い条件名の文字を保ち、自然な境目を使える場合と、幅の制約が残る場合を区別します。'),
    'seq-clearance-authored-active-six': ('sequence-clearance-cases', '作者が指定した改行と空行を保ち、活性区間と条件名の対応を確認します。'),
}
FOLDERS = ('er-spacing-cases', 'sequence-identifier-cases')
BASELINE_CASES = (*REPORTED, 'er-spacing-attributes-rl', 'seq-identifier-acronym-both')
READER_NOTES = {
    'seq-identifier-authored-blank': (
        '作者の改行と空行を変えない対照です。指定した長い行と活性区間・タブの接触は修正前後に残り、読みやすさの改善例には含めません。',
        '作者改行を保持・接触あり',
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
        current = {**row, 'check': row['check'] + (' ' + note[0] if note else '')}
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
    assert old_report['version']=='0.1.0-rc.22'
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
            comparison=f'''<details class="baseline"><summary>RC22と見比べる</summary><p class="baseline-note">同じ原稿・用紙・テーマで描いた修正前です。旧版が本文からはみ出す場合も、閲覧用として図を表示します。</p><div class="baseline-art"><img src="{escape(prev['image'])}" loading="lazy" alt="RC22の{escape(case['title'])}"></div><p class="baseline-measure">A5 ・ {escape(prev['size'])} ・ {escape(prev['font'])}</p><p class="baseline-diagnostics">{escape(' ／ '.join(prev['diagnostics']))}</p></details>'''
        focus=f'<p class="focus">{escape(case["focus"])}</p>' if case.get('focus') else ''
        measure=' ・ '.join(v for v in ['A5',selected['state'],selected.get('size'),selected.get('font')] if v)
        classes='card'+(' feature' if previous else '')+(' wide' if previous and case['type'] in ('stateDiagram-v2','erDiagram') else '')
        cards.append(f'''<article class="{classes}" id="{escape(id_)}"><div class="card-head"><p class="type">{escape(TITLES[case['type']])}</p><h2>{escape(case['title'])}</h2></div><p class="version-label">RC23</p><div class="art">{image}<p{(' hidden' if selected['image'] else '')}>{escape(selected['state'])}。下の診断を確認してください。</p></div><div class="body"><p class="measure">{escape(measure)}</p>{focus}<p>{escape(case['purpose'])}</p><p class="check">{escape(case['check'])}</p><p class="change changed" hidden></p><div class="note"{(' hidden' if not diagnostics else '')}>{diagnostics}</div><div class="actions"><a class="compare" href="{escape(compare_link(id_,'A5'))}">原稿と組版を比較</a><a class="save" href="{escape(selected['image'] or '#')}"{(' hidden' if not selected['image'] else '')}>単独SVG</a></div>{comparison}<details class="source"><summary>Mermaid原稿を読む</summary><pre>{escape(source)}</pre></details></div></article>''')
    script=JS.replace('const previous=record.baseline[paper.value];', '''const old=record.baselineFigures[paper.value], baseline=card.querySelector('.baseline');
    if (baseline && old) { baseline.querySelector('img').src=old.image; baseline.querySelector('.baseline-measure').textContent=[paper.value,old.size,old.font].join(' ・ '); baseline.querySelector('.baseline-diagnostics').textContent=old.diagnostics.join(' ／ '); }
    const previous=record.baseline[paper.value];''')
    data=json.dumps(payload,ensure_ascii=False).replace('<','\\u003c'); kinds=list(dict.fromkeys(c['type'] for c in manifest))
    options=''.join(f'<option value="{escape(k)}">{escape(TITLES[k])}</option>' for k in kinds)
    output.joinpath('index.html').write_text(f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>表の余白と条件名の改行｜図組 Zugumi</title><style>{CSS}{EXTRA_CSS}{WIDE_CSS}</style></head><body><header><a class="brand" href="../../comparison/index.html">図組 Zugumi</a><nav><a href="../../comparison/index.html">本文寸法で試す</a><a href="../../engineering/index.html">原稿を編集</a><a href="../rc22/index.html">前版の関係名と多重度</a></nav></header><main><div class="intro"><p class="release">Zugumi {escape(report['version'])}</p><h1>小さい紙面でも、表と条件を読みやすく</h1><p>ER図の属性列の余白と、シーケンス図の条件名の改行を確かめる{len(manifest)}原稿です。{len(BASELINE_CASES)}例はRC22との比較を開けます。</p><p>A5の並行ERでは、属性名やキーが列の罫線に近づいていました。二つの表を水平に結ぶ二つの関係でも、属性の折り返しや行内の配置を比較し、文字と罫線の空きを確保します。</p><p>シーケンス図では、HTTP<wbr>Request<wbr>Readyのような複合識別子を単語の境目で折り返します。参加者の順序、メッセージの接続先、条件枠の所属と作者の改行を保ち、活性区間に接触する候補を避けます。安全に変更できない条件や紙面の制約は診断に残します。</p><p>外部テーマでは、活性区間の枠線に指定色を適用し、テーマの厳密な検査を通して出力できるようにしています。<a href="../../comparison/index.html?sample=seq-identifier-acronym-both&amp;engine=print&amp;theme=shiokaze&amp;view=figure">潮風テーマで試す</a>。</p><p><a href="paper-A5.pdf">A5の実寸PDF</a>　<a href="paper-A4.pdf">A4の実寸PDF</a></p></div><div class="controls"><label for="paper">用紙<select id="paper"><option>A5</option><option>A4</option></select></label><label for="type">図の種類<select id="type"><option value="">すべて</option>{options}</select></label><label for="search">原稿を検索<input id="search" type="search" placeholder="属性、左右の向き、条件名…" autocomplete="off"></label></div><p class="count" id="count" aria-live="polite">{len(manifest)}原稿</p><div class="grid">{''.join(cards)}</div><p class="empty" id="empty" hidden>条件に合う原稿がありません。</p><div class="foot"><p>墨罫テーマ、四辺15 mmの余白、倍率100%で計測しています。実寸PDFはブラウザーの印刷経路で作成し、実紙の印刷確認は含みません。</p><p><a href="cases/current-chromium.json">測定記録</a></p></div></main><script id="records" type="application/json">{data}</script><script src="../rc10/systems/editor-font.js"></script><script>{script}</script></body></html>''')
    print(len(manifest),'manuscripts',len(BASELINE_CASES),'comparisons',output/'index.html')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name,default in [('record','evidence/rc23/cases/current-chromium.json'),('artwork','evidence/rc23/cases/current-svg'),('baseline','evidence/rc23/cases/before-chromium.json'),('baseline-artwork','evidence/rc23/cases/before-svg'),('output','evidence/rc23'),('dist','dist')]:p.add_argument('--'+name,type=Path,default=ROOT/default)
    a=p.parse_args();build(a.record,a.artwork,a.baseline,a.baseline_artwork,a.output,a.dist)
