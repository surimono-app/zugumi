import type { EngineTheme } from "./engines/types";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

/** Retain the larger native type when the existing fragment candidate wraps
 * participant names. This is only a candidate size: the final text, paper and
 * ink comparisons still decide whether the new drawing can replace its input.
 * Authored participant breaks, custom actors and native configuration retain
 * the established candidate so their presentation is not silently redefined. */
export function sequenceParticipantTextSize(
  source: string,
  selectedTextPt: number | undefined,
  plannedScale: number,
  theme: Pick<EngineTheme, "nodeSizePx" | "edgeSizePx" | "headingSizePx">,
): number | undefined {
  const sizes = [theme.nodeSizePx, theme.edgeSizePx, theme.headingSizePx];
  if (
    source.length > 8192 ||
    selectedTextPt === undefined ||
    ![selectedTextPt, plannedScale, ...sizes].every(
      (value) => Number.isFinite(value) && value > 0,
    ) ||
    /^\s*---/u.test(source) ||
    source.includes("%%{") ||
    /^\s*(?:actor|create|destroy|box|style|classDef)\b/mu.test(source)
  )
    return;
  const normalSize = Math.max(...sizes);
  if (selectedTextPt <= normalSize * 0.75 * plannedScale + 0.1) return;
  const declarations = [
    ...source.matchAll(/^[ \t]*participant[ \t]+([^\r\n]+)$/gmu),
  ];
  if (declarations.length < 2 || declarations.length > 12) return;
  const participants = new Set<string>();
  for (const [, declaration] of declarations) {
    const match = /^([^\s@;]+)[ \t]+as[ \t]+(.+)$/u.exec(declaration);
    if (!match || participants.has(match[1]) || /[<>;&@#]/u.test(match[2]))
      return;
    participants.add(match[1]);
  }
  // The selected minimum already includes the host's planned scale and any
  // paper fitting. Round up to a whole native pixel so the new drawing cannot
  // lose type size through a fractional measurement or serialization step.
  const retainedSize = Math.max(
    normalSize,
    Math.ceil(selectedTextPt / (0.75 * plannedScale)),
  );
  return Number.isFinite(retainedSize) ? retainedSize : undefined;
}

type Bounds = { left: number; right: number; top: number; bottom: number };
const compact = (text: string) => text.replace(/[\s\u200b]+/gu, "");
const number = (element: Element, name: string) =>
  element.hasAttribute(name) ? Number(element.getAttribute(name)) : NaN;

/** Fit the retained-size candidate's participant names and fragment keywords
 * to their measured ink. Different SVG engines position multiline actor text
 * differently; moving its complete row union keeps the existing box and every
 * event in place. A keyword tab may grow around its text, retaining its bevel.
 * The tab-only scope preserves participant geometry for a separate candidate.
 * The caller must still compare final captions, markers and paper bounds.
 * Unknown source/geometry and any write or measurement failure are atomic. */
export function fitSequenceRetainedTextBoxes(
  svg: SVGSVGElement,
  source: string,
  scope: "all" | "tabs" = "all",
): boolean {
  const original = svg.innerHTML;
  try {
    const parsed = sequenceMessageSource(source);
    if (!parsed?.frames.length) return false;
    const aliases = new Map(
      [
        ...source.matchAll(
          /^[ \t]*participant[ \t]+([A-Za-z_][\w-]*)[ \t]+as[ \t]+([^\r\n]+)$/gmu,
        ),
      ].map((match) => [match[1], match[2]] as const),
    );
    if (
      aliases.size !== parsed.participants.length ||
      [...aliases.values()].some((label) => /[<>;&@#]/u.test(label))
    )
      return false;
    const identity = (element: Element) => {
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
        if (current === svg) return true;
      }
      return false;
    };
    if (!identity(svg)) return false;
    const stroke = (element: Element) => {
      const style = getComputedStyle(element);
      const width =
        style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
      if (!Number.isFinite(width) || width < 0 || width > 8)
        throw Error("unknown retained text stroke");
      return width / 2;
    };
    const box = (element: SVGGraphicsElement): Bounds => {
      if (!identity(element)) throw Error("transformed retained text");
      const b = element.getBBox();
      if (
        ![b.x, b.y, b.width, b.height].every(Number.isFinite) ||
        b.width <= 0 ||
        b.height <= 0
      )
        throw Error("unmeasured retained text");
      return {
        left: b.x,
        right: b.x + b.width,
        top: b.y,
        bottom: b.y + b.height,
      };
    };
    const ink = (elements: SVGTextElement[]): Bounds => {
      const boxes = elements.map((element) => {
        if (
          [...element.querySelectorAll("*")].some(
            (child) =>
              child.tagName !== "tspan" ||
              child.children.length ||
              !identity(child),
          )
        )
          throw Error("unknown retained text child");
        const measured = box(element);
        const leaves = [element, ...element.querySelectorAll("tspan")].filter(
          (child) =>
            [...child.childNodes].some(
              (node) =>
                node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
            ),
        );
        const outset = Math.max(0, ...leaves.map(stroke));
        return {
          left: measured.left - outset,
          right: measured.right + outset,
          top: measured.top - outset,
          bottom: measured.bottom + outset,
        };
      });
      return {
        left: Math.min(...boxes.map((b) => b.left)),
        right: Math.max(...boxes.map((b) => b.right)),
        top: Math.min(...boxes.map((b) => b.top)),
        bottom: Math.max(...boxes.map((b) => b.bottom)),
      };
    };
    const changes: { element: Element; name: string; value: string }[] = [];
    const move = (text: SVGTextElement, axis: "x" | "y", delta: number) => {
      if (Math.abs(delta) < 0.01) return;
      for (const element of [text, ...text.querySelectorAll("tspan")]) {
        if (!element.hasAttribute(axis)) continue;
        const before = number(element, axis);
        if (!Number.isFinite(before))
          throw Error("unknown retained text coordinate");
        changes.push({ element, name: axis, value: String(before + delta) });
      }
    };
    const checks: { texts: SVGTextElement[]; area: Bounds; inset: number }[] =
      [];
    const groups = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
    ];
    if (
      groups.length !== aliases.size ||
      new Set(groups.map((group) => group.getAttribute("data-id"))).size !==
        groups.length
    )
      return false;
    for (const group of groups) {
      const id = group.getAttribute("data-id") ?? "";
      const rectangles = [
        ...group.querySelectorAll<SVGRectElement>("rect.actor-top"),
      ];
      const texts = [...group.querySelectorAll<SVGTextElement>("text.actor")];
      if (
        !aliases.has(id) ||
        group.getAttribute("data-type") !== "participant" ||
        rectangles.length !== 1 ||
        !texts.length ||
        [...group.querySelectorAll("*")].some(
          (child) => !child.matches("rect.actor-top,text.actor,tspan"),
        ) ||
        compact(texts.map((text) => text.textContent).join("")) !==
          compact(aliases.get(id) ?? "")
      )
        return false;
      if (scope === "tabs") continue;
      const rect = rectangles[0],
        measured = box(rect),
        content = ink(texts),
        halfStroke = stroke(rect);
      const inset = Math.max(
        2.5,
        ...texts.map(
          (text) => Number.parseFloat(getComputedStyle(text).fontSize) * 0.2,
        ),
      );
      const area = {
        left: measured.left + halfStroke,
        right: measured.right - halfStroke,
        top: measured.top + halfStroke,
        bottom: measured.bottom - halfStroke,
      };
      if (
        !Number.isFinite(inset) ||
        content.right - content.left >
          area.right - area.left - 2 * inset + 0.01 ||
        content.bottom - content.top > area.bottom - area.top - 2 * inset + 0.01
      )
        return false;
      const dx = (area.left + area.right - content.left - content.right) / 2;
      const dy = (area.top + area.bottom - content.top - content.bottom) / 2;
      for (const text of texts) {
        move(text, "x", dx);
        move(text, "y", dy);
      }
      checks.push({ texts, area, inset });
    }
    const frames = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="control-structure"]'),
    ];
    if (
      frames.length !== parsed.frames.length ||
      new Set(frames.map((frame) => frame.getAttribute("data-id"))).size !==
        frames.length
    )
      return false;
    for (const frame of frames) {
      const expected = parsed.frames.find(
        (item) => item.id === frame.getAttribute("data-id"),
      );
      const owned = <T extends Element>(items: T[]) =>
        items.filter(
          (item) => item.closest('g[data-et="control-structure"]') === frame,
        );
      const tabs = owned([
        ...frame.querySelectorAll<SVGPolygonElement>("polygon.labelBox"),
      ]);
      const texts = owned([
        ...frame.querySelectorAll<SVGTextElement>("text.labelText"),
      ]);
      const captions = owned([
        ...frame.querySelectorAll<SVGTextElement>(
          "text.loopText,text.sectionTitle",
        ),
      ]);
      const borders = owned([
        ...frame.querySelectorAll<SVGLineElement>("line.loopLine"),
      ]);
      if (
        !expected ||
        tabs.length !== 1 ||
        texts.length !== 1 ||
        borders.length < 4 ||
        compact(texts[0].textContent ?? "") !== expected.kind ||
        compact(captions.map((text) => text.textContent).join("")) !==
          compact(
            expected.conditions
              .map(
                (condition) => `[${condition.replace(/<br\s*\/?\s*>/giu, "")}]`,
              )
              .join(""),
          )
      )
        return false;
      const tab = tabs[0],
        content = ink(texts),
        halfStroke = stroke(tab);
      if (!identity(tab)) return false;
      const values = (tab.getAttribute("points") ?? "")
        .trim()
        .split(/[\s,]+/u)
        .map(Number);
      if (values.length !== 10 || !values.every(Number.isFinite)) return false;
      const [
        left,
        top,
        right,
        top2,
        right2,
        bevelTop,
        bevelLeft,
        bottom,
        left2,
        bottom2,
      ] = values;
      if (
        Math.abs(left - left2) > 0.01 ||
        Math.abs(right - right2) > 0.01 ||
        Math.abs(top - top2) > 0.01 ||
        Math.abs(bottom - bottom2) > 0.01 ||
        !(
          left < bevelLeft &&
          bevelLeft < right &&
          top < bevelTop &&
          bevelTop < bottom
        )
      )
        return false;
      const notchWidth = right - bevelLeft,
        notchHeight = bottom - bevelTop;
      // The tab-only candidate keeps the original narrow participant columns.
      // Leave an extra native pixel for the final viewport's text measurements;
      // admission still depends on the final, scaled inset and ink audit.
      const inset = Math.max(
        scope === "tabs" ? 4 : 3,
        Number.parseFloat(getComputedStyle(texts[0]).fontSize) * 0.25,
      );
      const width = Math.max(
        right - left,
        content.right - content.left + inset * 2 + halfStroke * 2 + notchWidth,
      );
      const height = Math.max(
        bottom - top,
        content.bottom - content.top + inset * 2 + halfStroke * 2,
      );
      const frameRight = Math.max(
        ...borders.flatMap((line) => [number(line, "x1"), number(line, "x2")]),
      );
      const frameBottom = Math.max(
        ...borders.flatMap((line) => [number(line, "y1"), number(line, "y2")]),
      );
      if (
        ![inset, width, height, frameRight, frameBottom].every(
          Number.isFinite,
        ) ||
        left + width + halfStroke >= frameRight ||
        top + height + halfStroke >= frameBottom
      )
        return false;
      if (width > right - left + 0.01 || height > bottom - top + 0.01)
        changes.push({
          element: tab,
          name: "points",
          value: [
            left,
            top,
            left + width,
            top,
            left + width,
            top + height - notchHeight,
            left + width - notchWidth,
            top + height,
            left,
            top + height,
          ].join(" "),
        });
      const area = {
        left: left + halfStroke,
        right: left + width - notchWidth - halfStroke,
        top: top + halfStroke,
        bottom: top + height - halfStroke,
      };
      move(
        texts[0],
        "x",
        (area.left + area.right - content.left - content.right) / 2,
      );
      move(
        texts[0],
        "y",
        (area.top + area.bottom - content.top - content.bottom) / 2,
      );
      checks.push({ texts, area, inset });
    }
    for (const change of changes)
      change.element.setAttribute(change.name, change.value);
    for (const check of checks) {
      const bounds = ink(check.texts);
      if (
        bounds.left < check.area.left + check.inset - 0.02 ||
        bounds.right > check.area.right - check.inset + 0.02 ||
        bounds.top < check.area.top + check.inset - 0.02 ||
        bounds.bottom > check.area.bottom - check.inset + 0.02
      )
        throw Error("retained text does not fit");
    }
    return true;
  } catch {
    svg.innerHTML = original;
    return false;
  }
}
