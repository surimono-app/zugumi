import { auditSequenceMessageInk } from "./native-sequence-caption-messages";
import { sequenceHeightSelfCurve } from "./native-sequence-height";
import { measureSequenceMessageInk } from "./native-sequence-message-clearance";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

const words = new Intl.Segmenter("ja", { granularity: "word" });
const japanese =
  /^[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]{4,24}$/u;
const paintProperties = [
  "fontSize",
  "fontFamily",
  "fontStyle",
  "fontWeight",
  "fontStretch",
  "fontVariant",
  "letterSpacing",
  "wordSpacing",
  "textDecorationLine",
  "fill",
  "fillOpacity",
  "stroke",
  "strokeWidth",
  "strokeOpacity",
  "direction",
  "writingMode",
  "opacity",
  "visibility",
  "display",
  "paintOrder",
  "strokeDasharray",
  "strokeDashoffset",
  "strokeLinecap",
  "strokeLinejoin",
  "strokeMiterlimit",
  "markerStart",
  "markerMid",
  "markerEnd",
  "clipPath",
  "mask",
  "filter",
  "mixBlendMode",
  "transform",
  "textAnchor",
  "dominantBaseline",
  "alignmentBaseline",
] as const;
const textPaint = (element: Element) => {
  const style = getComputedStyle(element);
  return paintProperties.map((property) => style[property]).join("|");
};
const attributeRows = (element: Element, excluded: Set<string>) =>
  [...element.attributes]
    .filter(
      (attribute) =>
        attribute.namespaceURI !== null || !excluded.has(attribute.name),
    )
    .map((attribute) => [
      attribute.namespaceURI,
      attribute.name,
      attribute.value,
    ])
    .sort((left, right) =>
      JSON.stringify(left).localeCompare(JSON.stringify(right)),
    );

/** Bind the outer transaction to the original drawing, before the first
 * heading write. The inner lane repair takes a later snapshot and cannot
 * detect an earlier side effect. Only its documented horizontal coordinates,
 * the planned heading boxes and the bounded existing patches may differ. */
function retainedLayout(svg: SVGSVGElement): string {
  const visit = (node: Node): unknown => {
    if (!(node instanceof Element)) return [node.nodeType, node.nodeValue];
    const excluded = new Set<string>();
    let geometry: unknown;
    if (node === svg) {
      for (const name of [
        "width",
        "height",
        "viewBox",
        "data-zg-sequence-columns",
        "data-zg-sequence-self-label",
        "data-zg-sequence-same-row-headings",
      ])
        excluded.add(name);
    } else if (node.matches('rect[data-zg-role="paper"]')) {
      excluded.add("y");
      excluded.add("height");
    } else if (
      node.matches('rect[data-zg-sequence-caption-background="paper"]') ||
      (node.matches("rect.actor-top") &&
        node.closest('g[data-et="participant"]'))
    ) {
      for (const name of ["x", "y", "width", "height"]) excluded.add(name);
    } else if (node.matches('text,tspan,rect[class^="activation"]')) {
      excluded.add("x");
    } else if (
      node.matches('line.actor-line,line[data-et="message"],line.loopLine')
    ) {
      excluded.add("x1");
      excluded.add("x2");
    } else if (node.matches('path[data-et="message"]')) {
      const path = node.getAttribute("d") ?? "";
      if (!sequenceHeightSelfCurve(path))
        throw Error("unknown outer self curve");
      const values = path
        .match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu)
        ?.map(Number);
      if (values?.length !== 8) throw Error("unmeasured outer self curve");
      excluded.add("d");
      geometry = ["event-times", values[1], values[7]];
    } else if (node.matches("polygon.labelBox")) {
      const points = (node.getAttribute("points") ?? "")
        .trim()
        .split(/[\s,]+/u)
        .map(Number);
      if (
        points.length < 6 ||
        points.length % 2 ||
        !points.every(Number.isFinite)
      )
        throw Error("unknown outer keyword polygon");
      excluded.add("points");
      geometry = points.map((value, index) =>
        Number((index % 2 ? value : value - points[0]).toFixed(5)),
      );
    }
    const children =
      node.matches("text.actor") && node.closest('g[data-et="participant"]')
        ? ["complete-heading", node.textContent]
        : [...node.childNodes].map(visit);
    return [
      node.namespaceURI,
      node.localName,
      attributeRows(node, excluded),
      textPaint(node),
      geometry,
      children,
    ];
  };
  return JSON.stringify(visit(svg));
}

/** A final automatic trial may give Japanese participant names two natural
 * rows. Keep complete words and source characters; authored rows and Latin
 * identifiers are not candidates for this bounded heading donation. */
export function sequenceSameRowHeadingLines(
  text: string,
  measure: (text: string) => number,
): [string, string] | undefined {
  if (!japanese.test(text)) return;
  const parts = [...words.segment(text)].map((part) => part.segment);
  if (parts.length < 2 || parts.length > 12 || parts.join("") !== text) return;
  const original = measure(text);
  if (!Number.isFinite(original) || original <= 0) return;
  const candidates = parts.slice(1).map((_, index) => {
    const lines: [string, string] = [
      parts.slice(0, index + 1).join(""),
      parts.slice(index + 1).join(""),
    ];
    const widths = lines.map(measure);
    return { lines, widths, width: Math.max(...widths) };
  });
  return candidates
    .filter(
      (candidate) =>
        candidate.widths.every(
          (width) => Number.isFinite(width) && width > 0,
        ) && candidate.width <= original * 0.75,
    )
    .sort((a, b) => a.width - b.width)[0]?.lines;
}

const number = (element: Element, name: string) =>
  element.hasAttribute(name) ? Number(element.getAttribute(name)) : NaN;
const identity = (element: Element, root: Element) => {
  for (
    let current: Element | null = element;
    current;
    current = current.parentElement
  ) {
    if (
      current.hasAttribute("transform") ||
      getComputedStyle(current).transform !== "none"
    )
      return false;
    if (current === root) return true;
  }
  return false;
};
const overlap = (
  a: { left: number; right: number; top: number; bottom: number },
  b: { left: number; right: number; top: number; bottom: number },
) =>
  a.left < b.right - 0.01 &&
  a.right > b.left + 0.01 &&
  a.top < b.bottom - 0.01 &&
  a.bottom > b.top + 0.01;

function textInkPairs(
  measured: NonNullable<ReturnType<typeof measureSequenceMessageInk>>,
) {
  const elements = [...measured.ink.keys()];
  const pairs = new Set<string>();
  for (const [index, element] of elements.entries()) {
    if (
      element.localName !== "text" &&
      !element.hasAttribute("data-zg-sequence-caption-background")
    )
      continue;
    const text = measured.ink.get(element);
    if (!text) throw Error("missing text ink");
    for (const [otherIndex, other] of elements.entries()) {
      if (index === otherIndex) continue;
      const ink = measured.ink.get(other);
      if (!ink) throw Error("missing obstacle ink");
      if (overlap(text, ink)) pairs.add(`${index}:${otherIndex}`);
    }
    measured.markerInk.forEach((marker, markerIndex) => {
      if (overlap(text, marker)) pairs.add(`${index}:marker${markerIndex}`);
    });
  }
  return pairs;
}

/** Reclaim heading width without staggering participants or moving event rows.
 * Every box keeps the old bottom edge and shares one new top edge. The extra
 * height grows upward; original lifelines, message times and activations stay
 * in place. The callback must prove the ordinary source-bound self-lane repair.
 * Any refusal or measurement/write failure restores the entire input SVG. */
export function trySequenceSameRowHeadings(
  svg: SVGSVGElement,
  source: string,
  maximumHeightPx: number,
  repair: () => boolean,
): boolean {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  let changed = false;
  try {
    if (
      !Number.isFinite(maximumHeightPx) ||
      maximumHeightPx <= 0 ||
      source.length > 8192 ||
      /^\s*---/u.test(source) ||
      /%%\{|<br\b|^\s*(?:actor|create|destroy|box|style|classDef)\b/imu.test(
        source,
      ) ||
      svg.hasAttribute("data-zg-sequence-same-row-headings") ||
      !identity(svg, svg)
    )
      return false;
    const parsed = sequenceMessageSource(source);
    const before = measureSequenceMessageInk(svg);
    const audit = auditSequenceMessageInk(svg, source);
    if (
      !parsed ||
      !before ||
      !audit?.contacts.length ||
      !parsed.messages.some((message) => message.from === message.to)
    )
      return false;
    const aliases = new Map(
      [
        ...source.matchAll(
          /^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$/gmu,
        ),
      ].map((match) => [match[1], match[2]]),
    );
    const groups = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
    ];
    if (
      groups.length < 4 ||
      groups.length > 12 ||
      groups.length !== aliases.size ||
      [...source.matchAll(/^[ \t]*participant[ \t]+/gmu)].length !==
        aliases.size ||
      aliases.size !== parsed.participants.length
    )
      return false;
    const canvas = document.createElement("canvas").getContext("2d");
    if (!canvas) return false;
    const previousPairs = textInkPairs(before);
    const previousElements = [...before.ink.keys()].map((element) =>
      [
        element.localName,
        element.getAttribute("class"),
        element.getAttribute("data-id"),
        element.closest("g[data-id]")?.getAttribute("data-id"),
      ].join("|"),
    );
    const headings = groups.map((group) => {
      const name = aliases.get(group.getAttribute("data-id") ?? "");
      const rects = [
        ...group.querySelectorAll<SVGRectElement>("rect.actor-top"),
      ];
      const texts = [...group.querySelectorAll<SVGTextElement>("text.actor")];
      const rect = rects[0],
        text = texts[0];
      const spans = text
        ? [...text.querySelectorAll<SVGTSpanElement>("tspan")]
        : [];
      const span = spans[0];
      if (
        !name ||
        group.getAttribute("data-type") !== "participant" ||
        rects.length !== 1 ||
        texts.length !== 1 ||
        spans.length !== 1 ||
        !span ||
        span.children.length ||
        span.hasAttribute("id") ||
        text.childNodes.length !== 1 ||
        text.textContent !== name ||
        !identity(group, svg) ||
        !identity(rect, svg) ||
        !identity(text, svg) ||
        !identity(span, svg) ||
        [...group.querySelectorAll("*")].some(
          (element) => !element.matches("rect.actor-top,text.actor,tspan"),
        )
      )
        throw Error("unknown automatic heading geometry");
      const style = getComputedStyle(span);
      const size = Number.parseFloat(style.fontSize);
      const stroke = Number.parseFloat(getComputedStyle(rect).strokeWidth) / 2;
      const box = text.getBBox();
      const ink = before.ink.get(text);
      const old = {
        x: number(rect, "x"),
        y: number(rect, "y"),
        width: number(rect, "width"),
        height: number(rect, "height"),
      };
      if (
        ![
          size,
          stroke,
          ...Object.values(old),
          box.x,
          box.y,
          box.width,
          box.height,
        ].every(Number.isFinite) ||
        !ink ||
        size <= 0 ||
        stroke < 0 ||
        old.width <= 0 ||
        old.height <= 0 ||
        style.stroke !== "none" ||
        style.writingMode !== "horizontal-tb" ||
        !["normal", "0px"].includes(style.letterSpacing) ||
        !["normal", "0px"].includes(style.wordSpacing) ||
        box.x < old.x + stroke - 0.04 ||
        box.x + box.width > old.x + old.width - stroke + 0.04 ||
        box.y < old.y - 0.04 ||
        box.y + box.height > old.y + old.height + 0.04
      )
        throw Error("unmeasured or already overflowing participant heading");
      canvas.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      const lines = sequenceSameRowHeadingLines(
        name,
        (label) => canvas.measureText(label).width,
      );
      if (!lines) throw Error("no natural two-row heading");
      return {
        id: group.getAttribute("data-id"),
        group,
        rect,
        text,
        span,
        paint: textPaint(span),
        spanAttributes: attributeRows(span, new Set(["x", "y", "dy"])),
        name,
        lines,
        old,
        size,
        stroke,
        oldGlyphWidth: box.width,
        glyphOutset: Math.max(
          box.x - ink.left,
          ink.right - box.x - box.width,
          box.y - ink.top,
          ink.bottom - box.y - box.height,
        ),
        rowAdvance: Math.max(box.height, size * 1.35) + 2,
        center: old.x + old.width / 2,
        rowY: [] as number[],
      };
    });
    const oldTop = headings[0].old.y,
      oldHeight = headings[0].old.height;
    if (
      headings.some(
        (heading) =>
          Math.abs(heading.old.y - oldTop) > 0.001 ||
          Math.abs(heading.old.height - oldHeight) > 0.001,
      )
    )
      return false;
    const viewport = svg.viewBox.baseVal;
    const oldView = {
      x: viewport.x,
      y: viewport.y,
      width: viewport.width,
      height: viewport.height,
    };
    const matrix = svg.getCTM();
    if (
      !matrix ||
      ![
        matrix.a,
        matrix.b,
        matrix.c,
        matrix.d,
        matrix.e,
        matrix.f,
        ...Object.values(oldView),
      ].every(Number.isFinite) ||
      oldView.width <= 0 ||
      oldView.height <= 0 ||
      matrix.a <= 0 ||
      Math.abs(matrix.a - matrix.d) > 1e-6 ||
      Math.abs(matrix.b) > 1e-6 ||
      Math.abs(matrix.c) > 1e-6
    )
      return false;
    const paper = svg.querySelector<SVGRectElement>(
      'rect[data-zg-role="paper"]',
    );
    if (
      paper &&
      (!identity(paper, svg) ||
        ["x", "y", "width", "height"].some(
          (name) =>
            !Number.isFinite(number(paper, name)) ||
            Math.abs(
              number(paper, name) - oldView[name as keyof typeof oldView],
            ) > 0.04,
        ))
    )
      return false;
    const retained = retainedLayout(svg);
    changed = true;
    for (const heading of headings) {
      heading.text.replaceChildren(
        ...heading.lines.map((line, index) => {
          const row = heading.span.cloneNode(true) as SVGTSpanElement;
          row.textContent = line;
          row.removeAttribute("dy");
          row.setAttribute("x", String(heading.center));
          row.setAttribute("y", String(index * heading.rowAdvance));
          return row;
        }),
      );
    }
    const height = Math.max(
      oldHeight,
      ...headings.map(
        (heading) =>
          heading.text.getBBox().height +
          2 *
            (Math.max(4, heading.size * 0.25) +
              heading.stroke +
              heading.glyphOutset),
      ),
    );
    const top = oldTop + oldHeight - height;
    const extra = oldTop - top;
    if (
      !Number.isFinite(height) ||
      extra <= 0 ||
      extra > 80 ||
      oldView.height + extra > maximumHeightPx + 0.001
    )
      throw Error("automatic headings exceed the available height");
    for (const heading of headings) {
      const box = heading.text.getBBox();
      const dy = top + (height - box.height) / 2 - box.y;
      heading.rect.setAttribute("y", String(top));
      heading.rect.setAttribute("height", String(height));
      for (const [index, row] of [
        ...heading.text.querySelectorAll("tspan"),
      ].entries()) {
        const y = index * heading.rowAdvance + dy;
        heading.rowY.push(y);
        row.setAttribute("y", String(y));
      }
      if (heading.text.getBBox().width > heading.oldGlyphWidth * 0.8)
        throw Error("automatic heading wrapping did not release enough width");
    }
    svg.setAttribute(
      "viewBox",
      `${oldView.x} ${oldView.y - extra} ${oldView.width} ${oldView.height + extra}`,
    );
    const expectedWidth = String(oldView.width * matrix.a);
    const expectedHeight = String((oldView.height + extra) * matrix.a);
    svg.setAttribute("width", expectedWidth);
    svg.setAttribute("height", expectedHeight);
    if (paper) {
      paper.setAttribute("y", String(oldView.y - extra));
      paper.setAttribute("height", String(oldView.height + extra));
    }
    // Native condition patches can retain up to 2.5 pixels of blank margin.
    // Shrink only that known excess before moving the unchanged caption rows.
    // The final original-to-result audit checks every text and patch contact.
    const patchSizes: { y: number; width: number; height: number }[] = [];
    for (const patch of svg.querySelectorAll<SVGRectElement>(
      'rect[data-zg-sequence-caption-background="paper"]',
    )) {
      const text = patch.nextElementSibling;
      const ink = text instanceof SVGGraphicsElement && before.ink.get(text);
      const background = before.ink.get(patch);
      if (
        !text?.matches("text.loopText,text.sectionTitle") ||
        !ink ||
        !background ||
        !identity(patch, svg) ||
        getComputedStyle(patch).stroke !== "none" ||
        background.left < ink.left - 2.5 ||
        background.right > ink.right + 2.5 ||
        background.top < ink.top - 2.5 ||
        background.bottom > ink.bottom + 2.5 ||
        background.left > ink.left ||
        background.right < ink.right ||
        background.top > ink.top ||
        background.bottom < ink.bottom
      )
        throw Error("unknown condition patch margin");
      const left = Math.max(background.left, ink.left - 1);
      const right = Math.min(background.right, ink.right + 1);
      const top = Math.max(background.top, ink.top - 1);
      const bottom = Math.min(background.bottom, ink.bottom + 1);
      patch.setAttribute("x", String(left));
      patch.setAttribute("y", String(top));
      patch.setAttribute("width", String(right - left));
      patch.setAttribute("height", String(bottom - top));
      patchSizes.push({ y: top, width: right - left, height: bottom - top });
    }
    if (!repair())
      throw Error("wrapped headings did not clear the self-message lane");
    svg.setAttribute("data-zg-sequence-same-row-headings", "wrapped");
    const after = measureSequenceMessageInk(svg);
    const finalAudit = auditSequenceMessageInk(svg, source);
    const finalMatrix = svg.getCTM();
    // CSS viewport dimensions are rounded to layout units. Express the bound
    // in physical type, rather than rejecting harmless matrix rounding.
    const maximumTypePx = Math.max(...headings.map((heading) => heading.size));
    if (
      !after ||
      !finalAudit ||
      finalAudit.signature !== audit.signature ||
      finalAudit.contacts.length ||
      !finalMatrix ||
      ![
        finalMatrix.a,
        finalMatrix.b,
        finalMatrix.c,
        finalMatrix.d,
        finalMatrix.e,
        finalMatrix.f,
      ].every(Number.isFinite) ||
      Math.abs(finalMatrix.b) > 1e-6 ||
      Math.abs(finalMatrix.c) > 1e-6 ||
      Math.abs(finalMatrix.a - matrix.a) * maximumTypePx * 0.75 > 0.001 ||
      Math.abs(finalMatrix.d - matrix.d) * maximumTypePx * 0.75 > 0.001 ||
      Math.abs(finalMatrix.e - matrix.e) > 0.04 ||
      Math.abs(finalMatrix.f - matrix.f - extra * matrix.a) > 0.04 ||
      svg.getAttribute("width") !== expectedWidth ||
      svg.getAttribute("height") !== expectedHeight ||
      Math.abs(svg.viewBox.baseVal.x - oldView.x) > 0.001 ||
      Math.abs(svg.viewBox.baseVal.y - oldView.y + extra) > 0.001 ||
      Math.abs(svg.viewBox.baseVal.width - oldView.width) > 0.001 ||
      Math.abs(svg.viewBox.baseVal.height - oldView.height - extra) > 0.001 ||
      svg.viewBox.baseVal.height > maximumHeightPx + 0.001
    )
      throw Error("wrapped-heading final geometry is not proven");
    const finalElements = [...after.ink.keys()].map((element) =>
      [
        element.localName,
        element.getAttribute("class"),
        element.getAttribute("data-id"),
        element.closest("g[data-id]")?.getAttribute("data-id"),
      ].join("|"),
    );
    if (
      previousElements.length !== finalElements.length ||
      previousElements.some((value, index) => value !== finalElements[index]) ||
      before.markerInk.length !== after.markerInk.length ||
      [...textInkPairs(after)].some((pair) => !previousPairs.has(pair))
    )
      throw Error(
        "wrapped headings changed ink identity or introduced a contact",
      );
    const finalInkElements = [...after.ink.keys()];
    for (const [index, element] of [...before.ink.keys()].entries()) {
      if (!element.matches('path[data-et="message"]')) continue;
      const old = before.ink.get(element);
      const next = after.ink.get(finalInkElements[index]);
      if (
        !old ||
        !next ||
        next.top < old.top - 0.04 ||
        next.bottom > old.bottom + 0.04
      )
        throw Error(
          "wrapped headings changed the original self-curve time extent",
        );
    }
    const patches = [
      ...svg.querySelectorAll<SVGRectElement>(
        'rect[data-zg-sequence-caption-background="paper"]',
      ),
    ];
    if (
      patches.length !== patchSizes.length ||
      patches.some((patch, index) =>
        Object.entries(patchSizes[index]).some(
          ([name, expected]) =>
            !Number.isFinite(number(patch, name)) ||
            Math.abs(number(patch, name) - expected) > 0.001,
        ),
      )
    )
      throw Error("wrapped headings changed the planned caption patch");
    for (const heading of headings) {
      const group = [...svg.querySelectorAll('g[data-et="participant"]')].find(
        (group) => group.getAttribute("data-id") === heading.id,
      );
      const element = group?.querySelector<SVGTextElement>("text.actor");
      const rectangle = group?.querySelector<SVGRectElement>("rect.actor-top");
      const text = element && after.ink.get(element);
      const rect = rectangle?.getBBox();
      const rows = element ? [...element.querySelectorAll("tspan")] : [];
      if (
        !text ||
        !rect ||
        element?.textContent !== heading.name ||
        rows.length !== 2 ||
        rows.some(
          (span, index) =>
            textPaint(span) !== heading.paint ||
            span.textContent !== heading.lines[index] ||
            span.children.length !== 0 ||
            span.hasAttribute("dy") ||
            JSON.stringify(attributeRows(span, new Set(["x", "y", "dy"]))) !==
              JSON.stringify(heading.spanAttributes) ||
            !Number.isFinite(number(span, "y")) ||
            Math.abs(number(span, "y") - heading.rowY[index]) > 0.001,
        ) ||
        rect.width > heading.old.width + 0.04 ||
        Math.abs(rect.y - top) > 0.001 ||
        Math.abs(rect.height - height) > 0.001 ||
        text.left < rect.x + heading.stroke + 3.2 ||
        text.right > rect.x + rect.width - heading.stroke - 3.2 ||
        text.top < rect.y + heading.stroke + 3.9 ||
        text.bottom > rect.y + rect.height - heading.stroke - 3.9
      )
        throw Error("wrapped participant heading lost its aligned clear box");
    }
    const finalPaper = svg.querySelector('rect[data-zg-role="paper"]');
    if (
      paper &&
      (!finalPaper ||
        ![number(finalPaper, "y"), number(finalPaper, "height")].every(
          Number.isFinite,
        ) ||
        Math.abs(number(finalPaper, "y") - oldView.y + extra) > 0.001 ||
        Math.abs(number(finalPaper, "height") - oldView.height - extra) > 0.001)
    )
      throw Error("wrapped headings changed the planned paper background");
    if (
      svg.getAttribute("data-zg-sequence-columns") !== "message-lanes" ||
      svg.getAttribute("data-zg-sequence-self-label") !== "whole-word-lane" ||
      svg.getAttribute("data-zg-sequence-same-row-headings") !== "wrapped" ||
      retainedLayout(svg) !== retained
    )
      throw Error(
        "wrapped headings changed retained source, time, structure or paint",
      );
    return true;
  } catch {
    if (changed) {
      svg.innerHTML = original;
      for (const attribute of [...svg.attributes])
        svg.removeAttributeNode(attribute);
      for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    }
    return false;
  }
}
