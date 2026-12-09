"""Direct failures must reach live nodes in the bounded second allocation."""

from hashlib import sha256
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

from browser_env import ROOT

NAMES = [
    'positive', 'width-limit', 'height-limit', 'missing-source', 'source-record',
    'source-cardinality', 'unknown-route', 'unknown-transform', 'unknown-marker',
    'first-content', 'first-paint', 'first-marker', 'retry-measurement',
    'retry-content', 'retry-paint', 'route-write-corruption', 'late-caption',
    'final-nonfinite', 'final-write-throw', 'final-write-content',
    'final-write-root', 'namespace-final-write', 'retry-final-content', 'late-cell-position', 'nonfinite-cell',
    'narrow-cell-gutter',
]

SCRIPT = r'''({drawing, source, name}) => {
 document.body.innerHTML = drawing;
 const svg = document.querySelector('svg');
 const root = [...svg.children].find(g => g.localName === 'g' && /^scale\(/u.test(g.getAttribute('transform') || ''));
 if (root) {
   const scale = Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]);
   const box = svg.viewBox.baseVal;
   const values = [box.x / scale, box.y / scale, box.width / scale, box.height / scale];
   svg.setAttribute('viewBox', values.join(' '));
   svg.setAttribute('width', values[2] + 'px');
   svg.setAttribute('height', values[3] + 'px');
   root.removeAttribute('transform');
 }
 svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(element => element.remove());
 if (name === 'missing-source') source = '';
 if (name === 'source-record') source = source.replace('ledgerIdentifier', 'otherLedgerIdentifier');
 if (name === 'source-cardinality') source = source.replace('ACCOUNT ||--o{ LEDGER', 'ACCOUNT |o--o{ LEDGER');
 if (name === 'unknown-route') {
   const path = svg.querySelector('path.relationshipLine');
   path.setAttribute('d', path.getAttribute('d').replace(/^M/u, 'm'));
 }
 if (name === 'unknown-transform') svg.querySelector('g.node').setAttribute('transform', 'rotate(2)');
 if (name === 'unknown-marker') svg.querySelector('marker').remove();
 if (name === 'namespace-final-write') svg.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', '#preserved');
 const serialize = () => new XMLSerializer().serializeToString(svg);
 const attributes = () => [...svg.attributes].map(a => [a.name, a.value, a.namespaceURI]).sort();
 const before = serialize(), beforeAttrs = attributes();
 const bbox = SVGGraphicsElement.prototype.getBBox, set = Element.prototype.setAttribute;
 const inner = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
 let restores = 0, firstShapes = 0, secondShapes = 0, trips = 0;
 Object.defineProperty(Element.prototype, 'innerHTML', {...inner, set(value) {
   if (this === svg) restores++;
   return inner.set.call(this, value);
 }});
 Element.prototype.setAttribute = function(attribute, value) {
   if (this === svg && attribute === 'viewBox' && !trips &&
       ['final-write-throw', 'final-write-content', 'final-write-root', 'namespace-final-write'].includes(name)) {
     trips++;
     const result = set.call(this, attribute, value);
     if (name === 'final-write-content') svg.querySelector('g.label.attribute-name text').textContent = 'Corrupted';
     else if (name === 'final-write-root') set.call(svg, 'width', '1px');
     else throw Error('Injected final write after mutation');
     return result;
   }
   if (attribute === 'd' && this.matches('path.relationshipLine') && name === 'route-write-corruption' && !trips) {
     trips++;
     return set.call(this, attribute, value + ' L1,1');
   }
   const result = set.call(this, attribute, value);
   if (attribute === 'data-zg-er-row-layout') {
     if (!restores) firstShapes++;
     else secondShapes++;
     if (!trips && ((name.startsWith('first-') && firstShapes === 4) ||
                    (['retry-content', 'retry-paint'].includes(name) && restores === 1 && secondShapes === 4) ||
                    (name === 'retry-final-content' && restores === 1 && secondShapes === 8))) {
       trips++;
       if (name.endsWith('content')) svg.querySelector('g.label.attribute-name text').textContent = 'Corrupted';
       if (name.endsWith('paint')) svg.querySelector('g.label.attribute-name text tspan').style.fill = 'red';
       if (name.endsWith('marker')) set.call(svg.querySelector('marker'), 'refX', '100');
     }
   }
   return result;
 };
 SVGGraphicsElement.prototype.getBBox = function(...args) {
   if (name === 'retry-measurement' && restores === 1 && !trips && svg.contains(this)) {
     trips++;
     throw Error('Injected live second-trial measurement failure');
   }
   if (name === 'late-cell-position' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-rank-width]')) {
     trips++; set.call(svg.querySelector('g.label.name'), 'transform', 'translate(0,0)');
   }
   if (name === 'nonfinite-cell' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-rank-width]')) {
     trips++; return {x: 0, y: 0, width: NaN, height: 10};
   }
   if (name === 'narrow-cell-gutter' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-rank-width]')) {
     trips++; const box = bbox.apply(this, args);
     return {x: box.x - 1, y: box.y, width: box.width, height: box.height};
   }
   if (this === svg && svg.querySelector('[data-zg-er-rank-width]') && !trips) {
     if (name === 'final-nonfinite') {trips++; return {x: 0, y: 0, width: NaN, height: 10};}
     if (name === 'late-caption') {trips++; svg.querySelector('g.edgeLabel text').textContent = 'Wrong relationship';}
   }
   return bbox.apply(this, args);
 };
 let accepted;
 try {
   const paper = {...Zugumi.paperPreset('A4'), ...(name === 'width-limit' ? {widthPt: 200} : {}),
                 ...(name === 'height-limit' ? {heightPt: 30} : {})};
   accepted = ZugumiErRankWidthProbe(svg, paper, source);
 } finally {
   SVGGraphicsElement.prototype.getBBox = bbox;
   Element.prototype.setAttribute = set;
   Object.defineProperty(Element.prototype, 'innerHTML', inner);
 }
 const after = serialize();
 const result = {accepted, beforeSVG: before, afterSVG: after, unchanged: before === after,
   attributesRestored: JSON.stringify(beforeAttrs) === JSON.stringify(attributes()),
   restores, firstShapes, secondShapes, trips};
 if (name === 'positive') {
   result.secondAccepted = ZugumiErRankWidthProbe(svg, Zugumi.paperPreset('A4'), source);
   result.secondUnchanged = after === serialize();
 }
 return result;
}'''


def direct_controls(page, output, source, drawing):
    probe = output / 'er-rank-width-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / 'tests/browser_er_rank_width.ts'), '--target=browser',
                    '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    raw = output / 'rank-control-input.svg'
    raw.write_text(drawing)
    results = {}
    for name in NAMES:
        row = page.evaluate(SCRIPT, dict(drawing=drawing, source=source, name=name))
        if name == 'positive':
            assert row['accepted'] and not row['unchanged'] and row['restores'] == 1, (name, row)
            assert row['firstShapes'] == 4 and row['secondShapes'] == 8, (name, row)
            assert not row['secondAccepted'] and row['secondUnchanged'], (name, row)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'], (name, row)
            if name.startswith('first-'):
                assert row['trips'] == 1 and row['restores'] == 1 and not row['secondShapes'], (name, row)
            elif name in NAMES[NAMES.index('retry-measurement'):]:
                assert row['trips'] == 1 and row['restores'] == 2, (name, row)
        for phase in ('before', 'after'):
            value = row.pop(phase + 'SVG')
            path = output / f'rank-control-{name}-{phase}.svg'
            path.write_text(value)
            row[phase + 'SVGFile'] = path.name
            row[phase + 'SVGSHA256'] = sha256(value.encode()).hexdigest()
        results[name] = row
    return results, dict(probeFile=probe.name, probeSHA256=sha256(probe.read_bytes()).hexdigest(),
                         scriptSHA256=sha256(SCRIPT.encode()).hexdigest(),
                         rawSVGFile=raw.name, rawSVGSHA256=sha256(drawing.encode()).hexdigest(),
                         sourceSHA256=sha256(source.encode()).hexdigest())
