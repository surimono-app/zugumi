import type {
  OfficialEdge,
  OfficialGraph,
  OfficialNode,
} from "../src/layout/types";
import { options as settings } from "../tests/layout/settings";

export const nestedSeed = 828051;
const directions = ["TB", "BT", "LR", "RL"] as const;

/** Independent directions, branches, return edges and 8–72 px local type. */
export function* nestedFrameCases() {
  let state = nestedSeed;
  function random() {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 2 ** 32;
  }
  const integer = (exclusive: number) => Math.floor(random() * exclusive);
  const pick = <T>(values: readonly T[]) => values[integer(values.length)];
  const run = (length: number) => "編".repeat(length);
  for (let sample = 0; sample < 1600; sample++) {
    const groups = 2 + integer(4);
    const nodes: OfficialNode[] = [];
    for (let i = 0; i < groups; i++) {
      const node: OfficialNode = {
        id: `g${i}`,
        label: run(2 + integer(8)),
        isGroup: true,
      };
      if (i > 0 && random() < 0.5) node.parentId = `g${integer(i)}`;
      if (random() < 0.7) node.dir = pick(directions);
      nodes.push(node);
    }
    const count = groups + integer(8);
    for (let i = 0; i < count; i++) {
      const node: OfficialNode = {
        id: `n${i}`,
        label: run(1 + integer(12)),
        shape: random() < 0.2 ? "diamond" : "squareRect",
      };
      if (random() < 0.34)
        node.cssStyles = [`font-size:${pick([8, 12, 18, 30, 48, 72])}px`];
      if (i < groups) node.parentId = `g${i}`;
      else if (random() < 0.85) node.parentId = `g${integer(groups)}`;
      nodes.push(node);
    }
    const edges = new Map<string, OfficialEdge>();
    function connect(start: number, end: number) {
      const id = `e${start}_${end}`;
      edges.set(id, {
        id,
        start: `n${start}`,
        end: `n${end}`,
        arrowTypeEnd: "arrow_point",
        label: random() < 0.12 ? run(1 + integer(5)) : "",
      });
    }
    for (let i = 1; i < count; i++) if (random() < 0.88) connect(integer(i), i);
    if (random() < 0.2) connect(count - 1, integer(count));
    if (random() < 0.12) connect(integer(count), integer(count));
    const input: OfficialGraph = {
      direction: pick(directions),
      nodes,
      edges: [...edges.values()],
    };
    const options = {
      ...settings,
      strokeWidth: pick([0.5, 0.66667, 1.5, 2.4]),
      headerStyle: pick(["band", "tab", "outline"] as const),
    };
    yield { input, options, sample };
  }
}
