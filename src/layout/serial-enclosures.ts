import { margin as normalMargin, svgBudget } from "./hierarchy";
import { groupHeading, rankGutter } from "./rhythm";
import { type FramePlan, frameInset } from "./serial-ranks";
import {
  type Direction,
  horizontal,
  type MeasuredGroup,
  type PaperLayoutOptions,
  type PlacedGroup,
} from "./types";

/** The outer stroke straddles its path. Keep one pixel of paper beyond a
 * wide authored frame, without reducing the normal theme's usable width. */
export function framePageMargin(groups: MeasuredGroup[]) {
  return Math.max(
    normalMargin,
    ...groups.filter((g) => !g.parent).map((g) => g.paint.strokeWidth / 2 + 1),
  );
}

function wrapperInset(frame: MeasuredGroup, paper: PaperLayoutOptions) {
  return (
    1.25 * Math.max(paper.node.size, frame.label.font.size) +
    frame.paint.strokeWidth / 2
  );
}

export function wrapperSpan(
  groups: MeasuredGroup[],
  flat: boolean,
  paper: PaperLayoutOptions,
) {
  return groups.reduce(
    (sum, g) =>
      sum +
      2 * wrapperInset(g, paper) +
      (flat ? 0 : groupHeading(g, paper).bodyOffset),
    0,
  );
}

interface Panel {
  frame?: MeasuredGroup;
  plan?: FramePlan;
  children: Panel[];
  along: number;
  across: number;
  start: number;
  side: number;
  line: number;
}

/** Reserve each ancestor only around its own descendants. Unframed ranks
 * before/after the tree take part in the same lane sequence but sit outside
 * its ink. No synthetic nodes or frame edges enter the routing graph. */
export function positionPanels(
  plans: FramePlan[],
  flat: boolean,
  rootDirection: Direction,
  margin: number,
  paper: PaperLayoutOptions,
) {
  const panel = (frame?: MeasuredGroup, plan?: FramePlan): Panel => ({
    frame,
    plan,
    children: [],
    along: 0,
    across: 0,
    start: 0,
    side: 0,
    line: 0,
  });
  const root = panel();
  const ancestors = new Map<string, Panel>();
  for (const plan of plans) {
    let parent = root;
    for (const wrapper of plan.wrappers) {
      let entry = ancestors.get(wrapper.id);
      if (!entry) {
        entry = panel(wrapper);
        parent.children.push(entry);
        ancestors.set(wrapper.id, entry);
      }
      parent = entry;
    }
    parent.children.push(panel(plan.frame, plan));
  }
  const gutter = rankGutter(paper, 0.55, 0, true, 0);
  const between = Math.max(2 * paper.node.size, gutter);
  const longest = Math.max(
    ...plans.flatMap((p) => p.rows.map((r) => r.length)),
  );
  const limit =
    svgBudget(flat ? paper.paperWidth : paper.paperHeight) - 2 * margin;
  function size(p: Panel, available: number) {
    const { frame, plan } = p;
    const inset = !frame
      ? 0
      : plan
        ? frameInset(frame, plan.ranks, paper)
        : wrapperInset(frame, paper);
    const heading = frame ? groupHeading(frame, paper) : undefined;
    p.start = inset + (flat ? 0 : (heading?.bodyOffset ?? 0));
    p.side = inset + (flat ? (heading?.bodyOffset ?? 0) : 0);
    const content = available - p.start - inset;
    if (plan) {
      // Align reading heads in siblings when space permits, but avoid
      // charging a shallow sibling's longest line to every deeper frame.
      p.line = Math.max(
        ...plan.rows.map((r) => r.length),
        Math.min(longest, content),
      );
      p.along = p.line;
      p.across =
        plan.rows.reduce(
          (sum, r) =>
            sum +
            r.breadth +
            (r.returnBand?.width ?? 0) +
            (r.nearBand?.width ?? 0),
          0,
        ) +
        (plan.rows.length - 1) * gutter;
    } else {
      for (const child of p.children) size(child, content);
      p.along = Math.max(...p.children.map((c) => c.along));
      p.across =
        p.children.reduce((sum, c) => sum + c.across, 0) +
        (p.children.length - 1) * between;
    }
    p.along += p.start + inset;
    p.across += p.side + inset;
    if (flat) p.along = Math.max(p.along, heading?.minFrameWidth ?? 0);
    else p.across = Math.max(p.across, heading?.minFrameWidth ?? 0);
  }
  size(root, limit);
  const perimeter = plans.some((p) => p.perimeter) ? paper.edge.size * 1.2 : 0;
  const width = 2 * margin + (flat ? root.along : root.across + 2 * perimeter);
  const height = 2 * margin + (flat ? root.across + 2 * perimeter : root.along);
  if (
    width > svgBudget(paper.paperWidth) ||
    height > svgBudget(paper.paperHeight)
  )
    return;
  const groups: PlacedGroup[] = [];
  const origins = new Map<
    FramePlan,
    { along: number; across: number; line: number }
  >();
  function place(p: Panel, along: number, across: number) {
    if (p.frame) {
      const { box } = groupHeading(p.frame, paper);
      const x = flat ? along : across,
        y = flat ? across : along;
      groups.push({
        ...p.frame,
        x,
        y,
        width: flat ? p.along : p.across,
        height: flat ? p.across : p.along,
        headingBox: { ...box, x: x + box.x, y: y + box.y },
      });
    }
    along += p.start;
    across += p.side;
    if (p.plan) origins.set(p.plan, { along, across, line: p.line });
    const direction = p.frame?.direction ?? rootDirection;
    const reversed =
      horizontal(direction) !== flat &&
      (direction === "BT" || direction === "RL");
    for (const child of reversed ? p.children.toReversed() : p.children) {
      place(child, along, across);
      across += child.across + between;
    }
  }
  place(root, margin, margin + perimeter);
  return { width, height, gutter, groups, origins };
}
