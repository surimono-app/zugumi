import { expect, test } from "bun:test";
import {
  applyStockSankeyPaintOrder,
  canRaiseSankeyLabels,
  raiseStockSankeyLabelLayer,
} from "../src/native-sankey-paint-order";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

const svgNamespace = "http://www.w3.org/2000/svg";
const work = {
  type: "sankey-beta",
  source: "sankey-beta\nUnit,Retry,10\nRetry,Pass,10",
  engine: "print",
  automatic: true,
  explicitAppearance: false,
  paper: paperPreset("A5"),
  theme: defaults,
};

test("the paint-order pass is limited to automatic stock A5 printing", () => {
  expect(canRaiseSankeyLabels(work)).toBe(true);
  for (const option of [
    { type: "quadrantChart" },
    { engine: "mermaid" },
    { automatic: false },
    { explicitAppearance: true },
    { paper: paperPreset("A4") },
    { paper: paperPreset("A5", 12) },
    { paper: paperPreset("A5", 15, 0.9) },
    { theme: { ...defaults, colors: { ...defaults.colors, ink: "#000000" } } },
    { source: `%%{init:{}}%%\n${work.source}` },
    { source: `${work.source}\nstyle Retry fill:#111` },
  ]) {
    expect(canRaiseSankeyLabels({ ...work, ...option })).toBe(false);
    expect(
      applyStockSankeyPaintOrder("original bytes", { ...work, ...option }),
    ).toBe("original bytes");
  }
});

class Shape {
  readonly namespaceURI = svgNamespace;
  constructor(
    readonly localName: string,
    readonly attrs: Record<string, string> = {},
    public children: Shape[] = [],
    readonly textContent = "",
  ) {}
  get childNodes() {
    return this.children;
  }
  getAttribute(name: string) {
    return this.attrs[name] ?? null;
  }
  hasAttribute(name: string) {
    return this.getAttribute(name) !== null;
  }
  querySelector() {
    return null;
  }
  append(shape: Shape) {
    this.children = this.children.filter((child) => child !== shape);
    this.children.push(shape);
  }
}

const group = (name: string, children: Shape[]) =>
  new Shape("g", { class: name }, children);

function drawing() {
  const paper = new Shape("rect", { "data-zg-role": "paper" });
  const spacer = new Shape("g");
  const nodes = group("nodes", [group("node", []), group("node", [])]);
  const labels = group("node-labels", [
    new Shape(
      "text",
      { "data-zg-role": "node", x: "20", dy: "0em" },
      [],
      "処理 10",
    ),
    new Shape(
      "text",
      { "data-zg-role": "node", x: "40", dy: "0em" },
      [],
      "Retry 10",
    ),
  ]);
  const gradient = new Shape("linearGradient", { id: "ribbon" });
  const ribbon = new Shape("path", {
    stroke: "url(#ribbon)",
    d: "M0,0C1,0,1,4,4,4",
  });
  const links = new Shape(
    "g",
    { class: "links", fill: "none", "stroke-opacity": "0.5" },
    [group("link", [gradient, ribbon])],
  );
  const root = new Shape(
    "svg",
    { "aria-roledescription": "sankey", fill: "rgb(32, 35, 38)" },
    [paper, spacer, nodes, labels, links],
  );
  return { root, nodes, labels, links, ribbon };
}

const apply = (root: Shape) =>
  raiseStockSankeyLabelLayer(root as unknown as Element);

test("place the same label layer in front without changing a node or ribbon", () => {
  const { root, nodes, labels, links, ribbon } = drawing();
  const before = JSON.stringify([nodes, labels, links]);
  expect(apply(root)).toBe(true);
  expect(root.children[3]).toBe(links);
  expect(root.children[4]).toBe(labels);
  expect(links.children[0].children[1]).toBe(ribbon);
  expect(JSON.stringify([nodes, labels, links])).toBe(before);
  expect(apply(root)).toBe(false);
});

test("leave non-stock paint or an ambiguous overlay unchanged", () => {
  for (const alter of [
    ({ root }: ReturnType<typeof drawing>) =>
      root.children.push(new Shape("g")),
    ({ labels }: ReturnType<typeof drawing>) => {
      labels.attrs.opacity = "0.7";
    },
    ({ labels }: ReturnType<typeof drawing>) => {
      labels.attrs.transform = "scale(2)";
    },
    ({ labels }: ReturnType<typeof drawing>) => {
      labels.children[0].attrs.fill = "#123456";
    },
    ({ links }: ReturnType<typeof drawing>) => {
      links.attrs["stroke-opacity"] = "0.8";
    },
    ({ ribbon }: ReturnType<typeof drawing>) => {
      ribbon.attrs.stroke = "url(#unowned)";
    },
  ]) {
    const testDrawing = drawing();
    alter(testDrawing);
    const before = JSON.stringify(testDrawing.root);
    expect(apply(testDrawing.root)).toBe(false);
    expect(JSON.stringify(testDrawing.root)).toBe(before);
  }
});
