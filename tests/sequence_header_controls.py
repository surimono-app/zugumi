"""Exercise the live, owner-bound joint tab/condition transaction."""

JOINT_CONTROLS = (
    "available", "idempotent", "source-message", "source-condition", "source-alias",
    "frame-identity", "header-transform", "header-child", "unknown-tab-shape", "occupied-header-band",
    "measurement-failure", "late-measurement-failure", "late-write-failure", "late-noop-write",
    "late-condition-text", "late-condition-paint", "late-condition-owner", "late-unrelated-caption",
    "late-paper-patch", "late-paper-patch-removal", "late-frame-line", "late-message-time",
    "late-marker-paint", "late-tab-shape", "late-root-namespace",
)

INITIAL_CONTACT_CONTROLS = ("initial-other-keyword", "initial-other-caption", "initial-message-contact", "initial-frame-contact", "initial-side-clearance", "initial-header-space", "initial-foreign-paint", "initial-wrong-owner")

JOINT_DIRECT = r'''({markup,source,kind,owner})=>{
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiSequenceKeywordTabProbe;
 const frame=[...svg.querySelectorAll('g[data-et="control-structure"]')].find(f=>f.getAttribute('data-id')===owner);
 const own=e=>e.closest('g[data-et="control-structure"]')===frame;
 const headers=[...frame.querySelectorAll('text.loopText')].filter(own);
 const header=headers[0],tab=[...frame.querySelectorAll('polygon.labelBox')].find(own);
 let firstApplied;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source);
 if(kind==='source-message')source=source.replace(/: (verify|reserve)/,': differentMessage');
 if(kind==='source-condition')source=source.replace(owner==='i6'?/opt [^\r\n]+/:/critical [^\r\n]+/,owner==='i6'?'opt changed condition':'critical changed condition');
 if(kind==='source-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='frame-identity')frame.setAttribute('data-id','i999');
 if(kind==='header-transform')header.setAttribute('transform','translate(0 1)');
 if(kind==='header-child'){
  const text=header.textContent,span=document.createElementNS(svg.namespaceURI,'tspan');span.textContent=text;header.replaceChildren(span);
 }
 if(kind==='unknown-tab-shape')tab.setAttribute('points','0 0 50 0 25 20');
 if(kind==='occupied-header-band'){
  const boxes=headers.map(t=>t.getBBox()),block=document.createElementNS(svg.namespaceURI,'rect');
  block.setAttribute('x',String(Math.min(...boxes.map(b=>b.x))));
  block.setAttribute('y',String(Math.max(...boxes.map(b=>b.y+b.height))+3));
  block.setAttribute('width',String(Math.max(...boxes.map(b=>b.width))));block.setAttribute('height','80');
  block.setAttribute('fill','black');svg.append(block);
 }
 const box=header.getBBox(),patches=headers.map(t=>t.previousElementSibling).filter(e=>e?.hasAttribute('data-zg-sequence-caption-background'));
 const move=(element,dx,dy)=>{element.setAttribute('x',String(Number(element.getAttribute('x'))+dx));element.setAttribute('y',String(Number(element.getAttribute('y'))+dy))};
 if(kind==='initial-other-keyword'){
  const other=[...svg.querySelectorAll('text.labelText')].find(t=>!own(t)),b=other.getBBox();move(other,box.x-b.x,box.y-b.y);
 }
 if(kind==='initial-other-caption'){
  const other=[...svg.querySelectorAll('text.loopText')].find(t=>!own(t)),b=other.getBBox(),dx=box.x-b.x,dy=box.y-b.y;
  const patch=other.previousElementSibling;if(patch?.hasAttribute('data-zg-sequence-caption-background'))move(patch,dx,dy);move(other,dx,dy);
 }
 if(kind==='initial-message-contact'||kind==='initial-header-space'){
  const event=svg.querySelector('[data-et="message"][data-id="i4"]');
  const y=kind==='initial-message-contact'?box.y+2:Math.max(...headers.map(t=>{const b=t.getBBox();return b.y+b.height}))+10;
  event.setAttribute('y1',String(y));event.setAttribute('y2',String(y));
 }
 if(kind==='initial-frame-contact'){
  const rule=[...frame.querySelectorAll('line.loopLine')].find(e=>e.getAttribute('x1')===e.getAttribute('x2'));
  rule.setAttribute('x1',String(box.x+3));rule.setAttribute('x2',String(box.x+3));
 }
 if(kind==='initial-side-clearance')for(const e of [...headers,...patches])move(e,-.5,0);
 if(kind==='initial-foreign-paint'){
  const rect=document.createElementNS(svg.namespaceURI,'rect');for(const [k,v]of Object.entries({x:box.x,y:box.y,width:box.width,height:box.height,fill:'black'}))rect.setAttribute(k,String(v));svg.append(rect);
 }
 if(kind==='initial-wrong-owner'){
  const other=[...svg.querySelectorAll('g[data-et="control-structure"]')].find(e=>e!==frame);other.append(frame.querySelector('text.labelText'));
 }
 if(kind==='late-root-namespace')svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#kept');
 const inputOwnedKeywordContact=probe.prepareHeaders(svg,source)?.hasOnlyOwnedKeywordContacts()??null,inputKeywordGeometry=kind==='available'?captureKeywordGeometry():undefined;
 const inputSvg=svg.outerHTML,inputHeaders=captureHeaderGeometry(),inputTabs=probe.measure(svg,source),inputFrameContacts=probe.frameContacts(svg,source),bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,tabWrites=0,headerWrites=0,applied;
 SVGGraphicsElement.prototype.getBBox=function(...args){
  if(kind==='measurement-failure'||kind==='late-measurement-failure'&&headerWrites>0){trips++;throw Error('controlled joint-header measurement failure')}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  const live=this.isConnected&&this.closest('svg')===svg;
  if(live&&this.matches('polygon.labelBox')&&args[0]==='points')tabWrites++;
  const moving=live&&headers.includes(this)&&args[0]==='y';
  if(moving){
   headerWrites++;
   if(kind==='late-write-failure'){trips++;throw Error('controlled joint-header write failure')}
   if(kind==='late-noop-write'){trips++;return;}
  }
  const result=set.apply(this,args);
  if(moving&&trips===0){
   if(kind==='late-condition-text'){this.textContent='[changed]';trips++;}
   if(kind==='late-condition-paint'){set.call(this,'fill','red');trips++;}
   if(kind==='late-condition-owner'){set.call(frame,'data-id','i999');trips++;}
   if(kind==='late-unrelated-caption'){
    const row=[...svg.querySelectorAll('text.loopText,text.sectionTitle')].find(t=>!headers.includes(t));
    set.call(row,'y',String(Number(row.getAttribute('y'))+1));trips++;
   }
   if(kind==='late-paper-patch'||kind==='late-paper-patch-removal'){
    const patch=svg.querySelector('[data-zg-sequence-caption-background]');
    if(kind==='late-paper-patch')set.call(patch,'width',String(Number(patch.getAttribute('width'))+1));else patch.remove();trips++;
   }
   if(kind==='late-frame-line'){set.call(frame.querySelector('line.loopLine'),'y1','0');trips++;}
   if(kind==='late-message-time'){
    const event=[...svg.querySelectorAll('[data-et="message"]')].at(-1);
    set.call(event,'y1',String(Number(event.getAttribute('y1'))+1));set.call(event,'y2',String(Number(event.getAttribute('y2'))+1));trips++;
   }
   if(kind==='late-marker-paint'){set.call(svg.querySelector('marker path'),'fill','red');trips++;}
   if(kind==='late-tab-shape'){set.call(tab,'points','0 0 50 0 25 20');trips++;}
   if(kind==='late-root-namespace'){
    svg.setAttributeNS('http://www.w3.org/1999/xlink','xlink:href','#changed');set.call(svg,'data-unexpected','changed');trips++;
   }
  }
  return result;
 };
 let thrown;
 try{applied=probe.repair(svg,source)}catch(error){thrown=String(error)}
 finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 return {kind,source,firstApplied,applied,thrown,inputOwnedKeywordContact,inputKeywordGeometry,unchanged:svg.outerHTML===inputSvg,trips,tabWrites,headerWrites,inputSvg,svg:svg.outerHTML,
  tabs:probe.measure(svg,source),captionsClear:probe.captions(svg),inputHeaders,inputTabs,inputFrameContacts,
  frameContacts:probe.frameContacts(svg,source),headerGeometry:captureHeaderGeometry(),
  keywordGeometry:kind==='available'?captureKeywordGeometry():undefined};
}'''
