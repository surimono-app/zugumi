import { inspectErRecordGraph } from "../er-work/source/src/engines/er-record-graph";
import { reshapeErRecords } from "../er-work/source/src/engines/er-reflow";
import { nativeLabelWordWidth } from "../er-work/source/src/engines/class-reflow";
import { erMonotoneHorizontalEnds } from "../er-work/source/src/native-er-clearance";
import { erBranchHub } from "../er-work/source/src/native-er-branch";
import { erFourTableBranch } from "../er-work/source/src/native-er-four-table";
import { erRelationshipMarkerBounds } from "../er-work/source/src/native-er-visibility";

globalThis.measureErMinima = ({drawing, source, count, placementScale = 1}) => {
  document.body.innerHTML = drawing;
  const svg = document.querySelector("svg");
  const root = [...svg.children].find(g => g.localName === "g" && /^scale\(/u.test(g.getAttribute("transform") || ""));
  if (root) {
    const scale = Number(/scale\(([^)]+)\)/u.exec(root.getAttribute("transform"))[1]);
    const box = svg.viewBox.baseVal;
    const values = [box.x / scale, box.y / scale, box.width / scale, box.height / scale];
    svg.setAttribute("viewBox", values.join(" "));
    svg.setAttribute("width", values[2] + "px");
    svg.setAttribute("height", values[3] + "px");
    root.removeAttribute("transform");
  }
  svg.querySelectorAll('rect[data-zg-role="paper"]').forEach(element => element.remove());
  const paper = {...globalThis.Zugumi.paperPreset("A5"), plannedScale:placementScale};
  const graph = inspectErRecordGraph(svg, paper, source, count, "data-zg-analysis-only", erMonotoneHorizontalEnds, count - 1);
  if (!graph) throw Error("Source-bound saved graph was not recognized");
  const {tables, routes, captions, side, available, stroke} = graph;
  const boxes = tables.map(table => table.box), edges = routes.map(route => route.ids);
  const branch = count === 3 ? erBranchHub(boxes, edges) : erFourTableBranch(boxes, edges, side);
  if (!branch) throw Error("Saved branch was not recognized");
  const continuation = count === 4 ? routes.find(route => route.ids.includes(branch.end)) : null;
  const markerWidths = routes.map(route => {
    const start = erRelationshipMarkerBounds(svg, route.path, "start", {x: 0, y: 0}, 1);
    const end = erRelationshipMarkerBounds(svg, route.path, "end", {x: 0, y: 0}, 1);
    if (!start || !end) throw Error("Saved marker measurement is incomplete");
    const forward = Math.max(0, ...start.map(box => box.right));
    const backward = Math.max(0, ...end.map(box => -box.left));
    return {route, from:tables[route.ids[0]].title.text.textContent, to:tables[route.ids[1]].title.text.textContent,
      forward, backward, endpointGaps:route.offsets.map(offset => offset.gap),
      width:forward + backward + route.offsets[0].gap + route.offsets[1].gap + 8};
  });
  const gapParts = count === 3 ? [{
    floor:88,
    caption:Math.max(...captions.map(label => label.box.width + 48 * Math.max(1, stroke))),
    markers:Math.max(...markerWidths.map(item => item.width)),
  }] : [false, true].map(continuing => ({
    floor:64,
    caption:Math.max(...captions.filter(label => (label.edge === continuation) === continuing).map(label => label.box.width + 12)),
    markers:Math.max(...markerWidths.filter(item => (item.route === continuation) === continuing).map(item => item.width)),
  }));
  const gaps = gapParts.map(parts => Math.max(parts.floor, parts.caption, parts.markers));
  const pad = Math.max(8, stroke + 6);
  const nativeBodyPt = Number.parseFloat(getComputedStyle(tables[0].rows[0][0].text).fontSize) * .75;
  const word = item => item.data ? nativeLabelWordWidth(item.data) + 2 : item.fixedTitle ? item.text.getBBox().width : 0;
  const minima = tables.map(table => {
    const components = [
      {kind:"fixed minimum", text:"", width:48},
      {kind:"title", text:table.title.text.textContent, width:word(table.title) + pad},
      ...table.rows.flatMap(row => [
        {kind:"type and key", text:[row[0].text.textContent, row[2].text.textContent].join(" "),
          width:row[0].text.getBBox().width + row[2].text.getBBox().width + (row[2].data ? 6 : 0) + pad},
        {kind:"identifier", text:row[1].text.textContent, width:word(row[1]) + pad},
      ])
    ];
    const identifierWord = Math.max(...table.rows.map(row => row[1].data ? nativeLabelWordWidth(row[1].data) : 0));
    reshapeErRecords(table, 48, pad);
    return {name:table.title.text.textContent, minimumWidth:table.width, minimumHeight:table.height,
      identifierWord, dominant:components.sort((a,b) => b.width - a.width)[0], components};
  });
  const ranks = count === 3 ? [[branch.hub], branch.leaves] : [[branch.hub], branch.branches, [branch.end]];
  const rankMinimum = ranks.map(ids => Math.max(...ids.map(id => minima[id].minimumWidth)));
  const rankWord = ranks.map(ids => Math.max(...ids.map(id => minima[id].identifierWord)));
  const sum = values => values.reduce((a,b) => a+b, 0);
  const factor = .75 * placementScale;
  svg.style.width = svg.viewBox.baseVal.width * placementScale + "px";
  svg.style.height = svg.viewBox.baseVal.height * placementScale + "px";
  svg.style.maxWidth = "none";
  const text = tables[0].rows[0][0].text, matrix = text.getScreenCTM();
  const actualPaintBodyPt = Number.parseFloat(getComputedStyle(text).fontSize) * Math.hypot(matrix.a, matrix.b) * .75;
  return {scope:"local allocator decomposition, not release acceptance", paper, nativeBodyPt, actualPaintBodyPt,
    available, stroke, pad, gapParts, gaps, minima, rankMinimum, rankWord,
    markerWidths:markerWidths.map(({route,...value})=>value),
    physical:{availablePt:paper.widthPt, minimumRanksPt:sum(rankMinimum)*factor,
      corridorPt:sum(gaps)*factor, outerAllowancePt:21*factor,
      requiredPt:(sum(rankMinimum)+sum(gaps)+21)*factor,
      deficitPt:(sum(rankMinimum)+sum(gaps)+21-available)*factor,
      identifierOnlyPt:sum(rankWord)*factor,
      markerOnlyCorridorPt:sum(gapParts.map(parts=>parts.markers))*factor,
      optimisticCurrentRecordsWithMarkerCorridorsPt:(sum(rankMinimum)+sum(gapParts.map(parts=>parts.markers))+21)*factor}}
};
