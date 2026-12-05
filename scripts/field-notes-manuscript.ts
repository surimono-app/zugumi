import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import type {
  Label,
  MeasuredGraph,
  OfficialGraph,
  PaperLayoutOptions,
} from "../src/layout/types";
import type { positions } from "../tests/layout/browser-fixture";

const root = join(import.meta.dir, "..");
export const fixture = (await Bun.file(
  join(root, "fixtures/layout/field-notes-a5.json"),
).json()) as {
  source: string;
  sourceSha256: string;
  environment: unknown;
  measured: MeasuredGraph;
  positions: ReturnType<typeof positions>;
  options: PaperLayoutOptions;
};
export const document = await readFile(join(root, fixture.source), "utf8");
assert.equal(
  createHash("sha256").update(document).digest("hex"),
  fixture.sourceSha256,
);
// The official parser's normalized IDs, membership, direction, markers and shape
// come from the saved fixture. Resolve its measured lines against the *actual*
// manuscript to restore hard breaks and discard layout-dependent soft wraps.
function authorText(label: Label) {
  const explicit = label.lines.join("<br/>");
  if (document.includes(explicit)) return explicit;
  const unwrapped = label.lines.join("");
  assert.ok(document.includes(unwrapped), unwrapped);
  return unwrapped;
}
export const source: OfficialGraph = {
  direction: fixture.measured.direction,
  nodes: [
    ...fixture.measured.groups.map((g) => ({
      id: g.id,
      isGroup: true,
      parentId: g.parent,
      dir: g.direction,
      label: authorText(g.label),
    })),
    ...fixture.measured.nodes.map((n) => ({
      id: n.id,
      shape: n.shape,
      parentId: n.parent,
      label: authorText(n.label),
    })),
  ],
  edges: fixture.measured.edges.map((e) => ({
    id: e.id,
    start: e.start,
    end: e.end,
    stroke: e.stroke,
    minlen: e.minLength,
    arrowTypeStart: e.arrowStart,
    arrowTypeEnd: e.arrowEnd,
    label: e.label ? authorText(e.label) : "",
  })),
};
assert.equal(source.nodes.length, 16);
assert.equal(source.edges.length, 14);
assert.equal(
  source.nodes.find((n) => n.id === "outline")?.label,
  "特集の構成を<br/>決める",
);
