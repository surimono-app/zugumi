import type { Diagnostic } from "../theme/types";
import { foldComponents } from "./fold-components";
import type {
  PaperLayoutOptions,
  PlacedEdge,
  PlacedNode,
  PrintLayout,
} from "./types";

export function singleEnclosingFrame(chart: PrintLayout) {
  const [frame] = chart.groups;
  return chart.groups.length === 1 &&
    !frame.parent &&
    chart.nodes.every((n) => n.parent === frame.id)
    ? frame
    : undefined;
}

export interface FoldBlock {
  nodes: PlacedNode[];
  internal: PlacedEdge[];
  branched: boolean;
  cyclic: boolean;
  /** The only edge crossing from this prefix to the remaining manuscript. */
  exit?: PlacedEdge;
}

interface Stage {
  nodes: PlacedNode[];
  internal: PlacedEdge[];
  incoming: PlacedEdge[];
  outgoing: PlacedEdge[];
  remaining: number;
}

/** A single-edge frontier separates completed work from everything downstream.
 * With automatic/manual folding, a revision loop with one entering and one
 * leaving edge can travel together as an opaque stage. Its ports and paths
 * remain attached to the actual nodes. */
export function foldBlocks(
  chart: PrintLayout,
  options: Pick<PaperLayoutOptions, "paperFold" | "paperFoldLanes">,
) {
  const linear = options.paperFold === "linear";
  if (linear && chart.edges.length !== chart.nodes.length - 1) return;
  const allowCycles =
    !linear &&
    (options.paperFold === "auto" || options.paperFoldLanes !== undefined);
  const components = allowCycles ? foldComponents(chart) : undefined;
  const stages = new Map<string | number, Stage>();
  const owner = new Map<string, Stage>();
  for (const node of chart.nodes) {
    const key = components?.get(node.id) ?? node.id;
    let stage = stages.get(key);
    if (!stage) {
      stage = {
        nodes: [],
        internal: [],
        incoming: [],
        outgoing: [],
        remaining: 0,
      };
      stages.set(key, stage);
    }
    stage.nodes.push(node);
    owner.set(node.id, stage);
  }
  for (const edge of chart.edges) {
    const from = owner.get(edge.start),
      to = owner.get(edge.end);
    if (!from || !to) return;
    if (from === to) {
      if (!allowCycles) return;
      from.internal.push(edge);
    } else {
      from.outgoing.push(edge);
      to.incoming.push(edge);
      to.remaining++;
    }
  }
  const all = [...stages.values()];
  // Multiple external entrances or exits can enter a loop at unrelated
  // phases. Keep that manuscript in its original geometry.
  if (
    all.some(
      (s) =>
        s.internal.length &&
        (s.incoming.length !== 1 || s.outgoing.length !== 1),
    )
  )
    return;
  const ready = all.filter((s) => !s.remaining);
  if (ready.length !== 1 || all.filter((s) => !s.outgoing.length).length !== 1)
    return;
  const pending = new Set<PlacedEdge>();
  const blocks: FoldBlock[] = [];
  function emptyBlock(): FoldBlock {
    return { nodes: [], internal: [], branched: false, cyclic: false };
  }
  let block = emptyBlock();
  for (let i = 0; i < ready.length; i++) {
    const stage = ready[i];
    if (block.nodes.length) block.branched = true;
    if (stage.internal.length) block.cyclic = true;
    block.nodes.push(...stage.nodes);
    block.internal.push(...stage.internal);
    for (const e of stage.incoming) {
      pending.delete(e);
      if (e !== blocks.at(-1)?.exit) block.internal.push(e);
    }
    for (const e of stage.outgoing) {
      pending.add(e);
      const target = owner.get(e.end);
      if (!target) return;
      if (--target.remaining === 0) ready.push(target);
    }
    if (pending.size <= 1) {
      block.exit = pending.values().next().value;
      blocks.push(block);
      block = emptyBlock();
    }
  }
  if (ready.length === all.length && blocks.length >= 2) return blocks;
}

/** Describe why an exact lane request retained the ordinary layout. Report
 * only hard structural facts, or the actual absence of a full-size fit. */
export function unavailableFoldReason(
  chart: PrintLayout,
  lanes: number,
  paperFold: PaperLayoutOptions["paperFold"],
): {
  cause: NonNullable<Diagnostic["foldCause"]>;
  message: string;
  maximumLanes?: number;
} {
  if (lanes > chart.nodes.length)
    return {
      cause: "node-count",
      maximumLanes: chart.nodes.length,
      message: `原稿は全${chart.nodes.length}工程です。各段に少なくとも1工程必要です。`,
    };
  if (chart.groups.length && !singleEnclosingFrame(chart)) {
    const nested = chart.groups.filter((g) => g.parent).length;
    return {
      cause: "frame-candidates",
      message: `${chart.groups.length}個の外枠${nested ? `（うち入れ子${nested}個）` : ""}と工程の接続を保つ配置では、指定段数・読み順で本文に収まる候補が得られませんでした。`,
    };
  }
  const blocks = foldBlocks(chart, { paperFold, paperFoldLanes: lanes });
  if (!blocks) {
    const enters = new Set(chart.edges.map((e) => e.end)),
      leaves = new Set(chart.edges.map((e) => e.start));
    const starts = chart.nodes.filter((n) => !enters.has(n.id)).length,
      ends = chart.nodes.filter((n) => !leaves.has(n.id)).length;
    return {
      cause: "topology",
      message:
        paperFold === "linear"
          ? `工程間の接続が一本道になりません（工程${chart.nodes.length}個、接続${chart.edges.length}本）。「分岐を含む」か「自動」で試せます。`
          : `原稿の開始点は${starts}個、終了点は${ends}個です。分岐や循環を途中で切らずに折れる連続区間が得られませんでした。`,
    };
  }
  if (lanes > blocks.length)
    return {
      cause: "section-count",
      maximumLanes: blocks.length,
      message: `分岐から合流まで、および循環内の工程をまとめると、分割可能な工程区間は${blocks.length}個です。`,
    };
  return {
    cause: "no-fit",
    message:
      "文字と矢頭の寸法を保ち、選んだ読み順で本文領域に収まる折り位置が得られませんでした。",
  };
}
