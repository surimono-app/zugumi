source=>{
 const svg=document.querySelector('svg'),measured=SequenceExperimentAudit(svg),counts=new Map(),keys=new Map();
 for(const element of measured.ink.keys()){
  const base=[element.localName,element.getAttribute('class'),element.getAttribute('data-id'),element.getAttribute('data-zg-sequence-header-extension'),element.closest('g[data-id]')?.getAttribute('data-id')].join('|');
  const n=counts.get(base)??0;counts.set(base,n+1);keys.set(element,base+'|'+n);
 }
 const pairs=[],overlap=(a,b)=>a.left<b.right-.01&&a.right>b.left+.01&&a.top<b.bottom-.01&&a.bottom>b.top+.01;
 for(const [element,box] of measured.ink){
  if(element.localName!=='text'&&!element.hasAttribute('data-zg-sequence-caption-background'))continue;
  for(const [other,bounds]of measured.ink)if(element!==other&&overlap(box,bounds))pairs.push(keys.get(element)+'::'+keys.get(other));
  measured.markerInk.forEach((marker,i)=>{if(overlap(box,marker))pairs.push(keys.get(element)+'::marker'+i)});
 }
 const view=svg.getBoundingClientRect();
 return {widthPt:view.width*.75,heightPt:view.height*.75,sourceAudit:ZugumiSequenceSelfLabelProbe.audit(svg,source),inkPairs:pairs.sort(),ink:[...measured.ink].map(([e,b])=>({key:keys.get(e),...b})),
 textIdentity:[...svg.querySelectorAll('text')].map(t=>{const cs=getComputedStyle(t);return {text:t.textContent,lines:[...t.querySelectorAll('tspan')].map(e=>e.textContent),appearance:[cs.fontFamily,cs.fontWeight,cs.fontStyle,cs.textDecorationLine,cs.fill,cs.stroke,cs.fontSize],class:t.getAttribute('class')}}),
 idsUnique:new Set([...svg.querySelectorAll('[id]')].map(e=>e.id)).size===svg.querySelectorAll('[id]').length,
 headers:[...svg.querySelectorAll('g[data-et=participant]')].map(g=>{const r=g.querySelector('rect');return {id:g.getAttribute('data-id'),y:+r.getAttribute('y'),height:+r.getAttribute('height')}}),
 extension:[...svg.querySelectorAll('[data-zg-sequence-header-extension]')].map(e=>({owner:e.getAttribute('data-zg-sequence-header-extension'),x1:+e.getAttribute('x1'),x2:+e.getAttribute('x2'),y1:+e.getAttribute('y1'),y2:+e.getAttribute('y2')}))};
}
