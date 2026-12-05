import { EngineError } from "./types";

const html = "http://www.w3.org/1999/xhtml";
const svg = "http://www.w3.org/2000/svg";
function unsupported(reason: string): never {
  throw new EngineError(
    "unsupported-label",
    "svg.foreignObject",
    `HTMLラベルを静的な文字に変換できません。${reason}`,
  );
}
const layoutValues: Record<string, RegExp> = {
  display: /^(?:inline|inline-block|block|table|table-cell)$/,
  "text-align": /^(?:left|right|center|start|end)$/,
  "vertical-align": /^(?:top|middle|bottom|baseline)$/,
  "white-space": /^(?:normal|nowrap|pre|pre-wrap)$/,
  width: /^(?:auto|100%|\d+(?:\.\d+)?px)$/,
  "max-width": /^(?:none|100%|\d+(?:\.\d+)?px)$/,
  "line-height": /^(?:normal|\d+(?:\.\d+)?(?:px|em)?)$/,
  margin: /^0(?:px)?$/,
  "margin-block": /^0(?:px)?$/,
};

// This is the boundary before the SVG is attached to a live document. Only
// inert text containers can enter it. Styled/rich/external HTML is diagnosed.
export function validateHtmlLabel(fo: Element) {
  for (const attr of fo.attributes) {
    if (
      !["x", "y", "width", "height", "id", "class", "transform"].includes(
        attr.name,
      )
    )
      unsupported(`外側の属性「${attr.name}」は未対応です。`);
  }
  for (const key of ["width", "height"]) {
    const value = Number(fo.getAttribute(key));
    if (!Number.isFinite(value) || value <= 0)
      unsupported("有効な表示枠が必要です。");
  }
  for (const el of fo.querySelectorAll("*")) {
    if (
      el.namespaceURI !== html ||
      !["div", "p", "span", "br"].includes(el.localName)
    )
      unsupported(`要素「${el.localName}」は未対応です。`);
    for (const attr of el.attributes) {
      if (attr.name === "xmlns") continue;
      if (
        attr.name === "class" &&
        /^(?:nodeLabel|edgeLabel|label)$/.test(attr.value)
      )
        continue;
      if (attr.name === "style") {
        // Validate the literal declarations, including ones the browser would
        // otherwise discard. A CSS parser must not turn an unknown input into
        // a silently accepted declaration.
        for (const raw of attr.value
          .split(";")
          .filter((value) => value.trim())) {
          const m = /^\s*([a-z-]+)\s*:\s*([^:;]+?)\s*$/.exec(raw);
          if (
            !m ||
            !Object.hasOwn(layoutValues, m[1]) ||
            !layoutValues[m[1]].test(m[2])
          )
            unsupported("このインラインスタイルが指定されています。");
        }
        continue;
      }
      unsupported(`属性「${attr.name}」は未対応です。`);
    }
  }
}

const segments = new Intl.Segmenter("ja", { granularity: "grapheme" });
interface Run {
  text: string;
  top: number;
  left: number;
}
function visibleRuns(node: Text, range: Range): Run[] {
  range.selectNodeContents(node);
  const rectangles = [...range.getClientRects()].filter(
    (r) => r.width > 0 && r.height > 0,
  );
  if (!rectangles.length) return [];
  if (rectangles.length === 1)
    return [
      { text: node.data, top: rectangles[0].top, left: rectangles[0].left },
    ];
  // Split a wrapped run only at grapheme boundaries, never inside a surrogate,
  // combining sequence, or emoji. Adjacent graphemes on a row form one tspan.
  const lines: Run[] = [];
  for (const { segment, index } of segments.segment(node.data)) {
    range.setStart(node, index);
    range.setEnd(node, index + segment.length);
    const rect = range.getBoundingClientRect();
    if (!rect.width) continue;
    const last = lines.at(-1);
    if (last && Math.abs(rect.top - last.top) < 0.25) last.text += segment;
    else lines.push({ text: segment, top: rect.top, left: rect.left });
  }
  return lines;
}

/** Measure the actual plain HTML in an isolated SVG. Preserve real left/right
 * and block alignment, wrapped rows and fonts in local SVG user coordinates. */
export function flattenHtmlLabel(fo: SVGForeignObjectElement) {
  const matrix = fo.getScreenCTM();
  if (
    !matrix ||
    matrix.a <= 0 ||
    matrix.d <= 0 ||
    Math.abs(matrix.b) > 1e-5 ||
    Math.abs(matrix.c) > 1e-5
  )
    unsupported("回転または反転したHTMLの文字位置は計測できません。");
  const inverse = matrix.inverse();
  const doc = fo.ownerDocument;
  const text = doc.createElementNS(svg, "text");
  text.setAttribute("text-anchor", "start");
  text.setAttribute("dominant-baseline", "alphabetic");
  for (const key of ["id", "class", "transform"])
    if (fo.hasAttribute(key))
      text.setAttribute(key, fo.getAttribute(key) ?? "");
  const tree = doc.createTreeWalker(fo, NodeFilter.SHOW_TEXT);
  const range = doc.createRange();
  const canvas = doc.createElement("canvas").getContext("2d");
  if (!canvas) unsupported("文字寸法を計測できません。");
  const parentMetrics = new WeakMap<
    Element,
    {
      ascent: number;
      color: string;
      size: string;
      family: string;
      weight: string;
      style: string;
      space: string;
    }
  >();
  let current = tree.nextNode();
  while (current) {
    const item = current as Text,
      parent = item.parentElement;
    if (!parent) unsupported("文字列の配置先がありません。");
    let info = parentMetrics.get(parent);
    if (!info) {
      const cs = getComputedStyle(parent);
      if (cs.writingMode !== "horizontal-tb" || cs.direction !== "ltr")
        unsupported("この書字方向は未対応です。");
      const font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      canvas.font = font;
      info = {
        ascent: canvas.measureText(item.data).fontBoundingBoxAscent,
        color: cs.color,
        size: cs.fontSize,
        family: cs.fontFamily,
        weight: cs.fontWeight,
        style: cs.fontStyle,
        space: cs.whiteSpace,
      };
      if (!Number.isFinite(info.ascent))
        unsupported("ローカル書体の基準線を計測できません。");
      parentMetrics.set(parent, info);
    }
    for (const run of visibleRuns(item, range)) {
      const point = new DOMPoint(run.left, run.top).matrixTransform(inverse);
      const span = doc.createElementNS(svg, "tspan");
      span.setAttribute("x", String(point.x));
      span.setAttribute("y", String(point.y + info.ascent));
      span.setAttribute("fill", info.color);
      span.setAttribute("font-size", info.size);
      span.setAttribute("font-family", info.family);
      span.setAttribute("font-style", info.style);
      span.setAttribute("font-weight", info.weight);
      span.setAttribute("white-space", "pre");
      span.textContent = info.space.startsWith("pre")
        ? run.text
        : run.text.replace(/[ \t\r\n\f]+/g, " ");
      text.append(span);
    }
    current = tree.nextNode();
  }
  if (!text.textContent?.trim()) unsupported("可視の文字列がありません。");
  fo.replaceWith(text);
}
