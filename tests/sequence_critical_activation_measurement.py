"""Capture complete native ink together with its saved source-owned members."""

CRITICAL_FRAME_GEOMETRY = r'''() => {
 const svg=document.querySelector('svg'),measurement=ZugumiCriticalActivationProbe.ink(svg);
 if(!measurement)return null;
 const attrs=element=>Object.fromEntries([...element.attributes].filter(a=>a.namespaceURI!=='http://www.w3.org/2000/xmlns/').map(a=>[a.namespaceURI?`{${a.namespaceURI}}${a.localName}`:a.name,a.value]));
 const signature=element=>[element,...element.querySelectorAll('*')].map(e=>[e.localName,attrs(e),e.textContent,e.children.length]);
 const ancestors=element=>{const rows=[];for(let node=element.parentElement;node&&node!==svg;node=node.parentElement)rows.push([node.localName,attrs(node)]);return rows};
 const all=[...svg.querySelectorAll('*')];
 return {rootAttributes:attrs(svg),members:[...measurement.ink].map(([element,inkBounds])=>{
  const box=element.getBBox(),matrix=measurement.matrix(element);
  return {index:all.indexOf(element),signature:signature(element),ancestors:ancestors(element),
   glyphBounds:[box.x,box.y,box.width,box.height],matrix:[matrix.a,matrix.b,matrix.c,matrix.d,matrix.e,matrix.f],
   inkBounds,paint:measurement.styles.get(element)};
 }),markers:measurement.markerOwners.map(marker=>({index:all.indexOf(marker.element),end:marker.end,inkBounds:marker.box}))};
}'''
