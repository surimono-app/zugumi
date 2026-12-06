import { c4Calls } from "./c4-source";
import { EngineError, type MermaidInstance } from "./engines/types";

export interface C4RelationOccurrence {
  from: string;
  to: string;
  label: string;
  technology: string;
}

export interface C4OccurrencePlan {
  shapes: string[];
  nodes: {
    alias: string;
    name: string;
    stereotype: string;
    description: string;
  }[];
  relations: C4RelationOccurrence[];
}

function uncomment(value: string) {
  return value
    .replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|%%[^\r\n]*/gu, (token) =>
      token.startsWith("%%") ? "" : token,
    )
    .trim();
}

function literal(value: string | undefined) {
  if (value === undefined) return undefined;
  const match = /^(?:"([^"\\\r\n<>&]*)"|'([^'\\\r\n<>&]*)')$/u.exec(
    uncomment(value),
  );
  return match?.[1] ?? match?.[2];
}

function alias(value: string | undefined) {
  if (value === undefined) return undefined;
  const text = uncomment(value);
  const name = /^["']/u.test(text) ? literal(text) : text;
  return name && /^[\p{L}\p{N}_-]+$/u.test(name) ? name : undefined;
}

/** The provider identifies C4 relations by an ordered endpoint pair. A small
 * dynamic subset can instead retain each call as an independent occurrence.
 * Unsupported calls keep the existing refusal rather than guessing how an
 * index, directional relation, or pair-wide style applies to repetitions. */
export function c4OccurrencePlan(source: string): C4OccurrencePlan | undefined {
  if (!/^(?:\s|%%[^\r\n]*(?:\r\n?|\n|$))*C4Dynamic(?=\s|$)/u.test(source))
    return;
  const shapes: string[] = [];
  const nodes: C4OccurrencePlan["nodes"] = [];
  const relations: C4RelationOccurrence[] = [];
  for (const call of c4Calls(source)) {
    const args = call.args.map(uncomment);
    if (["Container", "Component", "System"].includes(call.name)) {
      const name = alias(args[0]);
      if (
        !name ||
        shapes.includes(name) ||
        args.length < 2 ||
        args.length > (call.name === "System" ? 3 : 4) ||
        args.slice(1).some((argument) => literal(argument) === undefined)
      )
        return;
      shapes.push(name);
      const technology = call.name === "System" ? "" : (literal(args[2]) ?? "");
      nodes.push({
        alias: name,
        name: literal(args[1]) ?? "",
        stereotype: `[${call.name === "System" ? "Software System" : call.name}${technology ? `: ${technology}` : ""}]`,
        description: literal(args[call.name === "System" ? 2 : 3]) ?? "",
      });
    } else if (call.name === "Rel") {
      const from = alias(args[0]),
        to = alias(args[1]),
        label = literal(args[2]),
        technology = args.length === 4 ? literal(args[3]) : "";
      if (
        !from ||
        !to ||
        from === to ||
        args.length < 3 ||
        args.length > 4 ||
        label === undefined ||
        technology === undefined
      )
        return;
      relations.push({ from, to, label, technology });
    } else if (call.name !== "UpdateLayoutConfig") return;
  }
  if (
    shapes.length < 2 ||
    shapes.length > 8 ||
    relations.length < 2 ||
    relations.length > 12 ||
    relations.some(
      (relation) =>
        !shapes.includes(relation.from) || !shapes.includes(relation.to),
    )
  )
    return;
  const pairs = new Map<string, number>();
  for (const relation of relations) {
    const key = JSON.stringify([relation.from, relation.to]);
    if (pairs.has(JSON.stringify([relation.to, relation.from]))) return;
    const count = (pairs.get(key) ?? 0) + 1;
    if (count > 3) return;
    pairs.set(key, count);
  }
  if (![...pairs.values()].some((count) => count > 1)) return;
  return { shapes, nodes, relations };
}

function mismatch(): never {
  throw new EngineError(
    "c4-repeated-relation",
    "source.relations",
    "C4 relation occurrence preservation could not be verified for this provider or drawing.",
  );
}

interface ProviderRelation {
  type: "rel";
  from: string;
  to: string;
  label: { text: string };
  techn: { text: string };
  descr: { text: string };
  wrap: boolean | null | undefined;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function providerRow(
  value: unknown,
  expected: C4RelationOccurrence,
): ProviderRelation | undefined {
  if (
    !isObject(value) ||
    Object.keys(value).some(
      (key) =>
        !["type", "from", "to", "label", "techn", "descr", "wrap"].includes(
          key,
        ),
    ) ||
    value.type !== "rel" ||
    value.from !== expected.from ||
    value.to !== expected.to ||
    !isObject(value.label) ||
    value.label.text !== expected.label ||
    !isObject(value.techn) ||
    value.techn.text !== expected.technology ||
    !isObject(value.descr) ||
    value.descr.text !== "" ||
    (value.wrap !== undefined &&
      value.wrap !== null &&
      typeof value.wrap !== "boolean")
  )
    return;
  for (const field of [value.label, value.techn, value.descr])
    if (Object.keys(field).some((key) => key !== "text")) return;
  return {
    type: "rel",
    from: expected.from,
    to: expected.to,
    label: { text: expected.label },
    techn: { text: expected.technology },
    descr: { text: "" },
    wrap: value.wrap,
  };
}

/** Run only inside withMermaidInstance. The original parser still validates
 * and builds every call; snapshot the bounded relation fields before a later
 * same-pair call overwrites them. All hooks are restored even when the renderer
 * rejects or the caller aborts while its asynchronous work is settling. */
export async function renderC4Occurrences(
  api: MermaidInstance,
  id: string,
  source: string,
  holder: Element,
  plan: C4OccurrencePlan,
): Promise<{ svg: string }> {
  const getDiagram = api.mermaidAPI?.getDiagramFromText;
  if (!getDiagram) mismatch();
  const diagram = await getDiagram.call(api.mermaidAPI, source);
  if (!isObject(diagram) || !isObject(diagram.db)) mismatch();
  const db = diagram.db;
  if (typeof db.getC4Type !== "function" || db.getC4Type() !== "C4Dynamic")
    mismatch();
  const keys = ["addRel", "getRels", "clear"] as const;
  const descriptors = keys.map((key) =>
    Object.getOwnPropertyDescriptor(db, key),
  );
  if (
    descriptors.some(
      (descriptor) =>
        !descriptor?.writable || typeof descriptor.value !== "function",
    )
  )
    mismatch();
  const [addRel, getRels, clear] = descriptors.map(
    (descriptor) => descriptor?.value,
  );
  let captured: ProviderRelation[] = [];
  let consumed = false;
  const hooks = {
    addRel(...args: unknown[]) {
      const expected = plan.relations[captured.length];
      if (
        !expected ||
        args.length < 4 ||
        args.length > 5 ||
        args[0] !== "rel" ||
        args[1] !== expected.from ||
        args[2] !== expected.to ||
        args[3] !== expected.label ||
        (args[4] ?? "") !== expected.technology
      )
        mismatch();
      const rows: unknown = getRels.call(db);
      if (!Array.isArray(rows) || Object.isFrozen(rows)) mismatch();
      const previous = rows.slice();
      let created: unknown;
      try {
        // A repeated provider relation otherwise inherits an omitted technology
        // from its predecessor. Construct each occurrence in isolation, then
        // return every original relation object to the provider-owned array.
        rows.splice(0, rows.length);
        addRel.apply(db, args);
        if (getRels.call(db) !== rows || rows.length !== 1) mismatch();
        const row = providerRow(rows[0], expected);
        if (!row) mismatch();
        created = rows[0];
        captured.push(row);
      } finally {
        rows.splice(0, rows.length, ...previous, ...(created ? [created] : []));
      }
    },
    getRels() {
      if (captured.length !== plan.relations.length || consumed) mismatch();
      consumed = true;
      return captured;
    },
    clear(...args: unknown[]) {
      captured = [];
      consumed = false;
      return clear.apply(db, args);
    },
  };
  try {
    for (const key of keys) db[key] = hooks[key];
    const result = await api.render(id, source, holder);
    if (
      !consumed ||
      captured.length !== plan.relations.length ||
      keys.some((key) => db[key] !== hooks[key])
    )
      mismatch();
    return result;
  } finally {
    for (const [index, key] of keys.entries()) {
      const descriptor = descriptors[index];
      if (descriptor) Object.defineProperty(db, key, descriptor);
    }
  }
}
