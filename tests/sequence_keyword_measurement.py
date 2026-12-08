"""Capture saved keyword glyphs with their exact SVG coordinates and scale.

Both sequence producers use this probe on a reopened drawing. The independent
Python reader checks its snapshots before trusting the physical inset values.
"""

KEYWORD_GEOMETRY = r'''() => {
 const svg=document.querySelector('svg');
 const attrs=element=>Object.fromEntries([...element.attributes].filter(a=>a.namespaceURI!=='http://www.w3.org/2000/xmlns/').map(a=>[a.namespaceURI?`{${a.namespaceURI}}${a.localName}`:a.name,a.value]));
 const signature=element=>[element,...element.querySelectorAll('*')].map(e=>[e.localName,attrs(e),e.textContent,e.children.length]);
 const ancestors=element=>{const rows=[];for(let node=element.parentElement;node&&node!==svg;node=node.parentElement)rows.push([node.localName,attrs(node)]);return rows};
 const stroke=element=>{const style=getComputedStyle(element);return style.stroke==='none'?0:parseFloat(style.strokeWidth)/2};
 return {rootAttributes:attrs(svg),frames:[...svg.querySelectorAll('g[data-et="control-structure"]')].map(frame=>{
  const own=e=>e.closest('g[data-et="control-structure"]')===frame;
  const polygon=[...frame.querySelectorAll('polygon.labelBox')].find(own),word=[...frame.querySelectorAll('text.labelText')].find(own);
  const box=word.getBBox(),matrix=word.getScreenCTM();
  return {id:frame.getAttribute('data-id'),polygon:signature(polygon),keyword:signature(word),glyphBounds:[box.x,box.y,box.width,box.height],
   keywordAncestors:ancestors(word),polygonAncestors:ancestors(polygon),
   nativeToPt:Math.hypot(matrix.a,matrix.b)*.75,fontSizePx:parseFloat(getComputedStyle(word).fontSize),
   textHalfStrokePx:Math.max(...[word,...word.querySelectorAll('*')].map(stroke)),tabHalfStrokePx:stroke(polygon)};
 })};
}'''
