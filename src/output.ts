import type { AppliedAppearance, DiagramRequest } from "./contract";
import type { EngineResult } from "./engines/types";
import {
  cssPxToPt,
  inspectPlacement,
  type PaperInput,
  type Placement,
  type PrintSample,
} from "./paper";
import type { Diagnostic, Mode, ResolvedTheme, Result } from "./theme";

import { checkNodeReadability, type NodeColors } from "./theme/readability";

const cssPixels = /^([+]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(?:px)?$/i;

function inherited(element: SVGElement, property: string): string {
  for (let node: Element | null = element; node; node = node.parentElement) {
    const value =
      (node as SVGElement).style?.getPropertyValue(property) ||
      node.getAttribute(property);
    if (value) return value;
  }
  return "";
}

// Lengths in a transformed node are measured in its local coordinates. The
// smallest singular value gives a conservative floor for any line normal.
function localScale(element: SVGElement): number {
  let matrix: DOMMatrix | undefined;
  for (let node: Element | null = element; node; node = node.parentElement) {
    if (!node.hasAttribute("transform")) continue;
    const list = (node as SVGGraphicsElement).transform?.baseVal;
    if (!list) return Number.NaN;
    let local = new DOMMatrix();
    for (let i = 0; i < list.numberOfItems; i++)
      local = local.multiply(list.getItem(i).matrix);
    matrix = matrix ? local.multiply(matrix) : local;
  }
  if (!matrix) return 1;
  const { a, b, c, d } = matrix;
  const sum = Math.hypot(a + d, b - c),
    diff = Math.hypot(a - d, b + c);
  return Math.abs(sum - diff) / 2;
}
function measure(
  element: SVGElement,
  property: string,
  nativeMetrics = false,
): number {
  const matched = cssPixels.exec(inherited(element, property).trim());
  const scale =
    nativeMetrics && element.hasAttribute("data-zg-native-scale")
      ? Number(element.getAttribute("data-zg-native-scale"))
      : localScale(element);
  return matched ? cssPxToPt(Number(matched[1])) * scale : Number.NaN;
}
/** Smallest painted text run in a normalized standalone SVG, at its natural size. */
export function smallestSvgTextPt(
  markup: string,
  nativeMetrics = false,
): number | undefined {
  const xml = new DOMParser().parseFromString(markup, "image/svg+xml");
  let minimum = Infinity;
  for (const run of xml.querySelectorAll<SVGElement>("text,tspan")) {
    if (
      run.closest(
        'defs,[display="none"],[visibility="hidden"],[opacity="0"]',
      ) ||
      !Array.from(run.childNodes).some(
        (n) => n.nodeType === Node.TEXT_NODE && n.textContent?.trim(),
      )
    )
      continue;
    const pt = measure(run, "font-size", nativeMetrics);
    if (Number.isFinite(pt) && pt > 0) minimum = Math.min(minimum, pt);
  }
  return Number.isFinite(minimum) ? minimum : undefined;
}
function sampleId(element: SVGElement) {
  const label =
    element.closest(
      "[data-node],[data-edge],[data-group],[data-edge-label],[data-id],[data-from]",
    ) ?? element;
  const edge = label.getAttribute("data-edge");
  return (
    label.getAttribute("data-node") ??
    label.getAttribute("data-group") ??
    label.getAttribute("data-edge-label") ??
    label.getAttribute("data-id") ??
    (edge === "true" ? null : edge) ??
    (label.hasAttribute("data-from")
      ? `${label.getAttribute("data-from")}→${label.getAttribute("data-to")}`
      : null) ??
    (element.id || undefined)
  );
}
/** The normalized SVG uses a one-to-one CSS-pixel viewBox. The size on the
 * standalone SVG is its planned placement, independent of the embedding page. */
export function prepareOutput(
  markup: string,
  viewBox: readonly number[],
  paper: PaperInput,
  nativeMetrics = false,
) {
  const doc = new DOMParser().parseFromString(markup, "image/svg+xml");
  const svg = doc.documentElement;
  const before = {
    widthPt: cssPxToPt(viewBox[2]),
    heightPt: cssPxToPt(viewBox[3]),
  };
  const after = {
    widthPt: before.widthPt * paper.plannedScale,
    heightPt: before.heightPt * paper.plannedScale,
  };
  const samples: PrintSample[] = [];
  const diagnostics: Diagnostic[] = [];
  const textStyles = new Map<string, AppliedAppearance["text"][number]>();
  const ruleStyles = new Map<string, AppliedAppearance["rules"][number]>();
  const nodeColors = new Map<string, NodeColors>();
  function recordPaint(
    id: string,
    role: keyof NodeColors,
    element: SVGElement,
    color: string,
  ) {
    if (color === "none" || element.closest('[display="none"]')) return;
    const visibility = inherited(element, "visibility");
    if (visibility === "hidden" || visibility === "collapse") return;
    const seen = nodeColors.get(id) ?? {
      box: new Set<string>(),
      text: new Set<string>(),
    };
    // Opacity of a parent applies to the whole group. Skip unknown
    // compositing instead of treating a transparent label as opaque.
    const opaque =
      Number(inherited(element, "fill-opacity") || 1) === 1 &&
      !element.closest('[opacity]:not([opacity="1"])');
    seen[role].add(opaque ? color : "");
    nodeColors.set(id, seen);
  }
  const measuredPaths = new Map<string, Set<number>>();
  function record(kind: "edge" | "rule", id: string, pt: number) {
    const base = `svg.${kind}.${id}`;
    const values = measuredPaths.get(base) ?? new Set<number>();
    if (values.has(pt)) return;
    const path = values.size ? `${base}.run${values.size + 1}` : base;
    values.add(pt);
    measuredPaths.set(base, values);
    if (Number.isFinite(pt) && pt > 0) samples.push({ path, kind, pt });
    else
      diagnostics.push({
        code: "measurement.missing",
        path,
        message: "静的SVGから有効な実寸を取得できません。",
      });
  }
  const marks = svg.querySelectorAll<SVGElement>(
    "text[data-zg-role],[data-zg-rule]",
  );
  for (const [index, element] of marks.entries()) {
    const id = sampleId(element) ?? String(index + 1);
    const ruleRole = element.getAttribute("data-zg-rule");
    if (ruleRole !== null) {
      const rule = {
        role: ruleRole,
        color: inherited(element, "stroke"),
        widthPt: measure(element, "stroke-width", nativeMetrics),
        dash: inherited(element, "stroke-dasharray"),
      };
      if (ruleRole === "node")
        recordPaint(id, "box", element, inherited(element, "fill"));
      ruleStyles.set(JSON.stringify(rule), rule);
      record("rule", id, rule.widthPt);
      continue;
    }
    const role = element.getAttribute("data-zg-role") ?? "";
    // An inline tspan can have a smaller size or a different face than its
    // parent. Inspect the element that directly owns each displayed text run.
    const runs = [element, ...element.querySelectorAll<SVGElement>("tspan")];
    for (const run of runs) {
      if (
        ![...run.childNodes].some(
          (node) =>
            node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
        )
      )
        continue;
      const text = {
        role,
        family: inherited(run, "font-family"),
        color: inherited(run, "fill"),
        sizePt: measure(run, "font-size", nativeMetrics),
      };
      textStyles.set(JSON.stringify(text), text);
      if (role === "node") recordPaint(id, "text", run, text.color);
      if (role === "edge") record("edge", id, text.sizePt);
    }
  }
  if (!nativeMetrics && !svg.querySelector("[data-zg-rule]"))
    diagnostics.push({
      code: "measurement.missing",
      path: "svg.rule",
      message: "通常罫の寸法を取得できません。",
    });
  svg.setAttribute("width", `${after.widthPt}pt`);
  svg.setAttribute("height", `${after.heightPt}pt`);
  return {
    svg: new XMLSerializer().serializeToString(svg),
    readability: checkNodeReadability(nodeColors),
    appearance: {
      text: [...textStyles.values()],
      rules: [...ruleStyles.values()],
    },
    before,
    after,
    samples,
    diagnostics,
  };
}

export function checkOutput(
  drawn: Extract<EngineResult, { ok: true }>,
  paper: PaperInput,
  theme: ResolvedTheme,
  options: DiagramRequest,
  mode: Mode,
  nativeMetrics = false,
): Result<{
  svg: string;
  placement: Placement;
  fits: boolean;
  diagnostics: Diagnostic[];
  appearance: AppliedAppearance;
}> {
  const output = prepareOutput(drawn.svg, drawn.viewBox, paper, nativeMetrics);
  if (output.diagnostics.length)
    return { ok: false, diagnostics: output.diagnostics };
  const checked = inspectPlacement(
    paper,
    output.before,
    output.samples,
    theme.minimums,
  );
  if (!checked.ok) {
    const allowAnyOverflow = mode === "view" && options.allowOverflow === true;
    const allowed = checked.diagnostics.every(
      (issue) =>
        issue.code === "paper.overflow" &&
        (allowAnyOverflow ||
          (options.allowVerticalPagination === true &&
            issue.path === "paper.heightPt")),
    );
    if (!allowed) return checked;
  }
  const placement = checked.ok
    ? checked.value
    : {
        before: output.before,
        after: output.after,
        plannedScale: paper.plannedScale,
        additionalScale: 1,
        totalScale: paper.plannedScale,
        samples: output.samples.map((s) => ({
          ...s,
          effectivePt: s.pt * paper.plannedScale,
        })),
      };

  return {
    ok: true,
    value: {
      svg: output.svg,
      placement,
      fits: checked.ok,
      appearance: output.appearance,
      diagnostics: checked.ok
        ? output.readability
        : [...checked.diagnostics, ...output.readability],
    },
  };
}
