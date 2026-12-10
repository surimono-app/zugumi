"""Reopen actual refused ER trials independently of the production budget code.

The probe watches existing renderer calls and rollback writes. It never chooses
a snapshot by its expected width and never calls a production layout helper.
Each public trial is bound to its actual Mermaid call index and root SVG ID.
"""

from contextlib import contextmanager
from hashlib import sha256
import json
import math


MEASURE_TRIAL = r'''(svg, requireStacked = true) => {
 const finite = values => values.every(Number.isFinite);
 const bounds = element => {
   const b = element.getBBox();
   if (!finite([b.x, b.y, b.width, b.height])) throw Error('Nonfinite saved ER trial bounds');
   return {x:b.x,y:b.y,width:b.width,height:b.height};
 };
 const relative = element => {
   const root = svg.getScreenCTM(), own = element.getScreenCTM();
   if (!root || !own) throw Error('Missing saved ER trial matrix');
   const m = root.inverse().multiply(own);
   if (!finite([m.a,m.b,m.c,m.d,m.e,m.f]) || Math.abs(m.a-1)>.001 || Math.abs(m.d-1)>.001 || Math.abs(m.b)>.001 || Math.abs(m.c)>.001)
     throw Error('Unsupported saved ER trial scaling');
 };
 const kinds = ['attribute-type','attribute-name','attribute-keys','attribute-comment'];
 const tables = [...svg.querySelectorAll('g.node')].map(node => {
   const outer = node.querySelector(':scope > g.outer-path'), title = node.querySelector(':scope > g.label.name text');
   if (!outer || !title || (requireStacked && node.getAttribute('data-zg-er-row-layout') !== 'stacked'))
     throw Error('Saved ER trial is not a complete stacked record');
   relative(outer);
   const columns = kinds.map(kind => [...node.querySelectorAll(':scope > g.label.'+kind+' text')]);
   if (!columns[0].length || columns.some(column => column.length !== columns[0].length))
     throw Error('Incomplete saved ER trial columns');
   const fonts = [];
   const cells = [[title,'heading'],...columns.flat().map(text => [text,'body'])];
   for (const [text,role] of cells) {
     if (!text.textContent.trim()) continue;
     relative(text);
     const leaves = [...text.querySelectorAll('tspan')].filter(span => !span.children.length && span.textContent);
     for (const element of leaves.length ? leaves : [text]) {
       relative(element);
       const style = getComputedStyle(element);
       const font = {family:style.fontFamily,sizePx:parseFloat(style.fontSize),weight:style.fontWeight,style:style.fontStyle,role};
       if (!font.family || !font.weight || !font.style || !Number.isFinite(font.sizePx) || font.sizePx <= 0)
         throw Error('Unmeasured saved ER trial font');
       if (!fonts.some(value => JSON.stringify(value) === JSON.stringify(font))) fonts.push(font);
     }
   }
   return {name:title.textContent,outer:bounds(outer),fonts,
     records:columns[0].map((_,i) => ({type:columns[0][i].textContent,name:columns[1][i].textContent,
       keys:columns[2][i].textContent.replace(/\s+/gu,''),comment:columns[3][i].textContent})),
     nodeAttributes:[...node.attributes].map(a=>[a.namespaceURI,a.name,a.value]),
     cellBounds:columns.map(column=>column.map(bounds))};
 });
 if (![3,4].includes(tables.length) || new Set(tables.map(table=>table.name)).size!==tables.length)
   throw Error('Unknown saved ER trial table inventory');
 const immutableNode = node => node.nodeType === Node.TEXT_NODE ? {text:node.data} :
   {tag:node.localName,attributes:[...node.attributes].map(a=>[a.namespaceURI,a.name,a.value]),
    children:[...node.childNodes].map(immutableNode)};
 const immutable = Object.fromEntries([['styles','style'],['markers','marker'],
   ['routes','path[data-edge="true"]'],['captions','g.edgeLabel']]
   .map(([name,selector])=>[name,[...svg.querySelectorAll(selector)].map(immutableNode)]));
 return {units:'native-svg',rootId:svg.id,rootAttributes:[...svg.attributes].map(a=>[a.namespaceURI,a.name,a.value]),
   viewBox:svg.getAttribute('viewBox'),tables,immutable};
}'''


MEASURE_INPUT = r'''svg => {
 const result = MEASURE_TRIAL(svg, false);
 const finite = values => values.every(Number.isFinite);
 const box = element => {
   const b=element.getBBox();
   if (!finite([b.x,b.y,b.width,b.height]) || b.width<0 || b.height<0) throw Error('Unknown ER input bounds');
   return {x:b.x,y:b.y,width:b.width,height:b.height};
 };
 const matrix = element => {
   const own=element.getScreenCTM(), root=svg.getScreenCTM();
   if (!own || !root) throw Error('Unknown ER input matrix');
   const m=root.inverse().multiply(own);
   if (!finite([m.a,m.b,m.c,m.d,m.e,m.f]) || Math.abs(m.a-1)>.000001 || Math.abs(m.d-1)>.000001 || Math.abs(m.b)>.000001 || Math.abs(m.c)>.000001)
     throw Error('Unsupported ER input transform');
   return {x:m.e,y:m.f};
 };
 const rootBox = element => {const b=box(element),m=matrix(element);return {...b,x:b.x+m.x,y:b.y+m.y};};
 const attributes = element => [...element.attributes].map(a=>[a.namespaceURI,a.name,a.value]);
 const font = element => {
   const s=getComputedStyle(element), f={family:s.fontFamily,sizePx:parseFloat(s.fontSize),weight:s.fontWeight,style:s.fontStyle};
   if (!f.family || !f.weight || !f.style || !finite([f.sizePx]) || f.sizePx<=0) throw Error('Unknown ER input font');
   return f;
 };
 const paint = element => {
   const s=getComputedStyle(element);
   if (s.filter!=='none' || s.clipPath!=='none' || (s.mask && s.mask!=='none') || s.vectorEffect!=='none' || s.mixBlendMode!=='normal')
     throw Error('Unsupported ER input paint');
   return {fill:s.fill,fillOpacity:s.fillOpacity,stroke:s.stroke,strokeWidth:parseFloat(s.strokeWidth),
     strokeOpacity:s.strokeOpacity,opacity:s.opacity,linecap:s.strokeLinecap,linejoin:s.strokeLinejoin,miterlimit:parseFloat(s.strokeMiterlimit)};
 };
 const stroke = element => {
   const p=paint(element), width=p.stroke==='none' ? 0 : p.strokeWidth;
   if (!finite([width]) || width<0 || width>16) throw Error('Unknown ER input stroke');
   return width;
 };
 const canvas=document.createElementNS('http://www.w3.org/1999/xhtml','canvas'), context=canvas.getContext('2d');
 if (!context) throw Error('No independent word measurement context');
 const graphemes=new Intl.Segmenter('ja',{granularity:'grapheme'});
 // The record contract allows separators, camel/acronym transitions and
 // unprohibited Japanese grapheme boundaries. Do not use display line breaks.
 const words = text => {
   const value=text.textContent;
   if (!value.trim()) return {text:value,runs:[],segments:[],width:0};
   const rows=[...text.children];
   if (!rows.length || rows.length>8 || rows.some(r=>r.localName!=='tspan' || !r.children.length || [...r.children].some(e=>e.localName!=='tspan' || e.children.length)))
     throw Error('Unrecognized original ER word runs');
   let offset=0;
   const runs=rows.flatMap(r=>[...r.children]).map(e=>{
     const run={start:offset,text:e.textContent,font:font(e)};offset+=run.text.length;return run;
   });
   if (runs.map(r=>r.text).join('')!==value || value.length>512) throw Error('Incomplete original ER word runs');
   const letters=[...graphemes.segment(value)], cuts=[0];
   for(let i=1;i<letters.length;i++) {
     const a=letters[i-1].segment,b=letters[i].segment,c=letters[i+1]?.segment ?? '';
     const separator=/[\s,(:_-]$/u.test(a);
     const camel=/[\p{Ll}\p{N}]$/u.test(a)&&/^\p{Lu}/u.test(b);
     const acronym=/\p{Lu}$/u.test(a)&&/^\p{Lu}/u.test(b)&&/^\p{Ll}/u.test(c);
     const japanese=/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(a+b) &&
       !/^[、。，．！？：；）］｝」』】〉》ぁぃぅぇぉっゃゅょァィゥェォッャュョー)\]}]/u.test(b) && !/[（［｛「『【〈《([{]$/u.test(a);
     if(separator||camel||acronym||japanese) cuts.push(letters[i].index);
   }
   cuts.push(value.length);
   const segments=cuts.slice(1).map((end,i)=>{
     const start=cuts[i], slices=[];
     for(const run of runs) {
       const a=Math.max(start,run.start),b=Math.min(end,run.start+run.text.length);
       if(a>=b) continue;
       const f=run.font,content=value.slice(a,b);
       context.font=`${f.style} ${f.weight} ${f.sizePx}px ${f.family}`;
       const width=context.measureText(content).width;
       if(!finite([width])||width<0) throw Error('Nonfinite ER word measure');
       slices.push({start:a,end:b,text:content,width,font:f});
     }
     return {start,end,text:value.slice(start,end),width:slices.reduce((sum,s)=>sum+s.width,0),slices};
   });
   return {text:value,runs,segments,width:Math.max(...segments.map(s=>s.width))};
 };
 const nodes=[...svg.querySelectorAll('g.node')], tables=nodes.map((node,i)=>({
   name:result.tables[i].name,rootBox:rootBox(node.querySelector(':scope > g.outer-path')),
   words:[['heading',-1,node.querySelector(':scope > g.label.name text')],
     ...['attribute-type','attribute-name','attribute-keys','attribute-comment'].flatMap(kind=>[...node.querySelectorAll(':scope > g.label.'+kind+' text')].map((text,row)=>[kind,row,text]))]
     .map(([kind,row,text])=>({kind,row,...words(text)})),
   rules:[...node.querySelectorAll(':scope > g.outer-path > path,:scope > g.divider > path')].map(e=>({attributes:attributes(e),paint:paint(e),strokeWidth:stroke(e)}))
 }));
 for(const table of tables) table.wholeWordWidth=Math.max(...table.words.map(w=>w.width));
 const marker = (path,side) => {
   const style=getComputedStyle(path),reference=side==='start'?style.markerStart:style.markerEnd;
   const id=/^url\(["']?#([^"')]+)["']?\)$/u.exec(reference)?.[1];
   const definitions=[...svg.querySelectorAll('marker')].filter(m=>m.id===id);
   if(definitions.length!==1) throw Error('Ambiguous ER input marker');
   const m=definitions[0],refX=Number(m.getAttribute('refX')),refY=Number(m.getAttribute('refY')),
     units=m.getAttribute('markerUnits')??'strokeWidth',unit=units==='strokeWidth'?stroke(path):units==='userSpaceOnUse'?1:NaN;
   if(!finite([refX,refY,unit])||unit<=0||m.hasAttribute('viewBox')||m.hasAttribute('transform')||getComputedStyle(m).transform!=='none'||m.getAttribute('orient')!=='auto')
     throw Error('Unsupported ER input marker coordinates');
   paint(m);
   const parts=[...m.children].map(e=>{
     if(!['path','circle'].includes(e.localName)||e.hasAttribute('transform')||getComputedStyle(e).transform!=='none') throw Error('Unsupported ER input marker part');
     const b=box(e),p=paint(e),sw=stroke(e),factor=e.localName==='circle'||p.linejoin!=='miter'?1:p.miterlimit;
     if(!finite([factor])||factor<1||factor>16||!['miter','bevel','round'].includes(p.linejoin)||!['butt','round','square'].includes(p.linecap))
       throw Error('Unknown ER input marker stroke extent');
     const pad=sw/2*factor;
     return {tag:e.localName,attributes:attributes(e),box:b,paint:p,pad,
       projected:{left:(b.x-pad-refX)*unit,top:(b.y-pad-refY)*unit,right:(b.x+b.width+pad-refX)*unit,bottom:(b.y+b.height+pad-refY)*unit}};
   });
   if(!parts.length) throw Error('Empty ER input marker');
   return {id,classes:[...m.classList],attributes:attributes(m),units,unit,refX,refY,parts,
     extent:side==='start'?Math.max(0,...parts.map(p=>p.projected.right)):Math.max(0,...parts.map(p=>-p.projected.left))};
 };
 const relationships=[...svg.querySelectorAll('path[data-edge="true"]')].map(path=>{
   const length=path.getTotalLength(),m=matrix(path);
   if(!finite([length])||length<=0) throw Error('Unknown ER input route');
   const ends=[path.getPointAtLength(0),path.getPointAtLength(length)].map(p=>({x:p.x+m.x,y:p.y+m.y}));
   const sign=Math.sign(ends[1].x-ends[0].x);
   if(![1,-1].includes(sign)) throw Error('ER input route is not horizontal');
   const owners=ends.map((point,i)=>{
     const candidates=tables.map(table=>{
       const b=table.rootBox,distance=Math.hypot(Math.max(b.x-point.x,0,point.x-b.x-b.width),Math.max(b.y-point.y,0,point.y-b.y-b.height));
       return {name:table.name,box:b,distance};
     }).sort((a,b)=>a.distance-b.distance);
     if(candidates[0].distance>24||candidates[1].distance<candidates[0].distance+1) throw Error('Unknown ER input route owner');
     const selected=candidates[0],b=selected.box,side=i===0?sign:-sign,gap=(point.x-b.x-(side>0?b.width:0))*side;
     if(!finite([gap])||gap<-.1||gap>24) throw Error('Unknown ER input route gap');
     return {name:selected.name,point,gap};
   });
   const start=marker(path,'start'),end=marker(path,'end');
   return {id:path.getAttribute('data-id'),attributes:attributes(path),from:owners[0],to:owners[1],
     strokeWidth:stroke(path),paint:paint(path),start,end,minimumWidth:start.extent+end.extent+owners[0].gap+owners[1].gap+8};
 });
 const captions=[...svg.querySelectorAll('g.edgeLabel')].filter(g=>g.textContent.trim()).map(group=>{
   const owners=group.querySelectorAll('g.label[data-id]'),texts=group.querySelectorAll('text');
   if(owners.length!==1||texts.length!==1) throw Error('Unknown ER input caption');
   const id=owners[0].getAttribute('data-id');
   if(relationships.filter(r=>r.id===id).length!==1) throw Error('Unknown ER input caption owner');
   return {id,text:group.textContent.trim(),box:rootBox(group),attributes:attributes(group),
     fonts:[...texts[0].querySelectorAll('tspan')].filter(e=>!e.children.length&&e.textContent).map(e=>({text:e.textContent,font:font(e)}))};
 });
 if(relationships.length!==tables.length-1||captions.length!==relationships.length||new Set(relationships.map(r=>r.id)).size!==relationships.length||new Set(captions.map(c=>c.id)).size!==captions.length)
   throw Error('Incomplete ER input relationship inventory');
 return {...result,inputs:{tables,relationships,captions,maxStrokeWidth:Math.max(...tables.flatMap(t=>t.rules.map(r=>r.strokeWidth)),...relationships.map(r=>r.strokeWidth))}};
}'''.replace('MEASURE_TRIAL', '(' + MEASURE_TRIAL + ')')


INSTALL = r'''() => {
 if (globalThis.__zugumiWidthTrialCapture) throw Error('ER trial capture is already active');
 const api = globalThis.mermaid, render = api.render;
 const descriptor = Object.getOwnPropertyDescriptor(Element.prototype,'innerHTML');
 if (typeof render !== 'function' || !descriptor?.set || !descriptor.configurable)
   throw Error('ER trial capture hooks are unavailable');
 const state = {calls:[],snapshots:[],errors:[],api,render,descriptor};
 state.renderHook = async function(...args) {
   const row = {index:state.calls.length,id:args[0],source:args[1],completed:false};
   state.calls.push(row);
   try {const result = await render.apply(this,args); row.completed=true; return result;}
   catch(error) {row.error=String(error); throw error;}
 };
 state.setterHook = function(value) {
   let snapshot;
   if (this instanceof SVGSVGElement && this.id && this.querySelectorAll('g.node').length >= 3 &&
       this.querySelectorAll('g.node').length <= 4 &&
       this.querySelectorAll('g.node[data-zg-er-row-layout="stacked"]').length === this.querySelectorAll('g.node').length) {
     const calls = state.calls.filter(call => call.id === this.id);
     if (calls.length !== 1) state.errors.push('Refused SVG does not have one renderer call');
     else {
       const row = {renderIndex:calls[0].index,renderId:this.id,ordinal:state.snapshots.length};
       snapshot=row;
       try {row.svg=new XMLSerializer().serializeToString(this);row.live=MEASURE_TRIAL(this);}
       catch(error) {row.error=String(error);state.errors.push(row.error);}
       state.snapshots.push(row);
     }
   }
   const result=descriptor.set.call(this,value);
   if(snapshot) {
     try {snapshot.restoredSvg=new XMLSerializer().serializeToString(this);snapshot.restoredLive=MEASURE_INPUT(this);}
     catch(error) {snapshot.error=String(error);state.errors.push(snapshot.error);}
   }
   return result;
 };
 api.render = state.renderHook;
 if (api.render !== state.renderHook) throw Error('Cannot observe renderer calls');
 try {Object.defineProperty(Element.prototype,'innerHTML',{...descriptor,set:state.setterHook});}
 catch(error) {api.render=render;throw error;}
 globalThis.__zugumiWidthTrialCapture=state;
}'''.replace('MEASURE_TRIAL', '(' + MEASURE_TRIAL + ')').replace('MEASURE_INPUT', '(' + MEASURE_INPUT + ')')


STOP = r'''() => {
 const state=globalThis.__zugumiWidthTrialCapture;
 if (!state) throw Error('ER trial capture is not active');
 const hookUnchanged = state.api.render===state.renderHook &&
   Object.getOwnPropertyDescriptor(Element.prototype,'innerHTML').set===state.setterHook;
 try {return {calls:state.calls,snapshots:state.snapshots,errors:state.errors,hookUnchanged};}
 finally {
   state.api.render=state.render;
   Object.defineProperty(Element.prototype,'innerHTML',state.descriptor);
   delete globalThis.__zugumiWidthTrialCapture;
 }
}'''


@contextmanager
def capture_width_budget_trials(page):
    """Capture one public render and restore every hook even if it fails."""
    result = {}
    page.evaluate(INSTALL)
    try:
        yield result
    finally:
        result.update(page.evaluate(STOP))


def _same(left, right, tolerance=0.0002):
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isfinite(left) and math.isfinite(right) and abs(left-right) <= tolerance
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_same(left[key], right[key], tolerance) for key in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_same(a, b, tolerance) for a, b in zip(left, right))
    return left == right


def verify_captured_trials(context, output, case_name, row, captured, source, request):
    """Save all captured trials, then bind each budget to one ordinal-selected SVG.

    For the current supported star, one stacked attempt is rolled back. The
    continuation rolls back its equal-width attempt and then its minimum-width
    attempt. An unexpected count is an ambiguity, not permission to pick a SVG
    whose numbers happen to match. Every raw capture is retained for diagnosis.
    """
    root = output / 'width-budget-trials' / case_name
    root.mkdir(parents=True, exist_ok=False)
    capture_path = root / 'capture.json'
    capture_path.write_text(json.dumps(captured, ensure_ascii=False, indent=2) + '\n')
    assert captured['hookUnchanged'] and not captured['errors'], (
        case_name, 'capture hook or measurement failure', captured['hookUnchanged'], captured['errors'])
    calls = captured['calls']
    trials = row.get('native', {}).get('trials', [])
    assert len(calls) == len(trials), (case_name, 'renderer/trial count', len(calls), len(trials))
    assert [call['index'] for call in calls] == list(range(len(calls)))
    assert len({call['id'] for call in calls}) == len(calls)
    assert [snapshot['ordinal'] for snapshot in captured['snapshots']] == list(range(len(captured['snapshots'])))
    saved = []
    for snapshot in captured['snapshots']:
        assert 'error' not in snapshot and isinstance(snapshot.get('svg'), str) and isinstance(snapshot.get('restoredSvg'), str)
        assert type(snapshot['renderIndex']) is int and 0 <= snapshot['renderIndex'] < len(calls)
        assert snapshot['renderId'] == calls[snapshot['renderIndex']]['id']
        path = root / ('trial-%d-snapshot-%d.svg' % (snapshot['renderIndex'], snapshot['ordinal']))
        path.write_text(snapshot['svg'])
        with context.new_page() as page:
            page.goto(path.resolve().as_uri())
            page.evaluate('document.fonts.ready')
            measurement = page.evaluate('() => (' + MEASURE_TRIAL + ")(document.querySelector('svg'))")
        assert _same(snapshot['live'], measurement), (case_name, snapshot['ordinal'], 'saved trial measurements changed')
        restored_path = root / ('trial-%d-snapshot-%d-restored.svg' % (snapshot['renderIndex'], snapshot['ordinal']))
        restored_path.write_text(snapshot['restoredSvg'])
        with context.new_page() as page:
            page.goto(restored_path.resolve().as_uri())
            page.evaluate('document.fonts.ready')
            restored = page.evaluate('() => (' + MEASURE_INPUT + ")(document.querySelector('svg'))")
        assert _same(snapshot['restoredLive'], restored), (case_name, snapshot['ordinal'], 'saved original input measurements changed')
        saved.append({**{key: value for key, value in snapshot.items() if key not in ('svg', 'restoredSvg')},
                      'svgFile':path.relative_to(output).as_posix(),
                      'svgSHA256':sha256(path.read_bytes()).hexdigest(),
                      'reopened':measurement,
                      'restoredSvgFile':restored_path.relative_to(output).as_posix(),
                      'restoredSvgSHA256':sha256(restored_path.read_bytes()).hexdigest(),
                      'restoredReopened':restored})
    bindings = []
    scale = request.get('plannedScale', 1)
    pt = .75 * scale
    for index, trial in enumerate(trials):
        budget = trial.get('erWidthBudget')
        if budget is None:
            continue
        call = calls[index]
        assert call['completed'] and trial['rendered'] is True
        assert call['source'] == source == budget['source'], (case_name, 'rendered trial source differs')
        matching = [snapshot for snapshot in saved if snapshot['renderIndex'] == index]
        expected = 1 if budget['topology'] == 'three-table-branch' else 2
        assert len(matching) == expected, (case_name, index, 'ambiguous minimum-width rollback', len(matching), expected)
        snapshot = matching[-1]
        assert snapshot['renderId'] == call['id'] == snapshot['reopened']['rootId'] == snapshot['restoredReopened']['rootId']
        assert snapshot['reopened']['immutable'] == snapshot['restoredReopened']['immutable'], (case_name, 'refused minimum trial changed relationship ink or caption ownership')
        measured = {table['name']:table for table in snapshot['reopened']['tables']}
        original = {table['name']:table for table in snapshot['restoredReopened']['tables']}
        inputs = snapshot['restoredReopened']['inputs']
        word_measures = {table['name']:table for table in inputs['tables']}
        assert len(measured) == len(budget['tables']) and set(measured) == {table['name'] for table in budget['tables']}
        assert set(original) == set(measured) == set(word_measures)
        for table in budget['tables']:
            actual = measured[table['name']]
            assert _same(table['minimumWidthPt'], actual['outer']['width'] * pt), (case_name, table['name'], 'table minimum differs from actual refused SVG')
            assert table['records'] == actual['records'], (case_name, table['name'], 'records differ from actual refused SVG')
            fonts = [{**{key:value for key,value in font.items() if key != 'sizePx'}, 'sizePt':font['sizePx']*pt}
                     for font in actual['fonts']]
            sort = lambda rows: sorted(rows, key=lambda font:json.dumps(font,sort_keys=True))
            assert _same(sort(table['fonts']), sort(fonts)), (case_name, table['name'], 'font differs from actual refused SVG', table['fonts'], fonts)
            assert original[table['name']]['records'] == actual['records'], (case_name, table['name'], 'original records changed in trial')
            assert _same(sort(original[table['name']]['fonts']), sort(actual['fonts'])), (case_name, table['name'], 'original fonts changed in trial')
            assert _same(table['wholeWordMinimumPt'], word_measures[table['name']]['wholeWordWidth'] * pt), (case_name, table['name'], 'whole word minimum differs from actual input')
        # Infer ranks only from independently measured endpoint ownership.
        outgoing = {name:[] for name in measured}
        incoming = {name:[] for name in measured}
        for edge in inputs['relationships']:
            outgoing[edge['from']['name']].append(edge)
            incoming[edge['to']['name']].append(edge)
        hubs = [name for name in measured if len(outgoing[name]) == 2 and not incoming[name]]
        assert len(hubs) == 1, (case_name, 'unknown independent branch hub')
        hub = hubs[0]
        ranks = {hub:0, **{edge['to']['name']:1 for edge in outgoing[hub]}}
        continuing = [edge for edge in inputs['relationships'] if edge['from']['name'] != hub]
        if len(measured) == 4:
            assert len(continuing) == 1 and continuing[0]['from']['name'] in ranks and continuing[0]['to']['name'] not in ranks
            ranks[continuing[0]['to']['name']] = 2
        else:
            assert not continuing
        assert set(ranks) == set(measured)
        assert all(table['rank'] == ranks[table['name']] for table in budget['tables'])
        corridors = []
        for corridor_index in range(len(measured) - 2):
            edges = [edge for edge in inputs['relationships'] if ranks[edge['from']['name']] == corridor_index]
            assert edges
            ids = {edge['id'] for edge in edges}
            labels = [label for label in inputs['captions'] if label['id'] in ids]
            assert len(labels) == len(edges)
            policy = 88 if len(measured) == 3 else 64
            allowance = 48 * max(1, inputs['maxStrokeWidth']) if len(measured) == 3 else 12
            caption = max(label['box']['width'] + allowance for label in labels)
            marker = max(edge['minimumWidth'] for edge in edges)
            expected_corridor = dict(index=corridor_index, policyMinimumPt=policy*pt,
                captionMinimumPt=caption*pt, markerMinimumPt=marker*pt,
                minimumWidthPt=max(policy, caption, marker)*pt)
            assert _same(budget['corridors'][corridor_index], expected_corridor), (case_name, corridor_index, 'corridor differs from actual input', budget['corridors'][corridor_index], expected_corridor)
            corridors.append(expected_corridor)
        bindings.append(dict(trialIndex=index,strategy=trial['strategy'],renderId=call['id'],
                             snapshotOrdinal=snapshot['ordinal'],svgFile=snapshot['svgFile'],
                             svgSHA256=snapshot['svgSHA256'],restoredSvgFile=snapshot['restoredSvgFile'],
                             restoredSvgSHA256=snapshot['restoredSvgSHA256'],corridors=corridors))
    return dict(schemaVersion=1,scope='actual-refused-trial-before-rollback',
                captureFile=capture_path.relative_to(output).as_posix(),
                captureSHA256=sha256(capture_path.read_bytes()).hexdigest(),
                calls=calls,snapshots=saved,bindings=bindings,
                hookRestored=True,sourceSHA256=sha256(source.encode()).hexdigest())
