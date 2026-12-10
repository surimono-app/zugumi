"""A refused width trial may report measurements only after faithful rollback."""

from hashlib import sha256
import math
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

from browser_env import ROOT


NAMES = [
    'positive', 'scaled', 'below-floor-scale', 'requested-floor-above-body', 'missing-source',
    'source-record', 'source-cardinality', 'source-caption', 'source-direction',
    'unknown-route', 'unknown-transform', 'missing-marker', 'unmeasured-paint',
    'font-size-invalid', 'font-family-missing', 'body-bbox-nonfinite',
    'canvas-word-nonfinite', 'measurement-throw', 'first-content', 'first-paint', 'first-marker',
    'rollback-write-throw', 'rollback-corruption', 'observer-throw',
    'invalid-width', 'invalid-height', 'invalid-scale', 'invalid-floor',
    'infinite-floor', 'negative-floor',
]

SCRIPT = r'''({drawing, source, name, topology}) => {
 document.body.innerHTML = drawing;
 const svg = document.querySelector('svg');
 const wrapper = [...svg.children].find(g => g.localName === 'g' && /^scale\(/u.test(g.getAttribute('transform') || ''));
 if (wrapper) {
   const scale = Number(/scale\(([^)]+)\)/u.exec(wrapper.getAttribute('transform'))[1]);
   const box = svg.viewBox.baseVal;
   const values = [box.x / scale, box.y / scale, box.width / scale, box.height / scale];
   svg.setAttribute('viewBox', values.join(' '));
   svg.setAttribute('width', values[2] + 'px');
   svg.setAttribute('height', values[3] + 'px');
   wrapper.removeAttribute('transform');
 }
 svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(element => element.remove());
 const tableCount = topology === 'four-table-continuation' ? 4 : 3;
 const firstRecord = /\b(?:operatorIdentifier|accountIdentifier)\b/u;
 let sourceChanged = false;
 const changeSource = next => {sourceChanged = next !== source; source = next;};
 if (name === 'missing-source') changeSource('');
 if (name === 'source-record') changeSource(source.replace(firstRecord, 'differentSourceIdentifier'));
 if (name === 'source-cardinality') changeSource(source.replace('||--o{', '|o--o{'));
 if (name === 'source-caption') changeSource(source.replace(/: (?:executes|records)/u, ': changedCaption'));
 if (name === 'source-direction') changeSource(source.replace('direction LR', 'direction RL'));
 if (name === 'unknown-route') {
   const path = svg.querySelector('path.relationshipLine');
   path.setAttribute('d', path.getAttribute('d').replace(/^M/u, 'm'));
 }
 if (name === 'unknown-transform') svg.querySelector('g.node').setAttribute('transform', 'rotate(2)');
 if (name === 'missing-marker') {
   const path = svg.querySelector('path.relationshipLine');
   const id = /^url\(#([^)]*)\)$/u.exec(path.getAttribute('marker-start'))[1];
   svg.querySelector('[id="' + id + '"]').remove();
 }
 if (name === 'unmeasured-paint') svg.querySelector('g.node').style.filter = 'blur(1px)';
 const serialize = () => new XMLSerializer().serializeToString(svg);
 const attributes = () => [...svg.attributes].map(a => [a.name, a.value, a.namespaceURI]).sort();
 const before = serialize(), beforeAttrs = attributes();
 const bbox = SVGGraphicsElement.prototype.getBBox;
 const set = Element.prototype.setAttribute;
 const computed = globalThis.getComputedStyle;
 const measureText = CanvasRenderingContext2D.prototype.measureText;
 const inner = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
 let restores = 0, shapes = 0, trips = 0, exception = null;
 const terminalMeasurement = () => shapes >= (tableCount === 4 ? 8 : 3);
 const isBody = element => element.matches?.('g.label.attribute-type text, g.label.attribute-name text, g.label.attribute-keys text, g.label.attribute-type text tspan, g.label.attribute-name text tspan, g.label.attribute-keys text tspan');
 Object.defineProperty(Element.prototype, 'innerHTML', {...inner, set(value) {
   const result = inner.set.call(this, value);
   if (this === svg) {
     restores++;
     if (!trips && terminalMeasurement() && name === 'rollback-write-throw') {
       trips++;
       throw Error('Injected restored-content write failure');
     }
     if (!trips && terminalMeasurement() && name === 'rollback-corruption') {
       trips++;
       svg.querySelector('g.label.attribute-name text').textContent = 'Corrupted rollback';
     }
   }
   return result;
 }});
 Element.prototype.setAttribute = function(attribute, value) {
   const result = set.call(this, attribute, value);
   if (attribute === 'data-zg-er-row-layout') {
     shapes++;
     if (!trips && shapes === tableCount && name.startsWith('first-')) {
       trips++;
       if (name === 'first-content') svg.querySelector('g.label.attribute-name text').textContent = 'Corrupted record';
       if (name === 'first-paint') svg.querySelector('g.label.attribute-name text').style.fill = 'red';
       if (name === 'first-marker') set.call(svg.querySelector('marker'), 'refX', '100');
     }
   }
   return result;
 };
 SVGGraphicsElement.prototype.getBBox = function(...args) {
   if (name === 'body-bbox-nonfinite' && isBody(this)) {
     trips++; return {x: 0, y: 0, width: NaN, height: 10};
   }
   return bbox.apply(this, args);
 };
 CanvasRenderingContext2D.prototype.measureText = function(...args) {
   if (!trips && terminalMeasurement()) {
     if (name === 'measurement-throw') {trips++; throw Error('Injected budget word measurement failure');}
     if (name === 'canvas-word-nonfinite') {trips++; return {width: NaN};}
   }
   return measureText.apply(this, args);
 };
 globalThis.getComputedStyle = function(element, ...args) {
   const style = computed.call(this, element, ...args);
   if (!trips && terminalMeasurement() && isBody(element) &&
       ['font-size-invalid', 'font-family-missing'].includes(name)) {
     const property = name === 'font-size-invalid' ? 'fontSize' : 'fontFamily';
     const value = name === 'font-size-invalid' ? 'NaNpx' : '';
     return new Proxy(style, {get(target, key) {
       if (key === property && !trips) {trips++; return value;}
       const member = Reflect.get(target, key, target);
       return typeof member === 'function' ? member.bind(target) : member;
     }});
   }
   return style;
 };
 const budgets = [];
 let observerAfterRollback = true;
 const paper = {...Zugumi.paperPreset('A5'), widthPt: 300};
 let floor = 8;
 if (name === 'scaled') {paper.plannedScale = 1.25;}
 if (name === 'below-floor-scale') {paper.plannedScale = .75; floor = 7;}
 if (name === 'requested-floor-above-body') floor = 10;
 if (name === 'invalid-width') paper.widthPt = NaN;
 if (name === 'invalid-height') paper.heightPt = NaN;
 if (name === 'invalid-scale') paper.plannedScale = NaN;
 if (name === 'invalid-floor') floor = NaN;
 if (name === 'infinite-floor') floor = Infinity;
 if (name === 'negative-floor') floor = -1;
 const observer = {requestedMinFontSizePt: floor, record(budget) {
   observerAfterRollback &&= serialize() === before;
   budgets.push(JSON.parse(JSON.stringify(budget)));
   if (name === 'observer-throw') {trips++; throw Error('Injected diagnostic observer failure');}
 }};
 const call = () => topology === 'four-table-continuation'
   ? ZugumiErWidthBudgetProbe.continuation(svg, paper, source, observer)
   : ZugumiErWidthBudgetProbe.branch(svg, paper, source, 'long-hub', observer);
 let accepted = null;
 try {accepted = call();} catch (error) {exception = String(error);}
 finally {
   SVGGraphicsElement.prototype.getBBox = bbox;
   Element.prototype.setAttribute = set;
   globalThis.getComputedStyle = computed;
   CanvasRenderingContext2D.prototype.measureText = measureText;
   Object.defineProperty(Element.prototype, 'innerHTML', inner);
 }
 const after = serialize();
 const result = {accepted, budgets, observerAfterRollback, exception, sourceChanged,
   beforeSVG: before, afterSVG: after, unchanged: before === after,
   attributesRestored: JSON.stringify(beforeAttrs) === JSON.stringify(attributes()),
   restores, shapes, trips};
 if (name === 'positive') {
   const first = JSON.stringify(budgets);
   budgets.length = 0;
   result.secondAccepted = call();
   result.secondUnchanged = after === serialize();
   result.repeatedBudgetIdentical = first === JSON.stringify(budgets);
 }
 return result;
}'''


def validate_budget(budget, source, topology, *, scale=1, floor=8):
    """Recompute the width identity without calling the production serializer."""
    assert budget['version'] == 1 and budget['units'] == 'pt'
    assert budget['model'] == 'separate-horizontal-ranks'
    assert budget['scope'] == 'refused-stacked-record-trial'
    assert budget['topology'] == topology and budget['direction'] == 'LR'
    assert budget['source'] == source and budget['plannedScale'] == scale
    assert budget['requestedMinFontSizePt'] == floor
    assert budget['measuredMinBodyPt'] >= floor - .01
    expected_tables = 4 if topology == 'four-table-continuation' else 3
    assert len(budget['tables']) == expected_tables
    assert len(budget['ranks']) == expected_tables - 1
    assert len(budget['corridors']) == expected_tables - 2
    assert len({table['name'] for table in budget['tables']}) == expected_tables
    for table in budget['tables']:
        assert table['records'] and table['fonts']
        assert table['minimumWidthPt'] >= table['wholeWordMinimumPt'] > 0
        for font in table['fonts']:
            assert font['family'] and font['weight'] and font['style']
            assert font['role'] in ('heading', 'body')
            assert math.isfinite(font['sizePt']) and font['sizePt'] > 0
    for rank in budget['ranks']:
        members = [table for table in budget['tables'] if table['rank'] == rank['index']]
        assert set(rank['tableNames']) == {table['name'] for table in members}
        assert math.isclose(rank['minimumWidthPt'], max(table['minimumWidthPt'] for table in members), abs_tol=1e-6)
    for corridor in budget['corridors']:
        assert math.isclose(corridor['minimumWidthPt'], max(corridor[key] for key in
            ('policyMinimumPt', 'captionMinimumPt', 'markerMinimumPt')), abs_tol=1e-6)
    required = (sum(rank['minimumWidthPt'] for rank in budget['ranks'])
                + sum(corridor['minimumWidthPt'] for corridor in budget['corridors'])
                + budget['outerAllowancePt'])
    assert budget['availableWidthPt'] == 300
    assert required > 300
    assert math.isclose(budget['requiredWidthPt'], required, abs_tol=1e-6)
    assert math.isclose(budget['shortfallPt'], required - 300, abs_tol=1e-6)


def direct_controls(page, output, source, drawing, topology='three-table-branch'):
    output.mkdir(parents=True, exist_ok=True)
    probe = output / 'er-width-budget-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_width_budget.ts'),
                    '--target=browser', '--format=iife', '--outfile=' + str(probe)],
                   check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    raw = output / 'width-budget-control-input.svg'
    raw.write_text(drawing)
    results = {}
    for name in NAMES:
        row = page.evaluate(SCRIPT, dict(drawing=drawing, source=source, name=name, topology=topology))
        summary = {key: value for key, value in row.items() if not key.endswith('SVG')}
        if name != 'rollback-corruption':
            assert row['unchanged'] and row['attributesRestored'], (name, summary)
        else:
            assert not row['unchanged'] and row['trips'] == 1, (name, summary)
        if name != 'rollback-write-throw':
            assert row['accepted'] is False and row['exception'] is None, (name, summary)
        assert row['observerAfterRollback'], (name, summary)
        if name in ('positive', 'scaled', 'observer-throw'):
            assert len(row['budgets']) == 1, (name, summary)
            validate_budget(row['budgets'][0], source, topology,
                            scale=1.25 if name == 'scaled' else 1, floor=8)
        else:
            assert row['budgets'] == [], (name, summary)
        if name == 'positive':
            assert not row['secondAccepted'] and row['secondUnchanged'] and row['repeatedBudgetIdentical'], summary
        if name in ('missing-source', 'source-record', 'source-cardinality', 'source-caption', 'source-direction'):
            assert row['sourceChanged'], (name, summary)
        if name in NAMES[NAMES.index('font-size-invalid'):NAMES.index('invalid-width')]:
            expected_trips = row['trips'] >= 1 if name == 'body-bbox-nonfinite' else row['trips'] == 1
            assert expected_trips, (name, summary)
        for phase in ('before', 'after'):
            value = row.pop(phase + 'SVG')
            path = output / f'width-budget-control-{name}-{phase}.svg'
            path.write_text(value)
            row[phase + 'SVGFile'] = path.name
            row[phase + 'SVGSHA256'] = sha256(value.encode()).hexdigest()
        results[name] = row
    return results, dict(probeFile=probe.name, probeSHA256=sha256(probe.read_bytes()).hexdigest(),
        scriptSHA256=sha256(SCRIPT.encode()).hexdigest(), rawSVGFile=raw.name,
        rawSVGSHA256=sha256(drawing.encode()).hexdigest(), sourceSHA256=sha256(source.encode()).hexdigest(),
        parameters=dict(topology=topology, availableWidthPt=300, plannedScale=1, requestedMinFontSizePt=8))
