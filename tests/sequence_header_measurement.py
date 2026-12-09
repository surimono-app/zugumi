"""Bind condition glyphs and their paper patches to saved SVG coordinates."""

HEADER_GEOMETRY = r'''() => {
 const svg=document.querySelector('svg'),measurement=ZugumiSequenceKeywordTabProbe.ink(svg);
 if(!measurement)return null;
 const attrs=element=>Object.fromEntries([...element.attributes].filter(a=>a.namespaceURI!=='http://www.w3.org/2000/xmlns/').map(a=>[a.namespaceURI?`{${a.namespaceURI}}${a.localName}`:a.name,a.value]));
 const signature=element=>[element,...element.querySelectorAll('*')].map(e=>[e.localName,attrs(e),e.textContent,e.children.length]);
 const ancestors=element=>{const rows=[];for(let node=element.parentElement;node&&node!==svg;node=node.parentElement)rows.push([node.localName,attrs(node)]);return rows};
 const all=[...svg.querySelectorAll('*')];
 return {rootAttributes:attrs(svg),members:[...svg.querySelectorAll('text.loopText,text.sectionTitle,[data-zg-sequence-caption-background]')].map(element=>{
  const box=element.getBBox();
  return {index:all.indexOf(element),owner:element.closest('g[data-et="control-structure"]')?.getAttribute('data-id'),
   signature:signature(element),ancestors:ancestors(element),glyphBounds:[box.x,box.y,box.width,box.height],
   inkBounds:measurement.ink.get(element),paint:measurement.styles.get(element)};
 })};
}'''
