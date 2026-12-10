"""Exercise the critical-frame transaction without replacing public evidence."""

DIRECT = r'''({svg:markup,source,kind,paper,lastBoxCall,compact=false}) => {
 document.body.innerHTML=markup;
 const svg=document.querySelector('svg'),probe=ZugumiCriticalActivationProbe;
 const frame=svg.querySelector('g[data-et="control-structure"]'),word=frame.querySelector('text.labelText'),tab=frame.querySelector('polygon.labelBox');
 const activation=svg.querySelector('rect[class^="activation"]'),message=svg.querySelector('[data-et="message"]'),caption=frame.querySelector('text.loopText');
 let firstApplied=false;
 if(kind==='idempotent')firstApplied=probe.repair(svg,source,paper,compact?'compact-bevel':'ordinary');
 if(kind==='source-message')source=source.replace(': reserve',': changed');
 if(kind==='source-condition')source=source.replace('ReservationService','DifferentService');
 if(kind==='source-alias')source=source.replace('受付窓口','別の窓口');
 if(kind==='source-kind')source=source.replace('critical ','alt ');
 if(kind==='activation-owner')activation.setAttribute('x',String(Number(activation.getAttribute('x'))+20));
 if(kind==='frame-id')frame.setAttribute('data-id','i999');
 if(kind==='nested-frame'){const copy=frame.cloneNode(true);copy.setAttribute('data-id','i999');frame.append(copy);}
 if(kind==='unknown-marker')message.setAttribute('marker-end','url(#unknown)');
 if(kind==='tab-shape')tab.setAttribute('points','115 106 180 106 150 130');
 if(kind==='insufficient-bevel'){
  const points=[...tab.points].map(p=>({x:p.x,y:p.y}));
  points[1].x=points[2].x=points[3].x+1;
  tab.setAttribute('points',points.map(p=>`${p.x} ${p.y}`).join(' '));
 }
 if(kind==='root-transform')svg.setAttribute('transform','translate(1 0)');
 if(kind==='line-transform')frame.querySelector('line.loopLine').setAttribute('transform','translate(1 0)');
 if(kind==='unknown-shape')svg.append(document.createElementNS(svg.namespaceURI,'foreignObject'));
 if(kind==='insufficient-left-gap'){
  const line=[...svg.querySelectorAll('line.actor-line')].find(e=>(e.getAttribute('data-id')??e.getAttribute('name'))==='P0');
  for(const key of ['x1','x2'])line.setAttribute(key,String(Number(line.getAttribute(key))+15));
 }
 if(kind==='occupied-gap'){
  const box=tab.getBBox(),obstacle=document.createElementNS(svg.namespaceURI,'rect');
  for(const [name,value] of Object.entries({x:compact?24:60,y:box.y+(compact?10:-2),width:20,height:5,fill:'#000'}))obstacle.setAttribute(name,String(value));
  svg.append(obstacle);
 }
 if(kind==='paper-width')paper={...paper,widthPt:200};
 if(kind==='paper-height')paper={...paper,heightPt:200};
 if(kind==='planned-scale')paper={...paper,plannedScale:.75};
 if(kind==='small-keyword')word.setAttribute('font-size',compact?'16px':'12px');
 if(kind==='namespace-write-failure'){
  svg.setAttributeNS('http://www.w3.org/2000/xmlns/','xmlns:trial','urn:zugumi-critical-control');
  svg.setAttributeNS('urn:zugumi-critical-control','trial:state','retain');
 }
 const inputGeometry=captureCriticalFrameGeometry(),inputKeywordGeometry=captureKeywordGeometry();
 const original=svg.outerHTML,bbox=SVGGraphicsElement.prototype.getBBox,set=Element.prototype.setAttribute;
 let trips=0,writes=0,lateBoxCalls=0,thrown=null;
 const lateChange=()=>{
  if(kind==='late-condition-time')set.call(caption,'y',String(Number(caption.getAttribute('y'))+1));
  if(kind==='late-event-time')set.call(message,'y1',String(Number(message.getAttribute('y1'))+1));
  if(kind==='late-activation-height')set.call(activation,'height',String(Number(activation.getAttribute('height'))+1));
  if(kind==='late-frame-paint')set.call(frame.querySelector('line.loopLine'),'stroke-dasharray','9,1');
  if(kind==='late-marker-paint')set.call(svg.querySelector('marker path'),'fill','#e00');
  if(kind==='late-source-owner')set.call(message,'data-from','P5');
  if(kind==='late-root-namespace')svg.setAttributeNS('urn:zugumi-critical-control','trial:changed','bad');
  if(kind==='late-bevel-collapse'){
   const points=[...tab.points].map(p=>({x:p.x,y:p.y}));
   points[1].x=points[2].x=points[3].x+0.1;
   set.call(tab,'points',points.map(p=>`${p.x} ${p.y}`).join(' '));
  }
  if(kind==='late-keyword-x')set.call(word,'x',String(Number(word.getAttribute('x'))+1));
 };
 const mutationKinds=['late-condition-time','late-event-time','late-activation-height','late-frame-paint','late-marker-paint','late-source-owner','late-root-namespace'];
 SVGGraphicsElement.prototype.getBBox=function(...args){
  const live=this===svg||svg.contains(this);
  if(live&&writes>0)lateBoxCalls++;
  if(live&&kind==='measurement-failure'&&trips===0){trips++;throw Error('controlled initial critical measurement');}
  if(live&&kind==='early-measurement-mutation'&&trips===0){trips++;set.call(svg,'data-controlled-early','bad');}
  if(live&&kind==='late-measurement-failure'&&writes>0&&trips===0){trips++;throw Error('controlled late critical measurement');}
  if(live&&kind==='late-final-audit'&&writes>0&&lateBoxCalls===lastBoxCall&&trips===0){trips++;set.call(svg,'data-controlled-final','bad');}
  return bbox.apply(this,args);
 };
 Element.prototype.setAttribute=function(...args){
  const live=this===svg||svg.contains(this);
  if(live)writes++;
  if(live&&writes===3&&['late-write-failure','namespace-write-failure'].includes(kind)){trips++;throw Error('controlled critical write');}
  if(live&&writes===3&&kind==='late-noop-write'){trips++;return;}
  const result=set.apply(this,args);
  if(live&&writes===3&&mutationKinds.includes(kind)){trips++;lateChange();}
  if(live&&this===word&&args[0]===(compact?'y':'x')&&['late-bevel-collapse','late-keyword-x'].includes(kind)){trips++;lateChange();}
  return result;
 };
 let applied;
 try{applied=probe.repair(svg,source,paper,compact?'compact-bevel':'ordinary')}catch(error){thrown=String(error)}
 finally{SVGGraphicsElement.prototype.getBBox=bbox;Element.prototype.setAttribute=set;}
 return {kind,source,paper,compact,firstApplied,applied,unchanged:svg.outerHTML===original,trips,writes,lateBoxCalls,lastBoxCall,thrown,
  inputSVG:original,svg:svg.outerHTML,tabs:probe.tabs(svg,source),inputGeometry,inputKeywordGeometry,
  criticalFrameGeometry:captureCriticalFrameGeometry(),keywordGeometry:captureKeywordGeometry()};
}'''
