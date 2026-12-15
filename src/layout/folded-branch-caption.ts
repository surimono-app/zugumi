import { routingQuality } from "./bypass-lanes";
import {
  edgeInk,
  expand,
  geometryIssues,
  overlap,
  segments,
  selfIntersects,
} from "./geometry";
import { nodeStrokeExtents, terminalApproach } from "./rhythm";
import { segmentBox } from "./spatial";
import type {
  Box,
  PaperLayoutOptions,
  PlacedEdge,
  Point,
  PrintLayout,
} from "./types";

const tolerance = 0.001;
const aligned = (a: number, b: number) => a === b;

// An unchanged side leg may already touch the caption or determine its
// closest ink. Measure the entire shaft, with its stroke radius, rather
// than treating the first elbow's vertical gap as the measured improvement.
// The physical placement scale is unchanged, so compare in CSS pixels.
function shaftClearance(points: Point[], caption: Box, radius: number) {
  let gap = Infinity;
  for (const [a, b] of segments(points)) {
    const run = segmentBox(a, b);
    const dx = Math.max(
      0,
      caption.x - run.x - run.width,
      run.x - caption.x - caption.width,
    );
    const dy = Math.max(
      0,
      caption.y - run.y - run.height,
      run.y - caption.y - caption.height,
    );
    // The transverse stroke radius is conservative at bevels and butt ends.
    gap = Math.min(gap, Math.hypot(dx, dy) - radius);
  }
  return gap;
}

// Reserve only the unused strip above a solid approval elbow. The dotted
// sibling's caption stays on its own shaft and clear of its own marker.
// After print-fit selection, changing an equal-length interior leg cannot
// change the paper size, type choice, lane count or route score.
export function separateFoldedBranchCaption(
  layout: PrintLayout,
  paper: PaperLayoutOptions,
): PrintLayout {
  if (
    paper.fitPolicy?.mode !== "auto" ||
    paper.paperFold !== "auto" ||
    paper.paperFoldLanes !== undefined ||
    !layout.printFit?.fits ||
    layout.direction !== "TB" ||
    layout.fold?.axis !== "columns" ||
    layout.fold.lanes !== 2 ||
    layout.fold.style !== "return" ||
    layout.fold.branchBlocks !== 1 ||
    layout.fold.cycleBlocks !== 0 ||
    layout.groups.length !== 0 ||
    layout.edges.length > 48
  )
    return layout;

  const branches = new Map<string, PlacedEdge[]>();
  for (const edge of layout.edges) {
    const outgoing = branches.get(edge.start) ?? [];
    outgoing.push(edge);
    branches.set(edge.start, outgoing);
  }
  const radius = paper.strokeWidth / 2;
  for (const node of layout.nodes) {
    if (
      node.shape !== "diamond" ||
      node.paint.strokeWidth > paper.strokeWidth + tolerance
    )
      continue;
    const outgoing = branches.get(node.id);
    if (outgoing?.length !== 2) continue;
    const leg = outgoing.find((e) => e.stroke === "normal");
    const sister = outgoing.find((e) => e.stroke === "dotted");
    if (
      !leg?.labelBox ||
      leg.label?.lines.length !== 1 ||
      !sister?.labelBox ||
      sister.label?.lines.length !== 1 ||
      leg.start === leg.end ||
      sister.start === sister.end ||
      leg.end === sister.end ||
      leg.points.length !== 6 ||
      sister.points.length !== 2 ||
      leg.arrowStart !== "none" ||
      sister.arrowStart !== "none" ||
      leg.arrowEnd !== "arrow_point" ||
      sister.arrowEnd !== "arrow_point"
    )
      continue;
    const [start, a, b, c, lastBend, target] = leg.points;
    const [otherStart, otherEnd] = sister.points;
    const caption = sister.labelBox;
    const offset = sister.label.font.size * 0.3;
    if (
      !aligned(start.x, a.x) ||
      !aligned(a.y, b.y) ||
      !aligned(b.x, c.x) ||
      !aligned(c.y, lastBend.y) ||
      !aligned(lastBend.x, target.x) ||
      !aligned(start.x, target.x) ||
      !aligned(otherStart.x, otherEnd.x) ||
      !(
        b.x < a.x &&
        a.x <= otherStart.x &&
        start.y < a.y &&
        b.y < c.y &&
        lastBend.y < target.y
      ) ||
      !(otherStart.y < caption.y && caption.y + caption.height < otherEnd.y) ||
      !(
        caption.x <= otherStart.x && otherStart.x <= caption.x + caption.width
      ) ||
      !(
        b.x < caption.x &&
        caption.x < a.x &&
        a.x < caption.x + caption.width
      ) ||
      !Number.isFinite(offset) ||
      a.y - offset - start.y < terminalApproach(paper.strokeWidth) + radius
    )
      continue;
    const gap = caption.y - a.y - radius;
    if (gap <= tolerance || gap >= offset) continue;
    const a1 = { ...a, y: a.y - offset };
    const b1 = { ...b, y: b.y - offset };
    const points = [start, a1, b1, c, lastBend, target];
    const beforeGap = shaftClearance(leg.points, caption, radius);
    if (
      !(beforeGap > tolerance) ||
      !(shaftClearance(points, caption, radius) > beforeGap + tolerance)
    )
      continue;
    const swept = expand(segmentBox(a, b1), radius + 0.05);
    if (
      swept.x < 0 ||
      swept.y < 0 ||
      swept.x + swept.width > layout.width ||
      swept.y + swept.height > layout.height ||
      layout.nodes.some((item) => {
        const ink = nodeStrokeExtents(item);
        return overlap(swept, {
          x: item.x - ink.x,
          y: item.y - ink.y,
          width: item.width + 2 * ink.x,
          height: item.height + 2 * ink.y,
        });
      }) ||
      layout.edges.some(
        (edge) =>
          (edge.labelBox && overlap(swept, edge.labelBox)) ||
          (edge !== leg &&
            edgeInk(
              edge,
              edge.points,
              paper.strokeWidth,
              layout.markerSize,
            ).some((box) => overlap(swept, box))),
      )
    )
      continue;
    if (selfIntersects(points)) continue;
    const edges = layout.edges.map((e) => (e === leg ? { ...e, points } : e));
    const result = { ...layout, edges };
    const before = routingQuality(layout.edges);
    const after = routingQuality(edges);
    if (
      after.crossings === before.crossings &&
      after.contacts === before.contacts &&
      after.bends === before.bends &&
      after.shortApproaches === before.shortApproaches &&
      Math.abs(after.length - before.length) <= tolerance &&
      !geometryIssues(result).length
    )
      return result;
  }
  return layout;
}
