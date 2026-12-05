"""Compare opt-in root directions without losing labels, edges or manuscript bytes."""
import argparse, hashlib, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from browser_env import ROOT, browser_session, clean_consumer, write_json
from check_generated_native import cases
from inspect_workbench import download, edit, open_page, settled

MEASURE = r'''async ({source,paper,orientation='preserve',fit='auto',minFontSizePt,failSecondary=false})=>{
 const started=performance.now();
 const engine=failSecondary?{initialize:c=>mermaid.initialize(c),parse:s=>mermaid.parse(s),mermaidAPI:mermaid.mermaidAPI,
  render:async(...args)=>{if(args[1].includes('direction TB'))throw Error('optional candidate unavailable');return mermaid.render(...args)}}:mermaid;
 const r=await Zugumi.renderDiagram({source,mermaid:engine,engine:'print',mode:'view',allowOverflow:true,
  nativeOrientation:orientation,paperFit:fit,minFontSizePt,paper:Zugumi.paperPreset(paper),availableFonts:['Noto Sans CJK JP']});
 if(!r.ok)return {ok:false,diagnostics:r.diagnostics,sourcePreserved:r.source===source};
 document.body.innerHTML=r.svg;
 const svg=document.querySelector('svg'),norm=s=>s.replace(/\s+/gu,'');
 const marker=value=>{
  if(!value)return null;
  const id=/url\(["']?#([^"')]+)["']?\)/u.exec(value)?.[1];
  const m=id&&document.getElementById(id);
  return m?m.innerHTML.replace(/id="[^"]*"/gu,''):value;
 };
 const edges=[...svg.querySelectorAll('path[data-edge="true"]')].map(p=>({
  id:p.getAttribute('data-id'),start:marker(p.getAttribute('marker-start')),
  end:marker(p.getAttribute('marker-end')),dash:getComputedStyle(p).strokeDasharray,
  classes:[...p.classList].filter(c=>!c.startsWith('LS-')&&!c.startsWith('LE-')).sort()
 })).sort((a,b)=>(a.id||'').localeCompare(b.id||''));
 const ids=new Set([...svg.querySelectorAll('[id]')].map(e=>e.id));
 const broken=[...r.svg.matchAll(/url\(#([^)]*)\)/gu)].map(m=>m[1]).filter(id=>!ids.has(id));
 return {ok:true,elapsedMs:performance.now()-started,sourcePreserved:r.source===source,fits:r.fits,native:r.nativeLayout,
  diagnostics:r.diagnostics,dimensions:r.placement.after,edges,broken,
  text:[...svg.querySelectorAll('text')].filter(t=>!t.closest('defs')).map(t=>norm(t.textContent||'')).filter(Boolean).sort(),svg:r.svg};
}'''

def check_ui(page, folder):
    open_page(page, ROOT, 'manuscript=dev-class-contract&theme=sumikei&mode=view&engine=print')
    assert page.locator('#native-orientation').count()==1, 'missing orientation selector'
    page.locator('#open-editor').click()
    source=next(c['source'] for c in cases() if c['id']=='class-5-lr')
    edit(page, source)
    assert page.locator('#native-orientation').input_value()=='preserve'
    page.locator('#native-orientation').select_option('auto');settled(page)
    assert '採用TB' in page.locator('[data-size="A5"] .dimensions').inner_text()
    recipe=json.loads(download(page,'#download-recipe',folder).read_text())
    assert recipe['version']==6 and recipe['nativeOrientation']=='auto'
    assert recipe['source']==source
    page.reload();settled(page)
    assert page.locator('#native-orientation').input_value()=='auto'
    page.locator('#open-editor').click()
    legacy=dict(recipe,version=5);legacy.pop('nativeOrientation')
    incoming=folder/'legacy.json';incoming.write_text(json.dumps(legacy))
    page.locator('#import-file').set_input_files(incoming);settled(page)
    assert page.locator('#native-orientation').input_value()=='preserve'
    scoped=source.replace('classDiagram','classDiagram\n%% zugumi: orientation=preserve\n%% zugumi: [width<=120mm] orientation=auto')
    edit(page,scoped)
    assert '採用TB' in page.locator('[data-size="A5"] .dimensions').inner_text()
    assert '採用TB' not in page.locator('[data-size="A4"] .dimensions').inner_text()
    scoped_recipe=json.loads(download(page,'#download-recipe',folder).read_text())
    assert scoped_recipe['version']==6
    page.locator('#manuscript-options').uncheck();settled(page)
    assert '採用TB' not in page.locator('[data-size="A5"] .dimensions').inner_text()
    page.locator('#native-orientation').select_option('auto');settled(page)
    page.locator('#paper-fit').select_option('fixed');settled(page)
    assert page.locator('#native-orientation').is_disabled()
    assert '採用TB' not in page.locator('[data-size="A5"] .dimensions').inner_text()
    page.locator('#paper-fit').select_option('auto');settled(page)
    assert page.locator('#native-orientation').is_enabled()
    page.locator('#manuscript-options').check()
    edit(page,'sequenceDiagram\n%% zugumi: orientation=auto\nparticipant A\nparticipant B\nA->>B: hello')
    assert page.locator('.proof-reason').first.is_visible()
    assert '向きの自動比較' in page.locator('.proof-reason').first.inner_text()
    page.goto((ROOT/'engineering/index.html').as_uri()+'?paper=A5')
    page.wait_for_selector('#drawing:not([hidden])')
    page.locator('#source').fill(source);page.locator('#apply').click()
    page.wait_for_selector('#drawing:not([hidden])')
    page.locator('#orientation').select_option('auto')
    from playwright.sync_api import expect
    expect(page.locator('#measures')).to_contain_text('採用TB')
    assert 'orientation=auto' in page.url
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1')
    assert page.locator('#svg').is_visible()
    return {'recipeV6':True,'v5PreservesDirection':True,'reload':True,'conditionalPaper':True,'fixedRespected':True,'unsupportedDiagnosed':True,'engineeringControl':True,'mobileWidth':True}

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    corpus=[c for c in cases() if c['type'] in ('classDiagram','stateDiagram-v2','erDiagram')]
    records={};errors=[]
    with browser_session(engine=args.browser,strict=True) as (ctx,env,network):
        if not args.ui_only:
            for version,dist in [('before',args.previous_dist),('after',args.dist)]:
                with clean_consumer(ctx,dist=dist,with_beautiful=False) as page:
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    for case in corpus:
                        for paper in ('A4','A5'):
                            key=case['id']+'-'+paper
                            for policy in (['preserve'] if version=='before' else ['preserve','auto']):
                                result=page.evaluate(MEASURE,dict(source=case['source'],paper=paper,orientation=policy))
                                assert result['ok'],(key,version,policy,result)
                                svg=result.pop('svg')
                                records.setdefault(key,{})[version+'-'+policy]=result
                                assert result['sourcePreserved'] and not result['broken']
                                if version=='after':
                                    old=records[key]['before-preserve']
                                    assert result['text']==old['text'],(key,policy,'text',result['text'],old['text'])
                                    assert result['edges']==old['edges'],(key,policy,'edges',result['edges'],old['edges'])
                                    extra = case['type']=='erDiagram' or (case['type']=='stateDiagram-v2' and result['native'].get('stateGeometry',{}).get('complete',False))
                                    assert result['native']['considered']<=3 + int(extra) + int(policy=='auto')
                                    assert result['native']['orientationStatus'] in ('preserved','compared','not-needed')
                                    assert result['native']['smallestTextPt']>=8-0.001
                                    assert result['native']['overlappingLabels']<=old['native']['overlappingLabels']
                                    if policy=='preserve': assert result['native']['selectedDirection']==result['native']['sourceDirection']
                                    if policy=='auto' and case['id'].endswith('-lr'): assert result['fits'],(key,result)
                                if case['id'] in ('class-5-lr','state-5-lr','er-5-lr') and paper=='A5':
                                    stem=f'{key}-{version}-{policy}-{args.browser}'
                                    (args.output/(stem+'.svg')).write_text(svg)
                                    page.locator('svg').screenshot(path=str(args.output/(stem+'.png')))
            with clean_consumer(ctx,dist=args.dist,with_beautiful=False) as page:
                source=next(c['source'] for c in corpus if c['id']=='class-5-lr')
                fixed=page.evaluate(MEASURE,dict(source=source,paper='A5',orientation='auto',fit='fixed'));fixed.pop('svg')
                assert fixed['native']['selectedDirection']=='LR' and fixed['native']['considered']==1
                assert fixed['native']['orientationStatus']=='fixed'
                large=page.evaluate(MEASURE,dict(source=source,paper='A5',orientation='auto',minFontSizePt=10));large.pop('svg')
                assert large['native']['smallestTextPt']>=10-0.001
                dense='classDiagram\n direction LR\n'+'\n'.join(f'class C{i} {{\n +String field{i}\n +String other{i}\n}}' for i in range(35))+'\n'+'\n'.join(f'C{i} --> C{i+1}' for i in range(34))
                skipped={}
                for label,text,extra in [
                  ('source-limit',source+'\n%% '+'x'*8500,{}),
                  ('ambiguous-source',source.replace('direction LR','direction LR\n direction LR'),{}),
                  ('label-limit',dense,{}),
                  ('candidate-unavailable',source,{'failSecondary':True})]:
                    row=page.evaluate(MEASURE,dict(source=text,paper='A5',orientation='auto',**extra));row.pop('svg',None)
                    assert row['ok'] and row['sourcePreserved'],(label,row)
                    assert row['native']['orientationStatus']==label,(label,row)
                    if label!='candidate-unavailable': assert row['native'].get('selectedDirection') in (None,'LR')
                    assert row['native']['considered']<=4
                    skipped[label]=row
        else: fixed=large=None;skipped={}
        with tempfile.TemporaryDirectory() as tmp:
            page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
            ui=check_ui(page,Path(tmp));page.close()
        assert not errors and not network,(errors,network)
        record={'browser':env[args.browser],'environment':env,'coreSHA256':hashlib.sha256((args.dist/'zugumi.js').read_bytes()).hexdigest(),
         'beforeSHA256':hashlib.sha256((args.previous_dist/'zugumi.js').read_bytes()).hexdigest(),
         'cases':records,'fixed':fixed,'largerMinimum':large,'skipped':skipped,'ui':ui,'pageErrors':errors,'externalRequests':network}
        write_json(args.output/f'orientation-{args.browser}.json',record)
        print(json.dumps({'browser':args.browser,'cases':len(records),'ui':ui},ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--browser',choices=('chromium','webkit'),default='chromium')
    p.add_argument('--dist',type=Path,default=ROOT/'dist');p.add_argument('--previous-dist',type=Path,required=True)
    p.add_argument('--output',type=Path,default=ROOT/'evidence/rc14/orientation');p.add_argument('--ui-only',action='store_true')
    run(p.parse_args())
