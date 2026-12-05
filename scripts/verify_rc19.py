"""Verify RC19 source-aware typography, paper proofs and exact delivered bytes."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import verify_rc18 as previous
import verify_rc17 as prior
from browser_env import ROOT, PIN, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_typography_timing import check as check_timing
from verify_rc5 import file_manifest, python_checks
from verify_readability_record import validate_readability

OUT=ROOT/'evidence/rc19'
RELEASE='0.1.0-rc.19'
RC18_CORE_SHA256='56d808781c5a12d7f2163cd7dd8d3af3ab61e4146fc04fdb7cf6fa07068ac10b'
RC18_ZIP_SHA256='e4e3b16c0e430dc054231c45e3f9bf9c4b6140d07d1fb2526e127f36dda394b4'
RC18_VERIFICATION_SHA256='c8f47f5355d68a2ef7a2c2ae45c8088fe1bf9c28c96991d6a8f0365e96c09607'
RC19_CORE_SHA256='a979baa2a5bd476827c3add746b0989ace288c30cf4152a6f75d33649e5eff80'
ENGINES=('chromium','webkit')
PAPERS={'A4','A5'}
require,sha=prior.require,prior.sha
validate_inventory,validate_environment=prior.validate_inventory,prior.validate_environment
validate_diagnostics,validate_saved_drawing=prior.validate_diagnostics,prior.validate_saved_drawing
validate_saved_native_bytes=previous.validate_saved_native_bytes
candidate_budget=previous.candidate_budget


def read(name):return json.loads((OUT/(name+'.json')).read_text())


def finite(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value)


def receipt(name,core,engine=None,baseline=False,strict=False):
    record=read(name)
    require(record['coreSHA256']==core,name+': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'),name+': runtime/network')
    if baseline:require(record.get('beforeSHA256',record.get('previousSHA256'))==RC18_CORE_SHA256,name+': RC18 reference')
    if engine:validate_environment(record.get('environment',record.get('browser')),engine)
    if strict:require(record['strictEnvironment'],name+': strict environment')
    return record


def archived_verification():
    path=ROOT/'evidence/rc18/verification.json'
    require(sha(path)==RC18_VERIFICATION_SHA256,'baseline: archived RC18 verification bytes')
    record=json.loads(path.read_text())
    require(record['bundleSHA256']['dist/zugumi.js']==RC18_CORE_SHA256,'baseline: verified RC18 core')
    return record




def validate_trials(native,placement,label,budget,fixed=False,paper=None):
    previous.validate_trials(native,placement,label,budget,fixed,paper)
    audit=native.get('readability');validate_readability(audit,label)
    for trial in native['trials']:
        for key in ('wordSplits','stackedLabels'):
            if key in trial:require(isinstance(trial[key],int) and not isinstance(trial[key],bool) and trial[key]>=0,label+': candidate '+key)
        if trial['selected']:
            for key in ('wordSplits','stackedLabels'):
                require((trial.get(key)==audit[key]) if audit and audit['complete'] else key not in trial,label+': candidate known/unknown readability')


def validate_readability_diagnostic(item,label):
    audit=(item.get('profile') or item.get('native') or {}).get('readability')
    validate_readability(audit,label)
    issue=bool(audit and audit['complete'] and (audit['wordSplits'] or audit['stackedLabels']))
    require(any(d['code']=='native-label-readability' for d in item['diagnostics'])==issue,label+': readability issue/diagnostic mismatch')


def check_catalogue(engine,core):
    record=receipt('development-'+engine,core,engine,strict=True)
    require(record['version']==RELEASE and record['mode']=='proof' and record['theme']=='sumikei','catalogue: version/proof/theme')
    declared={d['id']:d for d in documents()}
    validate_inventory([r['id'] for r in record['cases']],declared,'full development catalogue')
    old_path=ROOT/f'evidence/rc18/development-{engine}.json'
    require(sha(old_path)==archived_verification()['evidenceSHA256'][f'development-{engine}.json'],'catalogue: RC18 receipt bytes')
    old={r['id']:r for r in json.loads(old_path.read_text())['cases']}
    require(set(old)<=set(declared),'catalogue: previous manuscripts removed')
    additions={r['id'] for folder in ('state-typography-cases','sequence-typography-cases') for r in json.loads((ROOT/'fixtures'/folder/'manifest.json').read_text())['cases']}
    require(set(declared)-set(old)==additions,'catalogue: exact new sources')
    outcomes=Counter();limits=[];readability=[];warnings=[]
    for row in record['cases']:
        name=row['id'];spec=declared[name];source=(ROOT/spec['path']).read_text()
        require(row['sourceSHA256']==sha(ROOT/spec['path']),name+': actual authored bytes')
        if name in old:require(row['sourceSHA256']==old[name]['sourceSHA256'],name+': archived source changed')
        for field in ('path','type','anchors','expectedDiagnostics','allowPaperOverflow','expectedWarnings'):
            require(row[field]==spec[field],name+': source metadata '+field)
        require(set(row['papers'])==PAPERS,name+': two papers')
        for paper,item in row['papers'].items():
            key=name+'-'+paper;codes={d['code'] for d in item['diagnostics']};native=item.get('profile')
            validate_readability_diagnostic(item,key)
            if codes=={'native-label-readability'}:
                require(item['ok'] and item['fits'],key+': readability diagnosis requires a measured drawing')
                audit=native['readability'];validate_readability(audit,key)
                require(audit['complete'] and audit['wordSplits']+audit['stackedLabels']>0,key+': readable diagnosis without issue')
                copy={**item,'diagnostics':[]}
                previous.validate_declared_page(copy,{**spec,'expectedWarnings':{}},paper,key,candidate_budget(row['type'],source))
                state='readability-warning';readability.append(key)
            else:
                state=previous.validate_declared_page(item,spec,paper,key,candidate_budget(row['type'],source))
            outcomes[state]+=1
            if native:
                require(finite(native['smallestTextPt']) and native['smallestTextPt']>=7.999,key+': font floor')
                validate_readability(native.get('readability'),key)
                chosen=[t for t in native['trials'] if t['selected']]
                require(len(chosen)==1 and len(native['trials'])==native['considered'],key+': candidate inventory')
                for field in ('wordSplits','stackedLabels'):
                    audit=native.get('readability')
                    if audit:require((chosen[0].get(field)==audit[field]) if audit['complete'] else field not in chosen[0],key+': known/unknown quality')
            if item['ok']:
                require(item['svgFile']==key+'.svg' and item['svgSHA256']==sha(OUT/f'development-svg-{engine}'/item['svgFile']),key+': saved drawing bytes')
            if state=='paper-limit':
                limits.append(key)
                if name in old:require(not old[name]['papers'][paper]['ok'],key+': new paper failure')
            if state=='author-warning':warnings.append(key)
    return record,{'documents':len(declared),'newDocuments':len(additions),'declarations':len({r['type'] for r in record['cases']}),'paperProofs':len(declared)*2,'outcomes':dict(outcomes),'knownPaperLimits':limits,'readabilityWarnings':readability,'expectedAuthorWarnings':warnings}


def check_typography(kind,engine,core):
    inspector=prior.driver('inspect_'+kind+'_typography');specs=inspector.manuscripts()
    record=receipt(kind+'/'+kind+'-typography-'+engine,core,engine,baseline=True)
    expected={s['id']+'-'+paper:(s,paper) for s in specs for paper in PAPERS}
    validate_inventory(record['cases'],expected,kind+': exact comparisons')
    recovered=[]
    def sequence_reference(key,section,spec,paper):
        pair=record[section][key];before=pair['before']
        if before.get('ok',True):
            require('semanticReference' not in before and 'semanticReference' not in pair['after'],key+': unexpected foreign baseline')
            return before,True
        require(engine=='webkit' and spec['id'] in inspector.BLANK_LINE_CASES,key+': unexpected failed baseline')
        require(before['diagnostics']==inspector.OLD_BLANK_DIAGNOSTICS and before.get('ok') is False,key+': exact upstream baseline failure')
        require(before['sourceSHA256']==sha256(spec['source'].encode()).hexdigest() and before['sourcePath']==spec['path'],key+': failed baseline source')
        require('svgFile' not in before,key+': failed baseline has an invented SVG')
        path=OUT/'sequence/sequence-typography-chromium.json'
        report=json.loads(path.read_text());reference=before['semanticReference']
        require(reference==pair['after']['semanticReference'],key+': comparison reference differs')
        require(reference['engine']=='chromium' and reference['coreSHA256']==RC18_CORE_SHA256 and reference['phase']=='before',key+': reference engine/version')
        require(reference['report']=='sequence-typography-chromium.json' and reference['reportSHA256']==sha(path),key+': exact portable reference report')
        require(reference['section']==section and reference['record']==key,key+': exact reference record')
        row=report[section][key]['before']
        require(reference['recordSHA256']==sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),key+': exact baseline row')
        require(row.get('ok',True) and row['sourceSHA256']==sha256(spec['source'].encode()).hexdigest(),key+': successful unchanged reference')
        inspector.assert_blank_controls(spec,pair['after'])
        recovered.append((spec['id'],paper,'fixed' if section=='fixed' else 'auto'))
        return row,False
    for key,pair in record['cases'].items():
        spec,paper=expected[key]
        require(set(pair)=={'before','after'},key+': both versions')
        for phase,row in pair.items():
            if phase=='before' and row.get('ok') is False:continue
            saved_svg(kind,row,key+'-'+phase,spec['source'])
            prior.validate_native_paper({**row,'diagnostics':[d for d in row['diagnostics'] if d['code'].startswith('paper.')]},paper,key+'-'+phase)
            audit=row['native'].get('readability')
            reading_issue=bool(audit and audit['complete'] and (audit['wordSplits'] or audit['stackedLabels']))
            require(any(d['code']=='native-label-readability' for d in row['diagnostics'])==reading_issue,key+': truthful readability diagnosis')
        if kind=='state':
            orientation='preserve' if spec['id'].endswith(('-bt','-tb','-rl','-nested')) else 'auto'
            inspector.inspect_pair(pair['before'],pair['after'],key,orientation=orientation)
        else:
            before,same_browser=sequence_reference(key,'cases',spec,paper)
            failures=[];inspector.inspect_pair(before,pair['after'],key,failures,same_browser=same_browser)
            require(not failures,key+': sequence comparison '+str(failures))
        native=pair['after']['native'];validate_readability(native.get('readability'),key)
        validate_trials(native,{'after':pair['after']['dimensions']},key,5 if kind=='state' else 4)
    if kind=='state':
        validate_inventory(record['fixed'],{s['id']+'-A5' for s in specs},'state fixed')
        require(not record['unresolvedIdentifiers'],'state: remaining known word fractures')
        for key,pair in record['fixed'].items():
            source=expected[key][0]['source']
            for phase,row in pair.items():saved_svg(kind,row,key+'-fixed-'+phase,source)
            inspector.inspect_pair(pair['before'],pair['after'],key,fixed=True)
    else:
        validate_inventory(record['fixed'],{s['id'] for s in specs},'sequence fixed')
        require(not record['failures'],'sequence: failed comparison')
        for key,pair in record['fixed'].items():
            require(pair['after'].get('ok',True) is True,key+': expected successful fixed drawing')
            spec=next(s for s in specs if s['id']==key)
            before,same_browser=sequence_reference(key,'fixed',spec,'A5')
            for phase,row in pair.items():
                if row.get('ok') is not False:saved_svg(kind,row,key+'-fixed-'+phase,spec['source'])
            require(pair['after']['sameBrowserGeometryCompared']==same_browser,key+': fixed geometry comparison scope')
            failures=[];inspector.inspect_pair(before,pair['after'],key,failures,fixed=True,same_browser=same_browser)
            require(not failures,key+': fixed comparison')
        validate_inventory(record['customFloor'],{'seq-self-six','native-twelve-fragments'},'sequence custom floor')
        for key,row in record['customFloor'].items():
            require(row['minPaintPt']>=9.999 and row['sourcePreserved'],key+': custom font floor')
            saved_svg(kind,row,key+'-custom-font',next(s['source'] for s in specs if s['id']==key))
        for paper in PAPERS:
            row=record['cases']['seq-self-six-'+paper]['after']
            require(row['fits'] and not row['stackedCaptions'] and len(row['fragmentRows'])<=4,'sequence: short caption target')
        wanted={(name,paper,fit) for name in inspector.BLANK_LINE_CASES for paper,fit in (('A4','auto'),('A5','auto'),('A5','fixed'))} if engine=='webkit' else set()
        validate_inventory(recovered,wanted,'sequence recovered native baseline failures')
        validate_inventory([(r['id'],r['paper'],r['fit']) for r in record['baselineUnavailable']],wanted,'sequence baseline failure inventory')
        for row in record['baselineUnavailable']:
            key=row['id'] if row['fit']=='fixed' else row['id']+'-'+row['paper']
            before=record['fixed' if row['fit']=='fixed' else 'cases'][key]['before']
            require(row=={'id':row['id'],'paper':row['paper'],'fit':row['fit'],**before},key+': actual baseline error receipt')
        require(record['fixedGeometryCompared']==len(specs)-(2 if engine=='webkit' else 0),'sequence: same-browser fixed count')
    return {'sources':len(specs),'conditions':len(expected),'fixedControls':len(record['fixed']),**({'recoveredBaselineFailures':len(recovered),'fixedGeometryCompared':record['fixedGeometryCompared']} if kind=='sequence' else {})}

def saved_svg(folder,row,label,source=None):
    from verify_native_empty_rows import with_legacy_empty_row_count
    require(row.get('ok',True) is True,label+': expected successful drawing')
    diagnoses=[(d['code'],d.get('path')) for d in row['diagnostics']]
    allowed={('paper.overflow','paper.widthPt'),('paper.overflow','paper.heightPt'),('native-label-readability','nativeLayout.readability')}
    require(len(diagnoses)==len(set(diagnoses)) and set(diagnoses)<=allowed,label+': unexpected current diagnostics')
    validate_readability_diagnostic(row,label)
    if source is not None:require(row['sourceSHA256']==sha256(source.encode()).hexdigest(),label+': exact authored source')
    path=(OUT/folder/row['svgFile']).resolve()
    require(path.is_relative_to((OUT/folder).resolve()),label+': saved SVG path')
    raw=path.read_text()
    require(sha256(raw.encode()).hexdigest()==row['svgSHA256'],label+': saved SVG bytes')
    validate_saved_native_bytes(raw,with_legacy_empty_row_count(raw,row,label),label)
    return raw

def check_trials(engine,core):
    report=receipt('native-trials-'+engine,core,engine)
    require(report['uiSHA256']==sha(ROOT/'comparison/paper-diagnostics.js'),'candidate table: inspected UI bytes')
    names=('state-review-lr-preserve','native-twelve-fragments','er-audit-lr-preserve','c4-colour-with-auto-caption','state-identifier-auto','seq-self-six')
    expected={f'{name}-{paper}-{fit}':fit for name in names for paper in PAPERS for fit in ('auto','fixed')}
    validate_inventory(report['cases'],expected,'candidate table conditions')
    for key,row in report['cases'].items():
        require(row['sourcePreserved'] and row['rowCount']==row['native']['considered'] and row['selectedRows']==1,key+': candidate table/source')
        paper=key.rsplit('-',2)[1];bounds=tuple(v*72/25.4 for v in {'A4':(180,267),'A5':(118,180)}[paper])
        validate_trials(row['native'],row['placement'],key,3 if key.startswith('c4-') else 5 if key.startswith('state-identifier-auto') else 4,fixed=expected[key]=='fixed',paper=bounds)
    controls=report['controls']
    validate_inventory(controls,{'unavailableExplained','unmeasuredNotZero','scaledHeightFloor','optionalFailure'},'candidate table controls')
    require(controls['unavailableExplained'] is True and controls['unmeasuredNotZero'] is True,'candidate table: honest unavailable/unmeasured controls')
    for key in ('scaledHeightFloor','optionalFailure'):
        row=controls[key]
        require(row['sourcePreserved'] and row['rowCount']==row['native']['considered'] and row['selectedRows']==1,key+': candidate control source/UI')
        validate_trials(row['native'],row['placement'],key,4,paper=(118*72/25.4,120 if key=='scaledHeightFloor' else 180*72/25.4))
    scaled=controls['scaledHeightFloor']
    require(scaled['placement']['plannedScale']==.8 and scaled['native']['smallestTextPt']>=9.999,'candidate table: scaled physical font floor')
    require(any(not t['rendered'] for t in controls['optionalFailure']['native']['trials']) and '描画できず' in controls['optionalFailure']['text'],'candidate table: unavailable alternate retained')
    return {'conditions':len(expected),'controls':sorted(report['controls'])}

def check_reader(engine,core,development):
    from make_typography_reader import REPORTED,manuscripts
    specs=manuscripts();names=[s['id'] for s in specs]
    report=read('reader-'+engine);validate_environment(report['browser'],engine)
    require(report['strictEnvironment'] and not report['pageErrors'] and not report['externalRequests'],'reader: fixed offline browser')
    require(report['pageSHA256']==sha(OUT/'index.html') and report['fontSHA256']==sha(ROOT/'evidence/rc10/systems/editor-font.js'),'reader: actual page/font bytes')
    require(report['measurementsSHA256']==sha(OUT/'cases/current-chromium.json'),'reader: measured source bytes')
    require(report['cases']==len(specs) and report['search'],'reader: catalogue/search')
    validate_inventory(report['typeFilter'],{s['type'] for s in specs},'reader diagram types')
    validate_inventory([(r['width'],r['fontPx'],r['paper']) for r in report['layout']],{(w,f,p) for w,f in ((1440,16),(390,16),(320,32)) for p in PAPERS},'reader responsive views')
    require(all(r['horizontalOverflow']<=1 and not r['missingGlyphs'] for r in report['layout']),'reader: width/glyphs')
    measured=receipt('cases/current-'+engine,core,engine,strict=True)
    require(measured['version']==RELEASE and measured['mode']=='proof' and measured['theme']=='sumikei','reader: current proof theme/version')
    validate_inventory([r['id'] for r in measured['cases']],names,'reader measured inventory')
    full={r['id']:r for r in development['cases']}
    for row in measured['cases']:
        expected=full[row['id']]
        require(row==expected,'reader: subset differs from full measured catalogue '+row['id'])
    chromium=receipt('cases/current-chromium',core,'chromium',strict=True)
    current={r['id']:r for r in chromium['cases']}
    match=re.search(r'<script(?=[^>]*\bid=["\']records["\'])[^>]*>(.*?)</script>',(OUT/'index.html').read_text(),re.S)
    require(match is not None,'reader: source payload');payload=json.loads(match.group(1))
    require(list(payload)==names and {k for k,r in payload.items() if r['baselineFigures']}==set(REPORTED),'reader: exact manuscript/baseline order')
    baseline=receipt('cases/before-chromium',RC18_CORE_SHA256,'chromium',strict=True)
    require(baseline['version']=='0.1.0-rc.18' and baseline['mode']=='view' and baseline['theme']=='sumikei','reader: explicit RC18 baseline')
    validate_inventory([r['id'] for r in baseline['cases']],REPORTED,'reader baseline sources');old={r['id']:r for r in baseline['cases']}
    comparisons=set()
    for spec in specs:
        name=spec['id'];row=payload[name];source=current[name]
        require(row['type']==spec['type'] and set(row['papers'])==PAPERS and source['sourceSHA256']==sha(spec['sourcePath']),name+': reader source/type')
        require(set(row['baselineFigures'])==(PAPERS if name in REPORTED else set()),name+': before papers')
        for paper,result in row['papers'].items():
            item=source['papers'][paper]
            require(result['ok']==item['ok'] and result['printable']==(item['ok'] and not item['diagnostics']),name+': reader outcome')
            require(result['diagnostics']==[d['message'] for d in item['diagnostics']],name+': exact visible diagnoses')
            if item['ok']:
                require(result['image']==f'figures/{name}-{paper}.svg',name+': current drawing path')
                raw=(OUT/'cases/current-svg'/f'{name}-{paper}.svg').read_text()
                validate_saved_drawing(raw,(OUT/result['image']).read_text(),item['svgSHA256'],sha(OUT/result['image']),name)
            else:require(result['image'] is None and not result['printable'],name+': failed proof has no fitting drawing')
            if name not in REPORTED:continue
            previous=row['baselineFigures'][paper];declaration=old[name];before=declaration['papers'][paper]
            require(before['sourcePreserved'] and before['ok'] and not before['missing'] and not before['outside'] and not before['broken'] and before['minPt']>=7.49,name+': visible baseline')
            require({d['code'] for d in before['diagnostics']}<=({'native-label-geometry'} if before['fits'] else {'paper.overflow'}),name+': honest baseline diagnostic')
            require(previous['sourceSHA256']==declaration['sourceSHA256']==source['sourceSHA256'],name+': unchanged baseline source')
            require(previous['coreSHA256']==RC18_CORE_SHA256 and previous['diagnostics']==[d['message'] for d in before['diagnostics']],name+': baseline core/diagnostic')
            require(previous['image']=='figures/before-'+before['svgFile'] and previous['rawSHA256']==before['svgSHA256'],name+': exact baseline figure')
            raw=(OUT/'cases/before-svg'/before['svgFile']).read_text();validate_saved_drawing(raw,(OUT/previous['image']).read_text(),previous['rawSHA256'],previous['svgSHA256'],name+' baseline')
            if result['image']:comparisons.update((name,paper,width) for width in (1440,390,320))
    validate_inventory([(r['id'],r['paper'],r['width']) for r in report['baselineComparisons']],comparisons,'reader baseline views')
    for row in report['baselineComparisons']:
        require(row['image']==payload[row['id']]['baselineFigures'][row['paper']]['image'],'reader: inspected before image')
        a,b=row['displayAreas']['current'],row['displayAreas']['before']
        require(len(a)==len(b)==2 and all(x>0 and y>0 and abs(x-y)<.1 for x,y in zip(a,b)),'reader: equal before/after display area')
    return measured,{'manuscripts':len(specs),'responsiveViews':len(report['layout']),'baselineSources':len(REPORTED),'baselineViews':len(comparisons),'diagnosedCardsPreserved':sum(not p['ok'] for r in payload.values() for p in r['papers'].values())}

def check_reported_routing(engine,core):
    inspector=prior.driver('inspect_routing_readability')
    specs=[s for s in inspector.documents() if s['id'] in ('request-path','japanese-review-labels')]
    report=receipt('routing/routing-readability-'+engine,core,engine,baseline=True,strict=True)
    require(not report['baselineOnly'] and not report['failures'] and not report['negativeControls'],'reported routing: complete selected-source comparison')
    require(report['sourceSHA256']=={s['id']:sha(ROOT/s['path']) for s in specs},'reported routing: authored source bytes')
    expected={row['key']:row for row in inspector.conditions(specs)}
    validate_inventory(report['cases'],expected,'reported routing source/paper/UI options')
    for key,pair in report['cases'].items():
        condition=expected[key];spec=condition['spec']
        require(all(pair[field]==value for field,value in condition.items()) and pair['sourceSHA256']==report['sourceSHA256'][spec['id']],key+': routing source/options')
        for phase in ('before','after'):
            row=pair[phase]
            require(row['paper']==condition['paper'],key+': routing physical paper')
            prior.validate_flow_row(row,spec,key+'-'+phase,current=phase=='after')
            validate_diagnostics(row['diagnostics'],condition['requiredDiagnostics'],key)
            require(row['svgFile']==f'{key}-{phase}-{engine}.svg',key+': routing drawing path')
            raw=(OUT/'routing'/row['svgFile']).read_text()
            require(sha256(raw.encode()).hexdigest()==row['svgSHA256'],key+': actual routed SVG bytes')
            prior.validate_saved_flow_svg(raw,row,key+'-'+phase)
        before,after=pair['before'],pair['after']
        prior.validate_painted_pair(before,after,key,allow_nominal=True)
        require(before['layout']==after['layout'],key+': reported routing layout changed')
        require(not condition['forbidFold'] or not after['layout'].get('fold'),key+': unavailable fold must remain diagnosed')
    return {'sources':len(specs),'conditions':len(expected),'layoutPreserved':True,'savedSvgComparisons':len(expected)*2}

def check_flow_implementation():
    historical=archived_verification()['reviewFilesSHA256']
    expected={k:v for k,v in historical.items() if k.startswith('src/layout/')}
    actual={'src/layout/'+k:v for k,v in file_manifest(ROOT/'src/layout').items()}
    require(actual==expected,'implementation: flow layout files changed')
    return {'unchangedFlowLayoutFiles':len(actual)}

def check_printed(core,measured):
    # The print contract is unchanged; only the manuscript provider, output
    # directory and release-relative PDF paths differ. Keep the full original
    # SVG/font/margin/text inspections, rather than trusting the PDF receipt.
    import fitz
    from PIL import Image
    from make_typography_reader import manuscripts
    report=receipt('printed',core,'chromium')
    require(report['measurementsSHA256']==sha(OUT/'cases/current-chromium.json'),'PDF: current measurements')
    wanted=[r['id'] for r in manuscripts()];sources={r['id']:r for r in measured['cases']}
    require(set(report['books'])==PAPERS,'PDF: both papers')
    for paper,book in report['books'].items():
        require(book['path']==f'evidence/rc19/paper-{paper}.pdf' and sha(ROOT/book['path'])==book['sha256'],'PDF: current file bytes')
        require([r['id'] for r in book['pages']]==wanted and [r['page'] for r in book['pages']]==list(range(1,len(wanted)+1)),'PDF: page inventory/order')
        with fitz.open(ROOT/book['path']) as pdf:
            require(len(pdf)==len(wanted),'PDF: actual page count')
            for page in book['pages']:
                source=sources[page['id']];item=source['papers'][paper]
                require(page['sourceSHA256']==source['sourceSHA256'] and page['type']==source['type'],'PDF: authored source/type')
                sheet=pdf[page['page']-1];region=sheet.rect+(0,14.5*72/25.4,0,-13*72/25.4);actual=''.join(sheet.get_text(clip=region).split())
                mm_width,mm_height={'A4':(210,297),'A5':(148,210)}[paper]
                require(abs(sheet.rect.width-mm_width*72/25.4)<.05 and abs(sheet.rect.height-mm_height*72/25.4)<.05,'PDF: actual page size')
                spans=[span for block in sheet.get_text('dict',clip=region)['blocks'] if 'lines' in block for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                require(spans and abs(min(s['size'] for s in spans)-page['minTextPt'])<.001,'PDF: actual printed font')
                if item['ok'] and not item['diagnostics']:
                    require(page['outcome']=='drawn' and page['anchors']==source['anchors'],'PDF: drawn source anchors')
                    require(abs(page['minTextPt']-item['minPt'])<.3 and page['minTextPt']>=7.49 and min(page['marginsMm'])>14.7 and len(sheet.get_drawings())>=2,'PDF: actual drawing/font/margins')
                    # PDF path bounds include hidden portions of clipped SVG
                    # lifelines. Measure the rendered body at 144 dpi instead;
                    # this also distinguishes white page backgrounds from ink.
                    # Header/footer artwork is outside the body region.
                    raster_scale=2
                    pix=sheet.get_pixmap(matrix=fitz.Matrix(raster_scale,raster_scale),colorspace=fitz.csGRAY,clip=region,alpha=False)
                    pixels=Image.frombytes('L',(pix.width,pix.height),pix.samples)
                    bounds=pixels.point([255 if value<240 else 0 for value in range(256)]).getbbox()
                    require(bounds is not None,'PDF: no actual diagram ink')
                    # Pixmap origins use device pixels and include clip rounding.
                    # Retaining those origins avoids a subpixel top-margin shift.
                    x0,y0,x1,y1=((bounds[0]+pix.x)/raster_scale,(bounds[1]+pix.y)/raster_scale,(bounds[2]+pix.x)/raster_scale,(bounds[3]+pix.y)/raster_scale)
                    actual_margins=(x0,y0,sheet.rect.width-x1,sheet.rect.height-y1)
                    require(min(actual_margins)*25.4/72>14.6,'PDF: actual diagram enters page margin')
                    raw=(OUT/'cases/current-svg'/f'{page["id"]}-{paper}.svg').read_text();printed=(OUT/'figures'/f'{page["id"]}-{paper}.svg').read_text()
                    require(page['measuredSvgSHA256']==item['svgSHA256'],'PDF: exact measured drawing');validate_saved_drawing(raw,printed,item['svgSHA256'],page['svgSHA256'],page['id']);anchors=page['anchors']
                else:
                    require(page['outcome']=='diagnosed' and page['minTextPt']>=9.5,'PDF: readable diagnosis')
                    require(page['codes']==[d['code'] for d in item['diagnostics']] and page['messages']==[d['message'] for d in item['diagnostics']],'PDF: exact diagnostic content');anchors=page['messages']
                require(all(''.join(a.split()) in actual for a in anchors),'PDF: actual preserved text')
    require(report['physicalPrinterChecked'] is False,'PDF: physical printer unmeasured')
    return report

def check_runtime(core,supplied):
    record=receipt('runtime',core)
    require(record['previousArchiveSHA256']==RC18_ZIP_SHA256,'runtime: RC18 archive reference')
    with TemporaryDirectory() as temporary:
        target=Path(temporary)/'runtime.zip';create_runtime(target,host_mermaid=ROOT/'comparison/vendor/mermaid-12.2.0.min.js')
        require(sha(target)==record['runtimeSHA256'],'runtime: reproducible archive')
        if supplied is not None:require(sha(supplied)==record['runtimeSHA256'],'runtime: supplied archive')
    for engine in ENGINES:
        row=read('runtime-'+engine)
        require(row['engine']==engine and row['version']==PIN[engine] and not row['externalRequests'],'runtime: fixed offline browser')
        require(row['archiveSHA256']==record['runtimeSHA256'],'runtime: tested archive')
        require(row['runtime']['version']==row['outcome']['version']==RELEASE and row['runtime']['scripts']['dist/zugumi.js']==core,'runtime: release/core')
        require(row['outcome']['bridge'] and [r['engine'] for r in row['outcome']['rows']]==['print','mermaid','beautiful'],'runtime: bridge/engines')
        require(all(r['sourcePreserved'] and r['terminalLabel'] for r in row['outcome']['rows']),'runtime: authored source/labels')
        require(len(row['cyclicProof'])==4 and all(r['fits'] and r['edges']==5 for r in row['cyclicProof']),'runtime: cyclic meaning/themes')
        host=row['heightThroughHost'];require(host['sourcePreserved'] and host['scale']==1 and host['nodes']==host['edges']==14,'runtime: physical host graph')
        require(abs(host['usableMm']-220)<.025 and abs(host['drawnMm']-220)<.025,'runtime: physical height')
    return record


def check_manuscript_archive():
    import zipfile
    from make_typography_reader import manuscripts, REPORTED
    from package_typography_manuscripts import package
    path=OUT/'manuscripts.zip';specs=manuscripts()
    with TemporaryDirectory() as temporary:
        reproduced=Path(temporary)/'manuscripts.zip';package(reproduced)
        require(path.read_bytes()==reproduced.read_bytes(),'manuscripts: reproducible archive bytes')
    with zipfile.ZipFile(path) as archive:
        expected={'README.md','manifest.json'}|{'manuscripts/'+s['id']+'.mmd' for s in specs}
        validate_inventory(archive.namelist(),expected,'manuscripts: exact archive inventory')
        manifest=json.loads(archive.read('manifest.json'))
        require(manifest['release']==RELEASE,'manuscripts: release')
        validate_inventory([s['id'] for s in manifest['cases']],{s['id'] for s in specs},'manuscripts: source inventory')
        for spec,row in zip(specs,manifest['cases']):
            require(row['id']==spec['id'] and row['sourcePath']==spec['sourcePath'].relative_to(ROOT).as_posix(),'manuscripts: source order/path')
            raw=archive.read(row['file'])
            require(raw==spec['sourcePath'].read_bytes() and sha256(raw).hexdigest()==row['sourceSHA256'],'manuscripts: exact authored bytes')
            require(row['comparedWithRC18']==(spec['id'] in REPORTED),'manuscripts: baseline scope')
    return {'sources':len(specs),'baselineSources':len(REPORTED),'sha256':sha(path)}

def audit_receipt_cores(core):
    for file in OUT.rglob('*.json'):
        if file.name=='verification.json':continue
        record=json.loads(file.read_text())
        if isinstance(record,dict) and 'coreSHA256' in record:
            expected=RC18_CORE_SHA256 if file.relative_to(OUT).as_posix()=='cases/before-chromium.json' else core
            require(record['coreSHA256']==expected,str(file)+': stale evidence core')


def check_readability_probe(engine):
    record=read('native-readability-'+engine)
    validate_environment(record['environment'],engine)
    require(not record['externalRequests'],'readability: external requests')
    require(record['moduleSHA256']==sha(ROOT/'src/native-label-readability.ts'),'readability: measured module bytes')
    controls=record['controls']
    for key in ('fracture','camelCase','authored','sameBaseline','innerWords','foreignObject','htmlSoftWrap','stack','explicitStack','unmatched','missing','ambiguous','unsupported','overLimit'):
        require(key in controls,'readability: missing independent control '+key)
    require(controls['fracture']['wordSplits']==1 and controls['camelCase']['wordSplits']==0 and controls['authored']['wordSplits']==0,'readability: actual word boundaries')
    require(controls['stack']['stackedLabels']==1 and controls['explicitStack']['stackedLabels']==0,'readability: explicit stack distinction')
    for row in controls.values():validate_readability(row,'readability control')
    for key,reason in {'unmatched':'rendered-label-unmatched','missing':'source-label-unmatched','ambiguous':'ambiguous-source-label','unsupported':'unsupported-diagram','overLimit':'audit-limit','duplicateNestedId':'unsupported-source','duplicateImplicitId':'unsupported-source','unclosedGroup':'unsupported-source'}.items():
        require(key in controls and not controls[key]['complete'] and reason in controls[key]['reasons'],'readability: negative control '+key)
    for key in ('nestedOwners','nestedTwoLevels','descriptionAfterDeclaration'):
        require(key in controls and controls[key]['complete'],'readability: positive control '+key)
    require(len(record['baseline'])>=36,'readability: actual baseline SVG coverage')
    for name,row in record['baseline'].items():
        validate_readability(row,'readability '+name)
        require(re.fullmatch(r'[a-f0-9]{64}',row['svgSHA256']),'readability: SVG fingerprint')
    return {'independentControls':len(controls),'actualSvgAudits':len(record['baseline'])}


def check_saved_readability(engine,core,development):
    record=receipt('saved-label-readability-'+engine,core,engine)
    require(record['recordSHA256']==sha(OUT/('development-'+engine+'.json')),'saved readability: full catalogue bytes')
    require(record['moduleSHA256']==sha(ROOT/'src/native-label-readability.ts'),'saved readability: module bytes')
    expected={row['id']+'-'+paper:(row,item) for row in development['cases'] if row['type'] in ('stateDiagram-v2','sequenceDiagram') for paper,item in row['papers'].items() if item['ok']}
    validate_inventory(record['cases'],expected,'saved readability: every successful native audit')
    require(record['checkedCases']==len(expected),'saved readability: actual case count')
    for key,(source,item) in expected.items():
        result=record['cases'][key];audit=item['profile']['readability']
        checksum=sha256(json.dumps(audit,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        require(result['sourceSHA256']==source['sourceSHA256'] and result['svgSHA256']==item['svgSHA256'],'saved readability: exact source and SVG '+key)
        require(result['recordedAuditSHA256']==result['measuredAuditSHA256']==checksum,'saved readability: actual SVG lines differ '+key)
        require(result['complete']==audit['complete'],'saved readability: measured scope '+key)
    require(len(record['controls'])==7 and all(value is True for value in record['controls'].values()),'saved readability: rejection controls')
    return {'conditions':len(expected),'complete':sum(item['profile']['readability']['complete'] for _,item in expected.values()),'rejectionControls':len(record['controls'])}


def verify(previous_archive=None,runtime=None):
    require(json.loads((ROOT/'package.json').read_text())['version']==RELEASE,'RC19 verifier called for another release')
    if previous_archive is not None:require(sha(previous_archive)==RC18_ZIP_SHA256,'Wrong RC18 source archive')
    archived_verification();bundles=bundle_hashes();core=bundles['dist/zugumi.js']
    require(RC19_CORE_SHA256 and core==RC19_CORE_SHA256,'RC19: unfrozen distribution core')
    checks={'previousArchiveSHA256':RC18_ZIP_SHA256,'previousVerificationSHA256':RC18_VERIFICATION_SHA256,'flowImplementation':check_flow_implementation(),'manuscripts':check_manuscript_archive()}
    measured=None
    for engine in ENGINES:
        full,catalogue=check_catalogue(engine,core)
        subset,reader=check_reader(engine,core,full)
        if engine=='chromium':measured=subset
        checks[engine]={'catalogue':catalogue,'state':check_typography('state',engine,core),'sequence':check_typography('sequence',engine,core),'nativeTrials':check_trials(engine,core),'readabilityProbe':check_readability_probe(engine),'savedReadability':check_saved_readability(engine,core,full),'reportedRouting':check_reported_routing(engine,core),'reader':reader}
        timing=check_timing(OUT/('typography-timing-'+engine+'.json'),root=ROOT,browser=engine)
        checks[engine]['performance']={'cases':len(timing['cases']),'verifiedRawSamples':64,'recordSHA256':sha(OUT/('typography-timing-'+engine+'.json'))}
    require(checks['chromium']['catalogue']['outcomes']==checks['webkit']['catalogue']['outcomes'],'catalogue: browser outcomes differ')
    printed=check_printed(core,measured);runtime_record=check_runtime(core,runtime);audit_receipt_cores(core)
    target=OUT/'verification.json';folders=('src','scripts','tests','engineering','fixtures','evidence/rc10/systems','distribution')
    result={'release':RELEASE,'unit':unit_results(),'pythonTests':python_checks(),'guideLinksChecked':local_links(),'browserChecks':checks,'runtimeSHA256':runtime_record['runtimeSHA256'],'bundleSHA256':bundles,'comparisonSHA256':comparison_hashes(),'distributionSHA256':{'dist/'+name:value for name,value in file_manifest(ROOT/'dist').items()},'evidenceSHA256':file_manifest(OUT,target),'reviewFilesSHA256':{folder+'/'+name:value for folder in folders for name,value in file_manifest(ROOT/folder).items()},'engineeringBooks':{paper:book['sha256'] for paper,book in printed['books'].items()},'historicalEvidence':'RC1–RC18 receipts remain historical. Every RC19 current receipt binds to the frozen RC19 core. RC18 references preserve authored source and pin the core, archive and archived verification separately. Physical printing and macOS WKWebView remain unmeasured.','physicalPrinterChecked':False}
    write_json(target,result);print(RELEASE,result['unit'],result['pythonTests']);return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous',type=Path);parser.add_argument('--runtime',type=Path)
    args=parser.parse_args();verify(args.previous,args.runtime)
