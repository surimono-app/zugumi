"""Public native candidate records match the rendered page and the comparison table."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import unquote, urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser_env import ROOT,browser_session,clean_consumer,write_json

MEASURE=r'''async ({source,paper,fit,plannedScale,heightPt,minFontSizePt,failOptional})=>{
 let calls=0;
 const api=failOptional?{...mermaid,render:async(...args)=>{if(++calls===2)throw Error('Deliberate optional layout failure');return mermaid.render(...args)}}:mermaid;
 const area={...Zugumi.paperPreset(paper),...(plannedScale!==undefined?{plannedScale}:{}),...(heightPt!==undefined?{heightPt}:{})};
 const r=await Zugumi.renderDiagram({source,mermaid:api,engine:'print',mode:'view',allowOverflow:true,
   paper:area,paperFit:fit,minFontSizePt,availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)throw Error(JSON.stringify(r.diagnostics));
 document.body.innerHTML='<div id="trials"></div>';
 ZugumiPaperDiagnostics.showTrials(document.querySelector('#trials'),r);
 const table=document.querySelector('.native-trials table');
 return {sourcePreserved:r.source===source,placement:r.placement,native:r.nativeLayout,
   rowCount:table?.tBodies[0].rows.length??0,text:table?.textContent,
   columns:table?.tHead.rows[0].cells.length,
   tableRows:table?[...table.tBodies[0].rows].map(row=>[...row.cells].map(cell=>cell.textContent)):[],
   selectedRows:table?[...table.tBodies[0].rows].filter(t=>t.cells[0].textContent.startsWith('採用')).length:0};
}'''


def run(a):
    selected={
        'state-review-lr-preserve':'paper-cases',
        'native-twelve-fragments':'native-refinement-cases',
        'er-audit-lr-preserve':'paper-cases',
        'c4-colour-with-auto-caption':'c4-refinement-cases',
        'state-identifier-auto':'state-typography-cases',
        'seq-self-six':'sequence-refinement-cases',
    };rows={};errors=[];a.output.parent.mkdir(parents=True,exist_ok=True)
    with browser_session(engine=a.browser,strict=True) as(ctx,env,network):
        with clean_consumer(ctx,dist=a.dist,with_beautiful=False) as page:
            page.on('pageerror',lambda error:errors.append(str(error)))
            # WebKit treats another file directory as a separate origin. Keep
            # the real UI script beside this isolated host, under its CSP.
            ui=Path(unquote(urlsplit(page.url).path)).parent/'paper-diagnostics.js'
            shutil.copyfile(ROOT/'comparison/paper-diagnostics.js',ui)
            page.add_script_tag(url=ui.as_uri())
            for id_,folder in selected.items():
                source=(ROOT/'fixtures'/folder/(id_+'.mmd')).read_text()
                for paper in ('A4','A5'):
                    for fit in ('auto','fixed'):
                        row=page.evaluate(MEASURE,dict(source=source,paper=paper,fit=fit));layout=row['native']
                        row['sourceSHA256']=sha256(source.encode()).hexdigest()
                        assert isinstance(layout.get('trials'),list),'native candidate records missing'
                        assert row['columns']==11
                        for shown,trial_row in zip(row['tableRows'],layout['trials']):
                            for index,field in ((9,'wordSplits'),(10,'stackedLabels')):
                                assert shown[index]==(str(trial_row[field]) if field in trial_row else '未計測'),(id_,paper,fit,field,shown)
                        audit=layout.get('readability')
                        selected=next(t for t in layout['trials'] if t['selected'])
                        if audit:
                            for field in ('wordSplits','stackedLabels'):
                                assert (selected.get(field)==audit[field]) if audit['complete'] else field not in selected
                        assert row['sourcePreserved'] and row['rowCount']==layout['considered']==len(layout['trials'])
                        chosen=[trial for trial in layout['trials'] if trial['selected']]
                        assert len(chosen)==row['selectedRows']==1 and chosen[0]['rendered']
                        trial=chosen[0]
                        assert abs(trial['widthPt']*layout['layoutScale']-row['placement']['after']['widthPt'])<.001
                        assert abs(trial['heightPt']*layout['layoutScale']-row['placement']['after']['heightPt'])<.001
                        if fit=='fixed':assert len(layout['trials'])==1 and trial['strategy']=='standard'
                        rows[f'{id_}-{paper}-{fit}']=row
            # Missing metric means unmeasured, including the deliberately skipped
            # dense label audit; it must not turn into a fictitious zero in UI.
            text=page.evaluate('''()=>{document.body.innerHTML='<div id="trials"></div>';ZugumiPaperDiagnostics.showTrials(document.querySelector('#trials'),{nativeLayout:{trials:[{strategy:'state-layout',rendered:false,selected:false},{strategy:'standard',rendered:true,selected:true,overlappingLabels:null,overfullLabels:3}]}});return document.body.textContent}''')
            assert '描画できず' in text and '未計測' in text and 'NaN' not in text and '縮小が必要' not in text
            assert '枠内のはみ出し' in text and '単語の分断' in text and '1文字ずつの縦積み' in text
            source=(ROOT/'fixtures/paper-cases/state-review-lr-preserve.mmd').read_text()
            scaled=page.evaluate(MEASURE,dict(source=source,paper='A5',fit='auto',plannedScale=.8,heightPt=120,minFontSizePt=10))
            scaled['sourceSHA256']=sha256(source.encode()).hexdigest()
            trial=next(t for t in scaled['native']['trials'] if t['selected'])
            assert abs(trial['widthPt']*scaled['native']['layoutScale']-scaled['placement']['after']['widthPt'])<.001
            assert abs(trial['heightPt']*scaled['native']['layoutScale']-scaled['placement']['after']['heightPt'])<.001
            assert scaled['native']['smallestTextPt']>=10-.001
            failed=page.evaluate(MEASURE,dict(source=source,paper='A5',fit='auto',failOptional=True))
            failed['sourceSHA256']=sha256(source.encode()).hexdigest()
            assert len(failed['native']['trials'])==failed['native']['considered']==failed['rowCount']
            assert sum(not t['rendered'] for t in failed['native']['trials'])==1
            assert '描画できず' in failed['text'] and failed['selectedRows']==1 and failed['sourcePreserved']
            controls={'unavailableExplained':True,'unmeasuredNotZero':True,'scaledHeightFloor':scaled,'optionalFailure':failed}
        assert not errors and not network,(errors,network)
    write_json(a.output,dict(environment=env,coreSHA256=sha256((a.dist/'zugumi.js').read_bytes()).hexdigest(),uiSHA256=sha256((ROOT/'comparison/paper-diagnostics.js').read_bytes()).hexdigest(),cases=rows,controls=controls,externalRequests=network,pageErrors=errors))
    print(a.browser,len(rows),'native candidate-table conditions passed')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=['chromium','webkit'],default='chromium');p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--output',type=Path,default=ROOT/'evidence/rc19/native-trials-chromium.json');run(p.parse_args())
