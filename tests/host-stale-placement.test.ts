import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const bridge = readFileSync(
  new URL("../integration/surimono/bridge.js", import.meta.url),
  "utf8",
);

// Simulate only DOM ownership and a fixed placement outcome. Actual page
// dimensions, transforms, glyphs and pagination remain browser checks.
class NodeFixture {
  parentElement: NodeFixture | null = null;
  childNodes: NodeFixture[] = [];
  surimonoWhole?: NodeFixture;
  style = {
    cssText: "",
    width: "",
    maxWidth: "",
    height: "",
    setProperty() {},
  };
  viewBox = { baseVal: { x: 0, y: 0, width: 60, height: 100 } };

  getScreenCTM() {
    return { a: 1, b: 0, c: 0, d: 1 };
  }
  getBoundingClientRect() {
    return { left: 0, right: 75, width: 75, height: 125 };
  }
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
  replaceWith(node: NodeFixture) {
    const parent = this.parentElement;
    if (!parent) return;
    node.remove();
    const index = parent.childNodes.indexOf(this);
    parent.childNodes.splice(index, 1, node);
    this.parentElement = null;
    node.parentElement = parent;
  }
  remove() {
    const parent = this.parentElement;
    if (!parent) return;
    parent.childNodes.splice(parent.childNodes.indexOf(this), 1);
    this.parentElement = null;
  }
}

function mountedBridge(
  page: { widthPx: number; heightPx: number },
  { proofFails = false } = {},
) {
  const document = {
    documentElement: new NodeFixture(""),
    importNode: () => new NodeFixture("drawing"),
    createElementNS: () => new NodeFixture("reference"),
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
        stalePlacementReconciled: true, // A provider result is not cleanup evidence.
      }),
      inspectPlacement: () => ({
        ok: !proofFails,
        stalePlacementReconciled: true,
        diagnostics: proofFails
          ? [
              {
                code: "paper.overflow",
                path: "paper.widthPt",
                stalePlacementReconciled: true,
              },
            ]
          : [],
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
      expect(report.stalePlacementReconciled).toBe(true);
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
      const repeated = environment.api.finishPlacement(failed.attempt);
      expect(repeated.diagnostics[0].code).toBe("host.stale-placement");
      expect("stalePlacementReconciled" in repeated).toBe(false);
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

for (const [paper, widthMM, heightMM] of papers) {
  const size = {
    widthPx: (widthMM * 72 * 1.25) / 25.4,
    heightPx: (heightMM * 72 * 1.25) / 25.4,
  };
  test(`${paper} foreign or copied attempt cannot claim stale reconciliation`, async () => {
    const local = mountedBridge(size);
    const foreign = mountedBridge(size);
    const own = await local.draw("flowchart TD\nA --> B");
    const other = await foreign.draw("flowchart TD\nC --> D");
    const copied = { ...own.attempt, stalePlacementReconciled: true };
    for (const attempt of [copied, other.attempt]) {
      const report = local.api.finishPlacement(attempt);
      expect(report).toMatchObject({
        ok: false,
        diagnostics: [{ code: "host.stale-placement", path: "svg" }],
      });
      expect("stalePlacementReconciled" in report).toBe(false);
      expect(own.block.childNodes[0]).toBe(own.svg);
      expect(other.block.childNodes[0]).toBe(other.svg);
      expect([...local.checked]).toEqual([own.svg]);
      expect([...local.indexed]).toEqual([own.svg]);
      expect([...foreign.checked]).toEqual([other.svg]);
      expect([...foreign.indexed]).toEqual([other.svg]);
    }
  });

  test(`${paper} replacement of the mounted SVG cannot claim reconciliation`, async () => {
    const environment = mountedBridge(size);
    const own = await environment.draw("flowchart TD\nA --> B");
    const sibling = await environment.draw("flowchart TD\nC --> D");
    const originalAttempt = own.attempt;
    originalAttempt.svg = sibling.svg;
    const rejected = environment.api.finishPlacement(originalAttempt);
    expect(own.attempt).toBe(originalAttempt);
    expect(own.block.childNodes[0]).toBe(own.svg);
    expect(sibling.block.childNodes[0]).toBe(sibling.svg);
    for (const registry of [environment.checked, environment.indexed]) {
      expect([...registry]).toEqual([own.svg, sibling.svg]);
    }
    expect(rejected).toMatchObject({
      ok: false,
      diagnostics: [{ code: "host.stale-placement", path: "svg" }],
    });
    expect("stalePlacementReconciled" in rejected).toBe(false);

    // Refusing the mismatch does not retire the real attempt. The same object
    // can still reconcile its actual original and remaining band once.
    originalAttempt.svg = own.svg;
    const orphan = environment.loseFirstStrip(own.svg, own.block);
    const valid = environment.api.finishPlacement(originalAttempt);
    expect(valid.stalePlacementReconciled).toBe(true);
    expect(own.block.childNodes[0]).toBe(own.pre);
    expect(orphan.isConnected).toBe(false);
    expect(sibling.block.childNodes[0]).toBe(sibling.svg);
    for (const registry of [environment.checked, environment.indexed]) {
      expect([...registry]).toEqual([sibling.svg]);
    }
    const repeated = environment.api.finishPlacement(originalAttempt);
    expect("stalePlacementReconciled" in repeated).toBe(false);
  });

  for (const proofFails of [false, true]) {
    test(
      paper +
        " nonstale placement cannot inherit provider cleanup metadata (" +
        String(proofFails) +
        ")",
      async () => {
        const environment = mountedBridge(size, { proofFails });
        const mounted = await environment.draw("flowchart TD\nA --> B");
        expect(mounted.attempt.result.stalePlacementReconciled).toBe(true);
        const report = environment.api.finishPlacement(mounted.attempt);
        expect(report.ok).toBe(!proofFails);
        expect(
          report.diagnostics.map(({ code }: { code: string }) => code),
        ).toEqual(proofFails ? ["paper.overflow"] : []);
        expect("stalePlacementReconciled" in report).toBe(false);
        expect(mounted.block.childNodes[0]).toBe(
          proofFails ? mounted.pre : mounted.svg,
        );
        expect([...environment.checked]).toEqual(
          proofFails ? [] : [mounted.svg],
        );
        expect([...environment.indexed]).toEqual(
          proofFails ? [] : [mounted.svg],
        );
      },
    );
  }
}
