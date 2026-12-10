"""Direct plain-branch failures must preserve the supplied source and SVG."""

from hashlib import sha256
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlparse

from browser_env import ROOT

NAMES = [
    'positive', 'width-limit', 'height-limit', 'missing-source', 'source-record',
    'source-cardinality', 'unknown-route', 'unknown-transform', 'unknown-marker',
    'authored-comment', 'first-content', 'first-paint', 'first-marker',
    'allocated-content', 'allocated-paint', 'route-write-corruption',
    'node-write-corruption', 'caption-write-corruption', 'late-caption',
    'final-nonfinite', 'final-write-throw', 'final-write-content', 'final-write-root',
    'namespace-final-write', 'late-cell-position', 'nonfinite-cell',
    'narrow-cell-gutter', 'late-measurement',
]

SCRIPT = r'''({drawing, source, name, paperName = 'A4', probeName = 'ZugumiErPlainBranchProbe',
  cardinalityFrom = 'OPERATOR ||--o{ AUDIT_EVENT', cardinalityTo = 'OPERATOR |o--o{ AUDIT_EVENT'}) => {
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
 if (name === 'source-record') source = source.replace('operatorIdentifier', 'otherOperatorIdentifier');
 if (name === 'source-cardinality') source = source.replace(cardinalityFrom, cardinalityTo);
 if (name === 'authored-comment') source = source.replace('operatorIdentifier PK', 'operatorIdentifier PK \"an authored comment\"');
 if (name === 'unknown-route') {
   const path = svg.querySelector('path.relationshipLine');
   path.setAttribute('d', path.getAttribute('d').replace(/^M/u, 'm'));
 }
 if (name === 'unknown-transform') svg.querySelector('g.node').setAttribute('transform', 'rotate(2)');
 if (name === 'unknown-marker') {
   const path = svg.querySelector('path.relationshipLine');
   const id = /^url\(#([^)]*)\)$/u.exec(path.getAttribute('marker-start'))[1];
   svg.querySelector('[id="' + id + '"]').remove();
 }
 if (name === 'namespace-final-write') svg.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', '#preserved');
 const serialize = () => new XMLSerializer().serializeToString(svg);
 const attributes = () => [...svg.attributes].map(a => [a.name, a.value, a.namespaceURI]).sort();
 const before = serialize(), beforeAttrs = attributes();
 const bbox = SVGGraphicsElement.prototype.getBBox, set = Element.prototype.setAttribute;
 const inner = Object.getOwnPropertyDescriptor(Element.prototype, 'innerHTML');
 let restores = 0, shapes = 0, trips = 0;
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
   if (attribute === 'transform' && !trips && shapes === 6 &&
       ((name === 'node-write-corruption' && this.matches('g.node')) ||
        (name === 'caption-write-corruption' && this.matches('g.edgeLabel')))) {
     trips++;
     return set.call(this, attribute, value + (name === 'node-write-corruption' ? ' translate(-22,0)' : ' translate(3,0)'));
   }
   const result = set.call(this, attribute, value);
   if (attribute === 'data-zg-er-row-layout') {
     shapes++;
     if (!trips && ((name.startsWith('first-') && shapes === 3) ||
                    (name.startsWith('allocated-') && shapes === 6))) {
       trips++;
       if (name.endsWith('content')) svg.querySelector('g.label.attribute-name text').textContent = 'Corrupted';
       if (name.endsWith('paint')) svg.querySelector('g.label.attribute-name text tspan').style.fill = 'red';
       if (name.endsWith('marker')) set.call(svg.querySelector('marker'), 'refX', '100');
     }
   }
   return result;
 };
 SVGGraphicsElement.prototype.getBBox = function(...args) {
   if (name === 'late-measurement' && svg.querySelector('[data-zg-er-plain-branch]') && !trips && svg.contains(this)) {
     trips++;
     throw Error('Injected live final measurement failure');
   }
   if (name === 'late-cell-position' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-plain-branch]')) {
     trips++; set.call(svg.querySelector('g.label.name'), 'transform', 'translate(0,0)');
   }
   if (name === 'nonfinite-cell' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-plain-branch]')) {
     trips++; return {x: 0, y: 0, width: NaN, height: 10};
   }
   if (name === 'narrow-cell-gutter' && !trips && this.matches('g.label.attribute-name text') && svg.querySelector('[data-zg-er-plain-branch]')) {
     trips++; const box = bbox.apply(this, args);
     return {x: box.x - 1, y: box.y, width: box.width, height: box.height};
   }
   if (this === svg && svg.querySelector('[data-zg-er-plain-branch]') && !trips) {
     if (name === 'final-nonfinite') {trips++; return {x: 0, y: 0, width: NaN, height: 10};}
     if (name === 'late-caption') {trips++; svg.querySelector('g.edgeLabel text').textContent = 'Wrong relationship';}
   }
   return bbox.apply(this, args);
 };
 let accepted;
 try {
   const paper = {...Zugumi.paperPreset(paperName), ...(name === 'width-limit' ? {widthPt: 200} : {}),
                 ...(name === 'height-limit' ? {heightPt: 30} : {})};
   accepted = globalThis[probeName](svg, paper, source);
 } finally {
   SVGGraphicsElement.prototype.getBBox = bbox;
   Element.prototype.setAttribute = set;
   Object.defineProperty(Element.prototype, 'innerHTML', inner);
 }
 const after = serialize();
 const result = {accepted, beforeSVG: before, afterSVG: after, unchanged: before === after,
   attributesRestored: JSON.stringify(beforeAttrs) === JSON.stringify(attributes()),
   restores, shapes, trips};
 if (name === 'positive') {
   result.secondAccepted = globalThis[probeName](svg, Zugumi.paperPreset(paperName), source);
   result.secondUnchanged = after === serialize();
 }
 return result;
}'''


def direct_controls(page, output, source, drawing, *,
                    probe_entry='tests/browser_er_plain_branch.ts', probe_name='ZugumiErPlainBranchProbe',
                    paper='A4', cardinality_from='OPERATOR ||--o{ AUDIT_EVENT',
                    cardinality_to='OPERATOR |o--o{ AUDIT_EVENT'):
    probe = output / 'er-plain-branch-probe.js'
    subprocess.run(['bun', 'build', str(ROOT / probe_entry), '--target=browser',
                    '--format=iife', '--outfile=' + str(probe)], check=True, capture_output=True)
    local = Path(unquote(urlparse(page.url).path)).parent / probe.name
    local.write_bytes(probe.read_bytes())
    page.add_script_tag(url=local.as_uri())
    raw = output / 'plain-branch-control-input.svg'
    raw.write_text(drawing)
    results = {}
    for name in NAMES:
        row = page.evaluate(SCRIPT, dict(drawing=drawing, source=source, name=name,
                            paperName=paper, probeName=probe_name,
                            cardinalityFrom=cardinality_from, cardinalityTo=cardinality_to))
        summary = {key: value for key, value in row.items() if not key.endswith('SVG')}
        if name == 'positive':
            assert row['accepted'] and not row['unchanged'] and row['restores'] == 0, (name, summary)
            assert row['shapes'] == 6, (name, summary)
            assert not row['secondAccepted'] and row['secondUnchanged'], (name, summary)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'], (name, summary)
            if name in NAMES[NAMES.index('first-content'):]:
                assert row['trips'] == 1 and row['restores'] == 1, (name, summary)
                if name.startswith('first-'):
                    assert row['shapes'] == 3, (name, summary)
        for phase in ('before', 'after'):
            value = row.pop(phase + 'SVG')
            path = output / f'plain-branch-control-{name}-{phase}.svg'
            path.write_text(value)
            row[phase + 'SVGFile'] = path.name
            row[phase + 'SVGSHA256'] = sha256(value.encode()).hexdigest()
        results[name] = row
    return results, dict(probeFile=probe.name, probeSHA256=sha256(probe.read_bytes()).hexdigest(),
                         scriptSHA256=sha256(SCRIPT.encode()).hexdigest(),
                         rawSVGFile=raw.name, rawSVGSHA256=sha256(drawing.encode()).hexdigest(),
                         sourceSHA256=sha256(source.encode()).hexdigest(),
                         parameters=dict(paperName=paper, probeName=probe_name, probeEntry=probe_entry,
                                         cardinalityFrom=cardinality_from, cardinalityTo=cardinality_to))
