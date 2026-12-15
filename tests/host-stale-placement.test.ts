import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const bridge = readFileSync(
  new URL("../integration/surimono/bridge.js", import.meta.url),
  "utf8",
);

// Only the DOM operations used up to mounting and by stale placement are
// simulated. Actual dimensions, glyphs and pagination remain browser checks.
class NodeFixture {
  parentElement: NodeFixture | null = null;
  childNodes: NodeFixture[] = [];
  surimonoWhole?: NodeFixture;
  style = { cssText: "", width: "", maxWidth: "", height: "" };
  private readonly attributes = new Map<string, string>();
  constructor(
    readonly textContent: string,
    readonly nodeType = 1,
    private readonly root?: object,
    readonly clientWidth = 0,
  ) {}
  get isConnected(): boolean {
    return (
      this.root !== undefined || (this.parentElement?.isConnected ?? false)
    );
  }
  get children() {
    return this.childNodes.filter((node) => node.nodeType === 1);
  }
  get childElementCount() {
    return this.children.length;
  }
  getRootNode(): object | undefined {
    return this.parentElement?.getRootNode() ?? this.root;
  }
  matches() {
    return true;
  }
  querySelectorAll() {
    return [];
  }
  setAttribute(name: string, value: string) {
    this.attributes.set(name, value);
  }
  getAttribute(name: string) {
    return this.attributes.get(name) ?? null;
  }
  append(...nodes: NodeFixture[]) {
    for (const node of nodes) {
      node.remove();
      node.parentElement = this;
      this.childNodes.push(node);
    }
  }
  replaceChildren(...nodes: NodeFixture[]) {
    for (const node of this.childNodes) node.parentElement = null;
    this.childNodes = [];
    this.append(...nodes);
  }
  remove() {
    const parent = this.parentElement;
    if (!parent) return;
    parent.childNodes.splice(parent.childNodes.indexOf(this), 1);
    this.parentElement = null;
  }
}

function mountedBridge(page: { widthPx: number; heightPx: number }) {
  const document = {
    documentElement: new NodeFixture(""),
    importNode: () => new NodeFixture("drawing"),
  };
  const checked = new Set<NodeFixture>();
  const indexed = new Set<NodeFixture>();
  const api = runInNewContext(`${bridge}\nZugumiSurimono`, {
    document,
    DOMParser: class {
      parseFromString() {
        return { documentElement: new NodeFixture("canonical") };
      }
    },
    getComputedStyle: () => ({ zoom: "1" }),
    surimonoCheckedDiagrams: checked,
    surimonoRenderedDiagrams: indexed,
    Zugumi: {
      surimonoPaper: (width: number, height: number) => ({
        widthPt: width / 1.25,
        heightPt: height / 1.25,
      }),
      renderDiagram: async ({
        source,
        paper,
      }: {
        source: string;
        paper: object;
      }) => ({
        ok: true,
        source,
        paper,
        svg: "<svg/>",
        placement: { after: { widthPt: 60, heightPt: 100 } },
      }),
    },
  });
  function startDrawing(source: string) {
    const block = new NodeFixture("", 1, document, Math.floor(page.widthPx));
    const pre = new NodeFixture(source);
    block.append(pre);
    return { block, pre, pending: api.renderBlock(pre, page) };
  }
  async function draw(source: string) {
    const { block, pre, pending } = startDrawing(source);
    const attempt = await pending;
    expect(attempt.ok).toBe(true);
    expect(attempt.result.paper).toEqual({
      widthPt: Math.floor(page.widthPx) / 1.25,
      heightPt: (page.heightPx - 2) / 1.25,
    });
    return { block, pre, svg: attempt.svg as NodeFixture, attempt };
  }
  function loseFirstStrip(svg: NodeFixture, block: NodeFixture) {
    // Match the pinned paginator's association, then mimic a stale first band.
    const canonical = new NodeFixture("canonical");
    const second = new NodeFixture("remaining band");
    svg.surimonoWhole = canonical;
    second.surimonoWhole = canonical;
    checked.add(second);
    indexed.add(second);
    block.append(second);
    svg.remove();
    return second;
  }
  return { api, checked, indexed, draw, startDrawing, loseFirstStrip };
}

const papers = [
  ["A4", 180, 267],
  ["A5", 118, 180],
] as const;

for (const [paper, widthMM, heightMM] of papers) {
  for (const edit of ["none", "text", "comment", "mixed"] as const) {
    test(`${paper} stale strip preserves ${edit} host edits and sibling drawing ownership`, async () => {
      const environment = mountedBridge({
        widthPx: (widthMM * 72 * 1.25) / 25.4,
        heightPx: (heightMM * 72 * 1.25) / 25.4,
      });
      const original = "flowchart TD\nA[Draft] --> B[Proof]";
      const failed = await environment.draw(original);
      const sibling = await environment.draw("flowchart LR\nC --> D");
      const orphan = environment.loseFirstStrip(failed.svg, failed.block);
      const external = [
        ...(["text", "mixed"].includes(edit)
          ? [new NodeFixture("host text edit", 3)]
          : []),
        ...(["comment", "mixed"].includes(edit)
          ? [new NodeFixture("host comment edit", 8)]
          : []),
      ];
      failed.block.append(...external);
      const report = environment.api.finishPlacement(failed.attempt);
      expect(report).toMatchObject({
        ok: false,
        source: original,
        strips: 0,
        additionalScale: null,
        diagnostics: [{ code: "host.stale-placement", path: "svg" }],
      });
      // Verify node identity, not just matching text, and unaffected siblings.
      const retained = external.length ? external : [failed.pre];
      expect(failed.block.childNodes.length).toBe(retained.length);
      expect(
        retained.every((node, i) => failed.block.childNodes[i] === node),
      ).toBe(true);
      expect(orphan.parentElement).toBeNull();
      expect(sibling.block.childNodes[0]).toBe(sibling.svg);
      for (const registry of [environment.checked, environment.indexed]) {
        expect([...registry]).toEqual([sibling.svg]);
      }
      // A second notification must not restore or delete anything again.
      expect(
        environment.api.finishPlacement(failed.attempt).diagnostics[0].code,
      ).toBe("host.stale-placement");
      expect(
        retained.every((node, i) => failed.block.childNodes[i] === node),
      ).toBe(true);
    });
  }
}

for (const [paper, widthMM, heightMM] of papers) {
  for (const edit of ["text", "comment", "mixed"] as const) {
    test(`${paper} async mount preserves a ${edit} host edit added beside the source`, async () => {
      const environment = mountedBridge({
        widthPx: (widthMM * 72 * 1.25) / 25.4,
        heightPx: (heightMM * 72 * 1.25) / 25.4,
      });
      const sibling = await environment.draw("flowchart LR\nC --> D");
      const source = "flowchart TD\nA[Draft] --> B[Proof]";
      const target = environment.startDrawing(source);
      // The provider returns asynchronously. The original PRE remains attached
      // and unchanged while the host inserts independent content beside it.
      expect(target.pre.parentElement).toBe(target.block);
      const external = [
        ...(edit !== "comment" ? [new NodeFixture("host text edit", 3)] : []),
        ...(edit !== "text" ? [new NodeFixture("host comment edit", 8)] : []),
      ];
      target.block.append(...external);
      const report = await target.pending;
      // In particular, the host's actual text and Comment nodes must still be
      // connected, not recreated from content or deleted by replaceChildren.
      expect(
        external.every((node) => node.parentElement === target.block),
      ).toBe(true);
      expect(target.block.childNodes[0]).toBe(target.pre);
      expect(target.block.childNodes.length).toBe(1 + external.length);
      for (const [index, node] of external.entries()) {
        expect(target.block.childNodes[index + 1]).toBe(node);
      }
      expect(report).toMatchObject({
        ok: false,
        source,
        diagnostics: [{ code: "host.source-changed", path: "source" }],
      });
      for (const registry of [environment.checked, environment.indexed]) {
        expect([...registry]).toEqual([sibling.svg]);
      }
    });
  }
}

for (const [paper, widthMM, heightMM] of papers) {
  for (const root of ["same", "different"] as const) {
    test(`${paper} in-flight block move to ${root} connected root`, async () => {
      const environment = mountedBridge({
        widthPx: (widthMM * 72 * 1.25) / 25.4,
        heightPx: (heightMM * 72 * 1.25) / 25.4,
      });
      const sibling = await environment.draw("flowchart LR\nC --> D");
      const source = "flowchart TD\nA[Draft] --> B[Proof]";
      const target = environment.startDrawing(source);
      const original = target.pre.getRootNode();
      expect(original).toBeDefined();
      const destination = new NodeFixture(
        "",
        1,
        root === "same" ? original : {},
      );
      destination.append(target.block);
      expect(target.pre.isConnected).toBe(true);
      expect(target.pre.parentElement).toBe(target.block);
      expect(target.block.childNodes[0]).toBe(target.pre);
      expect(target.pre.getRootNode() === original).toBe(root === "same");
      const report = await target.pending;
      if (root === "different") {
        expect(target.block.childNodes[0]).toBe(target.pre);
        expect(report).toMatchObject({
          ok: false,
          source,
          diagnostics: [{ code: "host.source-changed", path: "source" }],
        });
        for (const registry of [environment.checked, environment.indexed]) {
          expect([...registry]).toEqual([sibling.svg]);
        }
      } else {
        expect(report.ok).toBe(true);
        expect(target.block.childNodes[0]).toBe(report.svg);
        for (const registry of [environment.checked, environment.indexed]) {
          expect([...registry]).toEqual([sibling.svg, report.svg]);
        }
      }
    });
  }
}
