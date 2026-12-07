import { breakLabel, explicitLines, wrappingMetrics } from "./layout/measure";
import { planSequenceCaptionBorderShift } from "./native-sequence-caption-border";
import { sequenceCaptionFramePlan } from "./native-sequence-caption-frame";
import {
  protectSequenceCaptionInk,
  sequenceCaptionActivationBands,
  sequenceCaptionsAvoidActivations,
  sequenceCaptionsAvoidMessageMarkers,
  sequenceCaptionsAvoidSequenceInk,
} from "./native-sequence-caption-ink";
import { sequenceCaptionLanePlan } from "./native-sequence-caption-lane";
import {
  sequenceCaptionWordSplits,
  sequenceIdentifierRows,
} from "./native-sequence-identifier";

const compact = (text: string) => text.replace(/[\s\u200b]/gu, "");
const withoutBreaks = (text: string) => text.replace(/<br\s*\/?\s*>/giu, "");

/** Only automatic Japanese clearance rows ask for the existing fourth column
 * candidate. Explicit author paragraphs never create a density retry. */
export function sequenceCaptionNeedsColumnSpace(
  original: string,
  rows: string[],
) {
  return (
    rows.length >= 4 &&
    /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(original) &&
    explicitLines(original).length === 1
  );
}

/** Propose fewer rows within the frame. The SVG adapter separately measures
 * whether they fit below the tab before the next existing event. */
export function sequenceCaptionRows(
  original: string,
  previous: string[],
  width: number,
  measure: (text: string) => number,
): string[] | undefined {
  if (
    !Number.isFinite(width) ||
    width <= 0 ||
    previous.length < 3 ||
    /<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);|#\d+;/iu.test(original) ||
    compact(previous.join("")) !== compact(`[${withoutBreaks(original)}]`)
  )
    return;
  const label = `[${original}]`;
  const rows = breakLabel(label, width, measure);
  if (
    rows.length >= previous.length ||
    compact(rows.join("")) !== compact(withoutBreaks(label)) ||
    rows.some(
      (row) => !Number.isFinite(measure(row)) || measure(row) > width,
    ) ||
    (sequenceCaptionWordSplits(label, rows) ??
      wrappingMetrics(label, rows).wordSplits) >
      (sequenceCaptionWordSplits(label, previous) ??
        wrappingMetrics(label, previous).wordSplits)
  )
    return;
  return rows;
}

function nextInkTop(
  svg: SVGSVGElement,
  caption: SVGTextElement[],
  after: number,
  messagesOnly = false,
) {
  let limit = Infinity;
  for (const element of svg.querySelectorAll<SVGGraphicsElement>(
    "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject",
  )) {
    if (
      messagesOnly &&
      !element.matches(
        "line.messageLine0,line.messageLine1,path.messageLine0,path.messageLine1",
      )
    )
      continue;
    if (
      element.closest("defs,marker") ||
      caption.includes(element as SVGTextElement) ||
      element.getAttribute("data-zg-role") === "paper" ||
      /^activation\d*$/u.test(element.getAttribute("class") ?? "") ||
      (element.tagName === "line" &&
        element.getAttribute("x1") === element.getAttribute("x2"))
    )
      continue;
    const box = element.getBBox();
    if (box.y + box.height > after && box.width > 0)
      limit = Math.min(limit, Math.max(after, box.y));
  }
  return limit;
}

/** Empty strips on either side of a native fragment. A lifeline outside the
 * frame is an obstacle even though its ink has zero bounding-box width. Parent
 * borders and neighbouring notes/messages limit the same strips. */
function frameCaptionSpace(
  svg: SVGSVGElement,
  frame: SVGGElement,
  borders: SVGLineElement[],
  left: number,
  right: number,
) {
  const rootMatrix = svg.getCTM();
  const frameMatrix = frame.getCTM();
  if (!rootMatrix || !frameMatrix) return;
  const inverse = rootMatrix.inverse();
  const ownMatrix = inverse.multiply(frameMatrix);
  if (
    [
      ownMatrix.a - 1,
      ownMatrix.b,
      ownMatrix.c,
      ownMatrix.d - 1,
      ownMatrix.e,
      ownMatrix.f,
    ].some((value) => !Number.isFinite(value) || Math.abs(value) > 0.0001)
  )
    return;
  const top = Math.min(
    ...borders.map((line) => Number(line.getAttribute("y1"))),
  );
  const bottom = Math.max(
    ...borders.map((line) => Number(line.getAttribute("y2"))),
  );
  const viewport = svg.viewBox.baseVal;
  if (
    ![top, bottom, viewport.x, viewport.width].every(Number.isFinite) ||
    bottom <= top ||
    viewport.width <= 0
  )
    return;
  let start = viewport.x + 4;
  let end = viewport.x + viewport.width - 4;
  const elements = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      "text,rect,line,path,polygon,polyline,circle,ellipse,foreignObject",
    ),
  ];
  if (elements.length > 1024) return;
  for (const element of elements) {
    if (
      frame.contains(element) ||
      element.closest("defs,marker,clipPath,mask,pattern") ||
      element.getAttribute("data-zg-role") === "paper"
    )
      continue;
    const local = element.getBBox();
    const matrix = element.getCTM();
    if (!matrix) return;
    const relative = inverse.multiply(matrix);
    const corners = [
      [local.x, local.y],
      [local.x + local.width, local.y],
      [local.x, local.y + local.height],
      [local.x + local.width, local.y + local.height],
    ].map(([x, y]) => ({
      x: relative.a * x + relative.c * y + relative.e,
      y: relative.b * x + relative.d * y + relative.f,
    }));
    const x1 = Math.min(...corners.map((point) => point.x));
    const x2 = Math.max(...corners.map((point) => point.x));
    const y1 = Math.min(...corners.map((point) => point.y));
    const y2 = Math.max(...corners.map((point) => point.y));
    if (![x1, x2, y1, y2].every(Number.isFinite)) return;
    if (y2 <= top + 1 || y1 >= bottom - 1) continue;
    const stroke =
      Number.parseFloat(getComputedStyle(element).strokeWidth) || 0;
    const clearance = 4 + stroke / 2;
    if (x2 <= left) start = Math.max(start, x2 + clearance);
    else if (x1 < left) start = left;
    if (x1 >= right) end = Math.min(end, x1 - clearance);
    else if (x2 > right) end = right;
  }
  // An already close neighbouring object is not repaired by moving a frame.
  // It simply means that side cannot supply new horizontal space.
  return { left: Math.min(left, start), right: Math.max(right, end) };
}

function applyCaptionFrameWidth(
  frame: SVGGElement,
  borders: SVGLineElement[],
  tab: SVGGraphicsElement,
  left: number,
  right: number,
  newLeft: number,
  newRight: number,
): (() => void) | undefined {
  if (
    tab.tagName !== "polygon" ||
    tab.hasAttribute("transform") ||
    borders.some((line) => line.hasAttribute("transform"))
  )
    return;
  const points = (tab.getAttribute("points") ?? "")
    .trim()
    .split(/[\s,]+/u)
    .map(Number);
  const tabLabels = [
    ...frame.querySelectorAll<SVGTextElement>("text.labelText"),
  ].filter(
    (element) => element.closest('g[data-et="control-structure"]') === frame,
  );
  if (
    points.length < 6 ||
    points.length % 2 ||
    !points.every(Number.isFinite) ||
    !tabLabels.length
  )
    return;
  const changes: { element: Element; name: string; value: string }[] = [];
  for (const line of borders) {
    for (const name of ["x1", "x2"]) {
      const value = Number(line.getAttribute(name));
      if (Math.abs(value - left) < 0.01)
        changes.push({ element: line, name, value: String(newLeft) });
      else if (Math.abs(value - right) < 0.01)
        changes.push({ element: line, name, value: String(newRight) });
      else return;
    }
  }
  changes.push({
    element: tab,
    name: "points",
    value: points
      .map((value, index) => (index % 2 ? value : value + newLeft - left))
      .join(" "),
  });
  for (const label of tabLabels) {
    const x = Number(label.getAttribute("x"));
    if (!Number.isFinite(x)) return;
    changes.push({
      element: label,
      name: "x",
      value: String(x + newLeft - left),
    });
  }
  return () => {
    for (const change of changes)
      change.element.setAttribute(change.name, change.value);
    frame.setAttribute("data-zg-sequence-frame", "caption-space");
  };
}

function captionGroups(frame: SVGGElement) {
  const groups: SVGTextElement[][] = [];
  let pending: SVGTextElement[] = [];
  for (const text of frame.querySelectorAll<SVGTextElement>(
    "text.loopText,text.sectionTitle",
  )) {
    if (text.closest('g[data-et="control-structure"]') !== frame) continue;
    if (text.textContent?.trim().startsWith("[")) pending = [];
    pending.push(text);
    if (text.textContent?.trim().endsWith("]")) {
      groups.push(pending);
      pending = [];
    }
  }
  return groups;
}

/** The native tab is at least 50px wide even when labelBoxWidth is smaller.
 * A short fragment can therefore give its condition almost no width. Reflow
 * its text below the tab within the existing heading height. When a word still
 * breaks, an empty horizontal strip can widen only that frame. Participants,
 * messages, activation bars and every time coordinate retain their geometry. */
export function reflowSequenceFragmentCaptions(
  svg: SVGSVGElement,
  source: string,
  paperColor?: string,
  minimumTabClearance = 2,
  repairBorder = false,
) {
  if (!Number.isFinite(minimumTabClearance) || minimumTabClearance < 2) return;
  const originals = [
    ...source.matchAll(
      /^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$/gmu,
    ),
  ].map((match) => ({
    raw: match[1],
    key: compact(`[${withoutBreaks(match[1])}]`),
    authored: match[1].replace(/<br\s*\/?\s*>/giu, "\n"),
  }));
  if (!originals.length || originals.length > 32) return;
  const canvas = svg.ownerDocument.createElement("canvas").getContext("2d");
  if (!canvas) return;
  for (const frame of svg.querySelectorAll<SVGGElement>(
    'g[data-et="control-structure"]',
  )) {
    const owned = (element: Element) =>
      element.closest('g[data-et="control-structure"]') === frame;
    const borders = [
      ...frame.querySelectorAll<SVGLineElement>("line.loopLine"),
    ].filter(owned);
    const top = borders[0];
    const tab = [
      ...frame.querySelectorAll<SVGGraphicsElement>(".labelBox"),
    ].find(owned);
    if (!top || borders.length < 4 || !tab || frame.hasAttribute("transform"))
      continue;
    let left = Number(top.getAttribute("x1")),
      right = Number(top.getAttribute("x2"));
    if (![left, right].every(Number.isFinite) || right - left < 20) continue;
    for (const texts of captionGroups(frame)) {
      const previous = texts.map((text) => text.textContent ?? "");
      const matches = originals.filter(
        (original) => original.key === compact(previous.join("")),
      );
      // Identical words with different authored breaks are ambiguous without
      // native source IDs. Preserve those occurrences as drawn.
      if (
        !matches.length ||
        matches.some((match) => match.authored !== matches[0].authored)
      )
        continue;
      const first = texts[0];
      const style = getComputedStyle(first);
      const fontSize = Number.parseFloat(style.fontSize);
      if (!Number.isFinite(fontSize) || fontSize <= 0) continue;
      canvas.font = `${style.fontWeight} ${fontSize}px ${style.fontFamily}`;
      const boxes = texts.map((text) => text.getBBox());
      const priorBands = sequenceCaptionActivationBands(
        svg,
        Math.min(...boxes.map((box) => box.y)),
        Math.max(...boxes.map((box) => box.y + box.height)),
      );
      const activationContact = Boolean(
        /(?:\p{Ll}\p{Lu}|\p{Lu}\p{Lu}\p{Ll}|\p{L}\p{N}|\p{N}\p{L})/u.test(
          matches[0].raw,
        ) &&
          priorBands?.some((band) =>
            boxes.some(
              (box) => box.x < band.right && box.x + box.width > band.left,
            ),
          ),
      );
      const inkContact = sequenceCaptionsAvoidSequenceInk(svg, texts) === false;
      const identifierRows = sequenceIdentifierRows(
        matches[0].raw,
        previous,
        right - left - 8,
        (value) => canvas.measureText(value).width,
        activationContact,
      );
      const rows = sequenceCaptionRows(
        matches[0].raw,
        previous,
        right - left - 8,
        (value) => canvas.measureText(value).width,
      );
      const available =
        (sequenceCaptionWordSplits(`[${matches[0].raw}]`, rows ?? previous) ??
          wrappingMetrics(`[${matches[0].raw}]`, rows ?? previous)
            .wordSplits) ||
        (rows ?? previous).some(
          (row) => canvas.measureText(row).width > right - left - 8,
        )
          ? frameCaptionSpace(svg, frame, borders, left, right)
          : undefined;
      const expansion =
        available &&
        sequenceCaptionFramePlan(
          matches[0].raw,
          rows ?? previous,
          { left, right },
          available,
          (value) => canvas.measureText(value).width,
        );
      const expandFrame =
        expansion &&
        applyCaptionFrameWidth(
          frame,
          borders,
          tab,
          left,
          right,
          expansion.left,
          expansion.right,
        );
      const proposals: {
        rows: string[];
        left: number;
        right: number;
        center?: number;
        apply?: () => void;
        requireInk?: boolean;
        identifier?: boolean;
        top?: number;
        baseline?: number;
        bottom?: number;
        strictInk?: boolean;
        localActivations?: boolean;
        borderRepair?: boolean;
      }[] = [];
      if (expandFrame && expansion)
        proposals.push({ ...expansion, apply: expandFrame });
      if (rows) proposals.push({ rows, left, right });
      if (identifierRows)
        proposals.unshift({
          rows: identifierRows,
          left,
          right,
          requireInk: true,
          identifier: true,
          strictInk: true,
        });
      // A frame widened for its first heading can now fit a later two-line
      // section that previously sat on the divider. Reposition it once within
      // its measured vertical space and protect it from the same lifelines.
      if (
        !proposals.length &&
        (frame.hasAttribute("data-zg-sequence-frame") ||
          svg.hasAttribute("data-zg-sequence-columns")) &&
        texts.length >= 2 &&
        texts.some((text) => !text.hasAttribute("data-zg-sequence-caption"))
      )
        proposals.push({ rows: previous, left, right });
      if (!proposals.length && inkContact)
        proposals.push({
          rows: previous,
          left,
          right,
          requireInk: true,
          identifier: true,
        });
      if (!proposals.length && !activationContact) continue;
      const firstY = Number(first.getAttribute("y"));
      const step =
        texts.length > 1
          ? Number(texts[1]?.getAttribute("y")) - firstY
          : fontSize * 1.5;
      const tabBox = tab.getBBox();
      const isHeader = first.classList.contains("loopText");
      const sectionTop = Math.max(
        boxes[0].y,
        ...borders
          .filter((line) => line.getAttribute("y1") === line.getAttribute("y2"))
          .map((line) => Number(line.getAttribute("y1")))
          .filter(
            (y) => y >= boxes[0].y - 1 && y < boxes[0].y + boxes[0].height,
          )
          .map((y) => y + 3),
      );
      const tabBottom = svg.hasAttribute("data-zg-sequence-columns")
        ? Math.max(
            tabBox.y + tabBox.height,
            ...[...frame.querySelectorAll<SVGTextElement>("text.labelText")]
              .filter(owned)
              .map((t) => {
                const b = t.getBBox();
                return b.y + b.height;
              }),
          )
        : tabBox.y + tabBox.height;
      const minimumTop = isHeader
        ? tabBottom + minimumTabClearance
        : sectionTop;
      const baseline = firstY + Math.max(0, minimumTop - boxes[0].y);
      const oldBottom = Math.max(...boxes.map((box) => box.y + box.height));
      if (
        ![firstY, step, baseline, oldBottom].every(Number.isFinite) ||
        step <= 0
      )
        continue;
      // Native message spacing can leave a little more room than the old
      // caption used. Borrow at most one old line, only where actual ink proves
      // that the next event or boundary remains at least 6px away.
      const availableBottom = Math.max(
        oldBottom,
        Math.min(oldBottom + step, nextInkTop(svg, texts, oldBottom) - 6),
      );
      const bands = sequenceCaptionActivationBands(
        svg,
        minimumTop,
        availableBottom,
      );
      const sideSpace =
        bands?.length && frameCaptionSpace(svg, frame, borders, left, right);
      const sidePlan =
        sideSpace &&
        bands &&
        sequenceCaptionLanePlan(
          matches[0].raw,
          previous,
          { left, right },
          sideSpace,
          bands,
          (value) => canvas.measureText(value).width,
          inkContact,
        );
      const sideApply =
        sidePlan &&
        applyCaptionFrameWidth(
          frame,
          borders,
          tab,
          left,
          right,
          sidePlan.left,
          sidePlan.right,
        );
      if (sidePlan && sideApply)
        proposals.unshift({
          ...sidePlan,
          apply: sideApply,
          requireInk: Boolean(sidePlan.identifier),
        });
      if (
        inkContact &&
        sidePlan &&
        sidePlan.left === left &&
        sidePlan.right === right
      ) {
        const width = Math.max(
          ...sidePlan.rows.map((row) => canvas.measureText(row).width),
        );
        proposals.unshift({
          ...sidePlan,
          center: right - 4 - width / 2,
          bottom: Math.min(
            oldBottom + step * 2,
            nextInkTop(svg, texts, oldBottom, true) - 6,
          ),
          requireInk: true,
          identifier: true,
          strictInk: true,
        });
      }
      // A heading can share the tab's vertical band when a measured horizontal
      // lane clears the tab, every activation and every neighbouring graphic.
      if (inkContact && isHeader && bands) {
        const beside = sequenceCaptionLanePlan(
          matches[0].raw,
          previous,
          { left, right },
          { left, right },
          [
            ...bands,
            { left: tabBox.x - 2, right: tabBox.x + tabBox.width + 2 },
          ],
          (text) => canvas.measureText(text).width,
          true,
        );
        if (beside) {
          const sideTop =
            Math.min(...borders.map((b) => Number(b.getAttribute("y1")))) + 3;
          const proposal = {
            ...beside,
            top: sideTop,
            baseline: firstY + sideTop - boxes[0].y,
            bottom: Math.min(
              oldBottom + step * 2,
              nextInkTop(svg, texts, oldBottom, true) - 6,
            ),
            requireInk: true,
            identifier: true,
            strictInk: true,
          };
          if (proposals.some((item) => item.rows.length < beside.rows.length))
            proposals.push(proposal);
          else proposals.unshift(proposal);
        }
      }
      // A single native heading can straddle its own top border while already
      // occupying a safe horizontal lane beside the tab. Preserve that lane
      // and move only far enough to clear the border, before trying a wider
      // or differently wrapped condition. Actual SVG ink remains the gate.
      if (repairBorder && inkContact && isHeader && texts.length === 1) {
        const firstBox = boxes[0];
        const borderBottom = Math.min(
          oldBottom + step,
          nextInkTop(svg, texts, oldBottom, true) - 6,
        );
        const shift = planSequenceCaptionBorderShift(
          {
            left: firstBox.x,
            right: firstBox.x + firstBox.width,
            top: firstBox.y,
            bottom: firstBox.y + firstBox.height,
          },
          {
            left,
            right,
            top: Math.min(...borders.map((b) => Number(b.getAttribute("y1")))),
            bottom: Math.max(
              ...borders.map((b) => Number(b.getAttribute("y2"))),
            ),
          },
          {
            left: tabBox.x,
            right: tabBox.x + tabBox.width,
            top: tabBox.y,
            bottom: tabBox.y + tabBox.height,
          },
          borderBottom,
        );
        if (shift !== undefined)
          proposals.unshift({
            rows: previous,
            left,
            right,
            center: Number(first.getAttribute("x")),
            top: firstBox.y + shift,
            baseline: firstY + shift,
            bottom: borderBottom,
            localActivations: true,
            borderRepair: true,
            requireInk: true,
            identifier: true,
            strictInk: true,
          });
      }
      // A preserved author line can use the horizontal strip beside the tab.
      // Its original rows (including empty rows) need not be pushed underneath
      // the tab and into the following message. Only the column adapter has
      // reserved this explicit space; other native layouts remain unchanged.
      if (isHeader && svg.hasAttribute("data-zg-sequence-columns") && bands) {
        const authored = explicitLines(`[${matches[0].raw}]`);
        if (authored.length > 1) {
          const laneLeft = Math.max(
            tabBox.x + tabBox.width + 4,
            left + 4,
            ...bands
              .filter((b) => b.left < (left + right) / 2)
              .map((b) => b.right + 2),
          );
          const laneRight = Math.min(
            right - 4,
            ...bands
              .filter((b) => b.right > (left + right) / 2)
              .map((b) => b.left - 2),
          );
          const sideTop =
            Math.min(...borders.map((b) => Number(b.getAttribute("y1")))) + 3;
          if (
            authored.every(
              (row) => canvas.measureText(row).width <= laneRight - laneLeft,
            )
          )
            proposals.unshift({
              rows: authored,
              left,
              right,
              center: (laneLeft + laneRight) / 2,
              top: sideTop,
              baseline: firstY + sideTop - boxes[0].y,
              requireInk: true,
              identifier: true,
            });
        }
      }
      const priorBackgrounds = texts.flatMap((text) => {
        const previous = text.previousElementSibling;
        return previous?.hasAttribute("data-zg-sequence-caption-background")
          ? [previous]
          : [];
      });
      for (const proposal of proposals) {
        const replacements = proposal.rows.map((row, index) => {
          const text = first.cloneNode(false) as SVGTextElement;
          text.setAttribute(
            "x",
            String(proposal.center ?? (proposal.left + proposal.right) / 2),
          );
          text.setAttribute(
            "y",
            String((proposal.baseline ?? baseline) + index * step),
          );
          text.setAttribute(
            "data-zg-sequence-caption",
            proposal.identifier ? "identifier" : "under-tab",
          );
          if (proposal.borderRepair)
            text.setAttribute("data-zg-sequence-caption-border", "cleared");
          text.textContent = row || "\u200b";
          if (!row) text.setAttribute("data-zg-sequence-blank", "normalized");
          first.before(text);
          return text;
        });
        // An identifier placed horizontally beside the tab may keep its old
        // baseline. Only a row that actually spans the tab word needs the
        // additional glyph-box clearance; shifting an unrelated outer heading
        // can consume its last free line and undo an already safe side lane.
        let proposalTop = proposal.top ?? minimumTop;
        if (isHeader && proposal.identifier && replacements.length) {
          const firstBox = replacements[0].getBBox();
          const tabTextBottom = Math.max(
            proposalTop,
            ...[...frame.querySelectorAll<SVGTextElement>("text.labelText")]
              .filter(owned)
              .map((text) => text.getBBox())
              .filter(
                (box) =>
                  firstBox.x < box.x + box.width &&
                  firstBox.x + firstBox.width > box.x,
              )
              .map((box) => box.y + box.height + minimumTabClearance),
          );
          const shift = Math.max(0, tabTextBottom - firstBox.y);
          if (shift > 0)
            for (const text of replacements)
              text.setAttribute(
                "y",
                String(Number(text.getAttribute("y")) + shift),
              );
          proposalTop = tabTextBottom;
        }
        // WebKit can quantize a freshly placed glyph box slightly above its
        // calculated boundary. Move the retained-type proposal inward and
        // measure again; the admission tolerance and ink checks stay strict.
        if (minimumTabClearance > 2 && replacements.length) {
          const remainder = proposalTop - replacements[0].getBBox().y;
          if (remainder > 0 && remainder < 0.125)
            for (const text of replacements)
              text.setAttribute(
                "y",
                String(Number(text.getAttribute("y")) + remainder + 1 / 32),
              );
        }
        const fits = replacements.every((text, index) => {
          if (!proposal.rows[index]) return true;
          const box = text.getBBox();
          return (
            box.width > 0 &&
            box.x >= proposal.left + 2 &&
            box.x + box.width <= proposal.right - 2 &&
            box.y >= proposalTop - 0.01 &&
            box.y + box.height <= (proposal.bottom ?? availableBottom) + 0.01
          );
        });
        // If widening would conceal an activation or another event, retain
        // the established within-frame reflow before trying other layouts.
        const avoidsActivations =
          !proposal.requireInk ||
          (proposal.localActivations
            ? sequenceCaptionsAvoidActivations(svg, replacements) === true
            : bands !== undefined &&
              replacements.every((text) => {
                const rootMatrix = svg.getCTM();
                const matrix = text.getCTM();
                if (!rootMatrix || !matrix) return false;
                const relative = rootMatrix.inverse().multiply(matrix);
                if (
                  [
                    relative.a - 1,
                    relative.b,
                    relative.c,
                    relative.d - 1,
                    relative.e,
                    relative.f,
                  ].some(
                    (value) =>
                      !Number.isFinite(value) || Math.abs(value) > 0.0001,
                  )
                )
                  return false;
                const box = text.getBBox();
                return bands.every(
                  (band) =>
                    box.x >= band.right || box.x + box.width <= band.left,
                );
              }));
        if (
          fits &&
          avoidsActivations &&
          (!proposal.borderRepair ||
            sequenceCaptionsAvoidMessageMarkers(svg, replacements)) &&
          (!proposal.strictInk ||
            sequenceCaptionsAvoidSequenceInk(svg, replacements, texts) ===
              true) &&
          (protectSequenceCaptionInk(
            svg,
            frame,
            replacements,
            texts,
            paperColor,
            Boolean(proposal.apply),
          ) ||
            (!proposal.requireInk &&
              !proposal.apply &&
              !frame.hasAttribute("data-zg-sequence-frame")))
        ) {
          for (const text of texts) text.remove();
          for (const background of priorBackgrounds) background.remove();
          proposal.apply?.();
          if (
            inkContact &&
            proposal.requireInk &&
            sequenceCaptionNeedsColumnSpace(matches[0].raw, proposal.rows)
          )
            svg.setAttribute("data-zg-sequence-caption-density", "crowded");
          left = proposal.left;
          right = proposal.right;
          break;
        }
        for (const text of replacements) text.remove();
      }
    }
    // Native single- and two-line conditions can already fit their frame but
    // still cross participant lifelines. Protect those words in place too;
    // no caption geometry, author breaks or text style changes are involved.
    if (tab.tagName !== "polygon") continue;
    for (const texts of captionGroups(frame)) {
      const key = compact(texts.map((text) => text.textContent ?? "").join(""));
      const matches = originals.filter((original) => original.key === key);
      if (
        !matches.length ||
        matches.some((match) => match.authored !== matches[0].authored)
      )
        continue;
      protectSequenceCaptionInk(svg, frame, texts, texts, paperColor);
    }
  }
}
