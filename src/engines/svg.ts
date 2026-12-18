import type { RequirementFields } from "../native-requirement-fields";
import {
  ClassFieldPairs,
  conflictingClassWhitespace,
  discardOverriddenClassPair,
  excludedClassOwners,
  preserveClassWordGaps,
  preserveReflowedClassSpaces,
  restoreClassMemberModifiers,
} from "./class-labels";
import { hasWhiteActivePaper, stockActiveIds } from "./gantt-active-outline";
import {
  hasStockMilestoneTransform,
  serializeGanttMilestones,
} from "./gantt-milestone";
import { flattenHtmlLabel, validateHtmlLabel } from "./html-label";
import {
  includeNativeLabels,
  recordNativeMetrics,
  resolveTimelineMarker,
  useJourneySvgLabels,
} from "./native-svg";
import { serializeRequirementFields } from "./requirement-fields";
import {
  captureGeometry,
  cssGeometry,
  verifyMetricSpace,
} from "./svg-geometry";
import { removeDuplicateTimelineLineOffset } from "./timeline-labels";
import { EngineError } from "./types";

export const SVG_NS = "http://www.w3.org/2000/svg";
const XML_NS = "http://www.w3.org/XML/1998/namespace";
const supported = new Set(
  "svg g defs symbol use path rect line polyline polygon circle ellipse text tspan title desc marker style filter feDropShadow clipPath mask linearGradient radialGradient stop".split(
    " ",
  ),
);
const geometry = new Set(
  "id class viewBox preserveAspectRatio x y x1 x2 y1 y2 dx dy cx cy fx fy r rx ry width height points d transform rotate textLength lengthAdjust markerWidth markerHeight markerUnits refX refY orient overflow filterUnits primitiveUnits stdDeviation gradientUnits gradientTransform offset clipPathUnits maskUnits maskContentUnits role version".split(
    " ",
  ),
);
// Freeze only SVG presentation properties. Geometry (especially transform and
// lengths in user coordinates) must retain its original coordinate system.
const paint =
  "color fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-dasharray stroke-dashoffset stroke-linecap stroke-linejoin stroke-miterlimit opacity paint-order vector-effect visibility display marker-start marker-mid marker-end clip-path clip-rule mask filter flood-color flood-opacity stop-color stop-opacity".split(
    " ",
  );
const typography =
  "font-family font-size font-weight font-style font-stretch font-variant letter-spacing word-spacing text-decoration text-anchor dominant-baseline alignment-baseline baseline-shift direction unicode-bidi white-space".split(
    " ",
  );
export const frozenSvgProperties = Object.freeze([...paint, ...typography]);
const initialNonInherited: Record<string, string> = {
  opacity: "1",
  display: "inline",
  "vector-effect": "none",
  "clip-path": "none",
  mask: "none",
  filter: "none",
  "baseline-shift": "0px",
  "unicode-bidi": "normal",
  "stop-color": "rgb(0, 0, 0)",
  "stop-opacity": "1",
  "flood-color": "rgb(0, 0, 0)",
  "flood-opacity": "1",
};
const cssAllowed = new Set([
  ...frozenSvgProperties,
  ...cssGeometry,
  "background",
  "background-color",
  "text-align",
  "vertical-align",
  "margin",
  "margin-block",
  "margin-top",
  "margin-bottom",
  "line-height",
  "color-interpolation",
  "shape-rendering",
  "text-rendering",
]);
const localUrl = /url\(\s*(['"]?)#([\w:.%-]+)\1\s*\)/gi;
let count = 0;
const instance = Math.random().toString(36).slice(2);
export function diagramId() {
  return `zg-${instance}-${++count}`;
}

function unsafe(message: string): never {
  throw new EngineError("unsafe-svg", "svg", message);
}
function checkResourceTokens(value: string) {
  // CSS escapes and secondary network primitives have no role in this static
  // print vocabulary. Validate before importing any element into a live tree.
  const plain = value.replace(localUrl, "");
  if (
    /\\|@(?:import|font-face|namespace|document)|(?:url|(?:-webkit-)?image(?:-set)?|cross-fade|paint|element|attr)\s*\(|(?:https?|data|javascript|file):/i.test(
      plain,
    )
  )
    unsafe("SVGのスタイルは図内の参照とローカルな描画値だけを使用できます。");
}

function checkCss(css: string, conflictingSelectors?: string[]): string {
  // Beautiful 1.1.3 emits this stylesheet import for every SVG. The local
  // font has already been resolved by the caller. Never attach this @import.
  const local = css
    .replace(
      /@import\s+url\(['"]https:\/\/fonts\.googleapis\.com\/css2\?[^'"()]*['"]\);?/gi,
      "",
    )
    .replace(/\/\*[\s\S]*?\*\//g, "");
  checkResourceTokens(local);
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(local);
  const rules: string[] = [];
  for (const rule of Array.from(sheet.cssRules)) {
    if (rule instanceof CSSKeyframesRule) continue;
    if (!(rule instanceof CSSStyleRule))
      unsafe("この種類のスタイル規則を静的SVGに変換できません。");
    // Drop animation, pointer handling, layout-media and UI-only rules. Native
    // shapes and text are captured below using their computed presentation.
    if (conflictingSelectors && conflictingClassWhitespace(rule.style))
      conflictingSelectors.push(rule.selectorText);
    const declarations = safeDeclarations(rule.style);
    if (declarations.length)
      rules.push(`${rule.selectorText}{${declarations.join(";")}}`);
  }
  return rules.join("\n");
}

function safeDeclarations(style: CSSStyleDeclaration) {
  const result: string[] = [];
  for (const key of Array.from(style)) {
    if (!cssAllowed.has(key) && !/^--[\w-]+$/.test(key)) continue;
    const value = style.getPropertyValue(key);
    checkResourceTokens(value);
    result.push(
      `${key}:${value}${style.getPropertyPriority(key) ? " !important" : ""}`,
    );
  }
  return result;
}

function viewBoxOf(root: Element): [number, number, number, number] {
  const parts = (root.getAttribute("viewBox") ?? "").trim().split(/[\s,]+/);
  const values = parts.map(Number);
  if (
    parts.length !== 4 ||
    !values.every(Number.isFinite) ||
    values[2] <= 0 ||
    values[3] <= 0
  )
    throw new EngineError(
      "invalid-viewbox",
      "svg.viewBox",
      "SVGのviewBoxには正の幅と高さが必要です。",
    );
  return [values[0], values[1], values[2], values[3]];
}

function inspectAttributes(element: Element) {
  for (const attr of [...element.attributes]) {
    const { name, value } = attr;
    if (
      (["rect", "line", "g"].includes(element.localName) && name === "name") ||
      name.startsWith("xmlns") ||
      name === "xml:space" ||
      (attr.localName === "lang" &&
        (attr.namespaceURI === XML_NS || attr.namespaceURI === null)) ||
      name.startsWith("data-") ||
      name.startsWith("aria-")
    )
      continue;
    if (/^on/i.test(name)) unsafe("SVGのイベント属性は利用できません。");
    if (name === "href" || name === "xlink:href") {
      if (element.localName !== "use" || !/^#[\w:.%-]+$/.test(value))
        unsafe("SVGの外部参照は利用できません。");
      continue;
    }
    if (name === "style") {
      checkResourceTokens(value);
      const allowed = safeDeclarations((element as SVGElement).style);
      if (allowed.length) element.setAttribute("style", allowed.join(";"));
      else element.removeAttribute("style");
    } else if (frozenSvgProperties.includes(name) || cssAllowed.has(name)) {
      checkResourceTokens(value);
    } else if (!geometry.has(name)) {
      throw new EngineError(
        "unsupported-svg-attribute",
        `svg.${element.localName}.${name}`,
        "この属性の静的な再現には対応していません。",
      );
    }
  }
}

export interface NormalizeOptions {
  background?: string;
  nativeType?: string;
  measureNative?: boolean;
  portableTimelineBaseline?: boolean;
  collectClassFieldSpaces?: boolean;
  requirementFields?: RequirementFields | null;
  portableGanttMilestones?: boolean;
  activeMilestoneAccent?: string;
  configure?: (svg: SVGSVGElement, classFields?: ClassFieldPairs) => void;
  observe?: (svg: SVGSVGElement) => void;
  // Final DOM context, including paper-dependent CSS. Only for in-place
  // changes that preserve the measured label geometry and drawing extent.
  onPaper?: (svg: SVGSVGElement, paper: SVGRectElement) => void;
  observeFrozen?: (
    svg: SVGSVGElement,
    presentation: ReadonlyMap<Element, readonly string[]>,
  ) => void;
}

function prepared(
  source: string,
  nativeType?: string,
  excluded?: number[],
  active?: { ids?: Set<string> },
) {
  if (/<!DOCTYPE|<\?xml-stylesheet/i.test(source))
    unsafe("文書型宣言や外部スタイルシートは使用できません。");
  const xml = new DOMParser().parseFromString(source, "image/svg+xml");
  const root = xml.documentElement;
  if (
    root.localName !== "svg" ||
    root.namespaceURI !== SVG_NS ||
    xml.querySelector("parsererror")
  )
    throw new EngineError(
      "invalid-svg",
      "svg",
      "エンジンの応答が有効なSVGではありません。",
    );
  if (active) active.ids = stockActiveIds(root);
  if (nativeType === "timeline") resolveTimelineMarker(root);
  if (nativeType === "journey") useJourneySvgLabels(root);
  if (nativeType === "classDiagram") restoreClassMemberModifiers(root);
  let sanitizedSheets: Map<Element, string> | undefined;
  if (excluded) {
    const selectors: string[] = [];
    sanitizedSheets = new Map();
    for (const sheet of root.querySelectorAll("style"))
      if (sheet.namespaceURI === SVG_NS && !sheet.closest("foreignObject"))
        sanitizedSheets.set(
          sheet,
          checkCss(sheet.textContent ?? "", selectors),
        );
    excluded.push(...excludedClassOwners(root, selectors));
  }
  function visit(element: Element) {
    if (
      element.namespaceURI === SVG_NS &&
      element.localName === "foreignObject"
    ) {
      validateHtmlLabel(element);
      return;
    }
    if (element.namespaceURI !== SVG_NS || !supported.has(element.localName))
      unsafe(`「${element.localName}」を印刷SVGへ取り込めません。`);
    inspectAttributes(element);
    if (element.localName === "style")
      element.textContent =
        sanitizedSheets?.get(element) ?? checkCss(element.textContent ?? "");
    else for (const child of element.children) visit(child);
  }
  visit(root);
  return root;
}

function rewriteLocal(value: string, ids: Map<string, string>, path: string) {
  const lookup = (original: string) => {
    const newId = ids.get(original);
    if (!newId)
      throw new EngineError(
        "broken-svg-reference",
        path,
        `図内に参照先「${original}」がありません。`,
      );
    return newId;
  };
  if (path === "href" || path === "xlink:href")
    return `#${lookup(value.slice(1))}`;
  if (path === "aria-labelledby" || path === "aria-describedby")
    return value.trim().split(/\s+/).map(lookup).join(" ");
  if (!/url\(/i.test(value)) return value;
  checkResourceTokens(value);
  return value.replace(
    localUrl,
    (_match, _quote, original) => `url(#${lookup(original)})`,
  );
}

// Localized OpenType glyphs can have different widths for the same font and
// text. Carry the actual DOM language into the standalone file before reading
// any geometry. Empty author declarations are meaningful and must survive.
function freezeInheritedLanguage(svg: SVGSVGElement) {
  if (svg.hasAttribute("lang") || svg.hasAttributeNS(XML_NS, "lang")) return;
  let node: Node | null = svg.parentNode;
  while (node) {
    if (node instanceof Element) {
      const language = node.hasAttributeNS(XML_NS, "lang")
        ? node.getAttributeNS(XML_NS, "lang")
        : node.getAttribute("lang");
      if (language !== null) {
        svg.setAttribute("lang", language);
        return;
      }
    }
    node = node instanceof ShadowRoot ? node.host : node.parentNode;
  }
}

export function normalizeSvg(source: string, options: NormalizeOptions = {}) {
  const div = document.createElement("div");
  div.style.cssText =
    "all:initial!important;position:fixed!important;left:-100000px!important;top:0!important;pointer-events:none!important;color:black!important;font:16px sans-serif!important;visibility:visible!important";
  const shadow = div.attachShadow({ mode: "closed" });
  const excluded =
    options.collectClassFieldSpaces && options.nativeType === "classDiagram"
      ? ([] as number[])
      : undefined;
  const active: { ids?: Set<string> } | undefined =
    options.activeMilestoneAccent ? {} : undefined;
  const parsed = prepared(source, options.nativeType, excluded, active);
  let box = viewBoxOf(parsed);
  const svg = document.importNode(parsed, true) as unknown as SVGSVGElement;
  const classFields = excluded ? new ClassFieldPairs() : undefined;
  if (classFields && excluded?.length) {
    const owners = svg.querySelectorAll("g.members-group text");
    for (const index of excluded) classFields.excludedOwners.add(owners[index]);
  }
  document.body.append(div);
  try {
    shadow.append(svg);
    const portableGantt =
      options.nativeType === "gantt" &&
      options.portableGanttMilestones &&
      hasStockMilestoneTransform(svg);
    const activeMarkers =
      portableGantt && active?.ids
        ? [...svg.querySelectorAll<SVGRectElement>("rect.milestone")].filter(
            (rect) => active.ids?.has(rect.id),
          )
        : [];
    freezeInheritedLanguage(svg);
    for (const fo of svg.querySelectorAll<SVGForeignObjectElement>(
      "foreignObject",
    ))
      flattenHtmlLabel(fo);
    options.configure?.(svg, classFields);
    if (options.nativeType) {
      includeNativeLabels(svg);
      box = viewBoxOf(svg);
    }
    if (options.measureNative) recordNativeMetrics(svg);
    options.observe?.(svg);
    if (options.background) {
      const rect = document.createElementNS(SVG_NS, "rect");
      for (const [i, name] of ["x", "y", "width", "height"].entries())
        rect.setAttribute(name, String(box[i]));
      rect.style.setProperty("fill", options.background, "important");
      rect.style.setProperty("stroke", "none", "important");
      rect.setAttribute("data-zg-role", "paper");
      svg.prepend(rect);
      options.onPaper?.(svg, rect);
    }
    const nodes = [svg, ...svg.querySelectorAll<SVGElement>("*:not(style)")];
    const geometricCss = captureGeometry(svg);
    verifyMetricSpace(svg, geometricCss, options.measureNative);
    const ids = new Map<string, string>();
    const prefix = diagramId();
    const assigned = new WeakMap<SVGElement, string>();
    const duplicates = new Set<string>();
    let idIndex = 0;
    for (const node of nodes) {
      if (!node.id) continue;
      if (ids.has(node.id)) {
        if (options.nativeType !== "mindmap")
          throw new EngineError(
            "duplicate-svg-id",
            "svg.id",
            `SVGに重複したID「${node.id}」があります。`,
          );
        duplicates.add(node.id);
      }
      const fresh = `${prefix}-${idIndex++}`;
      ids.set(node.id, fresh);
      assigned.set(node, fresh);
    }
    // Mermaid 12 gives a mindmap shape and its container the same ID. They
    // may share a CSS selector, which we freeze below. An actual reference
    // (marker, use, aria etc.) to either one is ambiguous and must fail.
    for (const id of duplicates) ids.delete(id);
    // Read all styles first. Removing a style on a parent before measuring its
    // children would silently change inherited colours, fonts or CSS variables.
    const computed = new Map<Element, string[]>();
    const frozen = nodes.map((node) => {
      if (classFields) discardOverriddenClassPair(node, classFields);
      const cs = getComputedStyle(node);
      const pairs: [string, string][] = [];
      if (
        node.hasAttribute("data-zg-rule") &&
        cs.vectorEffect === "non-scaling-stroke"
      )
        throw new EngineError(
          "unsupported-svg-transform",
          "svg.stroke",
          "この罫は配置倍率に応じて太さが変わらないため、通常の線幅として仕上がりを判定できません。",
        );
      const values = frozenSvgProperties.map((key) => cs.getPropertyValue(key));
      const parent = node.parentElement
        ? computed.get(node.parentElement)
        : undefined;
      for (const [i, key] of frozenSvgProperties.entries()) {
        const value = values[i];
        if (!value) continue;
        const baseline = initialNonInherited[key] ?? parent?.[i];
        // Retain explicit attributes, physical measurements, and changes from
        // SVG inheritance. Flat dense diagrams avoid 30+ redundant attributes
        // on each path and tspan while preserving paint/searchable text.
        const metric =
          (key === "font-size" && node.hasAttribute("data-zg-role")) ||
          (key === "stroke-width" && node.hasAttribute("data-zg-rule"));
        if (value !== baseline || node.hasAttribute(key) || metric)
          pairs.push([key, rewriteLocal(value, ids, key)]);
      }
      computed.set(node, values);
      return pairs;
    });
    for (const style of svg.querySelectorAll("style")) style.remove();
    nodes.forEach((node, i) => {
      node.removeAttribute("style");
      if (node.id) node.setAttribute("id", assigned.get(node) as string);
      for (const attr of [...node.attributes]) {
        if (
          /^(?:href|xlink:href|aria-labelledby|aria-describedby)$/.test(
            attr.name,
          )
        )
          node.setAttributeNS(
            attr.namespaceURI,
            attr.name,
            rewriteLocal(attr.value, ids, attr.name),
          );
      }
      for (const [key, value] of frozen[i]) node.setAttribute(key, value);
      for (const [key, value] of geometricCss.get(node) ?? [])
        node.style.setProperty(key, value);
    });
    if (options.nativeType === "classDiagram") preserveClassWordGaps(svg);
    if (classFields) preserveReflowedClassSpaces(svg, classFields);
    if (options.nativeType === "timeline" && options.portableTimelineBaseline)
      removeDuplicateTimelineLineOffset(svg);
    svg.setAttribute("width", String(box[2]));
    svg.setAttribute("height", String(box[3]));
    options.observeFrozen?.(svg, computed);
    return {
      svg: portableGantt
        ? serializeGanttMilestones(
            svg,
            undefined,
            options.activeMilestoneAccent &&
              activeMarkers.length &&
              activeMarkers.length === active?.ids?.size &&
              hasWhiteActivePaper(svg, activeMarkers)
              ? {
                  markers: activeMarkers,
                  accent: options.activeMilestoneAccent,
                }
              : undefined,
          )
        : options.nativeType === "requirementDiagram" &&
            options.requirementFields
          ? serializeRequirementFields(svg, options.requirementFields)
          : new XMLSerializer().serializeToString(svg),
      viewBox: box,
    };
  } finally {
    div.remove();
  }
}
