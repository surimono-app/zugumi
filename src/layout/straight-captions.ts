import { edgeInk, expand, overlap } from "./geometry";
import { nodeStrokeExtents, routeClearance } from "./rhythm";
import { SpatialIndex, segmentBox } from "./spatial";
import {
  type Box,
  type PaperLayoutOptions,
  type PlacedEdge,
  type PlacedGroup,
  type PlacedNode,
  printMarkerSize,
} from "./types";

/** A caption anchored to a cramped edge may force that edge to loop around
 * its own text. If both ports already face each other on one axis, try an
 * unobstructed straight shaft with its caption centered inline or alongside. */
export function straightenCaptions(
  edges: PlacedEdge[],
  nodes: PlacedNode[],
  groups: PlacedGroup[],
  tracks: ReadonlyMap<string, unknown>,
  options: PaperLayoutOptions,
  page: { width: number; height: number },
) {
  const eligible = edges.flatMap((edge) =>
    edge.labelBox && !tracks.has(edge.id) && edge.points.length >= 5
      ? [{ edge, original: edge.labelBox }]
      : [],
  );
  if (!eligible.length) return;
  const fixed = nodes.map((n) => {
    const ink = nodeStrokeExtents(n);
    return {
      id: n.id,
      box: {
        x: n.x - ink.x,
        y: n.y - ink.y,
        width: n.width + 2 * ink.x,
        height: n.height + 2 * ink.y,
      },
    };
  });
  const headings = groups.map((g) => g.headingBox);
  const borders = groups.flatMap((g) =>
    [
      { x: g.x, y: g.y, width: g.width, height: 0 },
      { x: g.x, y: g.y + g.height, width: g.width, height: 0 },
      { x: g.x, y: g.y, width: 0, height: g.height },
      { x: g.x + g.width, y: g.y, width: 0, height: g.height },
    ].map((b) => expand(b, g.paint.strokeWidth / 2)),
  );
  const gap = routeClearance(options.strokeWidth);
  const marker = printMarkerSize(options.strokeWidth);
  const occupied = new SpatialIndex<{
    box: Box;
    owner: PlacedEdge;
    revision: PlacedEdge["points"];
  }>();
  function indexEdge(edge: PlacedEdge) {
    const boxes = edgeInk(edge, edge.points, options.strokeWidth, marker);
    if (edge.labelBox) boxes.push(edge.labelBox);
    for (const box of boxes)
      occupied.add(box, { box, owner: edge, revision: edge.points });
  }
  for (const edge of edges) indexEdge(edge);
  for (const { edge, original } of eligible) {
    const obstructed = (box: Box) =>
      occupied
        .near(box)
        .some(
          (o) =>
            o.owner !== edge &&
            o.revision === o.owner.points &&
            overlap(o.box, box),
        ) || headings.some((h) => overlap(box, h));
    const p = edge.points,
      a = p[0],
      b = p[p.length - 1];
    const horizontal = Math.abs(a.y - b.y) < 0.001;
    if (!horizontal && Math.abs(a.x - b.x) >= 0.001) continue;
    const axis = horizontal ? "x" : "y",
      cross = horizontal ? "y" : "x",
      span = horizontal ? "width" : "height";
    const sign = Math.sign(b[axis] - a[axis]);
    if (
      sign * (p[1][axis] - a[axis]) <= 0 ||
      sign * (b[axis] - p[p.length - 2][axis]) <= 0
    )
      continue;
    const length = Math.abs(a[axis] - b[axis]);
    if (length < original[span] + 2 * gap) continue;
    const shaft = expand(segmentBox(a, b), gap);
    if (
      fixed.some(
        (n) =>
          n.id !== edge.start && n.id !== edge.end && overlap(n.box, shaft),
      )
    )
      continue;
    if (obstructed(shaft)) continue;
    const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    const inline =
      (length - original[span]) / 2 >=
      marker +
        Math.max(gap, options.edge.size * 0.4) +
        Math.max(edge.startMarkerInset ?? 0, edge.endMarkerInset ?? 0);
    const offset =
      (horizontal ? original.height : original.width) / 2 +
      gap +
      options.strokeWidth;
    for (const shift of inline ? [0, -offset, offset] : [-offset, offset]) {
      const box = {
        ...original,
        x: mid.x - original.width / 2,
        y: mid.y - original.height / 2,
      };
      box[cross] += shift;
      const guard = expand(box, gap);
      if (
        box.x < 1 ||
        box.y < 1 ||
        box.x + box.width > page.width - 1 ||
        box.y + box.height > page.height - 1
      )
        continue;
      if (
        fixed.some((n) => overlap(guard, n.box)) ||
        borders.some((b) => overlap(guard, b)) ||
        obstructed(shift ? expand(box, gap * 1.5 + options.strokeWidth) : guard)
      )
        continue;
      edge.labelBox = box;
      edge.points = [a, b];
      indexEdge(edge);
      break;
    }
  }
}
