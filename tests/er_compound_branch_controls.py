"""Check the fallback's ordering, opt-in gate and exception boundary."""

from hashlib import sha256

FLOW_SCRIPT = r'''({drawing, source, name}) => {
 document.body.innerHTML = drawing;
 const svg = document.querySelector('svg');
 const root = [...svg.children].find(g => g.localName === 'g' && /^scale\(/u.test(g.getAttribute('transform') || ''));
 if (root) {
   const scale = Number(/scale\(([^)]+)\)/u.exec(root.getAttribute('transform'))[1]);
   const view = svg.viewBox.baseVal;
   const values = [view.x / scale, view.y / scale, view.width / scale, view.height / scale];
   svg.setAttribute('viewBox', values.join(' '));
   svg.setAttribute('width', values[2] + 'px');
   svg.setAttribute('height', values[3] + 'px');
   root.removeAttribute('transform');
 }
 svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(element => element.remove());
 svg.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', '#retained-flow-input');
 const serialize = () => new XMLSerializer().serializeToString(svg);
 const attributes = () => [...svg.attributes].map(a => [a.name, a.value, a.namespaceURI]).sort();
 const before = serialize(), beforeAttrs = attributes();
 const set = Element.prototype.setAttribute;
 const layouts = [];
 let trips = 0, accepted;
 Element.prototype.setAttribute = function(attribute, value) {
   const result = set.call(this, attribute, value);
   if (attribute === 'data-zg-er-row-layout' || attribute === 'data-zg-er-reflow') {
     const layout = attribute === 'data-zg-er-reflow' ? 'columns' : value;
     layouts.push(layout);
     if (name === 'column-exception' && layout === 'columns' && !trips) {
       trips++;
       throw Error('Injected column-layout exception');
     }
   }
   return result;
 };
 try {
   accepted = ZugumiErCompoundBranchFlowProbe(svg, Zugumi.paperPreset('A5'), source, name !== 'stacked-disabled');
 } finally {
   Element.prototype.setAttribute = set;
 }
 const after = serialize();
 const result = {accepted, beforeSVG: before, afterSVG: after, unchanged: before === after,
   attributesRestored: JSON.stringify(beforeAttrs) === JSON.stringify(attributes()),
   trips, layouts, stacked: svg.querySelectorAll('[data-zg-er-plain-branch]').length};
 if (name === 'positive') {
   result.secondAccepted = ZugumiErCompoundBranchFlowProbe(svg, Zugumi.paperPreset('A5'), source, true);
   result.secondUnchanged = after === serialize();
 }
 return result;
}'''


def flow_controls(page, output, source, drawing):
    result = {}
    for name in ('positive', 'stacked-disabled', 'column-exception'):
        row = page.evaluate(FLOW_SCRIPT, dict(drawing=drawing, source=source, name=name))
        summary = {key: value for key, value in row.items() if not key.endswith('SVG')}
        if name == 'positive':
            assert row['accepted'] and not row['unchanged'] and row['stacked'] == 3, (name, summary)
            assert row['layouts'] == ['stacked'] * 3 + ['columns'] * 3 + ['stacked'] * 6, (name, summary)
            assert not row['secondAccepted'] and row['secondUnchanged'], (name, summary)
        else:
            assert not row['accepted'] and row['unchanged'] and row['attributesRestored'], (name, summary)
            if name == 'column-exception':
                assert row['trips'] == 1 and row['layouts'] == ['stacked'] * 3 + ['columns'], (name, summary)
            else:
                assert row['trips'] == 0 and row['layouts'] == ['columns'] * 3, (name, summary)
        for phase in ('before', 'after'):
            value = row.pop(phase + 'SVG')
            path = output / f'compound-flow-{name}-{phase}.svg'
            path.write_text(value)
            row[phase + 'SVGFile'] = path.name
            row[phase + 'SVGSHA256'] = sha256(value.encode()).hexdigest()
        result[name] = row
    return result
