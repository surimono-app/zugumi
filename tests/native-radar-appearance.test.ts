import { expect, test } from "bun:test";
import {
  applyStockRadarAppearance,
  canClarifyRadarSeries,
  clarifyStockRadarSeries,
} from "../src/native-radar-appearance";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

const source =
  'radar-beta\n axis A, B, C\n curve a["Before"]{1,2,3}\n curve b["After"]{2,3,4}';
const request = {
  type: "radar-beta",
  source,
  engine: "print",
  automatic: true,
  explicitAppearance: false,
  paper: paperPreset("A5"),
  theme: defaults,
};

test("admit only automatic stock A5 radar with two plain series", () => {
  expect(canClarifyRadarSeries(request)).toBe(true);
  for (const change of [
    { type: "sankey-beta" },
    { engine: "mermaid" },
    { automatic: false },
    { explicitAppearance: true },
    { paper: paperPreset("A4") },
    { paper: paperPreset("A5", 15, 0.9) },
    { theme: { ...defaults, colors: { ...defaults.colors, ink: "#171717" } } },
    { source: `\n%%{init:{}}%%\n${source}` },
    { source: `${source}\n style a fill:#999` },
    { source: `${source}\n curve c["Test"]{2,3,4}` },
  ]) {
    const ctl = { ...request, ...change };
    expect(canClarifyRadarSeries(ctl)).toBe(false);
    expect(applyStockRadarAppearance("original bytes", ctl)).toBe(
      "original bytes",
    );
  }
});

class Mark {
  readonly namespaceURI = "http://www.w3.org/2000/svg";
  constructor(
    public localName: string,
    public attrs: Record<string, string> = {},
    public children: Mark[] = [],
    public textContent = "",
  ) {}
  getAttribute(name: string) {
    return this.attrs[name] ?? null;
  }
  setAttribute(name: string, value: string) {
    this.attrs[name] = value;
  }
  hasAttribute(name: string) {
    return Object.hasOwn(this.attrs, name);
  }
  querySelectorAll(selector: string) {
    const match = /\[class\*="([^"]+)"\]/u.exec(selector);
    if (!match) throw new Error(selector);
    const pick = (mark: Mark): Mark[] => [
      ...(mark.attrs.class?.includes(match[1]) ? [mark] : []),
      ...mark.children.flatMap(pick),
    ];
    return this.children.flatMap(pick);
  }
  matches(selector: string) {
    if (selector.includes("[opacity]") && this.hasAttribute("opacity"))
      return true;
    if (selector.includes("[style]") && this.hasAttribute("style")) return true;
    return false;
  }
  querySelector(selector: string): Mark | null {
    for (const child of this.children) {
      if (child.matches(selector)) return child;
      const match = child.querySelector(selector);
      if (match) return match;
    }
    return null;
  }
}

function drawing() {
  const series = ["rgb(191, 191, 191)", "rgb(159, 165, 169)"];
  const paint = (i: number, rule: string, width: number) => ({
    "data-zg-rule": rule,
    stroke: series[i],
    fill: series[i],
    "fill-opacity": "0.5",
    "stroke-width": `${width}px`,
  });
  const curves = series.map(
    (_, i) =>
      new Mark("path", {
        class: `radarCurve-${i}`,
        d: `M0,0L0,${i + 4}L5,10Z`,
        ...paint(i, "line", 2),
      }),
  );
  const boxes = series.map(
    (_, i) =>
      new Mark("rect", {
        class: `radarLegendBox-${i}`,
        width: "12",
        height: "12",
        ...paint(i, "shape", 1),
      }),
  );
  const legend = boxes.map(
    (b, i) =>
      new Mark("g", { transform: `translate(159.375, ${-159.375 + 20 * i})` }, [
        b,
        new Mark(
          "text",
          { class: "radarLegendText" },
          [],
          i ? "After" : "Before",
        ),
      ]),
  );
  const plot = new Mark("g", { transform: "translate(212.5, 212.5)" }, [
    ...Array.from(
      { length: 5 },
      () => new Mark("circle", { class: "radarGraticule" }),
    ),
    ...curves,
    ...legend,
    new Mark("text", { class: "radarTitle" }, [], "Readiness"),
  ]);
  const root = new Mark(
    "svg",
    {
      "aria-roledescription": "radar",
      fill: "rgb(32, 35, 38)",
      viewBox: "0 -3.8 425 428.8",
    },
    [
      new Mark("rect", { "data-zg-role": "paper", fill: "rgb(255, 255, 255)" }),
      new Mark("g"),
      plot,
    ],
  );
  return { root, plot, curves, boxes, legend };
}

const apply = (root: Mark) =>
  clarifyStockRadarSeries(root as unknown as Element);

test("only matching series and legend strokes change; literal data and paper stay", () => {
  const { root, curves, boxes } = drawing();
  const before = JSON.stringify(root);
  const original = [curves[0], boxes[0], curves[1], boxes[1]].map((e) => ({
    ...e.attrs,
  }));
  expect(apply(root)).toBe(true);
  expect(curves.map((e) => e.attrs.stroke)).toEqual(["#303437", "#515a61"]);
  expect(boxes.map((e) => e.attrs.stroke)).toEqual(["#303437", "#515a61"]);
  expect(curves[1].attrs["stroke-dasharray"]).toBe("5 3");
  expect(boxes[1].attrs["stroke-dasharray"]).toBe("5 3");
  expect(apply(root)).toBe(false);
  for (const [i, element] of [
    curves[0],
    boxes[0],
    curves[1],
    boxes[1],
  ].entries()) {
    element.attrs.stroke = original[i].stroke;
    delete element.attrs["stroke-dasharray"];
  }
  expect(JSON.stringify(root)).toBe(before);
});

test("refuse coincident or unpaired series, custom paint, effects and swapped legend", () => {
  for (const alter of [
    ({ root }: ReturnType<typeof drawing>) => {
      root.attrs.style = "stroke:#000";
    },
    ({ curves }: ReturnType<typeof drawing>) => {
      curves[1].attrs.d = curves[0].attrs.d;
    },
    ({ curves }: ReturnType<typeof drawing>) => {
      curves[1].attrs["stroke-dasharray"] = "3";
    },
    ({ curves }: ReturnType<typeof drawing>) => {
      curves[0].attrs["stroke-opacity"] = "0.7";
    },
    ({ boxes }: ReturnType<typeof drawing>) => {
      boxes[1].attrs.fill = "#aaa";
    },
    ({ boxes }: ReturnType<typeof drawing>) => {
      boxes[0].attrs["stroke-width"] = "2px";
    },
    ({ legend }: ReturnType<typeof drawing>) => {
      legend[1].children[0].attrs.class = "radarLegendBox-0";
    },
    ({ legend }: ReturnType<typeof drawing>) => {
      legend[1].children[1].textContent = "Before";
    },
    ({ plot }: ReturnType<typeof drawing>) => {
      plot.children.unshift(new Mark("path", { class: "radarCurve-2" }));
    },
    ({ plot }: ReturnType<typeof drawing>) => {
      [plot.children[7], plot.children[8]] = [
        plot.children[8],
        plot.children[7],
      ];
    },
  ]) {
    const sample = drawing();
    alter(sample);
    const before = JSON.stringify(sample.root);
    expect(apply(sample.root)).toBe(false);
    expect(JSON.stringify(sample.root)).toBe(before);
  }
});

test("root-only and descendant effects are separate DOM scopes", () => {
  for (const key of ["opacity", "style"]) {
    const { root } = drawing();
    root.attrs[key] = key === "opacity" ? "0.75" : "opacity: 0.75";
    const selector = `[${key}]`;
    expect(root.matches(selector)).toBe(true);
    expect(root.querySelector(selector)).toBeNull();
    const before = JSON.stringify(root);
    expect(apply(root)).toBe(false);
    expect(JSON.stringify(root)).toBe(before);
  }
  const { root, plot } = drawing();
  plot.attrs.opacity = "0.55";
  expect(root.matches("[opacity]")).toBe(false);
  expect(root.querySelector("[opacity]")).toBe(plot);
  const before = JSON.stringify(root);
  expect(apply(root)).toBe(false);
  expect(JSON.stringify(root)).toBe(before);
});
