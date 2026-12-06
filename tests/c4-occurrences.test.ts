import { expect, test } from "bun:test";
import { c4OccurrencePlan, renderC4Occurrences } from "../src/c4-occurrences";
import type { MermaidInstance } from "../src/engines/types";

const source = `C4Dynamic
Container(api, "Order API", "Web", "Accept orders")
Container(stock, "Stock", "Service", "Reserve stock")
Container(pay, "Payment", "Adapter", "Reserve payment")
Rel(api, stock, "Reserve stock", "HTTP")
Rel(api, pay, "Reserve payment")
Rel(api, stock, "Commit stock")
UpdateLayoutConfig($c4ShapeInRow="1", $c4BoundaryInRow="1")`;

test("a bounded dynamic plan preserves every repeated call in source order", () => {
  const plan = c4OccurrencePlan(source);
  expect(plan?.shapes).toEqual(["api", "stock", "pay"]);
  expect(plan?.relations).toEqual([
    { from: "api", to: "stock", label: "Reserve stock", technology: "HTTP" },
    { from: "api", to: "pay", label: "Reserve payment", technology: "" },
    { from: "api", to: "stock", label: "Commit stock", technology: "" },
  ]);
  expect(
    c4OccurrencePlan(source.replace('"Commit stock"', '"Reserve stock"')),
  ).toBeDefined();
});

test("dynamic plans keep comments opaque and support quoted Unicode aliases", () => {
  const unicode = source
    .replaceAll("api", "注文")
    .replaceAll("stock,", '"在庫",')
    .replace("Rel(注文, pay", "Rel(\n%% api, stock, ignored\n注文, pay");
  expect(c4OccurrencePlan(unicode)?.relations[0].from).toBe("注文");
  expect(c4OccurrencePlan(unicode)?.relations[2].to).toBe("在庫");
});

test("an occurrence plan never substitutes for unique-pair native rendering", () => {
  expect(
    c4OccurrencePlan(source.replace('Rel(api, stock, "Commit stock")', "")),
  ).toBeUndefined();
});

test("node names, stereotypes and descriptions retain the provider's C4 vocabulary", () => {
  const plan = c4OccurrencePlan(`C4Dynamic
System(a, "Account", "Keep records")
Component(b, "Lookup", "Worker", "Look up records")
Rel(a, b, "First")
Rel(a, b, "Second")`);
  expect(plan?.nodes).toEqual([
    {
      alias: "a",
      name: "Account",
      stereotype: "[Software System]",
      description: "Keep records",
    },
    {
      alias: "b",
      name: "Lookup",
      stereotype: "[Component: Worker]",
      description: "Look up records",
    },
  ]);
});

test("unproved source forms retain the ordinary repeated-relation refusal", () => {
  const variants = [
    source.replace("C4Dynamic", "C4Context"),
    source.replace(
      'Rel(api, stock, "Commit stock")',
      'BiRel(api, stock, "Commit stock")',
    ),
    source.replace(
      'Rel(api, stock, "Commit stock")',
      'RelIndex(3, api, stock, "Commit stock")',
    ),
    source.replace(
      'Rel(api, stock, "Commit stock")',
      'Rel_D(api, stock, "Commit stock")',
    ),
    `${source}\nUpdateRelStyle(api, stock, $offsetX="0")`,
    `${source}\nUpdateRelStyle(api, stock, $lineColor="red")`,
    `${source}\nUpdateElStyle(api, $bgColor="red")`,
    source.replace('"Commit stock"', '"Commit<br/>stock"'),
    source.replace('"Commit stock"', '"Commit &amp; stock"'),
    source.replace('"Commit stock"', '"Commit\\nstock"'),
    source.replace('"Commit stock"', '$label="Commit stock"'),
    source.replace(
      '"Commit stock")',
      '"Commit stock", "HTTP", "Extra description")',
    ),
    source.replace('"Commit stock")', '"Commit stock", $techn="HTTP")'),
    source.replace("Container(api,", "Person(api,"),
    source.replace("Container(stock,", "ContainerDb(stock,"),
    source.replace("Container(pay,", "Container(api,"),
    source.replace("Rel(api, pay,", "Rel(api, unknown,"),
    source.replace("Rel(api, pay,", "Rel(api, api,"),
    `${source}\nUnknown(foo, "bar")`,
    `${source}\nRel(pay, api, "Return")`,
    source.replace("Container(stock,", "System_Boundary(stock,"),
  ];
  for (const candidate of variants)
    expect(c4OccurrencePlan(candidate), candidate).toBeUndefined();
});

test("the source adapter bounds shapes, relations, and repeated occurrences", () => {
  expect(c4OccurrencePlan(`${source}\nRel(api, stock, "Third")`)).toBeDefined();
  expect(
    c4OccurrencePlan(
      `${source}\nRel(api, stock, "Third")\nRel(api, stock, "Fourth")`,
    ),
  ).toBeUndefined();
  expect(
    c4OccurrencePlan(
      source +
        Array.from(
          { length: 6 },
          (_, i) => `\nContainer(extra${i}, "Extra")`,
        ).join(""),
    ),
  ).toBeUndefined();
});

type Relation = {
  type: string;
  from: string;
  to: string;
  label: { text: string };
  techn: { text: string };
  descr: { text: string };
  wrap: boolean;
};

function provider() {
  let rows: Relation[] = [];
  const db = {
    addRel(
      type: string,
      from: string,
      to: string,
      label: string,
      techn?: string,
    ) {
      let row = rows.find((value) => value.from === from && value.to === to);
      if (!row) {
        row = {
          type,
          from,
          to,
          label: { text: label },
          techn: { text: "" },
          descr: { text: "" },
          wrap: false,
        };
        rows.push(row);
      }
      row.type = type;
      row.label = { text: label };
      if (techn !== undefined) row.techn = { text: techn };
    },
    getRels: () => rows,
    getC4Type: () => "C4Dynamic",
    clear() {
      rows = [];
    },
  };
  const original = { addRel: db.addRel, getRels: db.getRels, clear: db.clear };
  let actual: Relation[] = [];
  const api: MermaidInstance = {
    initialize() {},
    parse: async () => true,
    mermaidAPI: {
      getDiagramFromText: async () => ({ db }),
    },
    render: async () => {
      db.clear();
      db.addRel("rel", "api", "stock", "Reserve stock", "HTTP");
      db.addRel("rel", "api", "pay", "Reserve payment");
      db.addRel("rel", "api", "stock", "Commit stock");
      actual = db.getRels();
      return { svg: "<svg/>" };
    },
  };
  return { api, db, original, actual: () => actual };
}

test("the provider adapter snapshots independent calls before the next overwrite", async () => {
  const fixture = provider();
  const plan = c4OccurrencePlan(source);
  expect(plan).toBeDefined();
  if (!plan) return;
  await renderC4Occurrences(fixture.api, "sample", source, {} as Element, plan);
  expect(
    fixture
      .actual()
      .map((row) => [row.from, row.to, row.label.text, row.techn.text]),
  ).toEqual(
    plan.relations.map((row) => [row.from, row.to, row.label, row.technology]),
  );
  expect(fixture.actual()[0]).not.toBe(fixture.actual()[2]);
  expect(fixture.actual()[0].label).not.toBe(fixture.actual()[2].label);
  for (const key of ["addRel", "getRels", "clear"] as const)
    expect(fixture.db[key]).toBe(fixture.original[key]);
});

test("successive provider draws do not retain another request's occurrence state", async () => {
  const fixture = provider(),
    plan = c4OccurrencePlan(source);
  if (!plan) throw Error("Missing source plan");
  await renderC4Occurrences(fixture.api, "first", source, {} as Element, plan);
  await renderC4Occurrences(fixture.api, "second", source, {} as Element, plan);
  expect(fixture.actual()).toHaveLength(3);
  fixture.db.clear();
  fixture.db.addRel("rel", "api", "stock", "First");
  fixture.db.addRel("rel", "api", "stock", "Second");
  expect(fixture.db.getRels()).toHaveLength(1);
  expect(fixture.db.getRels()[0].label.text).toBe("Second");
});

test("failed and cancelled renders restore every provider method", async () => {
  for (const error of [
    new Error("provider failed"),
    new DOMException("Stopped", "AbortError"),
  ]) {
    const fixture = provider(),
      plan = c4OccurrencePlan(source);
    if (!plan) throw Error("Missing source plan");
    fixture.api.render = async () => {
      throw error;
    };
    await expect(
      renderC4Occurrences(fixture.api, "sample", source, {} as Element, plan),
    ).rejects.toBe(error);
    await Promise.resolve();
    for (const key of ["addRel", "getRels", "clear"] as const)
      expect(fixture.db[key]).toBe(fixture.original[key]);
  }
});

test("a changed provider parse or an unconsumed relation list cannot claim success", async () => {
  for (const action of [
    "wrong-order",
    "missing",
    "extra",
    "no-get",
    "changed-get",
  ]) {
    const fixture = provider(),
      plan = c4OccurrencePlan(source);
    if (!plan) throw Error("Missing source plan");
    fixture.api.render = async () => {
      fixture.db.clear();
      fixture.db.addRel(
        "rel",
        "api",
        "stock",
        action === "wrong-order" ? "Commit stock" : "Reserve stock",
        "HTTP",
      );
      fixture.db.addRel("rel", "api", "pay", "Reserve payment");
      if (action !== "missing")
        fixture.db.addRel("rel", "api", "stock", "Commit stock");
      if (action === "extra")
        fixture.db.addRel("rel", "api", "stock", "Fourth");
      if (action === "changed-get") fixture.db.getRels = () => [];
      if (action !== "no-get") fixture.db.getRels();
      return { svg: "<svg/>" };
    };
    await expect(
      renderC4Occurrences(fixture.api, "sample", source, {} as Element, plan),
    ).rejects.toThrow("occurrence");
    for (const key of ["addRel", "getRels", "clear"] as const)
      expect(fixture.db[key]).toBe(fixture.original[key]);
  }
});

test("unavailable or immutable provider hooks retain a diagnostic", async () => {
  const plan = c4OccurrencePlan(source);
  if (!plan) throw Error("Missing source plan");
  for (const mutation of ["unavailable", "frozen", "wrong-type"]) {
    const fixture = provider();
    if (mutation === "unavailable")
      delete fixture.api.mermaidAPI?.getDiagramFromText;
    if (mutation === "frozen") Object.freeze(fixture.db);
    if (mutation === "wrong-type") fixture.db.getC4Type = () => "C4Context";
    await expect(
      renderC4Occurrences(fixture.api, "sample", source, {} as Element, plan),
    ).rejects.toThrow("occurrence");
    for (const key of ["addRel", "getRels", "clear"] as const)
      expect(fixture.db[key]).toBe(fixture.original[key]);
  }
});
