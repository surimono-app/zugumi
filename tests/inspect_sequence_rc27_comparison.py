"""Compare RC27 measured sequence lanes with immutable RC24 and reread saved SVGs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from inspect_sequence_density import MEASURE as BASE_MEASURE
from inspect_native_refinements import EXTRA
from inspect_sequence_fragments import STRUCTURE
from inspect_sequence_identifiers import manuscripts as previous_manuscripts
from inspect_native_label_readability import inspect as audit_saved

MEASURE = BASE_MEASURE.replace("fit='auto',changes={}", "fit='auto',changes={},theme='sumikei'").replace("availableFonts:['Noto Sans CJK JP'],...changes", "availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP'],theme:typeof theme==='string'?Zugumi.builtinThemes[theme]:theme,...changes")
INK = r'''() => {
 const svg=document.querySelector('svg');
 const attrs=['d','points','x','y','x1','y1','x2','y2','width','height','transform','stroke-width','stroke-dasharray','fill'];
 const snapshot=e=>[e.tagName,...attrs.map(a=>e.getAttribute(a))];
 const events=[...svg.querySelectorAll('line.actor-line,rect[class^="activation"],line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1')].map(snapshot);
 const box=e=>{const b=e.getBBox(),m=e.getScreenCTM(),pts=[[b.x,b.y],[b.x+b.width,b.y],[b.x,b.y+b.height],[b.x+b.width,b.y+b.height]].map(([x,y])=>({x:m.a*x+m.c*y+m.e,y:m.b*x+m.d*y+m.f}));const x=Math.min(...pts.map(p=>p.x)),y=Math.min(...pts.map(p=>p.y));const style=getComputedStyle(e),stroke=style.stroke==='none'?0:parseFloat(style.strokeWidth)*Math.hypot(m.a,m.b)/2;return{x:x-stroke,y:y-stroke,width:Math.max(...pts.map(p=>p.x))-x+stroke*2,height:Math.max(...pts.map(p=>p.y))-y+stroke*2};};
 const overlap=(a,b)=>a.x<b.x+b.width-.01&&a.x+a.width>b.x+.01&&a.y<b.y+b.height-.01&&a.y+a.height>b.y+.01;
 const activations=[...svg.querySelectorAll('rect[class^="activation"]')].map(box);
 const messages=[...svg.querySelectorAll('line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1')].map(box);
 const modified=[...svg.querySelectorAll('[data-zg-sequence-caption="identifier"]')].map(t=>({text:t.textContent,box:box(t),background:t.previousElementSibling?.hasAttribute('data-zg-sequence-caption-background')?box(t.previousElementSibling):null}));
 const contacts=modified.flatMap((t,index)=>[...activations.map((b,i)=>({kind:'activation',index:i,box:b})),...messages.map((b,i)=>({kind:'message',index:i,box:b}))].filter(o=>overlap(t.box,o.box)||t.background&&overlap(t.background,o.box)).map(o=>({caption:index,kind:o.kind,index:o.index})));
 const captionRows=[...svg.querySelectorAll('text.loopText,text.sectionTitle')].map(t=>({text:t.textContent,box:box(t)}));
 const captionContacts=captionRows.flatMap((t,index)=>[...activations.map((b,i)=>({kind:'activation',index:i,box:b})),...messages.map((b,i)=>({kind:'message',index:i,box:b}))].filter(o=>overlap(t.box,o.box)).map(o=>({caption:index,kind:o.kind,index:o.index})));
 const blankRows=[...svg.querySelectorAll('text')].filter(t=>t.textContent==='\u200b').map(t=>t.getAttribute('class'));
 const lifelines=[...svg.querySelectorAll('line.actor-line')];
 const owned=g=>e=>e.closest('g[data-et="control-structure"]')===g;
 const members=[...svg.querySelectorAll('g[data-et="control-structure"]')].map(g=>{const borders=[...g.querySelectorAll('line.loopLine')].filter(owned(g));const left=Math.min(...borders.map(b=>Number(b.getAttribute('x1')))),right=Math.max(...borders.map(b=>Number(b.getAttribute('x2'))));return lifelines.filter(l=>Number(l.getAttribute('x1'))>left&&Number(l.getAttribute('x1'))<right).map(l=>l.getAttribute('name'));});
 const frames=[...svg.querySelectorAll('g[data-et="control-structure"]')];
 const semanticEvents=[...svg.querySelectorAll('[data-et="message"]')].map(e=>[e.getAttribute('data-id'),e.getAttribute('data-from'),e.getAttribute('data-to'),e.tagName,e.getAttribute('class')]);
 const semanticFrames=frames.map((g,i)=>[g.getAttribute('data-id'),[...g.querySelectorAll('text.labelText')].filter(owned(g)).map(t=>t.textContent).join(''),members[i]]);
 const frameInk=[...svg.querySelectorAll('line.loopLine,polygon.labelBox,text.labelText')].map(e=>({box:box(e),kind:e.matches('line')?'border':'tab',frame:e.closest('g[data-et="control-structure"]')?.getAttribute('data-id')}));
 const obstacles=[...activations.map((b,i)=>({box:b,kind:'activation',index:i})),...messages.map((b,i)=>({box:b,kind:'message',index:i})),...frameInk.map((o,i)=>({...o,index:i}))];
 const conditionRows=[];
 for(const frame of frames){let section=-1;for(const t of [...frame.querySelectorAll('text.loopText,text.sectionTitle')].filter(owned(frame))){if(t.textContent?.trim().startsWith('['))section++;conditionRows.push({condition:frame.getAttribute('data-id')+':'+section,text:t.textContent,box:box(t),background:t.previousElementSibling?.hasAttribute('data-zg-sequence-caption-background')?box(t.previousElementSibling):null});}}
 const allCaptionContacts=conditionRows.flatMap((t,row)=>obstacles.filter(o=>overlap(t.box,o.box)||t.background&&overlap(t.background,o.box)).map(o=>({condition:t.condition,row,kind:o.kind,index:o.index})));
 const contactConditions=[...new Set(allCaptionContacts.map(c=>c.condition))].sort();
 const lifelineBoxes=lifelines.map(l=>({id:l.getAttribute('data-id')??l.getAttribute('name'),box:box(l)}));
 const messageLabelRows=[...svg.querySelectorAll('[data-et="message"]')].flatMap(e=>{const labels=[];let label=e.previousElementSibling;while(label?.matches('text.messageText')){labels.unshift(label);label=label.previousElementSibling;}return labels.map((label,row)=>({id:e.getAttribute('data-id'),from:e.getAttribute('data-from'),to:e.getAttribute('data-to'),row,text:label.textContent,box:box(label)}));});
 const messageLabelContacts=messageLabelRows.flatMap(t=>lifelineBoxes.filter(l=>l.id!==t.from&&l.id!==t.to&&overlap(t.box,l.box)).map(l=>({message:t.id,actor:l.id})));
 const columns=svg.getAttribute('data-zg-sequence-columns');
 return {eventGeometry:events,frameMembers:members,identifierRows:modified,identifierContacts:contacts,activationBoxes:activations,messageBoxes:messages,captionRows,captionContacts,blankRows,semanticEvents,semanticFrames,frameInk,conditionRows,allCaptionContacts,contactConditions,columns,lifelineBoxes,messageLabelRows,messageLabelContacts};
}'''


def manuscripts():
    rows = previous_manuscripts()
    for folder in ('sequence-lane-cases','sequence-height-cases','sequence-recovery-cases','sequence-message-cases','sequence-self-cases'):
        directory = ROOT / 'fixtures' / folder
        for row in json.loads((directory / 'manifest.json').read_text())['cases']:
            path = directory / (row['id'] + '.mmd')
            rows.append({**row, 'source': path.read_text(), 'path': str(path.relative_to(ROOT))})
    return rows


def pair_checks(before, after, key, failures, fixed=False):
    def check(value, reason):
        if not value:
            failures.append([key, reason])
    check(after['sourcePreserved'], 'source')
    for field in ('text', 'messages', 'actors', 'fragments', 'activations', 'actorNames', 'frameMembers'):
        check(before[field] == after[field], field)
    check(not before['fits'] or after['fits'], 'fit-regression')
    check(after['minPaintPt'] >= min(8, before['minPaintPt']) - .01, 'font-floor')
    check(after['minPaintPt'] >= before['minPaintPt'] - .01, 'font-regression')
    check(after['native']['considered'] <= (1 if fixed else 4), 'candidate-bound')
    for field in ('outsideLabels', 'overlappingLabels', 'overfullLabels'):
        check(after['native'][field] <= before['native'][field], field)
    old, new = before['native'].get('readability'), after['native'].get('readability')
    if old and new and old['complete']:
        check(new['complete'] and old['signature'] == new['signature'], 'audit-source')
        check(new['wordSplits'] <= old['wordSplits'], 'word-split-regression')
        check(new['stackedLabels'] <= old['stackedLabels'], 'stacked-regression')
    check(not after['identifierContacts'], 'identifier-touches-ink')
    check(set(after['contactConditions']) <= set(before['contactConditions']),'new-condition-contact')
    contact=lambda row:{(c['condition'],c['kind'],c['index']) for c in row['allCaptionContacts']}
    check(contact(after)<=contact(before),'new-obstacle-contact')
    message_contact=lambda row:{(c['message'],c['actor']) for c in row['messageLabelContacts']}
    check(message_contact(after)<=message_contact(before),'new-message-lifeline-contact')
    check(before['semanticEvents']==after['semanticEvents'],'event-identity')
    check(before['semanticFrames']==after['semanticFrames'],'frame-identity')
    selected=lambda row: next((trial['strategy'] for trial in row['native']['trials'] if trial['selected']),None)
    if fixed:
        check(before['eventGeometry'] == after['eventGeometry'], 'event-geometry')
    if fixed:
        check(before['geometry'] == after['geometry'], 'fixed-geometry')
        check(not after['identifierRows'], 'fixed-modified')


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'svg').mkdir(exist_ok=True)
    corpus = manuscripts()
    if args.quick:
        corpus = [c for c in corpus if any(folder in c['path'] for folder in ('sequence-lane-cases','sequence-height-cases','sequence-recovery-cases','sequence-message-cases','sequence-self-cases')) or c['id'] in ('seq-clearance-critical-both-six', 'seq-clearance-critical-long-six', 'seq-identifier-authored-blank', 'seq-identifier-acronym-both', 'seq-identifier-nested-active', 'seq-identifier-unbroken-control')]
    records, fixed, themes, errors, failures, audits = {}, {}, {}, [], [], {}
    core = sha256((args.dist / 'zugumi.js').read_bytes()).hexdigest()
    previous = sha256((args.previous_dist / 'zugumi.js').read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix='zugumi-sequence-identifiers-') as tmp:
        directory = Path(tmp)
        probe = directory / 'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_native_readability.ts'),'--target','browser','--outfile',str(probe)],check=True,capture_output=True,text=True)
        (directory/'host.html').write_text('<!doctype html><meta charset="utf-8"><script src="probe.js"></script><body></body>')
        with browser_session(engine=args.browser, strict=True) as (ctx, environment, network):
            saved_page = ctx.new_page()
            saved_page.goto((directory/'host.html').as_uri())
            for phase, dist in [('before', args.previous_dist), ('after', args.dist)]:
                with clean_consumer(ctx, dist=dist, with_beautiful=False) as page:
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    def capture(case,paper,fit='auto',theme='sumikei',changes=None):
                        row=page.evaluate(MEASURE,dict(source=case['source'],paper=paper,fit=fit,theme=theme,changes=changes or {}))
                        row.update(page.evaluate(EXTRA));row.update(page.evaluate(STRUCTURE));row.update(page.evaluate(INK))
                        row.update(request=dict(paper=paper,paperFit=fit,nativeOrientation='preserve',theme=theme),release=page.evaluate('Zugumi.version'))
                        svg=row.pop('svg')
                        return row,svg
                    for case in corpus:
                        for paper in ('A4','A5'):
                            key=case['id']+'-'+paper
                            row,svg=capture(case,paper)
                            stem=key+'-'+phase+'-'+args.browser
                            path=args.output/'svg'/(stem+'.svg');path.write_text(svg)
                            row.update(sourcePath=case['path'],sourceSHA256=sha256(case['source'].encode()).hexdigest(),svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                            records.setdefault(key,{})[phase]=row
                            if phase=='after':
                                pair_checks(records[key]['before'],row,key,failures)
                                audit=audit_saved(saved_page,case['source'],path.read_text(),'sequenceDiagram')
                                audits[key]={'svgSHA256':row['svgSHA256'],**audit}
                                if audit!=row['native'].get('readability'):failures.append([key,'saved-audit'])
                            if paper=='A5' and (any(folder in case['path'] for folder in ('sequence-lane-cases','sequence-height-cases','sequence-recovery-cases','sequence-message-cases','sequence-self-cases')) or case['id'] in ('seq-clearance-critical-both-six','seq-clearance-critical-long-six','seq-identifier-authored-blank')):
                                png=args.output/(stem+'.png');page.locator('svg').screenshot(path=str(png));row['pngFile']=png.name;row['pngSHA256']=sha256(png.read_bytes()).hexdigest()
                        row,svg=capture(case,'A5','fixed')
                        path=args.output/'svg'/(case['id']+'-fixed-'+phase+'-'+args.browser+'.svg');path.write_text(svg)
                        row.update(sourcePath=case['path'],sourceSHA256=sha256(case['source'].encode()).hexdigest(),svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                        fixed.setdefault(case['id'],{})[phase]=row
                        if phase=='after':pair_checks(fixed[case['id']]['before'],row,case['id']+'-fixed',failures,True)
                    target=next(c for c in corpus if c['id']=='seq-clearance-critical-both-six')
                    for name in ('sumikei','shoseki','chohyo','shiokaze'):
                        theme=json.loads((ROOT/'fixtures/themes/shiokaze.json').read_text()) if name=='shiokaze' else name
                        strict=None
                        if name=='shiokaze':
                            strict=page.evaluate("""async ({source,theme})=>{const r=await Zugumi.renderDiagram({source,theme,mermaid,engine:'print',mode:'view',allowOverflow:true,paper:Zugumi.paperPreset('A5'),availableFonts:['Noto Sans CJK JP','Noto Serif CJK JP']});return {ok:r.ok,diagnostics:r.diagnostics};}""",dict(source=target['source'],theme=theme))
                        differences=[]
                        row,svg=capture(target,'A5',theme=theme,changes={'allowThemeDifferences':differences})
                        row['allowedThemeDifferences']=differences
                        row['strictThemeResult']=strict
                        path=args.output/'svg'/('theme-'+name+'-'+phase+'-'+args.browser+'.svg');path.write_text(svg)
                        row.update(sourcePath=target['path'],sourceSHA256=sha256(target['source'].encode()).hexdigest(),svgFile='svg/'+path.name,svgSHA256=sha256(svg.encode()).hexdigest())
                        themes.setdefault(name,{})[phase]=row
                        if phase=='after':
                            pair_checks(themes[name]['before'],row,'theme-'+name,failures)
                            if name=='shiokaze' and (not strict['ok'] or any(d['code'].startswith('theme-') for d in strict['diagnostics'])):failures.append(['theme-'+name,'strict-theme'])
            for id_ in ('seq-clearance-critical-both-six','seq-clearance-critical-long-six','seq-identifier-authored-blank'):
                for paper in ('A4','A5'):
                    key=id_+'-'+paper
                    before,after=records[key]['before'],records[key]['after']
                    if id_=='seq-clearance-critical-long-six' and paper=='A4':
                        if after['native']['readability']['wordSplits']!=before['native']['readability']['wordSplits']:failures.append([key,'long-a4-font-preserved'])
                        continue
                    if not (after['native']['readability']['wordSplits']==0 and after['fits'] and not after['allCaptionContacts']):failures.append([key,'known-repair'])
            positive={
                'seq-height-nested-activation':('A4','A5'),
                'seq-lane-middle-both':('A4','A5'),
                'seq-lane-right-both':('A4',),
                'seq-lane-authored-blank':('A4','A5'),
                'seq-lane-nested-control':('A4','A5'),
                'seq-lane-remote-control':('A4',),
                'seq-lane-japanese-control':('A4','A5'),
                'seq-height-par-branches':('A4','A5'),
                'seq-height-authored-blank':('A4','A5'),
                'seq-height-self-message':('A4','A5'),
                'seq-recovery-japanese-punctuation':('A4','A5'),
                'seq-recovery-japanese-mixed':('A4','A5'),
                'seq-recovery-par-short':('A4','A5'),
                'seq-height-self-markers':('A4','A5'),
                'seq-height-authored-two-blanks':('A4','A5'),
            }
            for id_,papers in positive.items():
                for paper in papers:
                    key=id_+'-'+paper;after=records[key]['after']
                    if not (after['fits'] and after['native']['readability']['wordSplits']==0 and not after['allCaptionContacts']):failures.append([key,'new-manuscript-repair'])
            protected={
                'seq-lane-right-both':('A5',),'seq-lane-left-both':('A4','A5'),
                'seq-lane-remote-control':('A5',),
            }
            for id_,papers in protected.items():
                for paper in papers:
                    key=id_+'-'+paper;before,after=records[key]['before'],records[key]['after']
                    if after['columns'] or before['geometry']!=after['geometry']:failures.append([key,'protected-layout'])
            if network or errors:failures.append(['environment',network,errors])
            assert core==sha256((args.dist/'zugumi.js').read_bytes()).hexdigest()
            assert previous==sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest()
            write_json(args.output/f'sequence-refinement-{args.browser}.json',dict(version='0.1.0-rc.27',environment=environment,coreSHA256=core,beforeSHA256=previous,generatorSHA256=sha256(Path(__file__).read_bytes()).hexdigest(),measurementSHA256=sha256((MEASURE+'\n'+EXTRA+'\n'+STRUCTURE+'\n'+INK).encode()).hexdigest(),measurementModulesSHA256={p:sha256((ROOT/p).read_bytes()).hexdigest() for p in ('tests/inspect_sequence_identifiers.py','tests/inspect_sequence_density.py','tests/inspect_sequence_columns.py','tests/inspect_native_refinements.py','tests/inspect_sequence_fragments.py','tests/inspect_sequence_clearance.py','tests/inspect_native_label_readability.py','tests/browser_native_readability.ts','scripts/browser_env.py')},moduleSHA256={p:sha256((ROOT/'src'/p).read_bytes()).hexdigest() for p in ('native-sequence-caption-columns.ts','native-sequence-identifier.ts','native-sequence-caption.ts','native-sequence-caption-lane.ts','native-sequence-caption-ink.ts','native-sequence-caption-messages.ts','native-sequence-height.ts','native-sequence-reading.ts','native-sequence-message-clearance.ts','native-paper.ts','standard-diagram.ts','native-sequence-self-clearance.ts')},cases=records,fixed=fixed,themes=themes,savedAudits=audits,externalRequests=network,pageErrors=errors,failures=failures,quick=args.quick))
    assert not failures,failures
    print(args.browser,len(records),'sequence comparisons,',len(fixed),'fixed,',len(themes),'themes and',len(audits),'saved audits passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    parser.add_argument('--dist',type=Path,default=ROOT/'dist')
    parser.add_argument('--previous-dist',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'evidence/rc27/sequence')
    parser.add_argument('--quick',action='store_true')
    run(parser.parse_args())
