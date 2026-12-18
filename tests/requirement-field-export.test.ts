import { expect, test } from "bun:test";
import { serializeRequirementFields } from "../src/engines/requirement-fields";

const xml = "http://www.w3.org/XML/1998/namespace";
const scaleAttr = "data-zg-native-scale";
type Attributes = Record<string, string>;

// The frozen group and run structure shared by the two pinned browsers.
class ElementStub {
  parentElement?: ElementStub;
  namespaceURI = "http://www.w3.org/2000/svg";
  constructor(
    public localName: string,
    public attrs: Attributes = {},
    public children: ElementStub[] = [],
    public content = "",
  ) {
    for (const c of children) c.parentElement = this;
  }
  get parentNode() {
    return this.parentElement;
  }
  get firstElementChild() {
    return this.children[0];
  }
  get lastElementChild() {
    return this.children.at(-1);
  }
  get childNodes(): (ElementStub | { nodeType: number })[] {
    return [...(this.content ? [{ nodeType: 3 }] : []), ...this.children];
  }
  get firstChild(): ElementStub | { nodeType: number } | undefined {
    return this.childNodes[0];
  }
  get textContent(): string {
    return this.content + this.children.map((el) => el.textContent).join("");
  }
  get attributes() {
    return Object.keys(this.attrs);
  }
  getAttribute(n: string) {
    return this.attrs[n] ?? null;
  }
  hasAttribute(n: string) {
    return Object.hasOwn(this.attrs, n);
  }
  hasAttributeNS(ns: string, n: string) {
    return ns === xml && this.hasAttribute(`xml:${n}`);
  }
  getAttributeNS(ns: string, n: string) {
    return ns === xml ? this.getAttribute(`xml:${n}`) : null;
  }
  setAttributeNS(ns: string, n: string, v: string) {
    if (ns !== xml) throw Error("Unexpected namespace");
    this.attrs[n] = v;
  }
  removeAttributeNS(ns: string, n: string) {
    if (ns === xml) delete this.attrs[`xml:${n}`];
  }
  querySelectorAll(selector: string): ElementStub[] {
    const matches = (el: ElementStub) =>
      selector.split(",").some((raw) => {
        const s = raw.trim();
        return (
          s === el.localName ||
          (s === ".node" && el.attrs.class === "node default") ||
          (s.startsWith("[") && el.hasAttribute(s.slice(1, -1)))
        );
      });
    return this.children.flatMap((el) => [
      ...(matches(el) ? [el] : []),
      ...el.querySelectorAll(selector),
    ]);
  }
  querySelector(s: string) {
    return this.querySelectorAll(s)[0];
  }
  toJSON(): unknown {
    return [this.localName, this.attrs, this.content, this.children];
  }
}
function fixture(scale: string) {
  const el = (
    name: string,
    attrs: Attributes = {},
    children: ElementStub[] = [],
    content = "",
  ) => new ElementStub(name, attrs, children, content);
  const run = (text: string) =>
    el(
      "tspan",
      {
        "font-style": "normal",
        class: "text-inner-tspan",
        "font-weight": "400",
        "text-anchor": "start",
        [scaleAttr]: scale,
      },
      [],
      text,
    );
  const words = ["Type:", " unit", " test"].map(run);
  const row = el(
    "tspan",
    {
      class: "text-outer-tspan row",
      x: "0",
      y: "-0.1em",
      dy: "1.1em",
      "text-anchor": "start",
      [scaleAttr]: scale,
    },
    words,
  );
  const owner = el(
    "text",
    {
      y: "-10.1",
      "data-zg-role": "node",
      [scaleAttr]: scale,
      display: "block",
      "font-size": "12px",
      "white-space": "nowrap",
    },
    [row],
  );
  const group = el("g", {}, [el("rect", { class: "background" }), owner]);
  const field = el(
    "g",
    {
      class: "label",
      color: "rgb(32, 35, 38)",
      transform: "translate(-12, 14.5)",
    },
    [group],
  );
  const rule = el("path", { "data-zg-rule": "line", [scaleAttr]: scale });
  const heading = el("text", { [scaleAttr]: scale }, [], "Dock");
  const node = el(
    "g",
    {
      class: "node default",
      "data-look": "classic",
      id: "dock",
      transform: "translate(10, 20)",
    },
    [
      el("g", { class: "basic label-container outer-path" }, [rule]),
      el("g", { class: "label" }, [], "<<Element>>"),
      el("g", { class: "label" }, [heading]),
      field,
      el("g", { class: "divider" }),
    ],
  );
  const extra = el("g", { [scaleAttr]: scale });
  const root = el(
    "svg",
    {
      class: "requirementDiagram",
      "aria-roledescription": "requirement",
      "white-space": "normal",
      "word-spacing": "0px",
      "letter-spacing": "normal",
    },
    [
      el("g", {}, [
        el("g", { class: "root" }, [el("g", { class: "nodes" }, [node])]),
      ]),
      extra,
    ],
  );
  return { root, rule, extra, heading, group, field, row, words, owner };
}
const fields = new Map([["Dock", ["<<Element>>", "Type: unit test"]]]);
const serialize = (
  s: ReturnType<typeof fixture>,
  serializer = { serializeToString: () => JSON.stringify(s.root) },
) =>
  serializeRequirementFields(
    s.root as unknown as SVGSVGElement,
    fields,
    serializer,
  );

test.each(["1", "0.9999999999999999"])(
  "mark only receiving runs with one consistent scale %s",
  (scale) => {
    const s = fixture(scale);
    const source = JSON.stringify(s.root);
    const result = serialize(s);
    expect(result.match(/"xml:space":"preserve"/gu)).toHaveLength(2);
    expect(result.replaceAll(',"xml:space":"preserve"', "")).toBe(source);
    expect(s.words[0].hasAttributeNS(xml, "space")).toBe(false);
    expect(serialize(s)).toBe(result);
  },
);

test("reject nonuniform, missing or alternate scales even outside the fields", () => {
  for (const target of [
    "root",
    "extra",
    "rule",
    "heading",
    "owner",
    "row",
  ] as const) {
    for (const scale of [
      "0.9999999999999999",
      "1.0",
      "0.99",
      "NaN",
      "Infinity",
      "",
    ]) {
      const s = fixture("1");
      s[target].attrs[scaleAttr] = scale;
      if (!scale && target !== "root" && target !== "extra")
        delete s[target].attrs[scaleAttr];
      const before = JSON.stringify(s.root);
      expect(serialize(s)).toBe(before);
      expect(JSON.stringify(s.root)).toBe(before);
    }
  }
});
test("preserve authored text, explicit spacing, nested runs and transforms", () => {
  for (const edit of [
    (s: ReturnType<typeof fixture>) => {
      s.words[1].content = "  unit";
    },
    (s: ReturnType<typeof fixture>) => {
      s.words[2].attrs.dx = "1";
    },
    (s: ReturnType<typeof fixture>) => {
      s.words[2].children.push(new ElementStub("tspan"));
    },
    (s: ReturnType<typeof fixture>) => {
      s.root.attrs["word-spacing"] = "2px";
    },
    (s: ReturnType<typeof fixture>) => {
      s.root.attrs["letter-spacing"] = "-1px";
    },
    (s: ReturnType<typeof fixture>) => {
      s.group.attrs.transform = "scale(1)";
    },
    (s: ReturnType<typeof fixture>) => {
      s.field.attrs.transform = "rotate(5)";
    },
    (s: ReturnType<typeof fixture>) => {
      s.field.attrs["xml:space"] = "default";
    },
    (s: ReturnType<typeof fixture>) => {
      s.heading.content = "Other";
    },
  ]) {
    const s = fixture("1");
    edit(s);
    const before = JSON.stringify(s.root);
    expect(serialize(s)).toBe(before);
    expect(JSON.stringify(s.root)).toBe(before);
  }
});

test.each(["write", "serialize"])(
  "return the original export and restore every receiving attribute on %s failure",
  (failure) => {
    const s = fixture("1");
    const original = JSON.stringify(s.root);
    if (failure === "write")
      s.words[2].setAttributeNS = (_ns, name, value) => {
        s.words[2].attrs[name] = value;
        throw Error("After write");
      };
    let calls = 0;
    const output = serialize(s, {
      serializeToString: () => {
        if (++calls > 1 && failure === "serialize") throw Error("Serialize");
        return JSON.stringify(s.root);
      },
    });
    expect(output).toBe(original);
    expect(JSON.stringify(s.root)).toBe(original);
  },
);
