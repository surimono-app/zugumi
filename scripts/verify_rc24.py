"""Reconcile RC24 sequence layout evidence with actual RC23 and delivery bytes.

Historical release receipts are immutable inputs, never counted as new runs.
Every changed diagnostic declaration needs a named, measured recovery.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from math import ceil, floor
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from browser_env import ROOT, bundle_hashes, comparison_hashes, write_json
from check_development_print import documents
from package_runtime import create_runtime
from verify_candidate import unit_results
from verify_rc5 import file_manifest, python_checks
import verify_rc17 as geometry
import verify_rc18 as native
import verify_rc19 as typography
import verify_rc22 as visibility
from verify_rc20 import (digest, read, finite, contained_file, validate_source_history,
                        validate_receipt, validate_catalogue_svg, validate_declared_page,
                        validate_pdf_page, saved_native)
from verify_rc23 import (validate_font_history, svg_signature, svg_snapshot,
                        identifier_contacts, validate_theme_svg,
                        check_cross_browser_catalogue)
from verify_typography_timing import check as validate_timing_receipt

OUT = ROOT / 'evidence/rc24'
RELEASE = '0.1.0-rc.24'
BASE_RELEASE = '0.1.0-rc.23'
BASE_CORE = 'a2a8a70abbe5a907ca2c5ef0a8b1013ce133b7dd4086d36cf50a925a53061ea1'
BASE_ARCHIVE = '821efdebf28c0f08ca8cadf979e0589f7182b9560589cb65c85cf941bd8ea00d'
BASE_VERIFICATION = '2d876834ad7e0ad9d9d06482e5b416291534eaccfdc79ad2e774f8372c8c0a6d'
ENGINES = ('chromium', 'webkit')
PAPERS = ('A4', 'A5')
require = geometry.require

# Populated only after both pinned browsers establish the actual recovery.
# Each entry names exactly which historical declaration may change.
RECOVERY_POLICY = {
    **{('seq-clearance-critical-both-six', paper): {'remove': {'native-label-readability'}} for paper in PAPERS},
    ('seq-clearance-critical-long-six', 'A5'): {'remove': {'native-label-readability'}},
    **{('seq-identifier-authored-blank', paper): {'remove': {'native-label-geometry'}} for paper in PAPERS},
    ('seq-identifier-unbroken-control', 'A5'): {'remove': {'paper.overflow'}},
    ('seq-identifier-nested-active', 'A5'): {'remove': {'paper.overflow'}},
}

MUTABLE_SOURCE_MODULES = {
    'src/index.ts', 'src/standard-diagram.ts', 'src/native-theme.ts',
    'src/native-sequence.ts', 'src/native-sequence-caption.ts',
    'src/native-sequence-caption-lane.ts', 'src/native-sequence-caption-ink.ts',
    'src/native-sequence-caption-columns.ts', 'src/native-sequence-height.ts',
}


def check_current_guide_links(root=ROOT):
    """Only this invocation's final output may be absent before verification."""
    root = root.resolve()
    pending = root / 'evidence/rc24/verification.json'
    checked = 0
    for doc in [root / 'README.md', root / 'THIRD-PARTY-NOTICES.md', root / 'AGENTS.md',
                *(root / '.docs').glob('*.md'), *(root / 'integration').rglob('README.md')]:
        for uri in re.findall(r'!?\[[^\]]*\]\(([^()\s]*)\)', doc.read_text()):
            if uri.startswith(('http:', 'https:', '#', 'mailto:')):
                continue
            target = (doc.parent / unquote(urlsplit(uri).path)).resolve()
            require(target.is_relative_to(root)
                    and (target.exists() or (target == pending and pending.parent.is_dir())),
                    f'Missing local link {doc.name}: {uri}')
            checked += 1
    return checked


def validate_catalogue_history(current, previous, label, *, policy=None):
    """Require measured recovery for every changed historical allowance.

    A warning already measured in an overflowing RC23 view may become visible
    in proof after height is fixed. It cannot be introduced from an unmeasured
    assumption or used to hide a worse readability result.
    """
    validate_source_history(current, previous, label)
    policy = RECOVERY_POLICY if policy is None else policy
    now = {row['id']: row for row in current}
    recoveries = []
    for old in previous:
        name = old['id']; row = now[name]
        for field in ('path', 'type', 'anchors', 'expectedDiagnostics'):
            require(row[field] == old[field], name + ': historical metadata changed: ' + field)
        for item in (old, row):
            require(set(item['expectedWarnings']) <= set(PAPERS)
                    and all(isinstance(values, list) and values and len(values) == len(set(values))
                            for values in item['expectedWarnings'].values())
                    and isinstance(item['allowPaperOverflow'], list)
                    and len(item['allowPaperOverflow']) == len(set(item['allowPaperOverflow']))
                    and set(item['allowPaperOverflow']) <= set(PAPERS), name + ': malformed historical declarations')
        changed = False
        for paper in PAPERS:
            declared = lambda item: (set(item['expectedWarnings'].get(paper, []))
                                      | ({'paper.overflow'} if paper in item['allowPaperOverflow'] else set()))
            before_codes, after_codes = declared(old), declared(row)
            if before_codes == after_codes:
                continue
            changed = True
            key = name + '-' + paper
            permission = policy.get((name, paper))
            require(isinstance(permission, dict), key + ': diagnostic change lacks a named recovery')
            removed, exposed = before_codes - after_codes, after_codes - before_codes
            require(removed == set(permission['remove']) and exposed == set(permission.get('expose', ()))
                    and removed and removed <= {'paper.overflow', 'native-label-readability', 'native-label-geometry'}
                    and exposed <= {'native-label-readability'}
                    and (not exposed or 'paper.overflow' in removed), key + ': undeclared diagnostic allowance change')
            before, after = old['papers'][paper], row['papers'][paper]
            observed = before if before['ok'] else before.get('overflowInspection', {})
            actual_before = {d['code'] for d in before['diagnostics']} | {d['code'] for d in observed.get('diagnostics', [])}
            actual_after = {d['code'] for d in after['diagnostics']}
            require(removed <= actual_before and exposed <= {d['code'] for d in observed.get('diagnostics', [])},
                    key + ': recovery/exposed warning not actually observed in RC23')
            require(after['ok'] is True and after['fits'] is True
                    and actual_after == after_codes | set(row['expectedDiagnostics'].get(paper, [])),
                    key + ': changed declaration lacks its actual fitting proof result')
            if 'paper.overflow' in removed:
                require(before['ok'] is False and before.get('fits',False) is False and observed.get('fits') is False
                        and {d['code'] for d in before['diagnostics']} == {'paper.overflow'},
                        key + ': baseline was not a measured proof height/width failure')
            old_profile, profile = observed.get('profile', {}), after.get('profile', {})
            old_audit, audit = old_profile.get('readability', {}), profile.get('readability', {})
            require(old_audit.get('complete') is True and audit.get('complete') is True
                    and old_audit.get('signature') == audit.get('signature')
                    and isinstance(audit.get('signature'), str) and bool(audit['signature']),
                    key + ': recovery lacks a complete source-bound readability audit')
            for field in ('wordSplits', 'stackedLabels'):
                require(finite(old_audit.get(field)) and finite(audit.get(field))
                        and 0 <= audit[field] <= old_audit[field], key + ': readability regressed: ' + field)
            for field in ('outsideLabels', 'overlappingLabels', 'overfullLabels'):
                require(finite(old_profile.get(field)) and finite(profile.get(field))
                        and 0 <= profile[field] <= old_profile[field], key + ': geometry regressed: ' + field)
            require(finite(profile.get('smallestTextPt')) and finite(old_profile.get('smallestTextPt'))
                    and profile['smallestTextPt'] >= max(8, old_profile['smallestTextPt']) - .001,
                    key + ': diagnostic recovery reduced the actual text size')
            if 'native-label-readability' in removed:
                require(audit['wordSplits'] == audit['stackedLabels'] == 0,
                        key + ': removed readability warning still has fractured/stacked words')
            if 'native-label-readability' in exposed:
                require((old_audit['wordSplits'] > 0 or old_audit['stackedLabels'] > 0)
                        and (audit['wordSplits'] > 0 or audit['stackedLabels'] > 0),
                        key + ': newly exposed readability warning lacks the previous measured defect')
            if 'native-label-geometry' in removed:
                require(all(profile[field] == 0 for field in ('outsideLabels','overlappingLabels','overfullLabels')),
                        key + ': removed geometry warning still has a measured conflict')
            recoveries.append(dict(id=name,paper=paper,removed=sorted(removed),exposed=sorted(exposed)))
        if not changed:
            require(row['expectedWarnings'] == old['expectedWarnings']
                    and row['allowPaperOverflow'] == old['allowPaperOverflow'],
                    name + ': declaration representation changed without a recovery')
    return recoveries


def check_implementation_scope(previous_archive, previous):
    old = {name: value for name, value in previous['reviewFilesSHA256'].items() if name.startswith('src/')}
    current = {'src/' + name: value for name, value in file_manifest(ROOT / 'src').items()}
    require({name: value for name, value in old.items() if name not in MUTABLE_SOURCE_MODULES}
            == {name: value for name, value in current.items() if name not in MUTABLE_SOURCE_MODULES},
            'implementation: unrelated source changed; extend explicit current coverage')
    require(set(old) <= set(current), 'implementation: previous source module removed')
    with ZipFile(previous_archive) as archive:
        before_index = archive.read('zugumi/src/index.ts').decode()
        text = (ROOT / 'src/index.ts').read_text()
        declaration = 'export const version = "' + RELEASE + '";'
        require(text.count(declaration) == 1 and text.replace(declaration,
                'export const version = "' + BASE_RELEASE + '";', 1) == before_index,
                'implementation: public entry changed beyond release declaration')
    er = {name: checksum for name, checksum in old.items()
          if name.startswith('src/native-er') or name == 'src/engines/er-reflow.ts'}
    require(er and all(current.get(name) == checksum for name, checksum in er.items()),
            'implementation: ER is outside the RC24 change scope')
    changed = {name: checksum for name, checksum in current.items() if old.get(name) != checksum}
    return {'changedSourceSHA256': changed, 'unchangedSourceFiles': len(current) - len(changed),
            'unchangedErModulesSHA256': er, 'historicalGuardExecutionsRepeated': False,
            'scope': 'Current sequence lanes and height transforms, full catalogue and saved readability. '
                     'ER implementation and prior dedicated receipts are byte-preserved; their prior runs are not current executions.'}


def sequence_semantics(raw, label):
    """Read endpoints, event order and interval membership from saved SVG.

    These observations are independent of the renderer's summary. Coordinates
    use Mermaid's common drawing space: its final uniform paper scale changes
    physical size but cannot change actor attachment or temporal containment.
    """
    root = ET.fromstring(raw)
    nodes = list(root.iter())
    parents = {child: parent for parent in nodes for child in parent}
    tag = lambda e: e.tag.rsplit('}', 1)[-1]
    has = lambda e, cls: cls in e.get('class', '').split()
    clean = lambda value: re.sub(r'\s+', '', value)
    content = lambda e: ''.join(e.itertext())
    def number(e, key):
        try:
            value = float(e.get(key, ''))
        except (ValueError, TypeError) as error:
            raise ValueError(label + ': invalid SVG coordinate ' + key) from error
        require(finite(value), label + ': nonfinite SVG coordinate')
        return value
    def owner(e):
        while e is not None:
            if e.get('data-et') == 'control-structure':
                return e
            e = parents.get(e)
        return None
    identity = (1.,0.,0.,1.,0.,0.)
    def multiply(a,b):
        return (a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],
                a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],
                a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5])
    numeric = r'[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[Ee][-+]?\d+)?'
    def transform(e):
        source=e.get('transform','');result=identity;end=0
        for match in re.finditer(r'(translate|scale|matrix)\(([^)]*)\)',source):
            require(not source[end:match.start()].strip(),label+': unsupported SVG transform')
            values=[float(value) for value in re.findall(numeric,match[2])]
            require(not re.sub(numeric,'',match[2]).strip(' ,\t\r\n') and all(finite(v) for v in values),
                    label+': invalid SVG transform values')
            if match[1]=='translate':
                require(len(values) in (1,2),label+': translate arity')
                next_matrix=(1,0,0,1,values[0],values[1] if len(values)==2 else 0)
            elif match[1]=='scale':
                require(len(values) in (1,2),label+': scale arity')
                next_matrix=(values[0],0,0,values[-1],0,0)
            else:
                require(len(values)==6,label+': matrix arity')
                next_matrix=tuple(values)
            result=multiply(result,next_matrix);end=match.end()
        require(not source[end:].strip() and result[0]>0 and result[3]>0
                and abs(result[0]-result[3])<.00001 and abs(result[1])<.00001 and abs(result[2])<.00001,
                label+': nonuniform or unmeasured SVG transform')
        return result
    geometric = [e for e in nodes if has(e,'actor-line') or e.get('data-et')=='message'
                 or has(e,'loopLine') or (tag(e)=='rect' and e.get('class','').startswith('activation'))]
    def ancestry(e):
        chain=[]
        while e is not None:chain.append(e);e=parents.get(e)
        return list(reversed(chain))
    chains=[ancestry(e) for e in geometric]
    require(chains,label+': empty sequence geometry')
    common=root
    for items in zip(*chains):
        if any(item is not items[0] for item in items):break
        common=items[0]
    for e in ancestry(common):transform(e)
    matrices={common:identity}
    def matrix(e):
        if e not in matrices:
            require(e in parents,label+': geometry escaped the common drawing space')
            matrices[e]=multiply(matrix(parents[e]),transform(e))
        return matrices[e]
    def point(e,x,y):
        a,b,c,d,tx,ty=matrix(e)
        return (a*x+c*y+tx,b*x+d*y+ty)
    def line_ends(e):
        return point(e,number(e,'x1'),number(e,'y1')),point(e,number(e,'x2'),number(e,'y2'))
    ids = {e.get('id'): e for e in nodes if e.get('id')}
    def marker(e, attr):
        value = e.get(attr)
        if value is None or value == 'none':
            return None
        match = re.fullmatch(r'url\(\s*[\"\']?#([^\)\"\'\s]+)[\"\']?\s*\)', value)
        require(match is not None and match[1] in ids and tag(ids[match[1]]) == 'marker',
                label + ': missing message marker')
        duplicate = deepcopy(ids[match[1]])
        for node in duplicate.iter():
            node.attrib.pop('id', None)
        return svg_signature(duplicate)
    paint_attrs = ('class', 'fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'style')
    paint = lambda e: tuple((name, e.get(name)) for name in paint_attrs)
    lifelines = [e for e in nodes if has(e, 'actor-line')]
    actor_x = {}
    for line in lifelines:
        name = line.get('name') or line.get('data-id')
        require(isinstance(name, str) and name and name not in actor_x,
                label + ': missing/duplicate lifeline identity')
        start,end=line_ends(line);x=start[0]
        require(abs(x-end[0]) < .001, label + ': lifeline is not vertical')
        actor_x[name] = x
    require(actor_x, label + ': no measured participant lifelines')
    actor_order = sorted(actor_x, key=actor_x.get)
    require(len(set(actor_x.values())) == len(actor_x), label + ': merged participant columns')
    actors = [(e.get('data-id'), e.get('data-type'), clean(content(e)))
              for e in nodes if e.get('data-et') == 'participant']
    messages, times, pending = [], [], []
    for e in nodes:
        if has(e, 'messageText'):
            pending.append(content(e))
        if e.get('data-et') != 'message':
            continue
        name, source, target = (e.get(key) for key in ('data-id','data-from','data-to'))
        require(name and name not in {m['id'] for m in messages} and source in actor_x and target in actor_x,
                label + ': ambiguous message identity/endpoints')
        if tag(e) == 'line':
            start,end=line_ends(e)
        else:
            require(tag(e) == 'path', label + ': unknown message shape')
            tokens = re.findall(r'[A-Za-z]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[Ee][-+]?\d+)?', e.get('d',''))
            commands = ''.join(t for t in tokens if re.fullmatch('[A-Za-z]',t))
            values = [float(t) for t in tokens if not re.fullmatch('[A-Za-z]',t)]
            require(commands == 'MC' and len(values) == 8 and all(finite(v) for v in values),
                    label + ': unmeasured message path grammar')
            start,end=point(e,*values[:2]),point(e,*values[-2:])
        messages.append(dict(id=name,source=source,target=target,tag=tag(e),paint=paint(e),
                             text=clean(''.join(pending)),startMarker=marker(e,'marker-start'),endMarker=marker(e,'marker-end'),
                             tether=(start[0]-actor_x[source],end[0]-actor_x[target]),start=start,end=end))
        pending = []
        times.extend([(start[1],'message:'+name+':start'),(end[1],'message:'+name+':end')])
    require(not pending, label + ': orphan message text')
    frames, frame_events, frame_bounds, semantic_frames = {}, {}, {}, []
    for group in [e for e in nodes if e.get('data-et') == 'control-structure']:
        name = group.get('data-id')
        require(name and name not in frames, label + ': missing/duplicate frame identity')
        lines = [e for e in group.iter() if has(e,'loopLine') and owner(e) is group]
        require(lines, label + ': frame has no measurable borders')
        endpoints=[point for e in lines for point in line_ends(e)]
        xs = [point[0] for point in endpoints]
        ys = [point[1] for point in endpoints]
        left,right,top,bottom=min(xs),max(xs),min(ys),max(ys)
        members = [e.get('name') or e.get('data-id') for e in lifelines
                   if left < line_ends(e)[0][0] < right]
        tabs = ''.join(content(e) for e in group.iter() if has(e,'labelText') and owner(e) is group)
        captions = {kind:clean(''.join(content(e) for e in group.iter() if has(e,kind) and owner(e) is group))
                    for kind in ('loopText','sectionTitle')}
        frames[name] = dict(tab=tabs,members=members,captions=captions,borderPaint=[paint(e) for e in lines])
        frame_events[name] = [m['id'] for m in messages if top <= (m['start'][1]+m['end'][1])/2 <= bottom]
        frame_bounds[name] = (left,right,top,bottom)
        semantic_frames.append([name,tabs,members])
        for index,line in enumerate(lines):
            times.extend((vertex[1],f'frame:{name}:{index}:{axis}') for axis,vertex in zip(('y1','y2'),line_ends(line)))
    frame_parents = {name:sorted(other for other,(l,r,t,b) in frame_bounds.items()
                                if other != name and l <= left+.001 and r >= right-.001
                                and t <= top+.001 and b >= bottom-.001)
                     for name,(left,right,top,bottom) in frame_bounds.items()}
    activations, activation_events, ordinals = {}, {}, Counter()
    for e in [e for e in nodes if e.get('class','').startswith('activation') and tag(e) == 'rect']:
        raw_x,raw_y,raw_width,raw_height=(number(e,key) for key in ('x','y','width','height'))
        x,y=point(e,raw_x,raw_y);right,bottom=point(e,raw_x+raw_width,raw_y+raw_height)
        width,height=right-x,bottom-y
        require(width > 0 and height >= 0, label + ': invalid activation dimensions')
        participant=min(actor_x,key=lambda name:abs(actor_x[name]-(x+width/2)))
        name=participant+':'+str(ordinals[participant]);ordinals[participant]+=1
        activations[name]=dict(paint=paint(e),width=width,offset=x-actor_x[participant])
        activation_events[name]=[m['id'] for m in messages
                                 if participant in (m['source'],m['target'])
                                 and y <= (m['start'][1]+m['end'][1])/2 <= y+height]
        times.extend([(y,'activation:'+name+':start'),(y+height,'activation:'+name+':end')])
    bands=[]
    for y,key in sorted(times):
        if bands and abs(y-bands[-1][0]) < .001:
            bands[-1][1].append(key)
        else:
            bands.append((y,[key]))
    return dict(actorOrder=actor_order,actors=actors,
                semanticEvents=[[m['id'],m['source'],m['target'],m['tag'],dict(m['paint'])['class']] for m in messages],
                semanticFrames=semantic_frames,
                messages=[{k:v for k,v in m.items() if k not in ('start','end')} for m in messages],
                frames=frames,frameEvents=frame_events,frameParents=frame_parents,
                activations=activations,activationEvents=activation_events,
                timeOrder=[sorted(keys) for _,keys in bands])


def compare_sequence_semantics(before, after, label):
    left,right=sequence_semantics(before,label+' before'),sequence_semantics(after,label+' after')
    def same(a,b):
        if isinstance(a,(float,int)) and not isinstance(a,bool) and isinstance(b,(float,int)) and not isinstance(b,bool):
            return abs(a-b) < .01
        if isinstance(a,dict) and isinstance(b,dict):
            return set(a)==set(b) and all(same(a[k],b[k]) for k in a)
        if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
            return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
        return a==b
    for key in left:
        require(same(left[key],right[key]),label+': saved sequence meaning changed: '+key)
    return right


def with_inherited_svg_language(root, inherited_language):
    """Complete only a missing SVG root language from a known HTML host.

    Explicit lang/xml:lang, including an empty value, and all descendant
    declarations remain untouched. None requests strict attribute comparison.
    This changes only the in-memory comparison tree, never the saved SVG.
    """
    if inherited_language is not None and not isinstance(inherited_language, str):
        raise ValueError("The inherited SVG language must be a known string or None.")
    if inherited_language is not None and "lang" not in root.attrib and "{http://www.w3.org/XML/1998/namespace}lang" not in root.attrib:
        root.set("lang", inherited_language)
    return root


def canonical_svg_signature(raw, *, inherited_language="ja"):
    """Compare browser drawings from the maintained HTML lang=ja consumers.

    Generated ID spelling is normalized with its references. An absent root
    language inherits the known consumer language, so saving that same language
    explicitly does not masquerade as a layout change. Authored declarations
    remain strict; callers outside that host may supply its actual language or
    None. No geometry, appearance, text, or saved SVG bytes are rewritten.
    """
    root=with_inherited_svg_language(ET.fromstring(raw), inherited_language)
    ids={e.get('id'):'node-'+str(i) for i,e in enumerate(root.iter()) if e.get('id')}
    def replace(value):
        if not value:return value
        for old in sorted(ids,key=len,reverse=True):
            value=re.sub(r'(?<![\w-])'+re.escape(old)+r'(?![\w-])',ids[old],value)
        return value
    for element in root.iter():
        element.attrib={key:replace(value) for key,value in element.attrib.items()}
        element.text=replace(element.text)
    return svg_signature(root)


def validate_sequence_ink(row, raw, label):
    """Recalculate all caption/background contacts and bind their identities."""
    semantics=sequence_semantics(raw,label)
    require(row['semanticEvents']==semantics['semanticEvents']
            and row['semanticFrames']==semantics['semanticFrames'],label+': actual event/frame identity')
    root=ET.fromstring(raw);nodes=list(root.iter());parents={child:parent for parent in nodes for child in parent}
    has=lambda e,cls:cls in e.get('class','').split()
    def owner(e):
        while e is not None:
            if e.get('data-et')=='control-structure':return e
            e=parents.get(e)
        return None
    expected_rows=[]
    for group in [e for e in nodes if e.get('data-et')=='control-structure']:
        section=-1
        for text in [e for e in group.iter() if (has(e,'loopText') or has(e,'sectionTitle')) and owner(e) is group]:
            content=''.join(text.itertext())
            if content.strip().startswith('['):section+=1
            expected_rows.append((group.get('data-id')+':'+str(section),content))
    require([(r['condition'],r['text']) for r in row['conditionRows']]==expected_rows,
            label+': actual complete condition rows')
    expected_frames=[]
    for element in nodes:
        if has(element,'loopLine') or has(element,'labelBox') or has(element,'labelText'):
            frame=owner(element)
            expected_frames.append(('border' if element.tag.rsplit('}',1)[-1]=='line' else 'tab',
                                    frame.get('data-id') if frame is not None else None))
    require([(item['kind'],item.get('frame')) for item in row['frameInk']]==expected_frames,
            label+': actual complete frame border/tab inventory')
    require(len(row['activationBoxes'])==len(semantics['activations'])
            and len(row['messageBoxes'])==len(semantics['messages']),
            label+': activation/message painted inventory is incomplete')
    def box(value):
        require(isinstance(value,dict) and all(finite(value.get(key)) for key in ('x','y','width','height'))
                and value['width']>=0 and value['height']>=0,label+': invalid painted observation')
        return value
    obstacles=[(kind,index,box(item)) for kind,values in [('activation',row['activationBoxes']),('message',row['messageBoxes'])]
               for index,item in enumerate(values)]
    obstacles.extend((item['kind'],index,box(item['box'])) for index,item in enumerate(row['frameInk']))
    overlaps=lambda a,b:(a['x']<b['x']+b['width']-.01 and a['x']+a['width']>b['x']+.01
                          and a['y']<b['y']+b['height']-.01 and a['y']+a['height']>b['y']+.01)
    contacts=[]
    for index,item in enumerate(row['conditionRows']):
        ink=[box(item['box'])]
        if item.get('background') is not None:ink.append(box(item['background']))
        contacts.extend(dict(condition=item['condition'],row=index,kind=kind,index=number)
                        for kind,number,obstacle in obstacles if any(overlaps(paint,obstacle) for paint in ink))
    require(row['allCaptionContacts']==contacts
            and row['contactConditions']==sorted({item['condition'] for item in contacts}),
            label+': contact summary differs from independently measured paint')
    return {(item['condition'],item['kind'],item['index']) for item in contacts}


def validate_message_ink(row, raw, label):
    """Every rendered message row is measured against every other lifeline."""
    root=ET.fromstring(raw);nodes=list(root.iter())
    has=lambda e,cls:cls in e.get('class','').split()
    lifelines=[e.get('data-id') or e.get('name') for e in nodes if has(e,'actor-line')]
    require([r['id'] for r in row['lifelineBoxes']]==lifelines,
            label+': complete actual lifeline inventory')
    expected=[]
    for parent in nodes:
        children=list(parent)
        for index,message in enumerate(children):
            if message.get('data-et')!='message':continue
            texts=[];previous=index-1
            while previous>=0 and has(children[previous],'messageText'):
                texts.insert(0,''.join(children[previous].itertext()));previous-=1
            expected.extend((message.get('data-id'),message.get('data-from'),message.get('data-to'),number,text)
                            for number,text in enumerate(texts))
    require([(r['id'],r['from'],r['to'],r['row'],r['text']) for r in row['messageLabelRows']]==expected,
            label+': complete actual message text rows')
    def box(value):
        require(isinstance(value,dict) and all(finite(value.get(k)) for k in ('x','y','width','height'))
                and value['width']>=0 and value['height']>=0,label+': invalid message/lifeline painted box')
        return value
    overlap=lambda a,b:(a['x']<b['x']+b['width']-.01 and a['x']+a['width']>b['x']+.01
                        and a['y']<b['y']+b['height']-.01 and a['y']+a['height']>b['y']+.01)
    observed=[(r['id'],box(r['box'])) for r in row['lifelineBoxes']]
    contacts=[]
    for text in row['messageLabelRows']:
        ink=box(text['box'])
        contacts.extend(dict(message=text['id'],actor=id_) for id_,paint in observed
                        if id_ not in (text['from'],text['to']) and overlap(ink,paint))
    require(row['messageLabelContacts']==contacts,
            label+': message/lifeline contacts disagree with complete painted rows')
    return {(r['message'],r['actor']) for r in contacts}


def baseline(archive_path):
    require(archive_path is not None and archive_path.is_file(), 'RC23 source ZIP is required')
    require(digest(archive_path) == BASE_ARCHIVE, 'baseline: wrong RC23 source ZIP')
    with ZipFile(archive_path) as archive:
        require(archive.testzip() is None, 'baseline: archive CRC')
        verification = archive.read('zugumi/evidence/rc23/verification.json')
        require(sha256(verification).hexdigest() == BASE_VERIFICATION, 'baseline: actual RC23 verification')
        record = json.loads(verification)
        require(record['release'] == BASE_RELEASE and record['bundleSHA256']['dist/zugumi.js'] == BASE_CORE,
                'baseline: actual release/core')
        require(sha256(archive.read('zugumi/dist/zugumi.js')).hexdigest() == BASE_CORE, 'baseline: actual renderer bytes')
        preserved = {}; verifiers = {}
        shared_font = 'evidence/rc10/systems/editor-font.js'
        for name in archive.namelist():
            relative = name.removeprefix('zugumi/')
            if re.fullmatch(r'scripts/verify_rc[0-9]+\.py', relative):
                raw = archive.read(name)
                require((ROOT / relative).read_bytes() == raw, 'baseline: historical verifier changed: ' + relative)
                verifiers[relative] = sha256(raw).hexdigest()
            match = re.match(r'evidence/rc([0-9]+)/', relative)
            if not match or int(match.group(1)) > 23 or name.endswith('/') or relative == shared_font:
                continue
            raw = archive.read(name)
            require((ROOT / relative).read_bytes() == raw, 'baseline: historical evidence changed: ' + relative)
            preserved[relative] = sha256(raw).hexdigest()
        current = {'evidence/' + name for name in file_manifest(ROOT / 'evidence')
                   if (match := re.match(r'rc([0-9]+)/', name)) and int(match.group(1)) <= 23
                   and 'evidence/' + name != shared_font}
        require(current == set(preserved), 'baseline: historical evidence inventory changed')
        require('scripts/verify_rc23.py' in verifiers, 'baseline: original verifier missing')
        font = validate_font_history(archive.read('zugumi/' + shared_font).decode(), (ROOT / shared_font).read_text())
        catalogues = {engine: json.loads(archive.read('zugumi/evidence/rc23/development-' + engine + '.json')) for engine in ENGINES}
        require(all(value['coreSHA256'] == BASE_CORE for value in catalogues.values()), 'baseline: catalogue core')
    return record, catalogues, {'previousArchiveSHA256': BASE_ARCHIVE, 'previousVerificationSHA256': BASE_VERIFICATION,
        'previousCoreSHA256': BASE_CORE, 'preservedEvidenceFiles': len(preserved), 'preservedVerifiersSHA256': verifiers,
        'sharedReaderFont': font}

def check_current_build():
    """Rebuild all shipping bytes away from dist; stale bundles cannot pass."""
    with TemporaryDirectory(prefix='zugumi-rc24-current-build-') as temporary:
        output = Path(temporary)
        subprocess.run(['bun', 'run', 'scripts/build.ts', '--output', str(output)],
                       cwd=ROOT, check=True, capture_output=True)
        subprocess.run(['bun', 'run', 'tsc', '-p', 'tsconfig.dist.json', '--outDir', str(output / 'types')],
                       cwd=ROOT, check=True, capture_output=True)
        actual, expected = file_manifest(ROOT / 'dist'), file_manifest(output)
        require(actual == expected, 'build: shipped JS/declaration inventory or bytes differ from current source')
    return {'reproducedFiles': len(actual), 'distributionSHA256': {'dist/' + name: value for name, value in actual.items()},
            'buildScriptSHA256': digest(ROOT / 'scripts/build.ts'), 'packageSHA256': digest(ROOT / 'package.json'),
            'lockfileSHA256': digest(ROOT / 'bun.lock'), 'tsconfigSHA256': digest(ROOT / 'tsconfig.dist.json'),
            'buildModifiedShippingDirectory': False}

def check_saved_readability(engine, core, development):
    path = OUT / f'saved-label-readability-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'saved readability ' + engine)
    require(record['recordSHA256'] == digest(OUT / f'development-{engine}.json'), 'saved readability: catalogue bytes')
    require(record['moduleSHA256'] == digest(ROOT / 'src/native-label-readability.ts'), 'saved readability: inspected module bytes')
    expected = {row['id'] + '-' + paper: (row, item)
                for row in development['cases'] if row['type'] in ('stateDiagram-v2', 'sequenceDiagram')
                for paper, item in row['papers'].items() if item['ok']}
    require(set(record['cases']) == set(expected) and record['checkedCases'] == len(expected), 'saved readability: exact successful inventory')
    for key, (source, item) in expected.items():
        result, audit = record['cases'][key], item['profile']['readability']
        checksum = sha256(json.dumps(audit, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        require(result['sourceSHA256'] == source['sourceSHA256'] and result['svgSHA256'] == item['svgSHA256'], key + ': saved readability inputs')
        require(result['recordedAuditSHA256'] == result['measuredAuditSHA256'] == checksum, key + ': saved SVG/audit mismatch')
        for field in ('complete', 'measuredLabels', 'unmeasuredLabels', 'wordSplits', 'stackedLabels'):
            require(type(result[field]) is type(audit[field]) and result[field] == audit[field], key + ': saved readability ' + field)
    require(len(record['controls']) >= 7 and all(value is True for value in record['controls'].values()), 'saved readability: rejection controls')
    return {'conditions': len(expected), 'complete': sum(item['profile']['readability']['complete'] for _, item in expected.values()),
            'rejectionControls': len(record['controls']), 'recordSHA256': digest(path)}

def check_reader(engine, core, development):
    from make_sequence_layout_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    names = [spec['id'] for spec in specs]
    path = OUT / f'reader-{engine}.json'
    report = read(path)
    geometry.validate_environment(report['browser'], engine)
    require(report['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_layout_reader.py'),
            'reader: actual inspector bytes')
    require(report['strictEnvironment'] and report['pageErrors'] == [] and report['externalRequests'] == [],
            'reader: pinned offline browser')
    require(report['pageSHA256'] == digest(OUT / 'index.html')
            and report['fontSHA256'] == digest(ROOT / 'evidence/rc10/systems/editor-font.js'), 'reader: actual page/font bytes')
    require(report['measurementsSHA256'] == digest(OUT / 'cases/current-chromium.json'), 'reader: measurement bytes')
    require(report['cases'] == len(specs) and report['search'] is True, 'reader: catalogue/search')
    require(set(report['typeFilter']) == {spec['type'] for spec in specs}, 'reader: complete diagram types')
    views = {(width, font, paper) for width, font in ((1440, 16), (390, 16), (320, 32)) for paper in PAPERS}
    require(len(report['layout']) == len(views) and {(row['width'], row['fontPx'], row['paper']) for row in report['layout']} == views,
            'reader: responsive view inventory')
    require(all(row['horizontalOverflow'] <= 1 and row['missingGlyphs'] == [] for row in report['layout']), 'reader: width and Japanese glyphs')
    for row in report['layout']:
        labels = row['selectionLabels']
        require(len(labels) == 2 and {value['id'] for value in labels} == {'paper', 'type'},
                'reader: complete paper/type selection observations')
        for item in labels:
            require(item['text'] == (row['paper'] if item['id'] == 'paper' else 'すべて')
                    and finite(item['available']) and item['available'] > 0
                    and finite(item['measured']) and item['measured'] > 0
                    and item['fits'] is True and item['measured'] <= item['available'] + 1,
                    'reader: selected option text clipped or not measured')
    measured = read(OUT / f'cases/current-{engine}.json')
    validate_receipt(measured, core, engine, 'reader current measurement', strict=True)
    require(measured['version'] == RELEASE and measured['mode'] == 'proof' and measured['theme'] == 'sumikei', 'reader: current request')
    require([row['id'] for row in measured['cases']] == names, 'reader: current source order')
    full = {row['id']: row for row in development['cases']}
    require(all(row == full[row['id']] for row in measured['cases']), 'reader: actual full-catalogue subset')
    chromium = read(OUT / 'cases/current-chromium.json')
    validate_receipt(chromium, core, 'chromium', 'reader page measurement', strict=True)
    current = {row['id']: row for row in chromium['cases']}
    match = re.search(r'<script(?=[^>]*\bid=["\']records["\'])[^>]*>(.*?)</script>', (OUT / 'index.html').read_text(), re.S)
    require(match is not None, 'reader: source payload')
    payload = json.loads(match.group(1))
    require(list(payload) == names and {key for key, row in payload.items() if row['baselineFigures']} == set(BASELINE_CASES),
            'reader: exact current/baseline source inventory')
    before = read(OUT / 'cases/before-chromium.json')
    validate_receipt(before, BASE_CORE, 'chromium', 'reader RC23 measurement', strict=True)
    require(before['version'] == BASE_RELEASE and before['mode'] == 'view' and before['theme'] == 'sumikei', 'reader: actual RC23 request')
    require(len(before['cases']) == len(BASELINE_CASES) and {row['id'] for row in before['cases']} == set(BASELINE_CASES), 'reader: reported RC23 source inventory')
    previous = {row['id']: row for row in before['cases']}
    comparisons = set(); diagnosed_comparisons = set()
    for spec in specs:
        name = spec['id']
        row, source = payload[name], current[name]
        require(row['type'] == spec['type'] and set(row['papers']) == set(PAPERS)
                and source['sourceSHA256'] == digest(spec['sourcePath']), name + ': reader authored source/type')
        require(set(row['baselineFigures']) == (set(PAPERS) if name in BASELINE_CASES else set()), name + ': baseline papers')
        for paper, result in row['papers'].items():
            item = source['papers'][paper]
            require(result['ok'] == item['ok'] and result['printable'] == (item['ok'] and not item['diagnostics']), name + ': reader outcome')
            require(result['diagnostics'] == [entry['message'] for entry in item['diagnostics']], name + ': visible diagnostics')
            if item['ok']:
                require(result['image'] == f'figures/{name}-{paper}.svg', name + ': current drawing path')
                raw = contained_file(OUT / 'cases/current-svg', item['svgFile'], name).read_text()
                printed = contained_file(OUT, result['image'], name)
                geometry.validate_saved_drawing(raw, printed.read_text(), item['svgSHA256'], digest(printed), name)
            else:
                require(result['image'] is None and not result['printable'], name + ': failed proof must retain its diagnostic')
            if name not in BASELINE_CASES:
                continue
            old = previous[name]
            old_item, figure = old['papers'][paper], row['baselineFigures'][paper]
            require(old_item['ok'] and old_item['sourcePreserved'] and old_item['minPt'] >= 7.49
                    and not old_item['missing'] and not old_item['outside'] and not old_item['broken'], name + ': measured baseline drawing')
            require({entry['code'] for entry in old_item['diagnostics']} <= {'paper.overflow', 'native-label-readability', 'native-label-geometry'},
                    name + ': unexpected baseline diagnostic')
            typography.validate_readability_diagnostic(old_item, name + ' baseline')
            require(figure['sourceSHA256'] == old['sourceSHA256'] == source['sourceSHA256'], name + ': unchanged baseline source')
            require(figure['coreSHA256'] == BASE_CORE and figure['diagnostics'] == [entry['message'] for entry in old_item['diagnostics']],
                    name + ': baseline core/diagnostics')
            require(figure['image'] == 'figures/before-' + old_item['svgFile'] and figure['rawSHA256'] == old_item['svgSHA256'],
                    name + ': baseline image identity')
            raw = contained_file(OUT / 'cases/before-svg', old_item['svgFile'], name).read_text()
            validate_catalogue_svg(raw, old_item, old['anchors'], name + ' baseline')
            portable = contained_file(OUT, figure['image'], name)
            geometry.validate_saved_drawing(raw, portable.read_text(), figure['rawSHA256'], figure['svgSHA256'], name + ' baseline')
            if result['image']:
                comparisons.update((name, paper, width) for width in (1440, 390, 320))
            else:
                diagnosed_comparisons.update((name, paper, width) for width in (1440, 390, 320))
    require(len(report['baselineComparisons']) == len(comparisons)
            and {(row['id'], row['paper'], row['width']) for row in report['baselineComparisons']} == comparisons, 'reader: baseline view inventory')
    for row in report['baselineComparisons']:
        require(row['image'] == payload[row['id']]['baselineFigures'][row['paper']]['image'], 'reader: inspected baseline image')
        a, b = row['displayAreas']['current'], row['displayAreas']['before']
        require(len(a) == len(b) == 2 and all(finite(x) and finite(y) and x > 0 and y > 0 and abs(x - y) < .1 for x, y in zip(a, b)),
                'reader: same before/after display area')
    require(len(report['diagnosedBaselineComparisons'])==len(diagnosed_comparisons)
            and {(row['id'],row['paper'],row['width']) for row in report['diagnosedBaselineComparisons']}==diagnosed_comparisons,
            'reader: diagnostic-page baseline view inventory')
    for row in report['diagnosedBaselineComparisons']:
        require(row['image']==payload[row['id']]['baselineFigures'][row['paper']]['image']
                and payload[row['id']]['papers'][row['paper']]['image'] is None
                and row['diagnosticVisible'] is True and len(row['baselineSize'])==2
                and all(finite(value) and value>0 for value in row['baselineSize']),
                'reader: diagnosed current page and actual loaded baseline drawing')
    require(len(comparisons|diagnosed_comparisons)==len(BASELINE_CASES)*len(PAPERS)*3,
            'reader: complete baseline inventory including diagnosed current drawings')
    return {'manuscripts': len(specs), 'responsiveViews': len(views), 'baselineSources': len(BASELINE_CASES),
            'baselineViews': len(comparisons), 'diagnosedBaselineViews':len(diagnosed_comparisons),
            'selectedLabelMeasurements': len(views) * 2, 'recordSHA256': digest(path)}

def check_manuscripts():
    from make_sequence_layout_reader import BASELINE_CASES, manuscripts
    specs = manuscripts()
    path = OUT / 'manuscripts.zip'
    with ZipFile(path) as archive:
        names = archive.namelist()
        expected = {'README.md', 'manifest.json'} | {'manuscripts/' + spec['id'] + '.mmd' for spec in specs}
        require(archive.testzip() is None and len(names) == len(set(names)) and set(names) == expected, 'manuscripts: complete ZIP files/CRC')
        manifest = json.loads(archive.read('manifest.json'))
        require(manifest['release'] == RELEASE and [row['id'] for row in manifest['cases']] == [spec['id'] for spec in specs], 'manuscripts: release/source order')
        for row, spec in zip(manifest['cases'], specs):
            relative = 'manuscripts/' + spec['id'] + '.mmd'
            require(row == {**{key: spec[key] for key in ('id', 'title', 'type', 'purpose', 'check')},
                            'file': relative, 'sourcePath': spec['sourcePath'].relative_to(ROOT).as_posix(),
                            'sourceSHA256': digest(spec['sourcePath']), 'comparedWithRC23': spec['id'] in BASELINE_CASES},
                    spec['id'] + ': packaged source metadata')
            require(archive.read(relative) == spec['sourcePath'].read_bytes(), spec['id'] + ': packaged authored source bytes')
        require(bool(archive.read('README.md').strip()), 'manuscripts: missing usage guide')
    return {'sources': len(specs), 'archiveSHA256': digest(path)}

def check_runtime(path):
    require(path is not None and path.is_file(), 'Current runtime ZIP is required')
    with TemporaryDirectory(prefix='zugumi-rc24-runtime-') as temp:
        generated = Path(temp) / path.name
        with ZipFile(path) as archive:
            manifest = json.loads(archive.read('runtime.json'))
            delivery = manifest['mermaid']['delivery']
            require(delivery in ('provided-by-host', 'bundled'), 'runtime: unknown Mermaid delivery')
        create_runtime(generated, host_mermaid=ROOT / 'comparison/vendor/mermaid-12.2.0.min.js' if delivery == 'provided-by-host' else None)
        with ZipFile(path) as delivered, ZipFile(generated) as expected:
            require(delivered.testzip() is None, 'runtime: ZIP CRC')
            require(delivered.namelist() == expected.namelist(), 'runtime: exact file inventory')
            for name in expected.namelist():
                require(delivered.read(name) == expected.read(name), 'runtime: current file differs ' + name)
            summary = {'runtimeSHA256': digest(path), 'files': len(expected.namelist()), 'generatedFromCurrentSource': True}
    reports = {}
    core = digest(ROOT / 'dist/zugumi.js')
    for engine in ENGINES:
        receipt_path = OUT / f'runtime-{engine}.json'
        row = read(receipt_path)
        geometry.validate_environment(row['environment'], engine)
        require(row['strictEnvironment'] is True and row['externalRequests'] == [] and row['pageErrors'] == [], 'runtime: pinned offline browser')
        require(row['engine'] == engine and row['version'] == row['environment'][engine], 'runtime: actual browser identity')
        require(row['archiveSHA256'] == summary['runtimeSHA256'] and row['runtime'] == manifest, 'runtime: tested archive/manifest')
        require(row['scriptSHA256'] == digest(ROOT / 'tests/inspect_runtime_delivery.py'), 'runtime: measured inspector bytes')
        require(row['sourceSHA256'] == {name: digest(ROOT / name) for name in (
            'fixtures/field-notes.mmd', 'fixtures/themes/shiokaze.json', 'fixtures/corpus/proof-loop.mmd')}, 'runtime: host fixture bytes')
        require(row['runtime']['version'] == row['outcome']['version'] == RELEASE and row['runtime']['scripts']['dist/zugumi.js'] == core,
                'runtime: executed release/core')
        require(row['hostMermaidSHA256'] == digest(ROOT / 'comparison/vendor/mermaid-12.2.0.min.js'), 'runtime: host renderer bytes')
        require(row['outcome']['bridge'] is True and [item['engine'] for item in row['outcome']['rows']] == ['print', 'mermaid', 'beautiful'],
                'runtime: bridge and three engines')
        require(all(item['sourcePreserved'] and item['terminalLabel'] for item in row['outcome']['rows']), 'runtime: source and Japanese labels')
        require([item['theme'] for item in row['cyclicProof']] == ['aizuri', 'wakaba', 'benigara', 'senmei']
                and all(item['fits'] and item['edges'] == 5 for item in row['cyclicProof']), 'runtime: cyclic graph/themes')
        host = row['heightThroughHost']
        require(host['sourcePreserved'] and host['scale'] == 1 and host['nodes'] == host['edges'] == 14, 'runtime: physical host graph')
        require(abs(host['usableMm'] - 220) < .025 and abs(host['drawnMm'] - 220) < .025, 'runtime: physical host height')
        require(isinstance(row['localNoticeLinks'], int) and row['localNoticeLinks'] > 0, 'runtime: local notice links')
        reports[engine] = {'engines': 3, 'cyclicProofs': 4, 'hostHeightMm': 220, 'recordSHA256': digest(receipt_path)}
    return {**summary, 'offlineBrowsers': reports, 'macOSWKWebViewChecked': False}

def check_printed(core, full_catalogue):
    import fitz
    from make_sequence_layout_reader import manuscripts

    path = OUT / 'printed.json'
    report = read(path)
    require(report['coreSHA256'] == core and report['externalRequests'] == [], 'PDF: current bundle/offline print')
    geometry.validate_environment(report['environment'], 'chromium')
    if 'pageErrors' in report:
        require(report['pageErrors'] == [], 'PDF: browser errors')
    measured_path = OUT / 'cases/current-chromium.json'
    require(report['measurementsSHA256'] == digest(measured_path), 'PDF: measured subset bytes')
    measured = read(measured_path)
    require(measured['coreSHA256'] == core and measured['version'] == RELEASE, 'PDF: current subset release/core')
    full = {row['id']: row for row in full_catalogue['cases']}
    sources = {row['id']: row for row in measured['cases']}
    require(sources and len(sources) == len(measured['cases']) and set(sources) <= set(full), 'PDF: actual unique manuscript subset')
    for name, row in sources.items():
        require(row == full[name], name + ': PDF subset differs from the full measured catalogue')
    sys.path.insert(0, str(ROOT / 'tests'))
    from inspect_kit_entry import paper_catalogue
    expected_ids = [row['id'] for row in paper_catalogue(ROOT, OUT / 'index.html')]
    require(list(sources) == expected_ids, 'PDF: exact reader source inventory and order')
    require(set(report['books']) == set(PAPERS), 'PDF: both paper sizes')
    notes = {row['id']: row['printNote'] for row in manuscripts() if row.get('printNote')}
    require(all(name in sources and isinstance(note, str) and bool(note) for name, note in notes.items()),
            'PDF: invalid declared limitation note')
    totals = {}
    for paper, book in report['books'].items():
        expected_path = 'evidence/rc24/paper-' + paper + '.pdf'
        require(book['path'] == expected_path, 'PDF: release/paper identity')
        pdf_path = contained_file(ROOT, book['path'], paper + ' PDF')
        require(digest(pdf_path) == book['sha256'], paper + ': actual PDF bytes')
        require([page['id'] for page in book['pages']] == list(sources), paper + ': page/source order')
        require([page['page'] for page in book['pages']] == list(range(1, len(sources) + 1)), paper + ': complete page sequence')
        with fitz.open(pdf_path) as pdf:
            require(len(pdf) == len(sources), paper + ': actual page count')
            for page in book['pages']:
                source = sources[page['id']]
                item = source['papers'][paper]
                key = page['id'] + '-' + paper
                require(page['sourceSHA256'] == source['sourceSHA256'] and page['type'] == source['type'], key + ': PDF authored source/type')
                validate_pdf_page(pdf[page['page'] - 1], page, source, item, paper, key)
                note = notes.get(page['id'])
                require(page.get('printNote') == note, key + ': actual limitation note metadata')
                if note:
                    extracted = re.sub(r'\s+', '', pdf[page['page'] - 1].get_text())
                    require(note in extracted,
                            key + ': printed limitation note missing from actual PDF text')
                if page['outcome'] == 'drawn':
                    raw_path = contained_file(OUT / 'cases/current-svg', item['svgFile'], key)
                    printed_path = contained_file(OUT / 'figures', key + '.svg', key)
                    require(page['measuredSvgSHA256'] == item['svgSHA256'], key + ': PDF drawing measurement')
                    geometry.validate_saved_drawing(raw_path.read_text(), printed_path.read_text(), item['svgSHA256'], page['svgSHA256'], key)
        totals[paper] = {'pages': len(book['pages']), 'drawn': sum(page['outcome'] == 'drawn' for page in book['pages']),
                         'diagnosed': sum(page['outcome'] == 'diagnosed' for page in book['pages']), 'sha256': book['sha256']}
    require(report['physicalPrinterChecked'] is False, 'PDF: physical printer must remain unmeasured')
    return {'books': totals, 'measurementsSHA256': digest(measured_path), 'recordSHA256': digest(path),
            'pageErrorsCaptured': 'pageErrors' in report, 'printedLimitationNotePages': len(notes) * len(PAPERS),
            'physicalPrinterChecked': False}

def check_timing(engine):
    path = OUT / f'typography-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine,
                                     baseline_core=BASE_CORE, baseline_version=BASE_RELEASE)
    return {'cases': len(record['cases']),
            'verifiedRawSamples': sum(len(row[phase]['samples']) for row in record['cases'].values()
                                      for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False,
            'recordSHA256': digest(path)}


def check_sequence_layout_timing(engine):
    expected = (
        ('sequence', 'sequence-clearance-cases', 'seq-clearance-critical-both-six'),
        ('sequence', 'sequence-clearance-cases', 'seq-clearance-critical-long-six'),
        ('sequence', 'sequence-clearance-cases', 'seq-clearance-authored-active-six'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-nested-active'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-unbroken-control'),
        ('sequence', 'sequence-identifier-cases', 'seq-identifier-authored-blank'),
    )
    from benchmark_sequence_layout import CASES
    require(CASES == expected, 'sequence timing: explicit current target inventory changed')
    path = OUT / f'sequence-layout-timing-{engine}.json'
    record = validate_timing_receipt(path, root=ROOT, browser=engine,
                                    baseline_core=BASE_CORE, baseline_version=BASE_RELEASE,
                                    case_specs=expected, producer_path='scripts/benchmark_sequence_layout.py')
    return {'cases': len(expected),
            'verifiedRawSamples': sum(len(row[phase]['samples']) for row in record['cases'].values()
                                     for phase in ('before', 'after')),
            'baselineRelease': BASE_RELEASE, 'speedRatioIsGate': False,
            'recordSHA256': digest(path)}


def check_sequence_theme_contract(engine, core):
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_layout_theme')
    path = OUT / 'sequence' / f'theme-contract-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence theme contract', strict=True, before=BASE_CORE)
    modules = ('native-theme.ts', 'standard-diagram.ts', 'native-sequence-caption-columns.ts', 'native-sequence-height.ts')
    require(record['release'] == RELEASE
            and record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_layout_theme.py')
            and record['moduleSHA256'] == {name:digest(ROOT/'src'/name) for name in modules}
            and record['measurementSHA256'] == sha256(inspector.RENDER.encode()).hexdigest(),
            'sequence theme: current generator/modules/measurements')
    previous = read(ROOT / 'evidence/rc23/sequence' / f'theme-contract-{engine}.json')
    require(record['sourceFile'] == previous['sourceFile'] == 'tests/fixtures/sequence-theme-activations.mmd'
            and record['sourceSHA256'] == previous['sourceSHA256'] == digest(ROOT / record['sourceFile'])
            and record['externalThemeSHA256'] == previous['externalThemeSHA256'] == digest(ROOT / 'fixtures/themes/shiokaze.json'),
            'sequence theme: unchanged actual source and external theme')
    themes = ('sumikei', 'shoseki', 'chohyo', 'aizuri', 'wakaba', 'benigara', 'senmei', 'shiokaze')
    require(inspector.THEMES == themes, 'sequence theme: explicit theme inventory changed')
    expected = {f'{theme}-{paper}-{fit}': (theme, paper, fit) for theme in themes
                for paper in PAPERS for fit in ('auto', 'fixed')}
    require(set(record['cases']) == set(expected), 'sequence theme: complete eight-theme 32 condition inventory')
    for key, (theme, paper, fit) in expected.items():
        pair = record['cases'][key]
        require(pair['theme'] == theme and pair['paper'] == paper and pair['fit'] == fit
                and set(pair) == {'theme','paper','fit','beforeStrict','afterStrict'}, key + ': exact strict theme condition')
        inspector.validate_pair(pair, key)
        require(pair['beforeStrict']['version'] == BASE_RELEASE and pair['afterStrict']['version'] == RELEASE,
                key + ': actual executed releases')
        raw = {}
        for phase in ('beforeStrict', 'afterStrict'):
            row = pair[phase]
            require(row['request'] == dict(mode='proof', allowThemeDifferences=[], paper=paper, paperFit=fit),
                    key + ': exact strict request')
            require(row['requestedTheme']['id'] == theme
                    and {'colors.ink','colors.rule'} <= set(row['requestedTheme']['requiredProperties']),
                    key + ': requested theme and required rules')
            file = contained_file(path.parent, row['svgFile'], key)
            require(digest(file) == row['svgSHA256'], key + ': actual saved strict drawing')
            raw[phase] = file.read_text()
            validate_theme_svg(raw[phase], row, key + ' ' + phase)
        require(pair['beforeStrict']['requestedTheme'] == pair['afterStrict']['requestedTheme']
                and pair['beforeStrict']['theme'] == pair['afterStrict']['theme'],
                key + ': same requested and resolved theme across versions')
        compare_sequence_semantics(raw['beforeStrict'],raw['afterStrict'],key)
    return {'themes':len(themes),'conditions':len(expected),'strictRetentions':len(expected),
            'nestedActivationsPerCondition':2,'recordSHA256':digest(path)}



def check_catalogue(engine, core, previous):
    path = OUT / f'development-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'catalogue ' + engine, strict=True)
    require(record['version'] == RELEASE and record['mode'] == 'proof' and record['theme'] == 'sumikei', 'catalogue: release/proof/theme')
    specs = {row['id']: row for row in documents()}
    additions = validate_source_history(record['cases'], previous['cases'], 'catalogue ' + engine)
    diagnostic_recoveries = validate_catalogue_history(record['cases'], previous['cases'], 'catalogue ' + engine)
    expected_additions = {row['id'] for folder in ('sequence-lane-cases', 'sequence-height-cases')
                          for row in read(ROOT / 'fixtures' / folder / 'manifest.json')['cases']}
    require(len(previous['cases']) == 336 and len(specs) == 336 + len(expected_additions)
            and expected_additions and set(additions) == expected_additions,
            'catalogue: complete original 336 and exactly the declared new manuscript inventory')
    rows = {row['id']: row for row in record['cases']}
    require(set(rows) == set(specs), 'catalogue: exact current manuscript inventory')
    old = {row['id']: row for row in previous['cases']}
    outcomes, limits, warnings, readability, limit_readability = Counter(), [], [], [], []
    retained_outcomes, new_outcomes = Counter(), Counter()
    improved = []
    for name, row in rows.items():
        spec = specs[name]
        for field in ('path', 'type', 'anchors', 'expectedDiagnostics', 'allowPaperOverflow', 'expectedWarnings'):
            require(row[field] == spec[field], name + ': source metadata ' + field)
        source_path = contained_file(ROOT, spec['path'], name)
        source = source_path.read_text()
        require(row['sourceSHA256'] == sha256(source.encode()).hexdigest(), name + ': actual source bytes')
        require(set(row['papers']) == set(PAPERS), name + ': exact A4/A5 conditions')
        budget = native.candidate_budget(row['type'], source)
        for paper, item in row['papers'].items():
            key = name + '-' + paper
            typography.validate_readability_diagnostic(item, key)
            codes = {d['code'] for d in item['diagnostics']}
            if codes == {'native-label-readability'}:
                checked = {**item, 'diagnostics': []}
                native.validate_declared_page(checked, {**spec, 'expectedWarnings': {}}, paper, key, budget)
                state = 'readability-warning'
                readability.append(key)
            else:
                state = validate_declared_page(item, spec, paper, key, budget)
            outcomes[state] += 1
            (retained_outcomes if name in old else new_outcomes)[state] += 1
            if state == 'paper-limit':
                limits.append(key)
                if any(d['code'] == 'native-label-readability' for d in item['overflowInspection']['diagnostics']):
                    limit_readability.append(key)
            if state == 'author-warning': warnings.append(key)
            previous_item = old.get(name, {}).get('papers', {}).get(paper)
            if previous_item and previous_item['ok']:
                require(item['ok'], key + ': new rendering failure')
                require(not previous_item['fits'] or item['fits'], key + ': new paper limit')
            if previous_item and not previous_item['ok'] and item['ok']:
                improved.append(key)
            if item['ok']:
                artwork = contained_file(OUT / f'development-svg-{engine}', item['svgFile'], key)
                require(item['svgFile'] == key + '.svg', key + ': SVG identity')
                validate_catalogue_svg(artwork.read_text(), item, row['anchors'], key)
                profile = item.get('profile')
                if profile:
                    require(finite(profile['smallestTextPt']) and profile['smallestTextPt'] >= 7.999, key + ': native font floor')
                    typography.validate_trials(profile, {'after': {'widthPt': item['reportedWidthPt'], 'heightPt': item['reportedHeightPt']}}, key, budget)
                    if profile.get('orientationPolicy') == 'preserve':
                        require(profile['selectedDirection'] == profile['sourceDirection'], key + ': authored direction changed')
    return record, {'documents': len(rows), 'newDocuments': len(additions), 'newIds': additions,
                    'declarations': len({row['type'] for row in rows.values()}), 'paperProofs': len(rows) * 2,
                    'outcomes': dict(outcomes), 'knownPaperLimits': limits,
                    'retainedDocuments': len(old), 'retainedPaperProofs': len(old) * len(PAPERS),
                    'retainedOutcomes': dict(retained_outcomes),
                    'newPaperProofs': len(additions) * len(PAPERS), 'newOutcomes': dict(new_outcomes),
                    'readabilityWarnings': readability, 'expectedAuthorWarnings': warnings,
                    'paperLimitReadability': limit_readability,
                    'recoveredPaperProofs': improved, 'diagnosticDeclarationRecoveries': diagnostic_recoveries,
                    'recordSHA256': digest(path),
                    'scope': 'All catalogue sources, anchors, physical dimensions, saved SVG references and declared diagnostics; complete graph semantics are checked by the dedicated comparisons.'}


def check_sequence_lanes(engine, core):
    sys.path.insert(0,str(ROOT/'tests'))
    inspector=import_module('inspect_sequence_lanes')
    path=OUT/'sequence'/f'sequence-lanes-{engine}.json'
    record=read(path)
    validate_receipt(record,core,engine,'sequence layout',before=BASE_CORE)
    require(record['version']==RELEASE and record['quick'] is False and record['failures']==[],
            'sequence layout: complete current release capture')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_lanes.py')
            and record['measurementSHA256']==sha256(('\n'.join((inspector.MEASURE,inspector.EXTRA,inspector.STRUCTURE,inspector.INK))).encode()).hexdigest(),
            'sequence layout: actual producer and observations')
    dependencies=('tests/inspect_sequence_identifiers.py','tests/inspect_sequence_density.py','tests/inspect_sequence_columns.py',
        'tests/inspect_native_refinements.py','tests/inspect_sequence_fragments.py','tests/inspect_sequence_clearance.py',
        'tests/inspect_native_label_readability.py','tests/browser_native_readability.ts','scripts/browser_env.py')
    require(record['measurementModulesSHA256']=={name:digest(ROOT/name) for name in dependencies},
            'sequence layout: actual transitive measurement sources')
    modules=('native-sequence-caption-columns.ts','native-sequence-identifier.ts','native-sequence-caption.ts',
             'native-sequence-caption-lane.ts','native-sequence-caption-ink.ts')
    require(record['moduleSHA256']=={name:digest(ROOT/'src'/name) for name in modules},
            'sequence layout: actual implementation modules')
    specs={row['id']:row for row in inspector.manuscripts()}
    expected={name+'-'+paper:(spec,paper) for name,spec in specs.items() for paper in PAPERS}
    new_ids={row['id'] for folder in ('sequence-lane-cases','sequence-height-cases')
             for row in read(ROOT/'fixtures'/folder/'manifest.json')['cases']}
    require(len(specs)==67 and new_ids<=set(specs) and set(record['cases'])==set(expected)
            and set(record['fixed'])==set(specs) and set(record['savedAudits'])==set(expected),
            'sequence layout: complete 67 sources, 134 paper conditions, fixed and saved inventories')
    require(set(record['themes'])=={'sumikei','shoseki','chohyo','shiokaze'},'sequence layout: exact theme comparisons')
    external=read(ROOT/'fixtures/themes/shiokaze.json')
    failures=[];improvements=[];retained=[];applied=[];height_applied=[]
    for section in ('cases','fixed','themes'):
        for key,pair in record[section].items():
            require(set(pair)=={'before','after'},key+': comparison inventory')
            spec,paper=expected[key] if section=='cases' else (specs[key],'A5') if section=='fixed' else (specs['seq-clearance-critical-both-six'],'A5')
            fit='fixed' if section=='fixed' else 'auto'
            theme=(external if key=='shiokaze' else key) if section=='themes' else 'sumikei'
            drawings={};contacts={};message_contacts={}
            for phase,row in pair.items():
                label=key+' '+phase
                require(row['sourcePath']==spec['path'] and row['release']==(BASE_RELEASE if phase=='before' else RELEASE)
                        and row['request']==dict(paper=paper,paperFit=fit,nativeOrientation='preserve',theme=theme),
                        label+': source, release and request')
                saved_native(path,row,spec['source'],label)
                raw=contained_file(path.parent,row['svgFile'],label).read_text();drawings[phase]=raw
                require(row['eventGeometry']==svg_snapshot(raw),label+': actual event geometry')
                contacts[phase]=validate_sequence_ink(row,raw,label)
                message_contacts[phase]=validate_message_ink(row,raw,label)
                require(row['identifierContacts']==identifier_contacts(row,label),label+': actual identifier contacts')
                require(row['captionContacts']==identifier_contacts({**row,'identifierRows':row['captionRows']},label),
                        label+': actual whole-caption contacts')
                nodes=list(ET.fromstring(raw).iter())
                captions=[e for e in nodes if e.tag.rsplit('}',1)[-1]=='text'
                          and {'loopText','sectionTitle'}.intersection(e.get('class','').split())]
                require([r['text'] for r in row['captionRows']]==[''.join(e.itertext()) for e in captions]
                        and row['blankRows']==[e.get('class') for e in nodes if e.tag.rsplit('}',1)[-1]=='text' and ''.join(e.itertext())=='\u200b'],
                        label+': actual complete caption and authored blank inventory')
                require(row['columns']==ET.fromstring(raw).get('data-zg-sequence-columns'),label+': actual selected column transformation')
                if phase=='after':require(not row['identifierContacts'],label+': modified identifiers touch paint')
                if 'pngFile' in row:
                    require(digest(contained_file(path.parent,row['pngFile'],label))==row['pngSHA256'],label+': actual image')
                if section=='themes':
                    require(row['allowedThemeDifferences']==[],label+': unapproved theme relaxation')
                    if key=='shiokaze':
                        require(row['strictThemeResult']['ok'] is True
                                and not any(d['code'].startswith('theme-') for d in row['strictThemeResult']['diagnostics']),
                                label+': strict external theme')
            compare_sequence_semantics(drawings['before'],drawings['after'],key)
            require(contacts['after']<=contacts['before'],key+': new condition/obstacle pair contact')
            require(message_contacts['after']<=message_contacts['before'],key+': new message/participant contact')
            inspector.pair_checks(pair['before'],pair['after'],key,failures,section=='fixed')
            if section=='cases':
                after=pair['after'];audit=after['native']['readability'];old=pair['before']['native']['readability']
                require(record['savedAudits'][key]=={'svgSHA256':after['svgSHA256'],**audit},key+': saved audit differs')
                if audit['wordSplits']<old['wordSplits']:
                    improvements.append(dict(id=key,before=old['wordSplits'],after=audit['wordSplits']))
                if audit['wordSplits'] or contacts['after']:
                    retained.append(dict(id=key,wordSplits=audit['wordSplits'],conditionContacts=len(after['allCaptionContacts']),fits=after['fits']))
                if after['columns']:applied.append(key)
                if ET.fromstring(drawings['after']).get('data-zg-sequence-height'):height_applied.append(key)
            if section=='fixed':
                require(canonical_svg_signature(drawings['before'])==canonical_svg_signature(drawings['after']),
                        key+': fixed layout changed SVG content')
    require(not failures,'sequence layout: independently rechecked pair failures '+repr(failures))
    repairs=[(name,paper) for name in ('seq-clearance-critical-both-six','seq-identifier-authored-blank') for paper in PAPERS]
    repairs.extend([('seq-clearance-critical-long-six','A5'),('seq-identifier-unbroken-control','A5'),
                    ('seq-identifier-nested-active','A5'),('seq-height-nested-activation','A5')])
    for name,paper in repairs:
        key=name+'-'+paper;before,after=(record['cases'][key][phase] for phase in ('before','after'))
        require(after['fits'] and after['native']['readability']['wordSplits']==0 and not after['allCaptionContacts']
                and after['minPaintPt']>=before['minPaintPt']-.01,key+': required paper/font/ink recovery')
        require(before['native']['readability']['wordSplits']>0 or before['allCaptionContacts'] or not before['fits'],
                key+': required observed RC23 defect')
    long=record['cases']['seq-clearance-critical-long-six-A4']
    require(long['before']['native']['readability']==long['after']['native']['readability']
            and long['after']['native']['readability']['wordSplits']==6 and abs(long['after']['minPaintPt']-12)<.01,
            'sequence layout: long A4 must preserve readable type and the measured limitation')
    for name in ('seq-height-authored-blank','seq-height-self-message'):
        pair=record['cases'][name+'-A5']
        require(not pair['before']['fits'] and not pair['after']['fits']
                and pair['before']['geometry']==pair['after']['geometry'],name+': excluded height case is not a recovery')
    require('seq-identifier-nested-active-A5' in height_applied and 'seq-height-nested-activation-A5' in height_applied,
            'sequence layout: actual height recovery must select empty-band output')
    require('seq-identifier-unbroken-control-A5' in applied and 'seq-identifier-unbroken-control-A5' not in height_applied,
            'sequence layout: unbroken A5 recovery is from columns, not height compression')
    return dict(sources=len(specs),conditions=len(expected),fixedControls=len(specs),themes=4,savedAudits=len(expected),
                independentlyComparedMeaningPairs=len(expected)+len(specs)+4,requiredRecoveries=[n+'-'+p for n,p in repairs],
                columnApplications=applied,heightApplications=height_applied,improvedWordSplits=improvements,
                retainedLimitations=retained,recordSHA256=digest(path))


def validate_height_plan(plan, before_view, after_view, label):
    require(isinstance(plan,dict) and set(plan)=={'beforeHeight','afterHeight','requestedHeight','limited','minimumGap','cuts'},
            label+': complete height plan')
    require(all(finite(plan[k]) and plan[k]>0 for k in ('beforeHeight','afterHeight','requestedHeight','minimumGap'))
            and isinstance(plan['limited'],bool) and plan['cuts'],label+': finite positive height plan')
    require(len(before_view)==len(after_view)==4 and all(finite(v) for v in before_view+after_view)
            and max(abs(a-b) for a,b in zip(before_view[:3],after_view[:3]))<.0001
            and abs(plan['beforeHeight']-before_view[3])<.0001 and abs(plan['afterHeight']-after_view[3])<.0001,
            label+': height plan differs from actual viewports')
    previous=before_view[1];removed=0
    for cut in plan['cuts']:
        require(set(cut)=={'start','end','removed'} and all(finite(v) for v in cut.values())
                and cut['start']>=previous-.0001 and cut['start']<cut['end']<=before_view[1]+before_view[3]+.0001
                and 0<cut['removed']<cut['end']-cut['start']
                and cut['end']-cut['start']-cut['removed']>=plan['minimumGap']-.0001,
                label+': cuts must be ordered, positive, disjoint and retain the font-based gap')
        previous=cut['end'];removed+=cut['removed']
    require(abs(plan['beforeHeight']-removed-plan['afterHeight'])<.0001
            and plan['afterHeight']<plan['beforeHeight']
            and plan['afterHeight']>=plan['requestedHeight']-.0001
            and plan['limited'] is (plan['afterHeight']>plan['requestedHeight']+.0001),
            label+': total removal/limited flag does not match actual height')
    def mapping(y):
        return y-sum(c['removed']*min(1,max(0,(y-c['start'])/(c['end']-c['start']))) for c in plan['cuts'])
    return mapping


def validate_height_observation(observation, raw, label, *, numeric=True):
    """Bind independent platform observations to every actual paint element."""
    root=ET.fromstring(raw);nodes=list(root.iter());parents={c:p for p in nodes for c in p}
    tag=lambda e:e.tag.rsplit('}',1)[-1]
    def in_definition(e):
        while e is not None:
            if tag(e) in ('defs','marker'):return True
            e=parents.get(e)
        return False
    shapes=[e for e in nodes if tag(e) in ('text','rect','line','path','polygon','polyline','circle','ellipse','foreignObject') and not in_definition(e)]
    require(observation['viewBox']==root.get('viewBox') and observation['width']==root.get('width')
            and observation['height']==root.get('height') and observation['heightApplied']==root.get('data-zg-sequence-height'),
            label+': actual root geometry')
    require(len(shapes)==len(observation['shapes']),label+': complete painted shape inventory')
    identity=(1,0,0,1,0,0)
    def multiply(a,b):
        return (a[0]*b[0]+a[2]*b[1],a[1]*b[0]+a[3]*b[1],a[0]*b[2]+a[2]*b[3],a[1]*b[2]+a[3]*b[3],
                a[0]*b[4]+a[2]*b[5]+a[4],a[1]*b[4]+a[3]*b[5]+a[5])
    numeric_token=r'[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[Ee][-+]?\d+)?'
    matrices={root:identity}
    def matrix(e):
        if e not in matrices:
            own=identity;value=e.get('transform','');end=0
            for match in re.finditer(r'(translate|scale|matrix)\(([^)]*)\)',value):
                require(not value[end:match.start()].strip(),label+': unmeasured transform syntax')
                values=[float(v) for v in re.findall(numeric_token,match[2])]
                require(all(finite(v) for v in values) and not re.sub(numeric_token,'',match[2]).strip(' ,\t\r\n'),label+': nonfinite transform')
                if match[1]=='translate':
                    require(len(values) in (1,2),label+': transform arity');part=(1,0,0,1,values[0],values[1] if len(values)==2 else 0)
                elif match[1]=='scale':
                    require(len(values) in (1,2),label+': transform arity');part=(values[0],0,0,values[-1],0,0)
                else:
                    require(len(values)==6,label+': transform arity');part=tuple(values)
                own=multiply(own,part);end=match.end()
            require(not value[end:].strip(),label+': unsupported transform')
            matrices[e]=multiply(matrix(parents[e]),own)
        return matrices[e]
    for index,(element,item) in enumerate(zip(shapes,observation['shapes'])):
        require(item['index']==index and item['tag']==tag(element) and item['attributes']==element.attrib
                and item['text']==(''.join(element.itertext()) if tag(element)=='text' else None),
                label+': observed shape is not the actual saved element '+str(index))
        if not numeric:continue
        local=item['localBox'];box=item['box'];m=item['matrix'];computed=matrix(element)
        require(isinstance(local,dict) and isinstance(box,dict)
                and all(finite(v.get(k)) for v in (local,box) for k in ('x','y','width','height'))
                and local['width']>=0 and local['height']>=0 and box['width']>=0 and box['height']>=0,
                label+': invalid platform bounding box')
        require(all(finite(m.get(k)) for k in 'abcdef')
                and max(abs(m[k]-v) for k,v in zip('abcdef',computed))<.0002
                and m['a']>0 and abs(m['a']-m['d'])<.0001 and abs(m['b'])<.0001 and abs(m['c'])<.0001,
                label+': observed root transform differs from saved geometry')
        expected=dict(x=local['x']*m['a']+m['e'],y=local['y']*m['d']+m['f'],width=local['width']*m['a'],height=local['height']*m['d'])
        require(max(abs(box[k]-expected[k]) for k in expected)<.0002,label+': local/root box projection')
        if tag(element) in ('rect','line'):
            try:
                if tag(element)=='rect':actual={k:float(element.get(k)) for k in ('x','y','width','height')}
                else:
                    x1,y1,x2,y2=(float(element.get(k)) for k in ('x1','y1','x2','y2'))
                    actual=dict(x=min(x1,x2),y=min(y1,y2),width=abs(x2-x1),height=abs(y2-y1))
                require(max(abs(local[k]-actual[k]) for k in actual)<.0002,label+': saved primitive differs from its measured local box')
            except (ValueError,TypeError) as error:raise ValueError(label+': invalid primitive') from error
    markers=[e for e in nodes if tag(e)=='marker']
    require(len(markers)==len(observation['markers']),label+': marker inventory')
    for marker,item in zip(markers,observation['markers']):
        children=[e for e in marker.iter() if tag(e) in ('path','polygon','polyline','circle','ellipse','line')]
        require(marker.attrib==item['attributes'] and len(children)==len(item['children']),label+': actual marker/child inventory')
        require(all(e.attrib==c['attributes'] and tag(e)==c['tag'] for e,c in zip(children,item['children'])),label+': actual marker paint shapes')
    return root,shapes


def validate_height_geometry(row, before, after, label):
    bg,ag=row['beforeGeometry'],row['afterGeometry']
    first,before_shapes=validate_height_observation(bg,before,label+' before',numeric=row['applied'])
    second,after_shapes=validate_height_observation(ag,after,label+' after',numeric=row['applied'])
    if not row['applied']:
        require(before==after and row['plan'] is None and row['unchanged'] and row['contentRestored'] and row['viewportUnchanged'],
                label+': refusal did not restore original SVG bytes')
        return dict(applied=False)
    vb=[float(v) for v in first.get('viewBox').split()];va=[float(v) for v in second.get('viewBox').split()]
    plan=row['plan'];mapping=validate_height_plan(plan,vb,va,label)
    require(row['idempotent'] is True and row['unchanged'] is False and second.get('data-zg-sequence-height')=='empty-bands',
            label+': actual one-time compaction')
    paper=row['paper'];scale=min(paper['plannedScale'],paper['widthPt']/(vb[2]*.75))
    require(abs(plan['requestedHeight']-(paper['heightPt']/(scale*.75)-.1))<.0001,label+': requested physical height')
    require(len(before_shapes)==len(after_shapes) and bg['markers']==ag['markers'],label+': paint/arrow inventory changed')
    finite_number=lambda text:float(re.sub(r'px$','',str(text)))
    fonts=[finite_number(x['style']['fontSize'])*x['matrix']['d'] for x in bg['shapes'] if x['tag']=='text']
    require(fonts and abs(plan['minimumGap']-max(4,min(fonts)/2))<.0001,label+': gap is tied to actual smallest text')
    bands=[];rigid=0;stretch=0
    marker_by_id={m['attributes']['id']:m for m in bg['markers']}
    for element,new_element,item,new in zip(before_shapes,after_shapes,bg['shapes'],ag['shapes']):
        attrs=item['attributes'];tag=item['tag'];cls=attrs.get('class','');box=item['box'];m=item['matrix'];style=item['style']
        vertical=(tag=='line' and attrs.get('x1')==attrs.get('x2') and ('actor-line' in cls.split() or cls=='loopLine'))
        span=tag=='rect' and (cls.startswith('activation') or attrs.get('data-zg-role')=='paper')
        moving=vertical or span;stretch+=int(moving);rigid+=int(not moving)
        require(item['style']==new['style'] and item['text']==new['text'],label+': text or computed paint changed')
        require(max(abs(m[k]-new['matrix'][k]) for k in ('a','b','c','d','e'))<.0002,label+': font/shape scale or X changed')
        expected=dict(x=box['x'],y=mapping(box['y']),width=box['width'],
                      height=mapping(box['y']+box['height'])-mapping(box['y']) if moving else box['height'])
        require(max(abs(new['box'][k]-expected[k]) for k in expected)<.05,label+': shape does not follow the common Y map')
        allowed={'y1','y2'} if vertical else {'y','height'} if span else {'transform'}
        require({k:v for k,v in attrs.items() if k not in allowed}=={k:v for k,v in new['attributes'].items() if k not in allowed},
                label+': changed shape attributes beyond vertical placement')
        for key in allowed:element.attrib.pop(key,None);new_element.attrib.pop(key,None)
        stroke=0 if style['stroke']=='none' else finite_number(style['strokeWidth'])
        join=finite_number(style['strokeMiterlimit']) if style['strokeLinejoin']=='miter' else 1
        pad=max(1,stroke*max(1,join)/2)
        if not moving:
            for attr in ('marker-start','marker-mid','marker-end'):
                value=attrs.get(attr)
                if not value or value=='none':continue
                reference=re.fullmatch(r'url\(#([^\s)]+)\)',value)
                require(reference is not None and reference[1] in marker_by_id,label+': unknown marker reference')
                marker=marker_by_id[reference[1]];ma=marker['attributes'];refy=float(ma['refY'])
                require(ma.get('markerUnits','strokeWidth') in ('userSpaceOnUse','strokeWidth') and 'viewBox' not in ma,
                        label+': unmeasured marker coordinate system')
                units=1 if ma.get('markerUnits')=='userSpaceOnUse' else stroke
                for child in marker['children']:
                    cb=child['localBox'];cs=child['style'];csw=0 if cs['stroke']=='none' else finite_number(cs['strokeWidth'])
                    cm=finite_number(cs['strokeMiterlimit']) if cs['strokeLinejoin']=='miter' else 1
                    pad=max(pad,(max(abs(cb['y']-refy),abs(cb['y']+cb['height']-refy))+csw*max(1,cm)/2)*units)
            bands.append((box['y']-pad*m['d'],box['y']+box['height']+pad*m['d']))
        elif attrs.get('data-zg-role')!='paper':
            for y in (box['y'],box['y']+box['height']):
                if y-pad*m['d']>=vb[1] and y+pad*m['d']<=vb[1]+vb[3]:bands.append((y-pad*m['d'],y+pad*m['d']))
    for cut in plan['cuts']:
        require(all(cut['end']<=top+.0002 or cut['start']>=bottom-.0002 for top,bottom in bands),
                label+': an allegedly empty cut intersects text, marker or semantic cap ink')
    for key in ('viewBox','data-zg-sequence-height'):first.attrib.pop(key,None);second.attrib.pop(key,None)
    require(svg_signature(first)==svg_signature(second),label+': non-geometric SVG content changed')
    compare_sequence_semantics(before,after,label)
    return dict(applied=True,rigidShapes=rigid,verticalSpans=stretch,protectedBands=len(bands),cuts=len(plan['cuts']),
                removedHeight=plan['beforeHeight']-plan['afterHeight'],limited=plan['limited'])


def validate_height_control_input(original, original_source, before, row, label):
    """Reconstruct the named mutation; the product cannot choose its input."""
    root,actual=ET.fromstring(original),ET.fromstring(before)
    nodes=list(root.iter());actual_nodes=list(actual.iter());tag=lambda e:e.tag.rsplit('}',1)[-1]
    has=lambda e,cls:cls in e.get('class','').split()
    first=next(e for e in nodes if has(e,'messageText'))
    messages=[e for e in nodes if e.get('data-et')=='message'];message,last=messages[0],messages[-1]
    frame=next(e for e in nodes if e.get('data-et')=='control-structure')
    marker_id=re.fullmatch(r'url\(#([^\s)]+)\)',message.get('marker-end'))[1]
    marker=next(e for e in nodes if e.get('id')==marker_id)
    def css(element,changes):
        existing={k.strip():v.strip() for k,v in (p.split(':',1) for p in element.get('style','').split(';') if ':' in p)}
        observed=actual_nodes[nodes.index(element)].get('style','')
        parsed={k.strip():v.strip() for k,v in (p.split(':',1) for p in observed.split(';') if ':' in p)}
        require(parsed=={**existing,**changes},label+': undeclared CSS mutation')
        element.set('style',observed)
    def numeric_attribute(element,key,value):
        text=actual_nodes[nodes.index(element)].get(key)
        require(text is not None and finite(float(text)) and abs(float(text)-value)<.00001,label+': unexpected numerical mutation')
        element.set(key,text)
    def append(name,attrs):root.append(ET.Element('{http://www.w3.org/2000/svg}'+name,attrs))
    kind=row['alteration'];source=original_source
    if kind=='unknown-path':append('path',{'d':'M 50 50 L 60 80','stroke':'black'})
    elif kind=='unknown-shape':append('circle',{'cx':'50','cy':'50','r':'4'})
    elif kind in ('rotate-transform','skew-transform','nonuniform-transform','singular-transform','nonfinite-transform','invalid-transform-arity'):
        frame.set('transform',{'rotate-transform':'rotate(1)','skew-transform':'matrix(1 0.01 0 1 0 0)',
            'nonuniform-transform':'scale(1 0.9)','singular-transform':'scale(0)',
            'nonfinite-transform':'translate(1e309,0)','invalid-transform-arity':'matrix(1 0 0 1 0)'}[kind])
    elif kind=='root-transform':root.set('transform','rotate(1)')
    elif kind=='css-transform':css(first,{'transform':'translateY(1px)'})
    elif kind=='filter':css(first,{'filter':'blur(1px)'})
    elif kind=='unresolved-marker':message.set('marker-end','url(#unknown-marker)')
    elif kind=='marker-viewbox':marker.set('viewBox','0 0 12 12')
    elif kind=='marker-units':marker.set('markerUnits','objectBoundingBox')
    elif kind=='marker-transform':next(e for e in marker.iter() if tag(e)=='path').set('transform','rotate(1)')
    elif kind=='nonfinite-coordinate':message.set('y2','NaN')
    elif kind=='diagonal-message':numeric_attribute(message,'y2',float(message.get('y2'))+1)
    elif kind=='missing-message-id':message.attrib.pop('data-id')
    elif kind=='duplicate-message-id':last.set('data-id',message.get('data-id'))
    elif kind=='missing-frame':frame.attrib.pop('data-et')
    elif kind=='source-endpoint':source=source.replace('P0->>P1: check','P0->>P2: check',1)
    elif kind=='source-activation':source=re.sub(r'^activate P1\n','',source,count=1,flags=re.M);source=re.sub(r'^deactivate P1\n','',source,count=1,flags=re.M)
    elif kind=='author-break':source=source.replace(': check',': check<br/>next',1)
    elif kind=='author-blank':source=source.replace(': check',': check<br/><br/>next',1)
    elif kind=='unsupported-note':source+='Note over P0,P1: manual note\n'
    elif kind=='translated-text':first.set('transform','translate(0,0.2)')
    elif kind=='miter-stroke':
        for e in nodes:
            if (tag(e)=='polygon' and has(e,'labelBox')) or (tag(e)=='line' and has(e,'loopLine')) or (tag(e)=='rect' and e.get('class','').startswith('activation')):
                css(e,{'stroke-width':'2px','stroke-linejoin':'miter','stroke-miterlimit':'4'})
    elif kind=='close-activation-endpoint':
        activation=next(e for e in nodes if tag(e)=='rect' and e.get('class','').startswith('activation'))
        numeric_attribute(activation,'height',float(messages[-2].get('y1'))+3-float(activation.get('y')))
    else:
        require(kind in ('nested','unbroken','nested-activation','parallel','authored-blank','self-message',
                         'already-fits','invalid-paper','limited-space','measurement-failure','late-measurement-rollback','late-write-rollback','late-mark-rollback'),
                label+': unknown input alteration')
    require(row['originalSource']==original_source and row['source']==source,label+': mutation source differs from actual manuscript')
    require(svg_signature(root)==svg_signature(actual),label+': control input has an undeclared SVG mutation')
    expected_paper=dict(widthPt=334.48818897637796,heightPt=510.23622047244095,plannedScale=1)
    if kind=='already-fits':expected_paper['heightPt']=10000
    elif kind=='limited-space':expected_paper['heightPt']=20
    elif kind=='invalid-paper':expected_paper['heightPt']=None
    require(row['paper']==expected_paper,label+': physical paper mutation')


def check_sequence_height_controls(engine, core):
    sys.path.insert(0,str(ROOT/'tests'))
    inspector=import_module('inspect_sequence_height_controls')
    path=OUT/'height-controls'/f'height-controls-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'height controls')
    require(record['schemaVersion']==1 and record['kind']=='sequence-empty-band-controls'
            and record['baselineCoreSHA256']==BASE_CORE and record['units']=='SVG root user units'
            and record['failures']==[], 'height controls: complete current contract')
    require(record['producerPath']=='tests/inspect_sequence_height_controls.py'
            and record['producerSHA256']==digest(ROOT/record['producerPath'])
            and record['measurementSHA256']==sha256(inspector.PROBE.encode()).hexdigest(),
            'height controls: actual independent measurements')
    modules=('tests/browser_sequence_height.ts','src/native-sequence-height.ts','src/native-sequence-caption-ink.ts','src/native-marker-ink.ts')
    require(record['modulesSHA256']=={name:digest(ROOT/name) for name in modules},'height controls: actual probe and transitive implementation')
    probe=contained_file(path.parent,record['probePath'],'height probe')
    require(digest(probe)==record['probeSHA256'],'height controls: saved probe')
    with TemporaryDirectory(prefix='zugumi-rc24-height-probe-') as tmp:
        rebuilt=Path(tmp)/'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_sequence_height.ts'),'--target=browser','--format=iife','--outfile='+str(rebuilt)],check=True,capture_output=True,cwd=ROOT)
        require(digest(rebuilt)==record['probeSHA256'],'height controls: probe was not built from current source')
    sources={'nested':'fixtures/sequence-identifier-cases/seq-identifier-nested-active.mmd',
             'unbroken':'fixtures/sequence-identifier-cases/seq-identifier-unbroken-control.mmd',
             'nested-activation':'fixtures/sequence-height-cases/seq-height-nested-activation.mmd',
             'parallel':'fixtures/sequence-height-cases/seq-height-par-branches.mmd',
             'authored-blank':'fixtures/sequence-height-cases/seq-height-authored-blank.mmd',
             'self-message':'fixtures/sequence-height-cases/seq-height-self-message.mmd'}
    negatives=('already-fits','invalid-paper','unknown-path','unknown-shape','rotate-transform','skew-transform',
               'nonuniform-transform','singular-transform','nonfinite-transform','invalid-transform-arity','root-transform',
               'css-transform','filter','unresolved-marker','marker-viewbox','marker-units','marker-transform',
               'nonfinite-coordinate','diagonal-message','missing-message-id','duplicate-message-id','missing-frame',
               'source-endpoint','source-activation','author-break','author-blank','unsupported-note','measurement-failure',
               'late-measurement-rollback','late-write-rollback','late-mark-rollback')
    positives=('translated-text','miter-stroke','close-activation-endpoint','limited-space')
    require(inspector.SOURCES==sources and inspector.NEGATIVE==negatives and inspector.POSITIVE==positives
            and inspector.ACCEPT=={'nested','nested-activation'},'height controls: fixed independent source/control inventory')
    require(set(record['inputs'])==set(sources) and set(record['cases'])==set(sources)|set(negatives)|set(positives),
            'height controls: complete actual inputs and controls')
    originals={}
    for key,name in sources.items():
        row=record['inputs'][key];source=(ROOT/name).read_text();saved=contained_file(path.parent,row['svgFile'],key)
        require(row['sourceFile']==name and row['sourceSHA256']==digest(ROOT/name) and row['svgSHA256']==digest(saved),
                key+': actual RC23 input/source')
        require(row['sdk']['sourcePreserved'] is True,key+': baseline source preservation')
        validate_catalogue_svg(saved.read_text(),dict(svgSHA256=row['svgSHA256'],reportedWidthPt=row['sdk']['dimensions']['widthPt'],
            reportedHeightPt=row['sdk']['dimensions']['heightPt']),[],key)
        originals[key]=(source,saved.read_text())
    checked={};accepted=[];refused=[];partial=[]
    for key,row in record['cases'].items():
        source_id=key if key in sources else 'nested';applied=key in {'nested','nested-activation'}|set(positives)
        require(row['sourceId']==source_id and row['alteration']==key and row['expectedApplied'] is applied
                and row['applied'] is applied and row['inputSVGSHA256']==record['inputs'][source_id]['svgSHA256'],
                key+': actual tested admission and input')
        require(row['mutated'] is (key not in sources)
                and row['trips']==(1 if key in ('measurement-failure','late-measurement-rollback','late-write-rollback','late-mark-rollback') else 0),
                key+': requested mutation/fault did not execute')
        drawings={}
        for phase in ('before','after'):
            file=contained_file(path.parent,row[phase]['svgFile'],key)
            require(digest(file)==row[phase]['svgSHA256'],key+': actual '+phase+' SVG')
            drawings[phase]=file.read_text()
        source,original=originals[source_id]
        validate_height_control_input(original,source,drawings['before'],row,key)
        checked[key]=validate_height_geometry(row,drawings['before'],drawings['after'],key)
        (accepted if applied else refused).append(key)
        if applied and row['plan']['limited']:partial.append(key)
    require(record['accepted']==len(accepted)==6 and record['refused']==len(refused)==35 and partial==['limited-space'],
            'height controls: exact full/partial application and refusal totals')
    return dict(conditions=len(checked),applied=len(accepted),refused=len(refused),partialApplications=partial,
                inputSources=len(sources),independentGeometry=checked,recordSHA256=digest(path))


def direct_time_geometry(raw):
    root=ET.fromstring(raw);nodes=list(root.iter());parents={c:p for p in nodes for c in p}
    tag=lambda e:e.tag.rsplit('}',1)[-1]
    def definition(e):
        while e is not None:
            if tag(e) in ('defs','marker'):return True
            e=parents.get(e)
        return False
    elements=[e for e in nodes if tag(e) in ('text','tspan','rect','line','polygon') and not definition(e)]
    rows=[]
    for e in elements:
        points=re.split(r'[\s,]+',e.get('points','').strip()) if tag(e)=='polygon' else []
        rows.append([tag(e),e.get('class'),*(e.get(k) for k in ('y','y1','y2','dy','height')),
                     ' '.join(points[1::2]) if tag(e)=='polygon' else None])
    return rows,[''.join(e.itertext()) for e in elements if tag(e)=='text'],[(tag(e),e.get('class')) for e in elements]


def check_sequence_lanes_direct(engine, core):
    sys.path.insert(0,str(ROOT/'tests'));inspector=import_module('inspect_sequence_lanes_direct')
    path=OUT/'sequence'/f'direct-lanes-{engine}.json';record=read(path)
    validate_receipt(record,core,engine,'horizontal direct')
    require(record['release']==RELEASE and record['kind']=='horizontal-sequence-adapter'
            and record['passed'] is True and record['failures']==[],'horizontal direct: complete current execution')
    expressions=(inspector.CAPTURE,inspector.PREPARE,inspector.SNAPSHOT,inspector.TRANSFORM,inspector.UNKNOWN,inspector.INK_CONTROL,inspector.INK)
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_lanes_direct.py')
            and record['measurementSHA256']==sha256(('\n'.join(expressions)).encode()).hexdigest(),
            'horizontal direct: actual measurement expressions')
    helpers=('tests/browser_sequence_lanes.ts','tests/inspect_sequence_lanes.py','src/native-sequence-caption-columns.ts',
             'src/native-sequence-caption.ts','src/native-sequence-caption-ink.ts','src/native-sequence-caption-frame.ts',
             'src/native-sequence-caption-lane.ts','src/native-sequence-identifier.ts','src/native-sequence.ts',
             'src/native-sequence-blank-lines.ts','src/layout/measure.ts','scripts/browser_env.py')
    require(record['helperSHA256']=={name:digest(ROOT/name) for name in helpers},'horizontal direct: actual transitive probe sources')
    probe=contained_file(path.parent,record['probeFile'],'horizontal probe')
    require(record['probeSHA256']==digest(probe),'horizontal direct: saved probe')
    with TemporaryDirectory(prefix='zugumi-rc24-horizontal-probe-') as tmp:
        rebuilt=Path(tmp)/'probe.js'
        subprocess.run(['bun','build',str(ROOT/'tests/browser_sequence_lanes.ts'),'--target','browser','--outfile',str(rebuilt)],
                       check=True,capture_output=True,cwd=ROOT)
        require(digest(rebuilt)==record['probeSHA256'],'horizontal direct: probe differs from current build')
    targets=(('seq-clearance-critical-both-six','sequence-clearance-cases'),('seq-clearance-critical-long-six','sequence-clearance-cases'),
             ('seq-identifier-authored-blank','sequence-identifier-cases'))
    require(inspector.TARGETS==targets and set(record['cases'])=={name for name,folder in targets},'horizontal direct: exact source inventory')
    def artwork(row,label):
        file=contained_file(path.parent,row['svgFile'],label)
        require(digest(file)==row['svgSHA256'],label+': actual saved drawing')
        return file.read_text()
    all_drawings={}
    for name,folder in targets:
        row=record['cases'][name];source_path=ROOT/'fixtures'/folder/(name+'.mmd');source=source_path.read_text()
        require(row['sourcePath']==source_path.relative_to(ROOT).as_posix() and row['sourceSHA256']==digest(source_path)
                and row['request']==dict(paper='A5',paperFit='auto',nativeOrientation='preserve',theme='sumikei'),name+': actual adapter source/request')
        drawings={phase:artwork(row[phase],name+' '+phase) for phase in ('nativeInput','before','columns','after')};all_drawings[name]=drawings
        rendered=row['nativeInput'];config=rendered['config'];sequence=config['sequence']
        require(config['securityLevel']=='strict' and config['htmlLabels'] is False and config['theme']=='base'
                and sequence['mirrorActors'] is False and sequence['actorFontSize']==sequence['messageFontSize']==sequence['noteFontSize']==12
                and 0<sequence['width']<37,name+': actual fourth native fragment candidate')
        without_display_breaks=lambda text:re.sub(r'[\s\u200b\u2060]','',re.sub(r'<br\s*/?>','',text,flags=re.I))
        require(without_display_breaks(rendered['renderSource'])==without_display_breaks(source),name+': native render input changes source meaning')
        prepared=ET.fromstring(drawings['nativeInput'])
        for e in prepared.iter():
            if not list(e) and e.text=='\u2060\u2007\u2060':e.text='\u200b';e.set('data-zg-sequence-blank','normalized')
        require(svg_signature(prepared)==svg_signature(ET.fromstring(drawings['before'])),name+': unexplained pre-adapter normalization')
        for phase in ('before','columns','after'):
            observed=row[phase];raw=drawings[phase]
            time,text,paint_inventory=direct_time_geometry(raw)
            require(observed['timeGeometry']==time and observed['text']==text
                    and [(r[0],r[1]) for r in observed['paint']]==paint_inventory,name+': actual complete direct snapshot '+phase)
            require(observed['eventGeometry']==svg_snapshot(raw),name+': actual direct event geometry '+phase)
            validate_sequence_ink(observed,raw,name+' '+phase);validate_message_ink(observed,raw,name+' '+phase)
        require(row['before']['timeGeometry']==row['columns']['timeGeometry'] and row['before']['paint']==row['columns']['paint']
                and row['before']['text']==row['columns']['text'],name+': horizontal transform moved time, changed type or paint')
        compare_sequence_semantics(drawings['before'],drawings['columns'],name+' columns')
        compare_sequence_semantics(drawings['columns'].replace('\u200b',''),drawings['after'].replace('\u200b',''),name+' final captions')
        if name=='seq-identifier-authored-blank':
            require(row['before']['blankRows']==row['columns']['blankRows']==row['after']['blankRows'] and row['after']['blankRows'],
                    name+': authored empty line lost during placement')
        before_root,columns_root=ET.fromstring(drawings['before']),ET.fromstring(drawings['columns'])
        for tree in (before_root,columns_root):
            for e in tree.iter():
                for attr in ('x','x1','x2','width','points','viewBox','data-zg-sequence-columns'):e.attrib.pop(attr,None)
        require(svg_signature(before_root)==svg_signature(columns_root),name+': horizontal transform changed unrelated content')
        require(row['before']['allCaptionContacts'] and not row['after']['allCaptionContacts']
                and row['before']['productInkClear'] is False and row['after']['productInkClear'] is True,
                name+': measured fault and recovery must agree with the product guard')
        checks={'changed','timeCoordinatesPreserved','textPreserved','paintPreserved','eventIdentityPreserved','frameMembershipPreserved',
                'beforeGoalFails','afterGoalPasses','beforeProductGuardFails','afterProductGuardPasses'}
        require(set(row['checks'])==checks and all(v is True for v in row['checks'].values()),name+': direct consistency checks')
    source_name=targets[0][0];base=record['cases'][source_name];base_source=(ROOT/base['sourcePath']).read_text();base_svg=all_drawings[source_name]['before']
    require(set(record['unknownControls'])=={'path','css-transform','foreign-object','implicit-actors','metadata-source'},
            'horizontal direct: exact unknown controls')
    for kind,row in record['unknownControls'].items():
        require(row['changed'] is False and row['unchanged'] is True
                and row['baseSVGFile']==base['before']['svgFile'] and row['baseSVGSHA256']==base['before']['svgSHA256']
                and row['baseSourcePath']==base['sourcePath'] and row['baseSourceSHA256']==base['sourceSHA256'],kind+': unknown control identity/refusal')
        source_file=contained_file(path.parent,row['sourceFile'],kind)
        require(digest(source_file)==row['sourceSHA256'],kind+': actual altered source')
        expected_source=base_source
        expected=ET.fromstring(base_svg)
        if kind=='implicit-actors':expected_source=re.sub(r'^participant[^\n]+\n','',base_source,flags=re.M)
        elif kind=='metadata-source':expected_source='%%{init:{}}%%\n'+base_source
        elif kind=='path':expected.append(ET.Element('{http://www.w3.org/2000/svg}path',{'d':'M 30 20 L 40 20'}))
        elif kind=='foreign-object':expected.append(ET.Element('{http://www.w3.org/2000/svg}foreignObject',{'width':'20','height':'20'}))
        elif kind=='css-transform':
            actor=next(e for e in expected.iter() if e.get('data-et')=='participant');actor.set('style','transform: translateX(1px);')
        before=contained_file(path.parent,row['beforeSVGFile'],kind);after=contained_file(path.parent,row['afterSVGFile'],kind)
        require(digest(before)==row['beforeSVGSHA256'] and digest(after)==row['afterSVGSHA256'] and before.read_bytes()==after.read_bytes(),
                kind+': unknown SVG was not preserved byte-for-byte')
        require(source_file.read_text()==expected_source and svg_signature(expected)==svg_signature(ET.fromstring(before.read_text())),
                kind+': undeclared unknown control mutation')
    require(set(record['inkControls'])=={'activation','message','border','tab','background'},'horizontal direct: exact ink fault controls')
    for kind,row in record['inkControls'].items():
        raw=artwork(row,kind);actual=ET.fromstring(raw);expected=ET.fromstring(all_drawings[source_name]['after'])
        target=next(e for e in actual.iter() if e.tag.rsplit('}',1)[-1]=='text' and 'loopText' in e.get('class','').split())
        reference=next(e for e in expected.iter() if e.tag.rsplit('}',1)[-1]=='text' and 'loopText' in e.get('class','').split())
        if kind=='background':
            parents={c:p for p in actual.iter() for c in p};parent=parents[target];index=list(parent).index(target)
            rectangle=list(parent)[index-1]
            require(rectangle.get('data-zg-sequence-caption-background')=='paper' and rectangle.tag.rsplit('}',1)[-1]=='rect',kind+': actual fault background')
            parent.remove(rectangle)
        else:
            require((reference.get('x'),reference.get('y'))!=(target.get('x'),target.get('y')),kind+': fault caption did not move')
            for attr in ('x','y'):reference.set(attr,target.get(attr))
        require(svg_signature(expected)==svg_signature(actual),kind+': ink control changed unrelated content')
        contacts=validate_sequence_ink(row,raw,'ink '+kind);validate_message_ink(row,raw,'ink '+kind)
        require(row['clear'] is False and contacts and any(c[1]==('activation' if kind=='background' else kind) for c in contacts),
                kind+': guard did not detect the independently observed injected contact')
    return dict(positiveTransformations=len(targets),unknownControls=5,inkFaultControls=5,
                originalCandidateInputs=len(targets),recordSHA256=digest(path))


def validate_layout_contacts(scene, raw, label):
    """Use complete saved paint boxes, including frame tabs and backgrounds."""
    root=ET.fromstring(raw);nodes=list(root.iter());tag=lambda e:e.tag.rsplit('}',1)[-1]
    has=lambda e,cls:cls in e.get('class','').split()
    counts={
        'activationBoxes':sum(tag(e)=='rect' and e.get('class','').startswith('activation') for e in nodes),
        'messageBoxes':sum(tag(e) in ('line','path') and bool({'messageLine0','messageLine1'}.intersection(e.get('class','').split())) for e in nodes),
        'frameBoxes':sum((tag(e)=='line' and has(e,'loopLine')) or (tag(e)=='polygon' and has(e,'labelBox')) or (tag(e)=='text' and has(e,'labelText')) for e in nodes),
        'backgroundBoxes':sum('data-zg-sequence-caption-background' in e.attrib for e in nodes),
    }
    for key,count in counts.items():
        require(len(scene[key])==count,label+': complete final '+key)
        for box in scene[key]:visibility._box(box,label)
    captions=[e for e in nodes if tag(e)=='text' and bool({'loopText','sectionTitle'}.intersection(e.get('class','').split()))]
    require([r['text'] for r in scene['captions']]==[''.join(e.itertext()) for e in captions],label+': complete final condition text')
    for row in scene['captions']:visibility._box(row['box'],label)
    overlap=lambda a,b:(a['x']<b['x']+b['width']-.01 and a['x']+a['width']>b['x']+.01
                        and a['y']<b['y']+b['height']-.01 and a['y']+a['height']>b['y']+.01)
    obstacles=[(kind,index,box) for kind,field in (('activation','activationBoxes'),('message','messageBoxes'),('frame','frameBoxes'))
               for index,box in enumerate(scene[field])]
    for field,kinds in (('captionContacts',{'activation','message'}),('frameContacts',{'frame'})):
        expected=[dict(caption=row['index'],kind=kind,index=index) for row in scene['captions']
                  for kind,index,box in obstacles if kind in kinds and overlap(row['box'],box)]
        require(scene[field]==expected,label+': independently recomputed '+field)
    expected=[dict(background=number,kind=kind,index=index) for number,background in enumerate(scene['backgroundBoxes'])
              for kind,index,box in obstacles if overlap(background,box)]
    require(scene['backgroundContacts']==expected,label+': independently recomputed final background contacts')


def validate_layout_control_svg(original, control, mode, label):
    require(mode in ('identity', 'ink', 'caption'), label + ': unknown repaint control')
    first, second = ET.fromstring(original), ET.fromstring(control)
    actual_nodes = list(second.iter()); expected_nodes = list(first.iter())
    require(len(actual_nodes) == len(expected_nodes), label + ': control changed SVG inventory')
    for expected, actual in zip(expected_nodes, actual_nodes):
        tag = expected.tag.rsplit('}', 1)[-1]; classes = expected.get('class', '').split()
        ink = ((tag == 'line' and 'actor-line' in classes)
               or (tag == 'rect' and expected.get('class', '').startswith('activation'))
               or (tag in ('line', 'path') and {'messageLine0', 'messageLine1'}.intersection(classes))
               or (tag == 'line' and 'loopLine' in classes)
               or (tag == 'polygon' and 'labelBox' in classes)
               or (tag == 'text' and 'labelText' in classes))
        caption = tag == 'text' and bool({'loopText', 'sectionTitle'}.intersection(classes))
        if (mode == 'ink' and ink) or (mode == 'caption' and caption):
            style = lambda text: {key.strip(): value.strip() for key, value in
                (part.split(':', 1) for part in text.split(';') if ':' in part)}
            require(style(actual.get('style', '')) == {**style(expected.get('style', '')), 'visibility': 'hidden !important'},
                    label + ': control changed paint beyond visibility')
            expected.set('style', actual.get('style'))
    require(svg_signature(first) == svg_signature(second),
            label + ': image control changed unrelated geometry, text or paint')


def layout_rendered_text(element, observation, label, *, parents=None):
    """Map SVG character coordinates to rendered text, preserving NBSP/ZWSP."""
    text=''.join(element.itertext());mode=observation['whiteSpace']
    require(not list(element) and all(ord(char)<=0xffff and not 0xd800<=ord(char)<=0xdfff for char in text),
            label+': unmeasured nested or non-BMP character indexing')
    inherited=element;xml_space=None
    while inherited is not None and xml_space is None:
        xml_space=inherited.get('{http://www.w3.org/XML/1998/namespace}space')
        inherited=parents.get(inherited) if parents else None
    require(xml_space in (None,'default','preserve') and observation['text']==text and observation['xmlSpace']==xml_space,
            label+': actual SVG text/space attribute')
    if mode in ('normal','nowrap'):
        rendered=re.sub(r'[\t\r\n ]+',' ',text).strip(' ')
    else:
        require(mode in ('pre','pre-wrap','break-spaces') and not re.search(r'[\t\r\n]',text),
                label+': unmeasured preserved-whitespace geometry')
        rendered=text
    require(observation['renderedText']==rendered and type(observation['renderedCharCount']) is int
            and observation['renderedCharCount']==len(rendered),label+': rendered glyph text/DOM count mismatch')
    return rendered


def layout_pixel_region(x, y, width, height, size):
    """Pixels whose centers belong to the measured half-open character box."""
    require(all(finite(value) for value in (x,y,width,height)) and width>0 and height>0,
            'image character: invalid continuous rectangle')
    limits=(size[0],size[1],size[0],size[1])
    return [min(limit,max(0,ceil(value-.5))) for value,limit in zip((x,y,x+width,y+height),limits)]


def layout_fringe_overlap(normal, ink, caption, region, outer):
    """Check visible antialias pixels just outside the mathematical box too."""
    normal_pixels=normal.load();ink_pixels=ink.load();caption_pixels=caption.load()
    changed=lambda first,second:max(abs(a-b) for a,b in zip(first,second))>=8
    return sum(changed(normal_pixels[x,y],ink_pixels[x,y]) and changed(normal_pixels[x,y],caption_pixels[x,y])
               for y in range(outer[1],outer[3]) for x in range(outer[0],outer[2])
               if not(region[0]<=x<region[2] and region[1]<=y<region[3]))


def validate_layout_pixels(path, row, raw, label):
    from PIL import Image, ImageChops
    scene = row['visibility']; proof = row['imagePixelProof']
    validate_layout_contacts(scene, raw, label)
    root = ET.fromstring(raw)
    parents={child:parent for parent in root.iter() for child in parent}
    vb = [float(value) for value in root.get('viewBox').split()]
    visibility._near(scene['viewBox'], dict(zip(('x', 'y', 'width', 'height'), vb)), label + ': actual SVG viewport')
    captions = [node for node in root.iter() if node.tag.rsplit('}', 1)[-1] == 'text'
                and {'loopText', 'sectionTitle'}.intersection(node.get('class', '').split())]
    require(len(captions) == len(scene['captions']) and scene['svgUnchanged'] is True, label + ': complete readonly caption observation')
    for index, (node, observed) in enumerate(zip(captions, scene['captions'])):
        text = ''.join(node.itertext())
        require(observed['index'] == index and observed['text'] == text, label + ': actual caption text/index')
        rendered=layout_rendered_text(node,observed,label,parents=parents)
        require([(item['index'], item['char']) for item in observed['chars']]
                == [(i, char) for i, char in enumerate(rendered) if not char.isspace() and char != '\u200b'],
                label + ': complete painted character inventory')
    probe = dict(identifierRows=[dict(box=value['box']) for value in scene['captions']],
                 activationBoxes=scene['activationBoxes'], messageBoxes=scene['messageBoxes'])
    require(identifier_contacts(probe, label) == scene['captionContacts'], label + ': recomputed final caption contacts')
    require(proof['threshold'] == 8 and set(proof['controls']) == {'identity', 'ink', 'caption'}, label + ': exact image control contract')
    def picture(relative, checksum):
        file = contained_file(path.parent, relative, label)
        require(digest(file) == checksum, label + ': actual PNG bytes')
        return Image.open(file).convert('RGB')
    normal = picture(proof['normal'], proof['normalSHA256'])
    require(list(normal.size) == proof['size'] and normal.width == 1200, label + ': actual image dimensions')
    paintings = {}
    for mode, item in proof['controls'].items():
        file = contained_file(path.parent, item['path'], label)
        require(digest(file) == item['sha256'], label + ': actual control SVG bytes')
        validate_layout_control_svg(raw, file.read_text(), mode, label + ' ' + mode)
        paintings[mode] = picture(item['png'], item['pngSHA256'])
        require(paintings[mode].size == normal.size, label + ': consistent image viewport')
    difference = lambda a, b: sum(max(pixel) >= 8 for pixel in ImageChops.difference(a, b).get_flattened_data())
    identity = proof['identity']; identity_control = proof['controls']['identity']
    require(identity == dict(path=identity_control['png'], sha256=identity_control['pngSHA256'],
                differentPixels=difference(normal, paintings['identity'])) and identity['differentPixels'] == 0,
            label + ': actual identity repaint pixels')
    projection = proof['projection']
    require(projection['width'] == 1200 and finite(projection['height']) and projection['height'] > 0
            and abs(normal.height - projection['height']) <= 1, label + ': image projection dimensions')
    scale = min(projection['width'] / vb[2], projection['height'] / vb[3])
    matrix = [scale, 0, 0, scale, (projection['width'] - scale * vb[2]) / 2 - scale * vb[0],
              (projection['height'] - scale * vb[3]) / 2 - scale * vb[1]]
    visibility._near(projection['matrix'], matrix, label + ': independently computed image projection')
    expected = []
    for caption in scene['captions']:
        for glyph in caption['chars']:
            box = glyph['box']; visibility._box(box, label)
            x = scale * box['x'] + matrix[4]; y = scale * box['y'] + matrix[5]
            region=layout_pixel_region(x,y,scale*box['width'],scale*box['height'],normal.size)
            require(region[2] > region[0] and region[3] > region[1], label + ': glyph outside delivered image')
            if row['requiresClear']:
                outer=[max(0,floor(x)),max(0,floor(y)),min(normal.width,ceil(x+scale*box['width'])),
                       min(normal.height,ceil(y+scale*box['height']))]
                require(layout_fringe_overlap(normal,paintings['ink'],paintings['caption'],region,outer)==0,
                        label+': rule and caption changes overlap on the antialiased character fringe')
            expected.append(dict(captionIndex=caption['index'], charIndex=glyph['index'], char=glyph['char'], roi=region,
                inkHiddenPixels=difference(normal.crop(region), paintings['ink'].crop(region)),
                captionHiddenPixels=difference(normal.crop(region), paintings['caption'].crop(region))))
    require(proof['glyphs'] == expected and expected and all(item['captionHiddenPixels'] > 0 for item in expected),
            label + ': actual glyph removal positive controls')
    if row['requiresClear']:
        require(not scene['captionContacts'] and not scene['frameContacts'] and not scene['backgroundContacts']
                and all(item['inkHiddenPixels'] == 0 for item in expected),
                label + ': delivered condition touches lifeline, activation or message ink')
    else:
        require(any(item['inkHiddenPixels'] > 0 for item in expected), label + ': unchanged limitation is not observable')
    return len(expected)


def check_sequence_layout_delivery(engine, core):
    from base64 import b64decode
    from make_development_reader import portable
    sys.path.insert(0, str(ROOT / 'tests'))
    inspector = import_module('inspect_sequence_layout_delivery')
    path = OUT / 'sequence' / f'delivery-layout-{engine}.json'
    record = read(path)
    validate_receipt(record, core, engine, 'sequence delivery', strict=True)
    require(record['release'] == RELEASE and record['kind'] == 'final-portable-sequence-repaint'
            and record['passed'] is True and record['failures'] == [], 'sequence delivery: complete current capture')
    require(record['generatorSHA256'] == digest(ROOT / 'tests/inspect_sequence_layout_delivery.py')
            and record['measurementSHA256'] == sha256(('\n'.join((inspector.LOAD_FONTS, inspector.MEASURE, inspector.VARIANTS))).encode()).hexdigest(),
            'sequence delivery: actual measurement sources')
    helpers = ('scripts/browser_env.py', 'scripts/make_development_reader.py', 'scripts/make_sequence_layout_reader.py',
               'tests/inspect_native_label_readability.py', 'tests/browser_native_readability.ts',
               'tests/inspect_sequence_delivery_characters.py')
    require(record['helperSHA256'] == {name: digest(ROOT / name) for name in helpers}, 'sequence delivery: actual transitive helpers')
    require(record['readerPath'] == 'evidence/rc24/index.html' and record['readerSHA256'] == digest(OUT / 'index.html')
            and record['caseReportPath'] == 'evidence/rc24/cases/current-chromium.json'
            and record['caseReportSHA256'] == digest(OUT / 'cases/current-chromium.json'), 'sequence delivery: actual reader/proof')
    originals = {row['id']: row for row in read(OUT / 'cases/current-chromium.json')['cases']}
    targets = (('seq-clearance-critical-both-six','A4'),('seq-clearance-critical-both-six','A5'),
               ('seq-clearance-critical-long-six','A4'),('seq-clearance-critical-long-six','A5'),
               ('seq-identifier-authored-blank','A4'),('seq-identifier-authored-blank','A5'),
               ('seq-identifier-nested-active','A4'),('seq-identifier-nested-active','A5'),
               ('seq-identifier-unbroken-control','A5'))
    require(inspector.TARGETS == targets and list(record['cases']) == [name + '-' + paper for name, paper in targets],
            'sequence delivery: exact final image conditions')
    character_mapping=check_delivery_characters(engine,record['characterMapping'])
    glyphs = {}; known = []
    for name, paper in targets:
        key = name + '-' + paper; row = record['cases'][key]; source = originals[name]; item = source['papers'][paper]
        original = OUT / 'cases/current-svg' / item['svgFile']; artwork = OUT / 'figures' / (key + '.svg')
        source_file = 'fixtures/' + ('sequence-clearance-cases' if name.startswith('seq-clearance-') else 'sequence-identifier-cases') + '/' + name + '.mmd'
        require(item['ok'] and row['id'] == name and row['paper'] == paper and row['sourceFile'] == source_file
                and row['sourceSHA256'] == source['sourceSHA256'] == digest(ROOT / source_file)
                and row['rawSVGPath'] == original.relative_to(ROOT).as_posix()
                and row['rawSVGSHA256'] == item['svgSHA256'] == digest(original)
                and row['inputSVGPath'] == artwork.relative_to(ROOT).as_posix()
                and row['svgFile'] == '../figures/' + artwork.name
                and row['inputSVGSHA256'] == row['svgSHA256'] == digest(artwork), key + ': actual final source/figure')
        require(row['requiresClear'] is (not (name == 'seq-clearance-critical-long-six' and paper == 'A4'))
                and row['request'] == dict(paper=paper, paperFit='auto', nativeOrientation='preserve', theme='sumikei'), key + ': condition contract')
        raw = artwork.read_text()
        require(raw == portable(original.read_text()), key + ': portable conversion of current saved proof')
        geometry.validate_saved_drawing(original.read_text(), raw, item['svgSHA256'], row['svgSHA256'], key)
        require(row['sourceAudit'] == item['profile']['readability'], key + ': final SVG independently recomputed readability')
        fonts = [b64decode(value, validate=True) for value in re.findall(r'url\(data:font/woff;base64,([A-Za-z0-9+/=]+)\)', raw)]
        require(fonts and row['embeddedFonts'] == [dict(bytes=len(value), sha256=sha256(value).hexdigest()) for value in fonts], key + ': embedded font bytes')
        families = set(re.findall(r'@font-face\{font-family:"([^"]+)"', raw))
        require(row['loadedFonts'] and all(value['status'] == 'loaded' for value in row['loadedFonts'])
                and {value['family'].strip('"\'') for value in row['loadedFonts']} == families, key + ': loaded embedded font families')
        inspector.check_case(row)
        glyphs[key] = validate_layout_pixels(path, row, raw, key)
        if not row['requiresClear']: known.append(key)
    return {'conditions': len(targets), 'imageRepaints': len(targets), 'identityImagePairs': len(targets),
            'glyphRegions': glyphs, 'knownNarrowLaneControls': known, 'cleanConditions': len(targets)-len(known),
            'characterMapping':character_mapping,'pixelCentersInsideHalfOpenCharacterBox':True,
            'visibleAntialiasFringesChecked':True,'recordSHA256': digest(path)}


def validate_character_mapping(record, label):
    cases=(('plain','is ready]','nowrap','is ready]'),('leading',' is ready]','nowrap','is ready]'),
           ('trailing','Ready is ','nowrap','Ready is'),('multiple','  is   ready]  ','normal','is ready]'),
           ('nbsp','\u00a0is\u00a0ready]\u00a0','nowrap','\u00a0is\u00a0ready]\u00a0'),('blank','\u200b','nowrap','\u200b'),
           ('pre',' is ready] ','pre',' is ready] '),('pre-wrap',' is ready] ','pre-wrap',' is ready] '),
           ('pre-line','is ready]','pre-line',None),('pre-newline','is\nready]','pre',None),
           ('non-bmp','is😀ready]','nowrap',None),('nested-span','is ready]','nowrap',None))
    require(record['passed'] is True and record['failures']==[] and set(record['cases'])=={x[0] for x in cases},
            label+': complete rendered-character controls')
    for id_,text,mode,expected in cases:
        row=record['cases'][id_];setup=row['setup']
        require(setup['raw']==text and setup['whiteSpace']==mode and type(setup['count']) is int and setup['count']>=0,
                label+' '+id_+': actual known character input')
        if expected is None:
            error='Unsupported SVG character structure' if id_ in ('non-bmp','nested-span') else 'Unsupported SVG white-space mode'
            require(row['rejected'] is True and error in row['error'],label+' '+id_+': unsupported indexing was not explicitly refused')
            continue
        require(row['rejected'] is False and row['svgUnchanged'] is True and setup['count']==len(expected),
                label+' '+id_+': measured character count and read-only observation')
        element=ET.Element('text');element.text=text;caption=row['caption']
        require(layout_rendered_text(element,caption,label+' '+id_)==expected,label+': normalized character control')
        require([(g['index'],g['char']) for g in caption['chars']]==[(i,c) for i,c in enumerate(expected) if not c.isspace() and c!='\u200b'],
                label+' '+id_+': actual DOM character indices')
        visibility._box(caption['box'],label)
        for glyph in caption['chars']:
            visibility._box(glyph['box'],label)
            require(glyph['box']['width']>0 and glyph['box']['height']>0,label+' '+id_+': empty visible glyph measurement')
    return dict(conditions=len(cases),accepted=8,refused=4)


def check_delivery_characters(engine, inline):
    sys.path.insert(0,str(ROOT/'tests'));inspector=import_module('inspect_sequence_delivery_characters')
    delivery=import_module('inspect_sequence_layout_delivery')
    path=OUT/'sequence'/f'delivery-characters-{engine}.json';record=read(path)
    geometry.validate_environment(record['environment'],engine)
    require(record['kind']=='svg-rendered-character-regression' and record['release']==RELEASE
            and record['strictEnvironment'] is True and record['externalRequests']==[],
            'character mapping: actual strict offline browser')
    require(record['generatorSHA256']==digest(ROOT/'tests/inspect_sequence_delivery_characters.py')
            and record['measurementGeneratorSHA256']==digest(ROOT/'tests/inspect_sequence_layout_delivery.py')
            and record['measurementSHA256']==sha256(delivery.MEASURE.encode()).hexdigest()
            and record['setupSHA256']==sha256(inspector.SETUP.encode()).hexdigest(),
            'character mapping: actual producer, setup and measurement bytes')
    expected=validate_character_mapping(record,'standalone characters')
    require(validate_character_mapping(inline,'delivery characters')==expected,'character mapping: inline regression coverage')
    return {**expected,'inlineCaptureAlsoChecked':True,'doubleCountedConditions':0,'recordSHA256':digest(path)}


def check_entry_source_counts(catalogue, printed):
    from html import unescape
    sys.path.insert(0,str(ROOT/'tests'))
    from inspect_kit_entry import validate_entry_counts
    source=ROOT/'distribution/open-kit.html';text=source.read_text();observed={}
    ids={'catalogue':'catalogue-summary','papers':'paper-summary','reader':'paper-cases','a4':'paper-a4','a5':'paper-a5'}
    for key,id_ in ids.items():
        matches=re.findall(r'<(p|a)\b[^>]*\bid="'+id_+ r'"[^>]*>(.*?)</\1>',text,re.S)
        require(len(matches)==1,'entry source: missing/duplicate current summary '+id_)
        observed[key]=unescape(re.sub(r'<[^>]+>','',matches[0][1]))
    catalog=read_catalogue_javascript(ROOT/'comparison/catalog.js')
    documents=sum(row['id'].startswith('dev-') for row in catalog['manuscripts'])
    formats=len(catalog['diagramNames']);pages=printed['books']['A4']['pages']
    require(documents==len(catalogue['cases'])==348 and formats==len({r['type'] for r in catalogue['cases']})==26
            and pages==printed['books']['A5']['pages']==18,'entry source: measured catalogue/PDF counts')
    validate_entry_counts(observed,documents=documents,formats=formats,manuscripts=pages)
    for key,target in (('reader','index.html'),('a4','paper-A4.pdf'),('a5','paper-A5.pdf')):
        match=re.search(r'<a\b[^>]*\bid="'+ids[key]+r'"[^>]*\bhref="([^"]+)"',text)
        require(match is not None and match[1]=='zugumi/evidence/rc24/'+target,'entry source: current release destination')
    return dict(documents=documents,formats=formats,manuscripts=pages,pdfPagesPerPaper=pages,visibleText=observed,
                entrySHA256=digest(source),catalogueSHA256=digest(ROOT/'comparison/catalog.js'),
                currentSourceChecked=True,extractedKitBrowserQA='Separate post-package check, not counted by this source inspection.')


def read_catalogue_javascript(path):
    text=path.read_text();prefix='globalThis.ZugumiCatalog = '
    require(text.startswith(prefix) and text.endswith(';\n'),'catalogue JS: expected data envelope')
    return json.loads(text[len(prefix):-2])


def verify(previous_archive, runtime):
    require(read(ROOT/'package.json')['version']==RELEASE,'RC24 verifier called for another release')
    print('RC24: immutable RC23 archive and implementation scope',flush=True)
    archived,old_catalogues,checks=baseline(previous_archive)
    bundles=bundle_hashes();core=bundles['dist/zugumi.js']
    folders=('src','scripts','tests','engineering','fixtures','evidence/rc10/systems','distribution','.docs')
    top_files=('README.md','AGENTS.md','THIRD-PARTY-NOTICES.md','package.json','bun.lock','tsconfig.json','tsconfig.dist.json')
    def source_manifest():
        return {**{folder+'/'+name:value for folder in folders for name,value in file_manifest(ROOT/folder).items()},
                **{name:digest(ROOT/name) for name in top_files}}
    before_files=source_manifest()
    checks['implementationScope']=check_implementation_scope(previous_archive,archived)
    checks['currentBuild']=check_current_build()
    full_catalogues={}
    for engine in ENGINES:
        print('RC24: current '+engine+' catalogue, geometry, controls and delivery',flush=True)
        full,catalogue=check_catalogue(engine,core,old_catalogues[engine]);full_catalogues[engine]=full
        checks[engine]={'catalogue':catalogue,'savedReadability':check_saved_readability(engine,core,full),
            'sequenceLanes':check_sequence_lanes(engine,core),'sequenceLaneControls':check_sequence_lanes_direct(engine,core),
            'sequenceHeightControls':check_sequence_height_controls(engine,core),'sequenceThemeContract':check_sequence_theme_contract(engine,core),
            'sequenceDeliveredLayout':check_sequence_layout_delivery(engine,core),'performance':check_timing(engine),
            'sequenceLayoutPerformance':check_sequence_layout_timing(engine),'reader':check_reader(engine,core,full)}
    checks['crossBrowserOutcomesMatch']=checks['chromium']['catalogue']['outcomes']==checks['webkit']['catalogue']['outcomes']
    checks['crossBrowserCatalogue']=check_cross_browser_catalogue(full_catalogues)
    print('RC24: printed pages, manuscript archive and runtime',flush=True)
    printed=check_printed(core,full_catalogues['chromium']);runtime_record=check_runtime(runtime)
    checks['kitEntrySourceCounts']=check_entry_source_counts(full_catalogues['chromium'],printed)
    print('RC24: lint, typecheck, Bun and Python tests',flush=True)
    unit=unit_results();python_count=python_checks()
    target=OUT/'verification.json'
    require(source_manifest()==before_files and bundle_hashes()==bundles,'verification inputs changed during the independent run')
    result={'release':RELEASE,'unit':unit,'pythonTests':python_count,'guideLinksChecked':check_current_guide_links(),
        'browserChecks':checks,'runtimeSHA256':runtime_record['runtimeSHA256'],'runtime':runtime_record,
        'engineeringBooks':{paper:book['sha256'] for paper,book in printed['books'].items()},'printed':printed,
        'manuscripts':check_manuscripts(),'bundleSHA256':bundles,'comparisonSHA256':comparison_hashes(),
        'distributionSHA256':{'dist/'+name:value for name,value in file_manifest(ROOT/'dist').items()},
        'evidenceSHA256':file_manifest(OUT,target),'reviewFilesSHA256':before_files,
        'historicalEvidence':'RC1–RC23 evidence and historical verifiers are byte-bound to the original RC23 source archive. '
            'The shared current reader font may add glyphs while preserving every historical glyph and license. '
            'Current comparisons execute actual RC23/RC24 bundles; historical guard receipts are not counted as new runs.',
        'physicalPrinterChecked':False,'macOSWKWebViewChecked':False}
    # Only write a complete success record. A failed check never creates a
    # placeholder verification merely to satisfy its own documentation link.
    temporary=OUT/'verification-pending.tmp'
    try:
        write_json(temporary,result);temporary.replace(target)
    finally:
        if temporary.exists():temporary.unlink()
    print(RELEASE,unit,'Python tests',python_count,'evidence files',len(result['evidenceSHA256']),flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous',type=Path,required=True)
    parser.add_argument('--runtime',type=Path,required=True)
    arguments=parser.parse_args()
    verify(arguments.previous,arguments.runtime)

