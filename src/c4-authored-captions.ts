import { c4Calls } from "./c4-source";
import { assessNativeLabelLines } from "./native-label-readability";

interface C4AuthoredNode {
  alias: string;
  kind: "Container" | "ContainerDb";
  name: string;
  technology: string;
  description: string;
}

export interface C4AuthoredCaptionPlan {
  source: string;
  displaySource: string;
  columns: 1 | 2;
  marginPx: 42 | 60;
  widthPx?: 120 | 132;
  boundaryInsetPx?: 20;
  nodes: C4AuthoredNode[];
  boundary?: { alias: string; name: string };
  relations: { from: string; to: string; label: string; technology: string }[];
  locked: { index: number; offsetX: number; offsetY: number };
}

const uncomment = (value: string) =>
  value
    .replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|%%[^\r\n]*/gu, (token) =>
      token.startsWith("%%") ? "" : token,
    )
    .trim();
const literal = (value: string | undefined) => {
  if (value === undefined) return;
  const match = /^(?:"([^"\\\r\n<>&]*)"|'([^'\\\r\n<>&]*)')$/u.exec(
    uncomment(value),
  );
  return match?.[1] ?? match?.[2];
};
const alias = (value: string | undefined) => {
  if (value === undefined) return;
  const plain = uncomment(value),
    name = /^["']/u.test(plain) ? literal(plain) : plain;
  return name && /^[\p{L}\p{N}_-]+$/u.test(name) ? name : undefined;
};

function callEnd(source: string, start: number) {
  let depth = 0;
  for (const token of source
    .slice(start)
    .matchAll(/%%[^\r\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[()]/gu)) {
    if (token[0] === "(") depth++;
    if (token[0] === ")" && --depth === 0) return start + token.index + 1;
  }
}

/** A bounded native-spacing alternative preserves the actual authored offset.
 * Explicit two-column source keeps both columns; an unconfigured two-node
 * diagram may compare one column. Unknown author controls keep the old result. */
export function c4AuthoredCaptionPlan(
  source: string,
): C4AuthoredCaptionPlan | undefined {
  if (source.length > 8192) return;
  const calls = c4Calls(source);
  if (
    !calls.length ||
    uncomment(source.slice(0, calls[0].offset)) !== "C4Container"
  )
    return;
  const nodes: C4AuthoredNode[] = [];
  const relations: C4AuthoredCaptionPlan["relations"] = [];
  let boundary: C4AuthoredCaptionPlan["boundary"],
    inBoundary = false,
    layout = false;
  let style:
    | { from: string; to: string; offsetX: number; offsetY: number }
    | undefined;
  for (const [index, call] of calls.entries()) {
    const end = callEnd(source, call.offset);
    if (end === undefined) return;
    const tail = uncomment(source.slice(end, calls[index + 1]?.offset));
    const args = call.args.map(uncomment);
    if (call.name === "System_Boundary") {
      const id = alias(args[0]),
        name = literal(args[1]);
      if (
        index ||
        boundary ||
        !id ||
        !name ||
        args.length !== 2 ||
        tail !== "{"
      )
        return;
      boundary = { alias: id, name };
      inBoundary = true;
    } else if (call.name === "Container" || call.name === "ContainerDb") {
      const id = alias(args[0]),
        name = literal(args[1]),
        technology = literal(args[2]),
        description = literal(args[3]);
      if (
        relations.length ||
        layout ||
        style ||
        args.length !== 4 ||
        !id ||
        !name ||
        technology === undefined ||
        description === undefined ||
        id === boundary?.alias ||
        nodes.some((node) => node.alias === id || node.name === name) ||
        (boundary && !inBoundary) ||
        !["", "}"].includes(tail) ||
        (tail === "}" && !inBoundary)
      )
        return;
      nodes.push({ alias: id, kind: call.name, name, technology, description });
      if (tail === "}") inBoundary = false;
    } else if (call.name === "Rel") {
      const from = alias(args[0]),
        to = alias(args[1]),
        label = literal(args[2]),
        technology = args.length === 4 ? literal(args[3]) : "";
      if (
        inBoundary ||
        layout ||
        style ||
        tail ||
        !from ||
        !to ||
        from === to ||
        label === undefined ||
        technology === undefined ||
        args.length < 3 ||
        args.length > 4 ||
        !nodes.some((node) => node.alias === from) ||
        !nodes.some((node) => node.alias === to) ||
        relations.some(
          (relation) =>
            (relation.from === from && relation.to === to) ||
            (relation.from === to && relation.to === from) ||
            (relation.label === label && relation.technology === technology),
        )
      )
        return;
      relations.push({ from, to, label, technology });
    } else if (call.name === "UpdateLayoutConfig") {
      if (
        inBoundary ||
        layout ||
        tail ||
        !relations.length ||
        args.length !== 2
      )
        return;
      const options = new Map(
        args.map((arg) => {
          const match =
            /^\$(c4ShapeInRow|c4BoundaryInRow)\s*=\s*([\s\S]+)$/u.exec(arg);
          return [match?.[1], literal(match?.[2])];
        }),
      );
      if (
        options.size !== 2 ||
        options.get("c4ShapeInRow") !== "2" ||
        options.get("c4BoundaryInRow") !== "1"
      )
        return;
      layout = true;
    } else if (call.name === "UpdateRelStyle") {
      const from = alias(args[0]),
        to = alias(args[1]);
      if (
        inBoundary ||
        style ||
        tail ||
        !from ||
        !to ||
        !relations.length ||
        args.length !== 4
      )
        return;
      const options = new Map(
        args.slice(2).map((arg) => {
          const match = /^\$(offsetX|offsetY)\s*=\s*([\s\S]+)$/u.exec(arg);
          const value = literal(match?.[2]);
          return [
            match?.[1],
            value !== undefined && /^-?\d+(?:\.\d+)?$/u.test(value)
              ? Number(value)
              : NaN,
          ];
        }),
      );
      const offsetX = options.get("offsetX"),
        offsetY = options.get("offsetY");
      if (
        options.size !== 2 ||
        offsetX === undefined ||
        offsetY === undefined ||
        ![offsetX, offsetY].every(
          (value) => Number.isFinite(value) && Math.abs(value) <= 128,
        )
      )
        return;
      style = { from, to, offsetX, offsetY };
    } else return;
  }
  if (inBoundary || !style) return;
  const lockedIndex = relations.findIndex(
    (relation) => relation.from === style.from && relation.to === style.to,
  );
  if (lockedIndex < 0) return;
  const grouped =
    !!boundary && layout && nodes.length === 4 && relations.length === 3;
  const pair =
    !boundary && !layout && nodes.length === 2 && relations.length === 1;
  if (!grouped && !pair) return;
  return {
    source,
    displaySource: grouped
      ? source
      : `${source}\nUpdateLayoutConfig($c4ShapeInRow="1", $c4BoundaryInRow="1")`,
    columns: grouped ? 2 : 1,
    marginPx: grouped ? 60 : 42,
    nodes,
    boundary,
    relations,
    locked: {
      index: lockedIndex,
      offsetX: style.offsetX,
      offsetY: style.offsetY,
    },
  };
}

export function c4AuthoredCandidateFits(
  previousTextPt: number | undefined,
  naturalTextPt: number | undefined,
  viewBox: readonly number[],
  paper: { widthPt: number; heightPt: number; plannedScale: number },
  minFontSizePt = 8,
) {
  return (
    previousTextPt !== undefined &&
    naturalTextPt !== undefined &&
    viewBox.length === 4 &&
    [
      previousTextPt,
      naturalTextPt,
      viewBox[2],
      viewBox[3],
      paper.widthPt,
      paper.heightPt,
      paper.plannedScale,
      minFontSizePt,
    ].every((value) => Number.isFinite(value) && value > 0) &&
    viewBox[2] * 0.75 * paper.plannedScale <= paper.widthPt + 0.01 &&
    viewBox[3] * 0.75 * paper.plannedScale <= paper.heightPt + 0.01 &&
    naturalTextPt * paper.plannedScale >= previousTextPt - 0.0001 &&
    naturalTextPt * paper.plannedScale >= minFontSizePt - 0.0001
  );
}

/** Keep the roomy native drawing first. If its two authored columns cannot
 * fit, two bounded native widths can spend node width on the caption's gap.
 * This never changes text size, source rows or the authored caption offset;
 * the final source, ink and physical-fit checks still decide acceptance. */
export function c4AuthoredCaptionCandidates(
  source: string,
): C4AuthoredCaptionPlan[] {
  const ordinary = c4AuthoredCaptionPlan(source);
  if (!ordinary) return [];
  return ordinary.boundary && ordinary.columns === 2
    ? [
        ordinary,
        { ...ordinary, widthPx: 132, boundaryInsetPx: 20 },
        { ...ordinary, widthPx: 120, boundaryInsetPx: 20 },
      ]
    : [ordinary];
}

interface BoundaryExtent {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** The native shape margin is used for both inter-node clearance and the
 * outer boundary. Keep the former, and reclaim only unused horizontal inset.
 * No node, relation, caption or vertical boundary coordinate changes. */
export function planC4AuthoredBoundary(
  frame: BoundaryExtent,
  children: BoundaryExtent[],
): BoundaryExtent | undefined {
  const valid = (box: BoundaryExtent) =>
    Object.values(box).every(Number.isFinite) &&
    box.left < box.right &&
    box.top < box.bottom;
  if (
    !valid(frame) ||
    children.length !== 4 ||
    children.some(
      (box) =>
        !valid(box) ||
        box.left < frame.left ||
        box.right > frame.right ||
        box.top < frame.top ||
        box.bottom > frame.bottom,
    )
  )
    return;
  const left = Math.min(...children.map((box) => box.left)) - 20;
  const right = Math.max(...children.map((box) => box.right)) + 20;
  if (
    left < frame.left ||
    right > frame.right ||
    right - left >= frame.right - frame.left - 1
  )
    return;
  return { ...frame, left, right };
}

/** This operates only on a native candidate already bound to its source.
 * The caller discards the whole candidate if any later source, boundary,
 * caption, marker, paper or physical-type check fails. */
export function compactC4AuthoredBoundary(
  svg: SVGSVGElement,
  plan: C4AuthoredCaptionPlan,
) {
  if (!plan.boundary || plan.columns !== 2 || plan.boundaryInsetPx !== 20)
    return false;
  const frames = [
    ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
  ].filter((frame) => !frame.closest(".c4-shape,defs"));
  const shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
  if (frames.length !== 1 || shapes.length !== 4) return false;
  const frame = frames[0];
  const matrix = frame.getScreenCTM();
  if (!axis(matrix)) return false;
  const inverse = matrix.inverse();
  const bounds = (element: SVGGraphicsElement): BoundaryExtent => {
    const box = element.getBoundingClientRect();
    const start = new DOMPoint(box.left, box.top).matrixTransform(inverse);
    const end = new DOMPoint(box.right, box.bottom).matrixTransform(inverse);
    return { left: start.x, top: start.y, right: end.x, bottom: end.y };
  };
  if (
    shapes.some(
      (shape, i) =>
        shape.getAttribute("data-zg-c4-authored-node") !==
          plan.nodes[i].alias || !axis(shape.getScreenCTM()),
    )
  )
    return false;
  const next = planC4AuthoredBoundary(bounds(frame), shapes.map(bounds));
  if (!next) return false;
  frame.setAttribute("x", String(next.left));
  frame.setAttribute("width", String(next.right - next.left));
  return true;
}

export interface C4AuthoredSnapshot {
  signature: string;
  rows: string[][];
  nodes: number[][];
  endpoints: number[][];
  locked: { signature: string; relativeAnchors: number[][] };
}

export function sameC4AuthoredDrawing(
  native: C4AuthoredSnapshot | undefined,
  final: C4AuthoredSnapshot | undefined,
) {
  if (
    !native ||
    !final ||
    native.signature !== final.signature ||
    JSON.stringify(native.rows) !== JSON.stringify(final.rows) ||
    native.locked.signature !== final.locked.signature
  )
    return false;
  const close = (a: number[][], b: number[][]) =>
    a.length === b.length &&
    a.every(
      (row, i) =>
        row.length === b[i].length &&
        row.every(
          (value, j) =>
            Number.isFinite(value) &&
            Number.isFinite(b[i][j]) &&
            Math.abs(value - b[i][j]) <= 0.07,
        ),
    );
  return (
    close(native.nodes, final.nodes) &&
    close(native.endpoints, final.endpoints) &&
    close(native.locked.relativeAnchors, final.locked.relativeAnchors)
  );
}

const textKey = (value: string) => value.replace(/\s/gu, "");
const axis = (matrix: DOMMatrix | null): matrix is DOMMatrix =>
  !!matrix &&
  [matrix.a, matrix.d, matrix.e, matrix.f].every(Number.isFinite) &&
  matrix.a > 0 &&
  matrix.d > 0 &&
  !matrix.b &&
  !matrix.c;
const numberAttribute = (element: Element, name: string) =>
  element.hasAttribute(name) ? Number(element.getAttribute(name)) : NaN;

function relationLabels(link: Element) {
  const labels: SVGTextElement[] = [];
  for (
    let next = link.nextElementSibling;
    next;
    next = next.nextElementSibling
  ) {
    if (next.hasAttribute("marker-end") || next.hasAttribute("marker-start"))
      break;
    if (next.localName === "text") labels.push(next as SVGTextElement);
    else if (!next.hasAttribute("data-zg-c4-caption-leader")) return;
  }
  return labels;
}

function markerSignature(svg: SVGSVGElement, link: SVGGeometryElement) {
  if (link.hasAttribute("marker-start") || link.hasAttribute("marker-mid"))
    return;
  const id = /^url\(["']?#([^"')]+)["']?\)$/u.exec(
    link.getAttribute("marker-end") ?? "",
  )?.[1];
  const matches = [...svg.querySelectorAll("marker")].filter(
    (marker) => marker.id === id,
  );
  if (matches.length !== 1) return;
  const marker = matches[0],
    path = marker.firstElementChild;
  if (
    marker.children.length !== 1 ||
    path?.localName !== "path" ||
    path.getAttribute("d")?.replace(/[\s,]/gu, "") !== "M00L105L010z" ||
    marker.getAttribute("orient") !== "auto" ||
    marker.getAttribute("markerUnits") !== "userSpaceOnUse" ||
    numberAttribute(marker, "refX") !== 9 ||
    numberAttribute(marker, "refY") !== 5 ||
    numberAttribute(marker, "markerWidth") !== 12 ||
    numberAttribute(marker, "markerHeight") !== 12 ||
    marker.hasAttribute("viewBox") ||
    marker.hasAttribute("transform") ||
    path.hasAttribute("transform") ||
    getComputedStyle(path).transform !== "none"
  )
    return;
  return JSON.stringify([
    [...marker.attributes]
      .filter(
        (attr) =>
          attr.name !== "id" &&
          // WebKit serializes this inherited default during style baking.
          // A marker containing only a path has no text baseline to move.
          !(attr.name === "baseline-shift" && attr.value === "baseline"),
      )
      .map((attr) => [attr.name, attr.value])
      .sort(),
    ["fill", "stroke", "stroke-width", "opacity", "visibility"].map((name) => [
      name,
      getComputedStyle(path).getPropertyValue(name),
    ]),
  ]);
}

function nearOutline(
  point: DOMPoint,
  outline: SVGGeometryElement,
  rootMatrix: DOMMatrix,
) {
  const matrix = outline.getScreenCTM();
  if (!axis(matrix)) return false;
  const local = point.matrixTransform(matrix.inverse().multiply(rootMatrix));
  if (outline.localName === "rect") {
    const box = outline.getBBox();
    const horizontal =
      local.x >= box.x - 1 &&
      local.x <= box.x + box.width + 1 &&
      Math.min(
        Math.abs(local.y - box.y),
        Math.abs(local.y - box.y - box.height),
      ) <= 1;
    const vertical =
      local.y >= box.y - 1 &&
      local.y <= box.y + box.height + 1 &&
      Math.min(
        Math.abs(local.x - box.x),
        Math.abs(local.x - box.x - box.width),
      ) <= 1;
    return horizontal || vertical;
  }
  const length = outline.getTotalLength();
  if (!Number.isFinite(length) || length <= 0 || length > 4096) return false;
  const steps = Math.ceil(length / 2);
  for (let i = 0; i <= steps; i++) {
    const candidate = outline.getPointAtLength((length * i) / steps);
    if (Math.hypot(candidate.x - local.x, candidate.y - local.y) <= 1.5)
      return true;
  }
  return false;
}

/** Snapshot the native candidate, then check the final connected SVG against
 * it. Binding uses source aliases before output ID namespacing. Visible source
 * text, shape types, groups, rows, marker paint and endpoint owners are checked
 * independently of the retained metadata. Unknown drawings decline the trial. */
export function captureC4AuthoredCaptions(
  svg: SVGSVGElement,
  plan: C4AuthoredCaptionPlan,
  bind = false,
): C4AuthoredSnapshot | undefined {
  try {
    const root = svg.getScreenCTM();
    if (!axis(root)) return;
    const inverse = root.inverse();
    const bounds = (element: SVGGraphicsElement) => {
      const box = element.getBoundingClientRect();
      const a = new DOMPoint(box.left, box.top).matrixTransform(inverse);
      const b = new DOMPoint(box.right, box.bottom).matrixTransform(inverse);
      const values = [a.x, a.y, b.x, b.y];
      if (!values.every(Number.isFinite) || b.x <= a.x || b.y <= a.y)
        throw Error("Unmeasured C4 shape.");
      return values;
    };
    const shapes = [...svg.querySelectorAll<SVGGraphicsElement>(".c4-shape")];
    if (shapes.length !== plan.nodes.length) return;
    const bound: SVGGraphicsElement[] = [],
      outlines = new Map<string, SVGGeometryElement>();
    const nodes: number[][] = [];
    const shapeSignatures: unknown[] = [];
    for (const expected of plan.nodes) {
      const matches = shapes.filter((shape) =>
        bind
          ? shape.id === `${svg.id}-${expected.alias}`
          : shape.getAttribute("data-zg-c4-authored-node") === expected.alias,
      );
      if (matches.length !== 1) return;
      const shape = matches[0],
        db = expected.kind === "ContainerDb";
      if (
        !shape.classList.contains(db ? "c4-container_db" : "c4-container") ||
        textKey(shape.querySelector(".c4-name")?.textContent ?? "") !==
          textKey(expected.name) ||
        textKey(shape.querySelector(".c4-type")?.textContent ?? "") !==
          textKey(
            `[Container${expected.technology ? `: ${expected.technology}` : ""}]`,
          ) ||
        textKey(shape.querySelector(".c4-descr")?.textContent ?? "") !==
          textKey(expected.description)
      )
        return;
      if (plan.widthPx) {
        // A narrower box must not exchange a caption collision for fractured
        // technical words or vertically stacked single-character rows.
        const fields = [
          [".c4-name", expected.name],
          [
            ".c4-type",
            `[Container${expected.technology ? `: ${expected.technology}` : ""}]`,
          ],
          [".c4-descr", expected.description],
        ];
        for (const [selector, original] of fields) {
          if (!textKey(original)) continue;
          const field = shape.querySelector(selector);
          const text = field?.matches("text")
            ? field
            : field?.querySelector("text");
          if (!text) return;
          const rows = text.children.length
            ? [...text.children].map((row) => row.textContent ?? "")
            : [text.textContent ?? ""];
          const reading = assessNativeLabelLines(original, rows);
          if (!reading || reading.wordSplits || reading.stacked) return;
        }
      }
      const candidates = [
        ...shape.querySelectorAll<SVGGeometryElement>(
          db
            ? ":scope > path.label-container.outer-path"
            : ":scope > rect.label-container",
        ),
      ];
      if (candidates.length !== 1 || !axis(candidates[0].getScreenCTM()))
        return;
      const outline = candidates[0];
      if (
        db &&
        !/^M[\d., -]+ a[\d., -]+ a[\d., -]+ l[\d., -]+ a[\d., -]+ l[\d., -]+$/u.test(
          outline.getAttribute("d") ?? "",
        )
      )
        return;
      bound.push(shape);
      outlines.set(expected.alias, outline);
      nodes.push(bounds(outline));
      shapeSignatures.push([
        expected,
        [...outline.attributes]
          .filter((attr) =>
            [
              "d",
              "x",
              "y",
              "width",
              "height",
              "rx",
              "ry",
              "transform",
            ].includes(attr.name),
          )
          .map((attr) => [attr.name, attr.value])
          .sort(),
      ]);
    }
    const rows: string[][] = [];
    for (let start = 0; start < nodes.length; start += plan.columns) {
      const row = nodes.slice(start, start + plan.columns);
      if (
        row.some((box) => Math.abs(box[1] - row[0][1]) > 0.8) ||
        row.some((box, i) => i > 0 && box[0] <= row[i - 1][2] + 16) ||
        (start > 0 &&
          row.some(
            (box) =>
              box[1] <=
              Math.max(
                ...nodes
                  .slice(start - plan.columns, start)
                  .map((node) => node[3]),
              ) +
                16,
          ))
      )
        return;
      rows.push(
        plan.nodes.slice(start, start + plan.columns).map((node) => node.alias),
      );
    }
    const frames = [
      ...svg.querySelectorAll<SVGRectElement>("g > rect[width]"),
    ].filter(
      (frame) =>
        !frame.closest(".c4-shape,defs") &&
        frame.getAttribute("data-zg-role") !== "paper",
    );
    if (frames.length !== (plan.boundary ? 1 : 0)) return;
    if (plan.boundary) {
      const headings = [
        ...(frames[0].parentElement?.querySelectorAll<SVGTextElement>(
          ":scope > text[x][y]",
        ) ?? []),
      ];
      const box = bounds(frames[0]);
      if (
        headings.length !== 2 ||
        textKey(headings[0].textContent ?? "") !==
          textKey(plan.boundary.name) ||
        textKey(headings[1].textContent ?? "") !== "[SYSTEM]" ||
        nodes.some(
          (node) =>
            node[0] < box[0] ||
            node[1] < box[1] ||
            node[2] > box[2] ||
            node[3] > box[3],
        )
      )
        return;
      if (plan.widthPx) {
        for (const [index, heading] of headings.entries()) {
          const reading = assessNativeLabelLines(
            index ? "[SYSTEM]" : plan.boundary.name,
            heading.children.length
              ? [...heading.children].map((row) => row.textContent ?? "")
              : [heading.textContent ?? ""],
          );
          if (!reading || reading.wordSplits || reading.stacked) return;
          if (!bind) {
            const ink = bounds(heading);
            if (
              ink[0] < box[0] + 2 - 0.07 ||
              ink[1] < box[1] + 2 - 0.07 ||
              ink[2] > box[2] - 2 + 0.07 ||
              ink[3] > box[3] - 2 + 0.07
            )
              return;
          }
        }
      }
    }
    const links = [
      ...svg.querySelectorAll<SVGGeometryElement>(
        "line[marker-end],path[marker-end],line[marker-start],path[marker-start]",
      ),
    ].filter((link) => !link.closest("defs,marker"));
    if (links.length !== plan.relations.length) return;
    const endpoints: number[][] = [],
      relationSignatures: unknown[] = [];
    let locked: C4AuthoredSnapshot["locked"] | undefined;
    for (const [index, link] of links.entries()) {
      const expected = plan.relations[index],
        labels = relationLabels(link),
        marker = markerSignature(svg, link);
      if (
        !labels ||
        !marker ||
        labels.length !== (expected.technology ? 2 : 1) ||
        textKey(labels[0].textContent ?? "") !== textKey(expected.label) ||
        (expected.technology &&
          textKey(labels[1].textContent ?? "") !==
            textKey(`[${expected.technology}]`))
      )
        return;
      if (
        !bind &&
        link.getAttribute("data-zg-c4-authored-relation") !== String(index)
      )
        return;
      const matrix = link.getScreenCTM(),
        length = link.getTotalLength();
      if (
        !axis(matrix) ||
        !Number.isFinite(length) ||
        length < 1 ||
        (link.localName === "path" &&
          !/^[\s,MQL\d.eE+-]+$/u.test(link.getAttribute("d") ?? ""))
      )
        return;
      const relative = inverse.multiply(matrix),
        a = link.getPointAtLength(0).matrixTransform(relative),
        b = link.getPointAtLength(length).matrixTransform(relative);
      const from = outlines.get(expected.from),
        to = outlines.get(expected.to);
      if (
        !from ||
        !to ||
        !nearOutline(a, from, root) ||
        !nearOutline(b, to, root)
      )
        return;
      endpoints.push([a.x, a.y, b.x, b.y]);
      relationSignatures.push([expected, marker]);
      if (index === plan.locked.index) {
        const runs: unknown[] = [],
          relativeAnchors: number[][] = [];
        for (const label of labels) {
          const lm = label.getScreenCTM(),
            x = numberAttribute(label, "x"),
            y = numberAttribute(label, "y");
          if (!axis(lm) || ![x, y].every(Number.isFinite)) return;
          const point = new DOMPoint(x, y).matrixTransform(
            inverse.multiply(lm),
          );
          relativeAnchors.push([
            point.x - (a.x + b.x) / 2,
            point.y - (a.y + b.y) / 2,
          ]);
          const children = [...label.querySelectorAll("*")];
          if (
            children.some(
              (child) => child.localName !== "tspan" || child.children.length,
            )
          )
            return;
          runs.push(
            [label, ...children].map((element) => {
              const style = getComputedStyle(element);
              return [
                element.localName,
                element.textContent,
                [
                  "x",
                  "y",
                  "dx",
                  "dy",
                  "transform",
                  "rotate",
                  "textLength",
                  "lengthAdjust",
                ].map((name) => [name, element.getAttribute(name)]),
                [
                  "font-family",
                  "font-size",
                  "font-weight",
                  "font-style",
                  "fill",
                  "stroke",
                  "stroke-width",
                  "text-anchor",
                ].map((name) => [name, style.getPropertyValue(name)]),
              ];
            }),
          );
        }
        locked = { signature: JSON.stringify(runs), relativeAnchors };
      }
    }
    if (!locked) return;
    if (bind) {
      for (const [index, shape] of bound.entries())
        shape.setAttribute("data-zg-c4-authored-node", plan.nodes[index].alias);
      for (const [index, link] of links.entries())
        link.setAttribute("data-zg-c4-authored-relation", String(index));
    }
    return {
      signature: JSON.stringify([
        shapeSignatures,
        plan.boundary,
        relationSignatures,
      ]),
      rows,
      nodes,
      endpoints,
      locked,
    };
  } catch {
    return;
  }
}
