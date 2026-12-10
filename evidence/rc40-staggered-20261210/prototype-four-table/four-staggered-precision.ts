import { inspectErRecordGraph } from "/tmp/zugumi-er-20261210/src/engines/er-record-graph";
import { reshapeErRecords, erTableRuleWidth } from "/tmp/zugumi-er-20261210/src/engines/er-reflow";
import { nativeRelativeMatrix, nativeRootBox } from "/tmp/zugumi-er-20261210/src/engines/class-reflow";
import { erMonotoneHorizontalEnds } from "/tmp/zugumi-er-20261210/src/native-er-clearance";
import { erFourTableBranch } from "/tmp/zugumi-er-20261210/src/native-er-four-table";
import { erRelationshipMarkerBounds } from "/tmp/zugumi-er-20261210/src/native-er-visibility";
import { erCommentBranchIdentity } from "/tmp/zugumi-er-20261210/src/engines/er-comment-branch-identity";

// Experimental four-table policy only. This file is outside the production
// repository. It changes rank overlap and uses disjoint vertical bands.
function planFourBands({ tables, branch, markerWidths, captions, outerPad, routingPad, extraGap, endCenterGap }) {
  const hub = tables[branch.hub], through = tables[branch.through], end = tables[branch.end];
  const [upper, lower] = branch.branches;
  const continuationAbove = branch.through === upper;
  const gap = Math.max(48, ...captions.map(c => c.box.height * 2 + 16)) + extraGap;
  const right = outerPad + hub.width;
  const firstOutside = right + Math.max(...markerWidths.filter(m => m.route.ids[0] === branch.hub)
    .map(m => m.route.offsets[0].gap + m.forward)) + routingPad;
  const continuation = markerWidths.find(m => m.route.ids[0] === branch.through && m.route.ids[1] === branch.end);
  if (!continuation) throw Error("Missing source-owned continuation");
  const throughRight = firstOutside;
  const secondOutside = throughRight + continuation.route.offsets[0].gap + continuation.forward + routingPad;
  const middleCenters = branch.branches.map(id => firstOutside - tables[id].width / 2);
  const endRight = Math.max(secondOutside, Math.max(...middleCenters) + endCenterGap + end.width / 2);
  const order = continuationAbove ? [branch.end, upper, branch.hub, lower] : [upper, branch.hub, lower, branch.end];
  const positions = tables.map(() => ({ x: 0, y: 0 }));
  let top = outerPad;
  for (const id of order) {
    const r = id === branch.hub ? right : id === branch.end ? endRight : firstOutside;
    positions[id] = { x: r - tables[id].width / 2, y: top + tables[id].height / 2 };
    top += tables[id].height + gap;
  }
  const boxes = tables.map((table, id) => ({ left: positions[id].x-table.width/2, right: positions[id].x+table.width/2,
    top: positions[id].y-table.height/2, bottom: positions[id].y+table.height/2 }));
  const routes = markerWidths.map(marker => {
    const { route } = marker, [from, to] = route.ids;
    const direction = Math.sign(positions[to].y - positions[from].y);
    const start = { x: boxes[from].right + route.offsets[0].gap,
      y: positions[from].y + route.offsets[0].y * tables[from].height };
    const target = { x: boxes[to].left - route.offsets[1].gap,
      y: positions[to].y + route.offsets[1].y * tables[to].height };
    const outside = from === branch.hub ? firstOutside : secondOutside;
    const inside = target.x - marker.backward - routingPad;
    const band = direction < 0 ? (boxes[from].top + boxes[to].bottom) / 2 : (boxes[from].bottom + boxes[to].top) / 2;
    const caption = captions.find(c => c.edge === route);
    if (!caption) throw Error("Missing source-owned caption");
    const captionY = band + direction * (caption.box.height/2 + 4);
    return { marker, direction, points: [start, {x:outside,y:start.y}, {x:outside,y:band},
      {x:inside,y:band}, {x:inside,y:target.y}, target], caption,
      captionAt: {x:(outside+inside)/2,y:captionY}, band, outside, inside };
  });
  return { positions, boxes, routes, order, gap, firstOutside, secondOutside, endRight, continuationAbove };
}

Object.assign(globalThis, {
  prototypeFourStaggeredPrecision({ drawing, source, bodyPt=9, outerPad=10, routingPad=8, extraGap=0,
      recordPad=8.25, leafBudget=160, continuationBudget=160, endCenterGap=1, preservePaintedThroughPorts=false, throughWidthExtra=0 }) {
    document.body.innerHTML = drawing;
    const svg=document.querySelector('svg') as unknown as SVGSVGElement;
    const wrapper=[...svg.children].find(g=>g.localName==='g'&&/^scale\(/u.test(g.getAttribute('transform')||''));
    if(wrapper){
      const s=Number(/scale\(([^)]+)\)/u.exec(wrapper.getAttribute('transform')!)[1]),b=svg.viewBox.baseVal;
      svg.setAttribute('viewBox',[b.x/s,b.y/s,b.width/s,b.height/s].join(' '));
      wrapper.removeAttribute('transform');
    }
    svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(rect=>rect.remove());
    const firstType=svg.querySelector('g.node g.label.attribute-type text');
    if(!firstType)throw Error('No source type');
    const nativeBodyPt=parseFloat(getComputedStyle(firstType).fontSize)*.75;
    const scale=bodyPt/nativeBodyPt,factor=.75*scale;
    const paper={...globalThis.Zugumi.paperPreset('A5'),plannedScale:scale};
    svg.setAttribute('width',svg.viewBox.baseVal.width*factor+'pt');
    svg.setAttribute('height',svg.viewBox.baseVal.height*factor+'pt');
    const original=new XMLSerializer().serializeToString(svg);
    const graph=inspectErRecordGraph(svg,paper,source,4,'data-zg-experimental-four-staggered',erMonotoneHorizontalEnds,3);
    if(!graph||graph.side!==1)throw Error('Source-bound four-table LR graph required');
    const {tables,routes,captions,available,stroke}=graph;
    const branch=erFourTableBranch(tables.map(t=>t.box),routes.map(r=>r.ids),1);
    if(!branch||routes.some(r=>r.sign!==1))throw Error('Plain forward continuation is required');
    if(tables.some(t=>t.rows.some(r=>r[3].text.textContent)))throw Error('Comments outside prototype scope');
    // Capture actual painted endpoint gaps before reshaping. Native SVG path
    // APIs can round a source decimal endpoint differently from its table CTM.
    const paintedThroughPorts = new Map();
    for (const route of routes) {
      const ports = [];
      for (const [side,id] of route.ids.entries()) if (id === branch.through) {
        const actual = route.path.getPointAtLength(side === 0 ? 0 : route.path.getTotalLength());
        const b = nativeRootBox(tables[id].outer,svg)!;
        ports.push({side,gap:side===0 ? actual.x+route.matrix.e-b.x-b.width : b.x-actual.x-route.matrix.e});
      }
      paintedThroughPorts.set(route,ports);
    }
    const mutable=new Map<Element,Set<string>>([[svg,new Set(['viewBox','width','height'])],
      ...routes.map(r=>[r.path,new Set(['d','data-points'])] as [Element,Set<string>]),
      ...captions.map(c=>[c.group,new Set(['transform'])] as [Element,Set<string>])]);
    for(const table of tables){
      mutable.set(table.node,new Set(['transform','data-zg-er-row-layout']));
      for(const cell of [table.title,...table.rows.flat()]){
        mutable.set(cell.group,new Set(['transform']));
        mutable.set(cell.text,new Set(['y','style.white-space','style.white-space-collapse','style.text-wrap-mode','style.white-space-trim']));
      }
      for(const group of [table.outer,...table.fills,...table.rules])for(const path of group.querySelectorAll(':scope > path'))
        mutable.set(path,new Set(['d']));
    }
    const identityUnchanged=erCommentBranchIdentity(svg,mutable);
    const markerWidths=routes.map(route=>{
      const start=erRelationshipMarkerBounds(svg,route.path,'start',{x:0,y:0},1);
      const end=erRelationshipMarkerBounds(svg,route.path,'end',{x:0,y:0},1);
      if(!start||!end)throw Error('Unmeasured marker');
      return {route,start,end,forward:Math.max(0,...start.map(b=>b.right)),backward:Math.max(0,...end.map(b=>-b.left))};
    });
    const pad=Math.max(recordPad,2*(2.1/factor+Math.max(stroke,...tables.map(erTableRuleWidth))/2));
    for(const table of tables)reshapeErRecords(table,48,pad);
    const minima=tables.map(table=>({name:table.title.text.textContent,width:table.width,height:table.height,
      widthPt:table.width*factor,heightPt:table.height*factor}));
    for(const [id,table] of tables.entries())if(id!==branch.hub)
      reshapeErRecords(table,id===branch.end?continuationBudget:leafBudget,pad);
    const plan=planFourBands({tables,branch,markerWidths,captions,outerPad,routingPad,extraGap,endCenterGap});
    // Keep the already planned center while adjusting only the representable
    // half-width phase. The optional nonzero value is experimental, not policy.
    if (throughWidthExtra !== 0) reshapeErRecords(tables[branch.through],tables[branch.through].width+throughWidthExtra,pad);
    for(const [id,table] of tables.entries()){
      const m=nativeRelativeMatrix(table.node.parentElement as unknown as SVGGraphicsElement,svg);
      if(!m)throw Error('Unknown table parent transform');
      table.node.setAttribute('transform',`translate(${plan.positions[id].x-m.e},${plan.positions[id].y-m.f})`);
    }
    const routeDetails=[];
    for(const item of plan.routes){
      const {route}=item.marker;
      if (preservePaintedThroughPorts) {
        const owned=nativeRootBox(tables[branch.through].outer,svg)!;
        for (const port of paintedThroughPorts.get(route)) {
          item.points[port.side===0?0:item.points.length-1].x=port.side===0 ? owned.x+owned.width+port.gap : owned.x-port.gap;
        }
      }
      route.path.setAttribute('d',item.points.map((p,i)=>`${i?'L':'M'}${p.x-route.matrix.e},${p.y-route.matrix.f}`).join(' '));
      route.path.removeAttribute('data-points');
      item.caption.group.setAttribute('transform',`translate(${item.captionAt.x-item.caption.box.x-item.caption.box.width/2},${item.captionAt.y-item.caption.box.y-item.caption.box.height/2}) ${item.caption.group.getAttribute('transform')||''}`);
      routeDetails.push({id:route.id,from:tables[route.ids[0]].title.text.textContent,to:tables[route.ids[1]].title.text.textContent,
        points:item.points,captionAt:item.captionAt,band:item.band,outside:item.outside,inside:item.inside,
        startOffset:route.offsets[0],endOffset:route.offsets[1],forwardMarker:item.marker.forward,backwardMarker:item.marker.backward,
        sourceEndpoint:route.original,markerBoundsStart:item.marker.start,markerBoundsEnd:item.marker.end});
    }
    const b=svg.getBBox(),box={x:b.x-outerPad,y:b.y-outerPad,width:b.width+2*outerPad,height:b.height+2*outerPad};
    svg.setAttribute('viewBox',[box.x,box.y,box.width,box.height].join(' '));
    svg.setAttribute('width',box.width*factor+'pt');svg.setAttribute('height',box.height*factor+'pt');
    if(!identityUnchanged())throw Error('Source characters, ownership, effective paint or untouched attributes changed');
    const physical={widthPt:box.width*factor,heightPt:box.height*factor,availableWidthPt:paper.widthPt,availableHeightPt:paper.heightPt};
    return {scope:'Experimental four-band continuation; no production or acceptance change',identity:true,
      source,nativeBodyPt,bodyPt,scale,pad,outerPad,routingPad,extraGap,leafBudget,continuationBudget,endCenterGap,preservePaintedThroughPorts,throughWidthExtra,minima,
      physical,plan:{order:plan.order.map(id=>tables[id].title.text.textContent),gap:plan.gap,firstOutside:plan.firstOutside,
        secondOutside:plan.secondOutside,endRight:plan.endRight,continuationAbove:plan.continuationAbove},
      tables:tables.map((table,id)=>({name:table.title.text.textContent,width:table.width,height:table.height,
        widthPt:table.width*factor,heightPt:table.height*factor,center:plan.positions[id],box:nativeRootBox(table.outer,svg),ruleWidth:erTableRuleWidth(table)})),
      routes:routeDetails,original,svg:new XMLSerializer().serializeToString(svg),
      fits:physical.widthPt<=paper.widthPt+.01&&physical.heightPt<=paper.heightPt+.01};
  }
});
