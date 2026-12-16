import { expect, test } from "bun:test";
import {
  applyStockGitAppearance,
  canOutlineGitCommits,
  outlineGitCommits,
} from "../src/native-git-appearance";
import { paperPreset } from "../src/paper";
import { defaults } from "../src/theme/presets";

const source =
  'gitGraph\n commit id: "base"\n branch api\n checkout api\n commit id: "work"\n checkout main\n merge api id: "ship"';
const request = {
  type: "gitGraph",
  source,
  engine: "print",
  automatic: true,
  explicitAppearance: false,
  paper: paperPreset("A5"),
  theme: defaults,
};

test("only plain automatic stock A5 history without tags", () => {
  expect(canOutlineGitCommits(request)).toBe(true);
  for (const change of [
    { type: "flowchart" },
    { engine: "mermaid" },
    { automatic: false },
    { explicitAppearance: true },
    { paper: paperPreset("A4") },
    { paper: paperPreset("A5", 15, 0.9) },
    { theme: { ...defaults, colors: { ...defaults.colors, rule: "#383838" } } },
    { theme: { ...defaults, sizes: { ...defaults.sizes, rulePt: 0.8 } } },
    { theme: { ...defaults, requiredProperties: ["colors.rule"] } },
    { source: `%%{init:{}}%%\n${source}` },
    { source: source.replace("gitGraph", "gitGraph TB:") },
    { source: `${source} tag: "release"` },
    { source: `${source} type: REVERSE` },
    { source: `${source}\n style base fill:#000` },
    { source: `${source}\n cherry-pick id: 1` },
  ]) {
    const control = { ...request, ...change };
    expect(canOutlineGitCommits(control)).toBe(false);
    expect(applyStockGitAppearance("original bytes", control)).toBe(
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
  ) {}
  getAttribute(name: string) {
    return this.attrs[name] ?? null;
  }
  setAttribute(name: string, value: string) {
    this.attrs[name] = value;
  }
  getAttributeNames() {
    return Object.keys(this.attrs);
  }
  hasAttribute(name: string) {
    return Object.hasOwn(this.attrs, name);
  }
  querySelectorAll(selector: string): Mark[] {
    if (selector !== "*") throw Error(selector);
    return this.children.flatMap((node) => [
      node,
      ...node.querySelectorAll("*"),
    ]);
  }
}

const grey = "rgb(191, 191, 191)",
  slate = "rgb(159, 165, 169)",
  white = "rgb(255, 255, 255)";
function sample() {
  const marker = (name: string, x: number, y: number, paint: string, r = 10) =>
    new Mark("circle", {
      class: `commit ${name}`,
      cx: String(x),
      cy: String(y),
      r: String(r),
      "data-zg-rule": "shape",
      "data-zg-native-scale": "1",
      fill: paint,
      stroke: paint,
      "stroke-width": "1px",
    });
  const branch = (d: string, lane: number, paint: string) =>
    new Mark("path", {
      d,
      class: `arrow arrow${lane}`,
      "data-zg-rule": "line",
      "data-zg-native-scale": "1",
      fill: "none",
      stroke: paint,
      "stroke-width": "8px",
      "stroke-linecap": "round",
    });
  const base = marker("base commit0", 10, -2, grey);
  const work = marker("work commit1", 60, 48, slate);
  const end = marker("ship commit0", 110, -2, grey);
  const cutout = marker("commit-merge ship commit0", 110, -2, white, 6);
  const circles = new Mark("g", { class: "commit-bullets" }, [
    base,
    work,
    end,
    cutout,
  ]);
  const fork = branch(
    "M 10 -2 L 10 28 A 20 20, 0, 0, 0, 30 48 L 60 48",
    1,
    slate,
  );
  const main = branch("M 10 -2 L 110 -2", 0, grey);
  const join = branch(
    "M 60 48 L 90 48 A 20 20, 0, 0, 0, 110 28 L 110 -2",
    1,
    slate,
  );
  const arrows = new Mark("g", { class: "commit-arrows" }, [fork, main, join]);
  const labels = new Mark("g", { class: "commit-labels" }, [
    new Mark("rect", {
      class: "commit-label-bkg",
      opacity: "0.5",
      fill: "rgb(226, 228, 229)",
    }),
  ]);
  const rail = new Mark("line", {
    x1: "0",
    y1: "-2",
    x2: "250",
    y2: "-2",
    class: "branch branch0",
    "data-zg-rule": "line",
    "data-zg-native-scale": "1",
    stroke: "rgb(48, 52, 55)",
    "stroke-width": "1px",
    "stroke-dasharray": "2px",
  });
  const paper = new Mark("rect", {
    "data-zg-role": "paper",
    x: "-59.5",
    y: "-22.5",
    width: "317.5",
    height: "163",
    fill: white,
    "font-size": "12px",
  });
  const root = new Mark(
    "svg",
    {
      "aria-roledescription": "gitGraph",
      viewBox: "-59.5 -22.5 317.5 163",
      "stroke-dashoffset": "0px",
      "stroke-linecap": "butt",
      "stroke-linejoin": "miter",
      fill: "rgb(32, 35, 38)",
      stroke: "none",
      "stroke-width": "1px",
      "stroke-opacity": "1",
      "stroke-dasharray": "none",
      "fill-opacity": "1",
      "paint-order": "normal",
    },
    [
      paper,
      new Mark("g"),
      new Mark("defs"),
      new Mark("g", { class: "commit-bullets" }),
      new Mark("g", { class: "commit-labels" }),
      new Mark("g", {}, [rail]),
      arrows,
      circles,
      labels,
    ],
  );
  return {
    root,
    rail,
    paper,
    arrows,
    circles,
    base,
    work,
    end,
    cutout,
    fork,
    join,
    main,
    labels,
  };
}

const apply = (root: Mark) => outlineGitCommits(root as unknown as Element);

test("only matching line endpoints receive an outline; preserve merge holes and every other attribute", () => {
  const { root, base, work, end, cutout } = sample();
  const before = JSON.stringify(root);
  expect(apply(root)).toBe(true);
  expect([base, work, end, cutout].map((node) => node.attrs.stroke)).toEqual([
    "#303437",
    "#303437",
    "#303437",
    white,
  ]);
  expect(apply(root)).toBe(false);
  for (const node of [base, work, end]) node.attrs.stroke = node.attrs.fill;
  expect(JSON.stringify(root)).toBe(before);
});

test("an unrelated same-colour marker on the interior of a path is not an endpoint", () => {
  const { root, circles, base, end } = sample();
  const other = new Mark("circle", {
    ...base.attrs,
    class: "commit other commit0",
    cx: "60",
  });
  circles.children.push(other);
  expect(apply(root)).toBe(true);
  expect([base, other, end].map((m) => m.attrs.stroke)).toEqual([
    "#303437",
    grey,
    "#303437",
  ]);
});

test("foreign-colour endpoints are not affected", () => {
  const { root, arrows, base, work, end } = sample();
  arrows.children.splice(1, 1);
  expect(apply(root)).toBe(true);
  expect([base, work, end].map((node) => node.attrs.stroke)).toEqual([
    grey,
    "#303437",
    grey,
  ]);
});

test("reject the complete pass, without partial edits, for uncertain paint or geometry", () => {
  type Sample = ReturnType<typeof sample>;
  const cases: [keyof Sample, string, string][] = [
    ["root", "stroke-dashoffset", "3px"],
    ["root", "stroke-linecap", "round"],
    ["rail", "stroke-dashoffset", "3px"],
    ["rail", "stroke-linecap", "square"],
    ["rail", "stroke-width", "2px"],
    ["rail", "transform", "translate(3,0)"],
    ["paper", "width", "2"],
    ["paper", "transform", "translate(1,1)"],
    ["root", "opacity", "0.75"],
    ["root", "stroke-opacity", "0.5"],
    ["root", "style", "stroke:none"],
    ["root", "filter", "url(#x)"],
    ["arrows", "transform", "translate(5,0)"],
    ["circles", "stroke-width", "3px"],
    ["work", "stroke-opacity", "0.7"],
    ["work", "stroke-width", "2px"],
    ["end", "fill", "#999"],
    ["main", "stroke-width", "2px"],
    ["fork", "stroke-dasharray", "3 2"],
    ["join", "stroke", grey],
    ["join", "d", "M 60 48 L 111 -2"],
    ["cutout", "cy", "2"],
    ["cutout", "fill", slate],
  ];
  const alterations: ((s: Sample) => void)[] = [
    ...cases.map(([node, key, value]) => (s: Sample) => {
      s[node].attrs[key] = value;
    }),
    ({ paper, labels }) => {
      labels.children.push(new Mark("rect", { ...paper.attrs }));
    },
    ({ root }) => {
      root.children.push(new Mark("title"));
    },
    ({ root }) => {
      root.children.push(new Mark("desc"));
    },
    ({ labels }) => {
      labels.children.push(new Mark("style"));
    },
    ({ labels }) => {
      labels.children.push(new Mark("polygon", { class: "tag-label-bkg" }));
    },
    ({ labels }) => {
      labels.children[0].attrs.fill = "#cc2020";
    },
    ({ circles }) => {
      circles.children.push(new Mark("rect"));
    },
    ({ root }) => {
      root.children[3].children.push(new Mark("circle"));
    },
  ];
  for (const change of alterations) {
    const trial = sample();
    change(trial);
    const before = JSON.stringify(trial.root);
    expect(apply(trial.root)).toBe(false);
    expect(JSON.stringify(trial.root)).toBe(before);
  }
});
