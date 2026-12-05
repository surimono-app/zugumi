"""Bind RC18 native refinements, source intent and delivery to the inspected bytes.

RC17 remains the immutable comparison renderer. Browser records are checked
against their source inventory, serialized SVG, physical paper bounds and the
reader/PDF/runtime actually delivered. Historical receipts are not current tests.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import verify_rc17 as prior
from browser_env import ROOT, PIN, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import local_links, unit_results
from verify_native_fit_timing import check as check_timing
from verify_rc5 import file_manifest, python_checks

OUT=ROOT/'evidence/rc18'
RELEASE='0.1.0-rc.18'
RC17_CORE_SHA256='fc19a5d282eb6f5f2f2395125bfb35ae6b8ce4b655c8607eadffcf0d3ec99a70'
RC17_ZIP_SHA256='ffe47d315390f27a6c43a78a3422ae330038142dc0e5e35b4a40613c9a1b3610'
RC17_VERIFICATION_SHA256='390bfd8870369fff14e93bff5b1878f69dc3ff5a51e055327e8106a070aca5ef'
# Freeze this only after integration; no current receipt may certify another core.
RC18_CORE_SHA256='56d808781c5a12d7f2163cd7dd8d3af3ab61e4146fc04fdb7cf6fa07068ac10b'
ENGINES=('chromium','webkit')
PAPERS={'A4','A5'}
require,sha=prior.require,prior.sha
validate_inventory,validate_environment=prior.validate_inventory,prior.validate_environment
validate_diagnostics,validate_saved_drawing=prior.validate_diagnostics,prior.validate_saved_drawing


def read(name):return json.loads((OUT/(name+'.json')).read_text())


def receipt(name,core,engine=None,baseline=False,strict=False):
    record=read(name)
    require(record['coreSHA256']==core,name+': stale core')
    require(not record.get('externalRequests') and not record.get('pageErrors'),name+': runtime/network')
    if baseline:require(record.get('beforeSHA256',record.get('previousSHA256'))==RC17_CORE_SHA256,name+': RC17 reference')
    if engine:
        env=record.get('environment',record.get('browser'))
        if isinstance(env,dict):validate_environment(env,engine)
        else:require(env==PIN[engine],name+': browser version')
    if strict:require(record['strictEnvironment'],name+': strict environment')
    return record


def archived_verification():
    path=ROOT/'evidence/rc17/verification.json'
    require(sha(path)==RC17_VERIFICATION_SHA256,'baseline: archived RC17 verification bytes')
    record=json.loads(path.read_text())
    require(record['bundleSHA256']['dist/zugumi.js']==RC17_CORE_SHA256,'baseline: verified RC17 core')
    return record


def candidate_budget(kind,source):
    base=4 if kind in ('erDiagram','stateDiagram-v2','sequenceDiagram') else 3
    auto=bool(re.search(r'%% zugumi:.*\borientation=auto\b',source))
    return base+int(auto and kind in ('classDiagram','stateDiagram-v2','erDiagram'))


def finite(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and isfinite(value)


def validate_trials(native,placement,label,budget,fixed=False,paper=None):
    trials=native.get('trials')
    require(isinstance(trials,list) and len(trials)==native['considered'] and 1<=len(trials)<=budget,label+': candidate inventory/budget')
    allowed={'standard','compact','wrapped','direction','er-readable','state-layout','sequence-fragments'}
    require(len({row['strategy'] for row in trials})==len(trials),label+': duplicate candidate strategy')
    for trial in trials:
        require(trial['strategy'] in allowed and isinstance(trial['selected'],bool) and isinstance(trial['rendered'],bool),label+': candidate identity')
        if not trial['rendered']:
            require(set(trial)=={'strategy','selected','rendered'} and not trial['selected'],label+': fabricated unavailable candidate')
            continue
        require(all(finite(trial.get(k)) and trial[k]>0 for k in ('widthPt','heightPt','fitSmallestTextPt')),label+': finite candidate dimensions/type')
        require(isinstance(trial['fitsAtPlannedScale'],bool),label+': candidate paper result')
        if paper is not None:require(trial['fitsAtPlannedScale']==(trial['widthPt']<=paper[0] and trial['heightPt']<=paper[1]),label+': candidate fit differs from measured dimensions')
        for key in ('outsideLabels','overfullLabels'):
            require(isinstance(trial[key],int) and trial[key]>=0,label+': candidate geometry')
        require(trial['overlappingLabels'] is None or isinstance(trial['overlappingLabels'],int) and trial['overlappingLabels']>=0,label+': unmeasured overlap must remain null')
        for key in ('contacts','crossings'):
            if key in trial:require(isinstance(trial[key],int) and trial[key]>=0,label+': measured candidate '+key)
    selected=[trial for trial in trials if trial['selected']]
    require(len(selected)==1 and selected[0]['rendered'],label+': one rendered candidate selected')
    require(finite(native['layoutScale']) and native['layoutScale']>0,label+': finite candidate scale')
    for key in ('widthPt','heightPt'):
        require(abs(selected[0][key]*native['layoutScale']-placement['after'][key])<.001,label+': selected candidate dimensions differ from actual drawing')
    if fixed:require(len(trials)==1 and selected[0]['strategy']=='standard',label+': fixed candidate strategy')


def validate_declared_page(item,spec,paper,label,budget):
    warnings=spec['expectedWarnings'].get(paper,[])
    if not warnings:
        return prior.prior.prior.validate_page(item,label,paper,spec['expectedDiagnostics'].get(paper,()),paper in spec['allowPaperOverflow'],budget)
    require(not spec['expectedDiagnostics'].get(paper),label+': conflicting declared diagnostics')
    validate_diagnostics(item['diagnostics'],warnings,label)
    require(item['ok'] and item['fits'],label+': author warning requires fitting drawing')
    profile=item.get('profile') or {}
    prior.prior.prior.validate_visible(item,label,budget,profile.get('overlappingLabels',0))
    audit=profile.get('c4Geometry',{})
    require(profile.get('overlappingLabels',0)>0 or audit.get('complete') and audit.get('captionNodeContacts',0)>0,label+': declared warning must describe measured contact')
    width,height={'A4':(180,267),'A5':(118,180)}[paper]
    require(item['widthPt']<=width*72/25.4+.06 and item['heightPt']<=height*72/25.4+.06,label+': author warning paper dimensions')
    return 'author-warning'


def validate_native_pair(before,after,label,*,fixed=False,floor=8):
    fields=('text','messages','actors') if 'messages' in after else ('text','edges')
    prior.prior.prior.validate_pair(before,after,label,fields,floor=floor,budget=1 if fixed else 4)
    require(not after.get('broken'),label+': broken SVG references')
    require(finite(after['minPaintPt']) and after['minPaintPt']>=floor-.01,label+': actual printed font floor')
    require(after['minPaintPt']>=before['minPaintPt']-.1,label+': actual font regression')
    if 'orientationPolicy' in after['native']:
        require(after['native']['selectedDirection']==after['native']['sourceDirection'],label+': authored native direction')
    if fixed:require(after['geometry']==before['geometry'],label+': fixed native geometry')


def table_meaning(row):
    return sorted((t['name'],[[c['kind'],c['text']] for c in t['cells']],t['colors']) for t in row['tables'])


def validate_er_pair(before,after,label,fixed=False):
    require(after['ok'] and after['sourcePreserved'] and not after.get('broken'),label+': ER source/drawing')
    for field in ('text','edges'):require(after[field]==before[field],label+': ER '+field+' meaning')
    require(after['routes']['endpoints']==before['routes']['endpoints'],label+': ER relationship owners')
    for field in ('crossingPairs','nodeTraversals'):
        require(len(after['routes'][field])<=len(before['routes'][field]),label+': ER '+field)
    require(not before['fits'] or after['fits'],label+': ER new paper limit')
    native=after['native']
    require(native['selectedDirection']==native['sourceDirection'],label+': ER authored direction')
    require(1<=native['considered']<=(1 if fixed else 4),label+': ER candidate budget')
    require(finite(native['smallestTextPt']) and native['smallestTextPt']>=7.999,label+': ER font floor')
    require(not native['outsideLabels'] and not native['overfullLabels'] and native['overlappingLabels']<=before['native']['overlappingLabels'],label+': ER label geometry')
    if 'tables' in after:
        require(table_meaning(before)==table_meaning(after),label+': ER attribute cells or colors')
        for table in after['tables']:
            for cell in table['cells']:
                require(not cell['outside'] and not cell['columnCrossing'],label+': ER cell crosses boundary')
                if cell['fontPt'] is not None:require(finite(cell['fontPt']) and cell['fontPt']>=7.99,label+': ER actual cell font')
    if fixed:
        for field in ('routes','fits','dimensions'):require(after[field]==before[field],label+': fixed ER '+field)


def validate_c4_pair(before,after,locked,paper,label,fixed=False):
    from inspect_c4_caption_groups import same_caption_geometry
    require(after['ok'] and after['sourcePreserved'],label+': C4 source/drawing')
    for field in ('text','shapes','markers'):require(after[field]==before[field],label+': C4 '+field)
    require([g['owners'] for g in after['groups']]==[g['owners'] for g in before['groups']],label+': C4 relationship owners')
    require(1<=after['native']['considered']<=(1 if fixed else 3),label+': C4 candidate budget')
    if fixed:
        require(same_caption_geometry(before,after),label+': fixed C4 geometry')
        return
    require(after['fits'] and after['native']['smallestTextPt']>=7.999,label+': C4 readable paper')
    for index,group in enumerate(after['groups']):
        if index in locked:
            if paper=='A4':require(same_caption_geometry({'groups':[before['groups'][index]]},{'groups':[group]}),label+': author caption position')
        else:
            require(all(c['contacts']==0 for c in group['captions']),label+': automatic caption crosses a node')
            for caption in group['captions']:
                if caption['text']=='検索を実行':require(any('検索' in line for line in caption['lines']),label+': Japanese caption word split')


def saved_svg(folder,row,label,source=None):
    if source is not None:require(row['sourceSHA256']==sha256(source.encode()).hexdigest(),label+': exact authored source')
    path=(OUT/folder/row['svgFile']).resolve()
    require(path.is_relative_to((OUT/folder).resolve()),label+': saved SVG path')
    raw=path.read_text()
    require(sha256(raw.encode()).hexdigest()==row['svgSHA256'],label+': saved SVG bytes')
    validate_saved_native_bytes(raw,row,label)
    return raw


def validate_saved_native_bytes(raw,row,label):
    root=ET.fromstring(raw);tag=lambda e:e.tag.rsplit('}',1)[-1]
    require(tag(root)=='svg' and not any(tag(e) in ('script','foreignObject') for e in root.iter()),label+': static saved SVG')
    parents={child:p for p in root.iter() for child in p}
    def chain(e):
        while e is not None:yield e;e=parents.get(e)
    outside=lambda e:not any(tag(p)=='defs' for p in chain(e))
    texts=[e for e in root.iter() if tag(e)=='text' and outside(e)]
    actual=[re.sub(r'\s+','',''.join(e.itertext())) for e in texts]
    actual=''.join(actual) if isinstance(row['text'],str) else sorted(t for t in actual if t)
    require(actual==row['text'],label+': saved SVG complete text')
    for text in texts:
        require(all(e.get('display')!='none' and e.get('visibility') not in ('hidden','collapse') and e.get('opacity')!='0' for e in chain(text)),label+': saved SVG hidden text')
    if 'geometry' in row:
        # The state producer normalizes only provably straight cubic sides of
        # choice boxes in addition to notes. Restore their exact raw path for
        # the existing saved-SVG checker after proving that normalization.
        adapted=deepcopy(row)
        elements=[e for e in root.iter() if tag(e) in ('path','rect','line','polygon','polyline','circle','ellipse') and outside(e)]
        for e,geometry in zip(elements,adapted['geometry']):
            if any('node' in p.get('class','').split() for p in chain(e)) and not any('statediagram-note' in p.get('class','').split() for p in chain(e)) and isinstance(geometry[1],str) and geometry[1].startswith('[['):
                require(prior.canonical_note_path(e.get('d'))==json.loads(geometry[1]),label+': saved state path normalization')
                geometry[1]=e.get('d')
        prior.validate_saved_native_svg(raw,adapted,label)
    else:
        viewport=[float(v) for v in root.get('viewBox','').split()]
        require(len(viewport)==4 and all(finite(v) for v in viewport) and min(viewport[2:])>0,label+': SVG viewport')
        height=prior.numeric(root.get('height'),label)
        if 'dimensions' in row:
            require(abs(height-row['dimensions']['heightPt'])<.001 and abs(prior.numeric(root.get('width'),label)-row['dimensions']['widthPt'])<.001,label+': SVG physical dimensions')
        fonts=[]
        for e in root.iter():
            if tag(e) not in ('text','tspan') or not outside(e) or not (e.text or '').strip():continue
            ancestors=list(chain(e));size=next((p.get('font-size') for p in ancestors if p.get('font-size')),None)
            require(size is not None,label+': explicit native font')
            scale=height/viewport[3]
            for p in ancestors:
                for op,values in re.findall(r'([a-zA-Z]+)\(([^)]*)\)',p.get('transform','')):
                    numbers=[float(v) for v in re.findall(prior.NUMBER,values)]
                    require(op in ('translate','scale') and len(numbers) in (1,2),label+': known native text transform')
                    if op=='scale':scale*=abs(numbers[-1])
            fonts.append(prior.numeric(size,label)*scale)
        require(fonts and all(finite(v) for v in fonts) and min(fonts)>=7.99,label+': actual saved font floor')
        ids={e.get('id'):e for e in root.iter() if e.get('id')}
        for e in root.iter():
            for attr in ('marker-start','marker-end'):
                if e.get(attr) and e.get(attr)!='none':
                    m=re.fullmatch(r'url\(["\']?#([^"\')]+)["\']?\)',e.get(attr))
                    require(m is not None and m.group(1) in ids,label+': saved marker reference')
        if 'tables' in row:
            nodes=[e for e in root.iter() if tag(e)=='g' and 'node' in e.get('class','').split()]
            require(len(nodes)==len(row['tables']),label+': saved table count')
            actual_cells=[]
            for node in nodes:
                cells=[g for g in node if tag(g)=='g' and 'label' in g.get('class','').split()]
                values=[[g.get('class'),''.join(g.itertext())] for g in cells]
                actual_cells.append((values[0][1],values,node.get('data-zg-er-reflow')=='true'))
            expected=sorted((t['name'],[[c['kind'],c['text']] for c in t['cells']],t['reflow']) for t in row['tables'])
            require(sorted(actual_cells)==expected,label+': saved attribute rows/cells')
            paths=[e for e in root.iter() if tag(e)=='path' and e.get('data-edge')=='true']
            validate_inventory([p.get('data-id') for p in paths],[e['id'] for e in row['edges']],label+' saved relationship IDs')
            by_id={p.get('data-id'):p for p in paths}
            def fingerprint(e):
                return (tag(e),sorted((k,v) for k,v in e.attrib.items() if k!='id'),(e.text or '').strip(),[fingerprint(c) for c in e])
            for edge in row['edges']:
                path=by_id[edge['id']]
                require(path.get('stroke-dasharray',root.get('stroke-dasharray','none'))==edge['dash'],label+': saved ER line type')
                for end in ('start','end'):
                    marker=path.get('marker-'+end)
                    if not marker or marker=='none':require(edge[end] is None,label+': saved ER missing cardinality')
                    else:
                        match=re.fullmatch(r'url\(["\']?#([^"\')]+)["\']?\)',marker)
                        require(match is not None and edge[end] is not None,label+': saved ER marker meaning')
                        expected_shapes=ET.fromstring('<g>'+edge[end]+'</g>')
                        require([fingerprint(c) for c in ids[match.group(1)]]==[fingerprint(c) for c in expected_shapes],label+': saved ER cardinality meaning')

        if 'groups' in row:
            links=[e for e in root.iter() if tag(e) in ('line','path') and outside(e) and (e.get('marker-end') or e.get('marker-start'))]
            require(len(links)==len(row['groups']),label+': saved C4 relationship count')
            require(sorted(e.get('d') for marker in root.iter() if tag(marker)=='marker' for e in marker.iter() if tag(e)=='path')==row['markers'],label+': saved C4 marker meaning')
    return raw


def check_er(engine,core):
    inspector=prior.driver('inspect_er_refinements');specs=inspector.cases()
    record=receipt('er/er-refinements-'+engine,core,engine,baseline=True)
    expected={s['id']+'-'+paper:(s,paper) for s in specs for paper in PAPERS}
    validate_inventory(record['cases'],expected,'ER conditions')
    improved=[];limits=[]
    for key,pair in record['cases'].items():
        spec,paper=expected[key]
        require(set(pair)=={'before','after'},key+': complete comparison')
        for phase,row in pair.items():
            require(row['svgFile']==f'svg/{key}-{phase}-{engine}.svg',key+': ER drawing path')
            saved_svg('er',row,key+'-'+phase,spec['source']);prior.validate_native_paper(row,paper,key+'-'+phase)
        validate_er_pair(pair['before'],pair['after'],key)
        if pair['after']['fits'] and not pair['before']['fits']:improved.append(key)
        if not pair['after']['fits']:
            require(paper in spec.get('allowPaperOverflow',[]),key+': undeclared ER paper limit');limits.append(key)
    validate_inventory(record['fixed'],[s['id'] for s in specs],'ER fixed controls')
    for key,pair in record['fixed'].items():
        validate_er_pair(pair['before'],pair['after'],key,fixed=True)
        for row in pair.values():prior.validate_native_paper(row,'A5',key)
    controls=record['controls']
    validate_inventory(controls,{'explicit-padding','required-padding','custom-floor','planned-scale-floor','late-measurement-fallback','seven-tables','thirteen-attributes','rowBoundaryNegativeControl','columnBoundaryNegativeControl'},'ER safety controls')
    require(controls['rowBoundaryNegativeControl'] is True and controls['columnBoundaryNegativeControl'] is True,'ER boundary negative controls')
    for key in ('explicit-padding','required-padding'):
        require(controls[key]['ok'] and controls[key]['sourcePreserved'] and not any(t['reflow'] for t in controls[key]['tables']),key+': authored ER padding')
    for key in ('custom-floor','planned-scale-floor'):
        row=controls[key];require(row['ok'] and row['sourcePreserved'] and min(c['fontPt'] for t in row['tables'] for c in t['cells'] if c['fontPt'])>=9.99,key+': actual ER minimum')
    old=record['cases']['er-audit-lr-preserve-A4']['before'];fallback=controls['late-measurement-fallback']
    require(fallback['ok'] and fallback['trips']>0 and all(fallback[f]==old[f] for f in ('text','edges','routes','fits','dimensions')),'ER transactional fallback')
    for key in ('seven-tables','thirteen-attributes'):
        row=controls[key];require(row['ok'] and row['sourcePreserved'] and 1<row['native']['considered']<=4,key+': bounded ER admission')
    for name in ('er-audit-lr-preserve','er-fulfillment-lr-preserve'):
        row=record['cases'][name+'-A4']['after'];require(row['fits'] and any(t['reflow'] for t in row['tables']),name+': A4 table improvement')
    return {'sources':len(specs),'conditions':len(expected),'fixedControls':len(record['fixed']),'controls':len(controls),'improved':improved,'knownPaperLimits':limits}


def check_native_family(kind,engine,core):
    name={'state':'state-refinements','sequence':'sequence-fragments'}[kind]
    inspector=prior.driver('inspect_'+name.replace('-','_'));specs=inspector.manuscripts()
    record=receipt(kind+'/'+name+'-'+engine,core,engine,baseline=True)
    expected={s['id']+'-'+paper:(s,paper) for s in specs for paper in PAPERS}
    validate_inventory(record['cases'],expected,kind+' comparison conditions')
    improved=[];limits=[]
    for key,pair in record['cases'].items():
        spec,paper=expected[key]
        require(set(pair)=={'before','after'},key+': complete comparison')
        for phase,row in pair.items():
            require(row['svgFile']==f'svg/{key}-{phase}-{engine}.svg',key+': native drawing path')
            saved_svg(kind,row,key+'-'+phase,spec['source']);prior.validate_native_paper(row,paper,key+'-'+phase)
        validate_native_pair(pair['before'],pair['after'],key)
        inspector.inspect_pair(pair['before'],pair['after'],key)
        if kind=='sequence':
            for field in ('fragments','activations','actorNames'):require(pair['before'][field]==pair['after'][field],key+': sequence '+field)
            if spec['id'] in ('seq-explicit-twelve','native-twelve-explicit'):require(pair['before']['actorRows']==pair['after']['actorRows'],key+': authored participant breaks')
        if kind=='state' and spec['id'].endswith('-control'):require(pair['before']['geometry']==pair['after']['geometry'],key+': bounded state control')
        if pair['after']['fits'] and not pair['before']['fits']:improved.append(key)
        if not pair['after']['fits']:
            require(paper in spec.get('allowPaperOverflow',[]),key+': undeclared native paper limit');limits.append(key)
    validate_inventory(record['fixed'],[s['id'] for s in specs],kind+' fixed controls')
    for key,pair in record['fixed'].items():
        validate_native_pair(pair['before'],pair['after'],key,fixed=True);inspector.inspect_pair(pair['before'],pair['after'],key,fixed=True)
        for row in pair.values():prior.validate_native_paper(row,'A5',key)
    if kind=='state':
        validate_inventory(record['controls'],{'unavailable','arrow','endpoints','text'},'state corrupted candidate controls')
        old=record['cases'][specs[0]['id']+'-A5']['before']
        for key,row in record['controls'].items():
            require(not row['native'].get('stateLayout') and row['native']['considered']==4,key+': rejected state candidate')
            require(all(row[f]==old[f] for f in ('geometry','text','edges')),key+': state fallback drawing')
        floor=record['customFloor'];target=record['cases']['state-review-lr-preserve-A5']['after']
        require(target['fits'] and not target['diagnostics'] and target['minPaintPt']>=8.99,'state: readable A5 review')
        require('AuthenticationService' in record['cases']['state-compact-identifiers-A5']['after']['rows'],'state: complete identifier')
        for paper in PAPERS:
            pair=record['cases']['state-compact-explicit-'+paper]
            for text,lines in {'申請内容を確認中':['申請内容を','確認中'],'公開の承認待ち':['公開の','承認待ち'],'公開済みの原稿':['公開済みの','原稿'],'内容の確認が完了':['内容の確認が','完了'],'修正箇所を差し戻す':['修正箇所を','差し戻す']}.items():
                require(pair['before']['labelRows'][text]==pair['after']['labelRows'][text]==lines,'state: authored line breaks')
    else:
        validate_inventory(record['customFloor'],{'native-twelve-fragments'},'sequence custom floor')
        floor=record['customFloor']['native-twelve-fragments'];target=record['cases']['native-twelve-fragments-A5']['after']
        require(target['fits'] and not target['diagnostics'] and target['minPaintPt']>=8.3,'sequence: readable A5 twelve participants')
        require(len(target['actorRows'])==12 and all(len(a['lines'])==2 and all(len(s)==2 for s in a['lines']) for a in target['actorRows']),'sequence: complete two-line participant names')
        require(len(target['fragmentRows'])<len(record['cases']['native-twelve-fragments-A5']['before']['fragmentRows']),'sequence: fragment label wrapping improved')
    require(floor['sourcePreserved'] and floor['minPaintPt']>=9.99 and floor['native']['smallestTextPt']>=9.999,kind+': custom actual font minimum')
    prior.validate_native_paper(floor,'A5',kind+' custom minimum',minimum=10)
    return {'sources':len(specs),'conditions':len(expected),'fixedControls':len(record['fixed']),'improved':improved,'knownPaperLimits':limits}


def check_c4(engine,core):
    inspector=prior.driver('inspect_c4_authored_labels');specs=inspector.sources()
    record=receipt('c4/authored-labels-'+engine,core,engine,baseline=True)
    expected={f'{name}-{paper}-{fit}':(spec,paper,fit) for name,spec in specs.items() for paper in PAPERS for fit in ('auto','fixed')}
    validate_inventory(record['cases'],expected,'C4 authored caption conditions')
    for key,pair in record['cases'].items():
        spec,paper,fit=expected[key]
        require(set(pair)=={'before','after'},key+': complete C4 comparison')
        for phase,row in pair.items():
            require(row['svgFile']==f'{key}-{phase}-{engine}.svg',key+': C4 drawing path')
            saved_svg('c4',row,key+'-'+phase,spec['source'])
        validate_c4_pair(pair['before'],pair['after'],spec['lockedRelations'],paper,key,fixed=fit=='fixed')
    return {'sources':len(specs),'conditions':len(expected),'authorPositionsPreserved':True}


def check_trials(engine,core):
    report=receipt('native-trials-'+engine,core,engine)
    require(report['uiSHA256']==sha(ROOT/'comparison/paper-diagnostics.js'),'candidate table: inspected UI bytes')
    names=('state-review-lr-preserve','native-twelve-fragments','er-audit-lr-preserve','c4-colour-with-auto-caption')
    expected={f'{name}-{paper}-{fit}':fit for name in names for paper in PAPERS for fit in ('auto','fixed')}
    validate_inventory(report['cases'],expected,'candidate table conditions')
    for key,row in report['cases'].items():
        require(row['sourcePreserved'] and row['rowCount']==row['native']['considered'] and row['selectedRows']==1,key+': candidate table/source')
        paper=key.rsplit('-',2)[1];bounds=tuple(v*72/25.4 for v in {'A4':(180,267),'A5':(118,180)}[paper])
        validate_trials(row['native'],row['placement'],key,3 if key.startswith('c4-') else 4,fixed=expected[key]=='fixed',paper=bounds)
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


def check_catalogue(engine,core):
    record=receipt('development-'+engine,core,engine,strict=True)
    require(record['version']==RELEASE and record['mode']=='proof' and record['theme']=='sumikei','catalogue: release/proof/theme')
    declared={d['id']:d for d in documents()}
    validate_inventory([r['id'] for r in record['cases']],declared,'development catalogue')
    old_path=ROOT/f'evidence/rc17/cases/current-{engine}.json'
    require(sha(old_path)==archived_verification()['evidenceSHA256'][f'cases/current-{engine}.json'],'catalogue: immutable RC17 receipt')
    old={r['id']:r for r in json.loads(old_path.read_text())['cases']}
    require(set(old)<=set(declared),'catalogue: previous manuscript removed')
    new=set(declared)-set(old)
    additions={r['id'] for folder in ('state-refinement-cases','er-refinement-cases','sequence-refinement-cases','c4-refinement-cases') for r in json.loads((ROOT/'fixtures'/folder/'manifest.json').read_text())['cases']}
    require(new==additions,'catalogue: exact new native manuscript inventory')
    counts=Counter();improved=[];limits=[];warnings=[]
    for row in record['cases']:
        spec=declared[row['id']];name=row['id'];source=(ROOT/spec['path']).read_text()
        for field in ('path','anchors','type','expectedDiagnostics','allowPaperOverflow','expectedWarnings'):require(row[field]==spec[field],name+': declared '+field)
        require(row['sourceSHA256']==sha(ROOT/spec['path']),name+': authored source bytes')
        if name in old:require(row['sourceSHA256']==old[name]['sourceSHA256'],name+': original source changed')
        require(set(row['papers'])==PAPERS,name+': both physical papers')
        for paper,item in row['papers'].items():
            key=name+'-'+paper;state=validate_declared_page(item,spec,paper,key,candidate_budget(row['type'],source));counts[state]+=1
            if item.get('profile'):
                require(finite(item['profile']['smallestTextPt']) and item['profile']['smallestTextPt']>=7.999,key+': native body font minimum')
            if item['ok']:
                require(item['svgFile']==key+'.svg' and item['svgSHA256']==sha(OUT/f'development-svg-{engine}'/item['svgFile']),key+': full catalogue saved SVG bytes')
            if state=='paper-limit':
                limits.append(key)
                if name in old:require(not old[name]['papers'][paper]['ok'],key+': new paper failure')
            if state=='author-warning':warnings.append(key)
            if state in ('printed','author-warning') and name in old and not old[name]['papers'][paper]['ok']:improved.append(key)
    return record,{'documents':len(declared),'newDocuments':len(new),'declarations':len({r['type'] for r in record['cases']}),'paperProofs':len(declared)*2,'outcomes':dict(counts),'knownPaperLimits':limits,'expectedAuthorWarnings':warnings,'improved':improved}


def check_reader(engine,core,development):
    from make_native_fit_reader import REPORTED,manuscripts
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
    baseline=receipt('cases/before-chromium',RC17_CORE_SHA256,'chromium',strict=True)
    require(baseline['version']=='0.1.0-rc.17' and baseline['mode']=='view' and baseline['theme']=='sumikei','reader: explicit RC17 baseline')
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
            require(previous['coreSHA256']==RC17_CORE_SHA256 and previous['diagnostics']==[d['message'] for d in before['diagnostics']],name+': baseline core/diagnostic')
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
    from make_native_fit_reader import manuscripts
    report=receipt('printed',core,'chromium')
    require(report['measurementsSHA256']==sha(OUT/'cases/current-chromium.json'),'PDF: current measurements')
    wanted=[r['id'] for r in manuscripts()];sources={r['id']:r for r in measured['cases']}
    require(set(report['books'])==PAPERS,'PDF: both papers')
    for paper,book in report['books'].items():
        require(book['path']==f'evidence/rc18/paper-{paper}.pdf' and sha(ROOT/book['path'])==book['sha256'],'PDF: current file bytes')
        require([r['id'] for r in book['pages']]==wanted and [r['page'] for r in book['pages']]==list(range(1,len(wanted)+1)),'PDF: page inventory/order')
        with fitz.open(ROOT/book['path']) as pdf:
            require(len(pdf)==len(wanted),'PDF: actual page count')
            for page in book['pages']:
                source=sources[page['id']];item=source['papers'][paper]
                require(page['sourceSHA256']==source['sourceSHA256'] and page['type']==source['type'],'PDF: authored source/type')
                sheet=pdf[page['page']-1];region=sheet.rect+(0,14.5*72/25.4,0,-13*72/25.4);actual=''.join(sheet.get_text(clip=region).split())
                spans=[span for block in sheet.get_text('dict',clip=region)['blocks'] if 'lines' in block for line in block['lines'] for span in line['spans'] if span['text'].strip()]
                require(spans and abs(min(s['size'] for s in spans)-page['minTextPt'])<.001,'PDF: actual printed font')
                if item['ok'] and not item['diagnostics']:
                    require(page['outcome']=='drawn' and page['anchors']==source['anchors'],'PDF: drawn source anchors')
                    require(abs(page['minTextPt']-item['minPt'])<.3 and page['minTextPt']>=7.49 and min(page['marginsMm'])>14.7 and len(sheet.get_drawings())>=2,'PDF: actual drawing/font/margins')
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
    require(record['previousArchiveSHA256']==RC17_ZIP_SHA256,'runtime: RC17 archive reference')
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


def audit_receipt_cores(core):
    for file in OUT.rglob('*.json'):
        if file.name=='verification.json':continue
        record=json.loads(file.read_text())
        if isinstance(record,dict) and 'coreSHA256' in record:
            expected=RC17_CORE_SHA256 if file.relative_to(OUT).as_posix()=='cases/before-chromium.json' else core
            require(record['coreSHA256']==expected,str(file)+': stale evidence core')


def verify(previous=None,runtime=None):
    require(json.loads((ROOT/'package.json').read_text())['version']==RELEASE,'RC18 verifier called for another release')
    if previous is not None:require(sha(previous)==RC17_ZIP_SHA256,'Wrong RC17 source archive')
    archived_verification();bundles=bundle_hashes();core=bundles['dist/zugumi.js']
    require(RC18_CORE_SHA256 and core==RC18_CORE_SHA256,'RC18: unfrozen distribution core')
    checks={'previousArchiveSHA256':RC17_ZIP_SHA256,'previousVerificationSHA256':RC17_VERIFICATION_SHA256,'flowImplementation':check_flow_implementation()};measured=None
    for engine in ENGINES:
        full,catalogue=check_catalogue(engine,core);subset,reader=check_reader(engine,core,full)
        if engine=='chromium':measured=subset
        checks[engine]={'catalogue':catalogue,'state':check_native_family('state',engine,core),'er':check_er(engine,core),'sequence':check_native_family('sequence',engine,core),'c4':check_c4(engine,core),'nativeTrials':check_trials(engine,core),'reportedRouting':check_reported_routing(engine,core),'reader':reader}
        timing=check_timing(OUT/('native-fit-timing-'+engine+'.json'),root=ROOT,browser=engine)
        checks[engine]['performance']={'cases':len(timing['cases']),'verifiedRawSamples':64,'recordSHA256':sha(OUT/('native-fit-timing-'+engine+'.json'))}
    require(checks['chromium']['catalogue']['outcomes']==checks['webkit']['catalogue']['outcomes'],'catalogue: browser outcomes differ')
    printed=check_printed(core,measured);runtime_record=check_runtime(core,runtime);audit_receipt_cores(core)
    target=OUT/'verification.json';folders=('src','scripts','tests','engineering','fixtures','evidence/rc10/systems','distribution')
    result={'release':RELEASE,'unit':unit_results(),'pythonTests':python_checks(),'guideLinksChecked':local_links(),'browserChecks':checks,'runtimeSHA256':runtime_record['runtimeSHA256'],'bundleSHA256':bundles,'comparisonSHA256':comparison_hashes(),'distributionSHA256':{'dist/'+name:value for name,value in file_manifest(ROOT/'dist').items()},'evidenceSHA256':file_manifest(OUT,target),'reviewFilesSHA256':{folder+'/'+name:value for folder in folders for name,value in file_manifest(ROOT/folder).items()},'engineeringBooks':{paper:book['sha256'] for paper,book in printed['books'].items()},'historicalEvidence':'RC1–RC17 receipts remain historical. Every RC18 current receipt binds to the frozen RC18 core. RC17 references preserve authored source and pin the core, archive and archived verification separately. Physical printing and macOS WKWebView remain unmeasured.','physicalPrinterChecked':False}
    write_json(target,result);print(RELEASE,result['unit'],result['pythonTests']);return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--previous',type=Path);parser.add_argument('--runtime',type=Path);args=parser.parse_args();verify(args.previous,args.runtime)
