import { redistributeSequenceSelfMessageColumns } from "./native-sequence-caption-columns";
import { auditSequenceMessageInk } from "./native-sequence-caption-messages";
import { sequenceFrameInkNotWorse } from "./native-sequence-frame-ink";
import { measureSequenceMessageInk } from "./native-sequence-message-clearance";
import { sequenceMessageSource } from "./native-sequence-self-clearance";

export interface PassiveHeaderExperimentRequest {
  paper: string;
  plannedScale: number;
  paperFit: string;
  theme: string;
  appearance?: unknown;
  maximumHeightPt: number;
  paperWidthPx: number;
}

const number = (element: Element | null, name: string) =>
  element?.hasAttribute(name) ? Number(element.getAttribute(name)) : NaN;
const identity = (element: Element) =>
  !element.hasAttribute("transform") &&
  getComputedStyle(element).transform === "none";

/** Experimental only: the input has already had the final uniform wrapper
 * scale moved into its viewBox, exactly as in the established direct probes.
 * No public renderer calls this function. Its admission is deliberately
 * limited to the two measured themes, A5, 0.75 scale and six native actors. */
export function tryPassiveHeaderExperiment(
  svg: SVGSVGElement,
  source: string,
  request: PassiveHeaderExperimentRequest,
): boolean {
  const original = svg.innerHTML;
  const attributes = [...svg.attributes].map(
    (attribute) => attribute.cloneNode() as Attr,
  );
  try {
    if (
      request.paper !== "A5" ||
      request.plannedScale !== 0.75 ||
      request.paperFit !== "auto" ||
      !["sumikei", "benigara"].includes(request.theme) ||
      request.appearance != null ||
      !Number.isFinite(request.maximumHeightPt) ||
      request.maximumHeightPt <= 0 ||
      !Number.isFinite(request.paperWidthPx) ||
      request.paperWidthPx <= 0 ||
      source.length > 8192 ||
      !identity(svg) ||
      svg.hasAttribute("data-zg-sequence-passive-header")
    )
      return false;
    const parsed = sequenceMessageSource(source),
      before = measureSequenceMessageInk(svg);
    const binding = auditSequenceMessageInk(svg, source);
    if (
      !parsed ||
      !before ||
      !binding?.contacts.length ||
      parsed.participants.length !== 6 ||
      parsed.frames.length !== 1 ||
      parsed.frames[0].kind !== "loop"
    )
      return false;
    const groups = [
      ...svg.querySelectorAll<SVGGElement>('g[data-et="participant"]'),
    ].sort(
      (a, b) =>
        number(a.querySelector("rect.actor-top"), "x") -
        number(b.querySelector("rect.actor-top"), "x"),
    );
    if (
      groups.length !== 6 ||
      groups.some(
        (group, index) =>
          group.getAttribute("data-id") !== parsed.participants[index],
      )
    )
      return false;
    const passive = (id: string) =>
      parsed.messages.every(
        (message) => message.from !== id && message.to !== id,
      ) && parsed.activationEvents.every((event) => event.owner !== id);
    const eligible = groups.filter(
      (_group, index) =>
        index > 0 &&
        index < groups.length - 1 &&
        [index - 1, index, index + 1].every((i) =>
          passive(parsed.participants[i]),
        ),
    );
    if (
      eligible.length !== 1 ||
      svg.querySelector(
        "[data-zg-sequence-header-extension],[data-zg-sequence-raised-header]",
      )
    )
      return false;
    const raised = eligible[0],
      owner = raised.getAttribute("data-id");
    const rect = raised.querySelector<SVGRectElement>("rect.actor-top");
    const lifeline = [
      ...svg.querySelectorAll<SVGLineElement>("line.actor-line"),
    ].find((line) => line.getAttribute("data-id") === owner);
    if (
      !owner ||
      !rect ||
      !lifeline ||
      !identity(raised) ||
      !identity(rect) ||
      !identity(lifeline)
    )
      return false;
    const top = number(rect, "y"),
      height = number(rect, "height"),
      shift = -(height + 4);
    if (
      ![top, height, shift].every(Number.isFinite) ||
      height <= 0 ||
      height > 76 ||
      number(lifeline, "y1") !== top + height ||
      groups.some((group) => {
        const header = group.querySelector("rect.actor-top");
        return (
          !header ||
          number(header, "y") !== top ||
          number(header, "height") !== height
        );
      })
    )
      return false;
    const paper = svg.querySelector<SVGRectElement>(
      'rect[data-zg-role="paper"]',
    );
    const viewport = svg.viewBox.baseVal;
    const oldView = [viewport.x, viewport.y, viewport.width, viewport.height];
    const physical = svg.getBoundingClientRect();
    const newHeightPt =
      (physical.height * 0.75 * (viewport.height - shift)) / viewport.height;
    if (
      !paper ||
      !oldView.every(Number.isFinite) ||
      viewport.width <= 0 ||
      viewport.height <= 0 ||
      !Number.isFinite(newHeightPt) ||
      newHeightPt > request.maximumHeightPt ||
      physical.width * 0.75 > request.paperWidthPx * 0.75 + 0.02
    )
      return false;
    const extent = (
      ink: NonNullable<ReturnType<typeof measureSequenceMessageInk>>,
    ) => {
      const boxes = [...ink.ink.values(), ...ink.markerInk];
      return {
        left: Math.min(...boxes.map((box) => box.left)),
        right: Math.max(...boxes.map((box) => box.right)),
      };
    };
    const oldExtent = extent(before),
      elements = [...before.ink.keys()];
    const key = new Map(
      elements.map((element, index) => [element, String(index)]),
    );
    const pairs = (
      ink: NonNullable<ReturnType<typeof measureSequenceMessageInk>>,
    ) => {
      const result = new Set<string>();
      const intersects = (
        a: { left: number; right: number; top: number; bottom: number },
        b: typeof a,
      ) =>
        a.left < b.right - 0.01 &&
        a.right > b.left + 0.01 &&
        a.top < b.bottom - 0.01 &&
        a.bottom > b.top + 0.01;
      for (const [element, box] of ink.ink) {
        if (
          element.localName !== "text" &&
          !element.hasAttribute("data-zg-sequence-caption-background")
        )
          continue;
        for (const [other, bounds] of ink.ink)
          if (element !== other && intersects(box, bounds))
            result.add(`${key.get(element)}:${key.get(other) ?? "extension"}`);
        ink.markerInk.forEach((marker, index) => {
          if (intersects(box, marker))
            result.add(`${key.get(element)}:marker${index}`);
        });
      }
      return result;
    };
    const previousPairs = pairs(before);
    const stableText = (element: SVGTextElement) => {
      const clone = element.cloneNode(true) as SVGTextElement;
      for (const node of [clone, ...clone.querySelectorAll("tspan")]) {
        node.removeAttribute("x");
        if (raised.contains(element)) node.removeAttribute("y");
      }
      return clone.outerHTML;
    };
    const physicalSize = (element: SVGTextElement) => {
      const matrix = element.getScreenCTM();
      if (!matrix) throw Error("Missing text transformation");
      const size =
        Number.parseFloat(getComputedStyle(element).fontSize) *
        Math.hypot(matrix.a, matrix.b);
      if (!Number.isFinite(size) || size <= 0)
        throw Error("Unmeasured physical text size");
      return size;
    };
    const text = [...svg.querySelectorAll<SVGTextElement>("text")].map(
      (element) => ({
        element,
        structure: stableText(element),
        size: physicalSize(element),
      }),
    );
    const eventTimes = () =>
      [
        ...svg.querySelectorAll<SVGGraphicsElement>(
          'line.actor-line,rect[class^="activation"],[data-et="message"]',
        ),
      ].map((element) => {
        const values =
          element.localName === "path"
            ? (
                element
                  .getAttribute("d")
                  ?.match(/[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?/giu) ?? []
              ).map(Number)
            : undefined;
        if (values && values.length !== 8)
          throw Error("Unknown self-message endpoints");
        return [
          element.localName,
          element.getAttribute("data-id"),
          element.getAttribute("transform"),
          values
            ? [values[1], values[7]]
            : ["y", "y1", "y2", "height"].map((name) =>
                element.getAttribute(name),
              ),
        ];
      });
    const times = JSON.stringify(eventTimes());

    raised.setAttribute("data-zg-sequence-raised-header", "passive");
    for (const element of raised.querySelectorAll("rect,text,tspan")) {
      if (!identity(element)) throw Error("Unknown header transform");
      if (element.hasAttribute("y")) {
        const y = number(element, "y");
        if (!Number.isFinite(y)) throw Error("Unknown header coordinates");
        element.setAttribute("y", String(y + shift));
      }
    }
    const extension = lifeline.cloneNode(false) as SVGLineElement;
    const lineStyle = getComputedStyle(lifeline);
    extension.removeAttribute("id");
    extension.setAttribute("class", "zg-passive-header-extension");
    extension.setAttribute("data-zg-sequence-header-extension", owner);
    extension.setAttribute("y1", String(top + height + shift));
    extension.setAttribute("y2", String(top + height));
    for (const property of [
      "stroke",
      "stroke-width",
      "stroke-dasharray",
      "stroke-linecap",
      "stroke-linejoin",
      "stroke-opacity",
      "fill",
      "opacity",
      "visibility",
    ])
      extension.setAttribute(property, lineStyle.getPropertyValue(property));
    lifeline.before(extension);
    paper.setAttribute("y", String(oldView[1] + shift));
    paper.setAttribute("height", String(oldView[3] - shift));
    svg.setAttribute(
      "viewBox",
      `${oldView[0]} ${oldView[1] + shift} ${oldView[2]} ${oldView[3] - shift}`,
    );
    svg.setAttribute("height", `${newHeightPt}pt`);

    // Serialized native text can have a slightly different glyph box. Reduce
    // only an existing small paper patch; never add covered ink or text rows.
    for (const patch of svg.querySelectorAll<SVGRectElement>(
      'rect[data-zg-sequence-caption-background="paper"]',
    )) {
      const row = patch.nextElementSibling as SVGTextElement | null;
      const bounds = row && before.ink.get(row),
        old = before.ink.get(patch);
      if (
        !row?.matches('text[data-zg-sequence-caption="identifier"]') ||
        !bounds ||
        !old ||
        !identity(patch) ||
        !identity(row)
      )
        throw Error("Unknown caption paper patch");
      const padding = [
        bounds.left - old.left,
        old.right - bounds.right,
        bounds.top - old.top,
        old.bottom - bounds.bottom,
      ];
      if (
        padding.some(
          (value) => !Number.isFinite(value) || value < 0 || value > 2.5,
        )
      )
        throw Error("Unbounded caption paper patch");
      const left = Math.max(old.left, bounds.left - 1),
        right = Math.min(old.right, bounds.right + 1);
      const top = Math.max(old.top, bounds.top - 1),
        bottom = Math.min(old.bottom, bounds.bottom + 1);
      for (const [name, value] of Object.entries({
        x: left,
        y: top,
        width: right - left,
        height: bottom - top,
      }))
        patch.setAttribute(name, String(value));
    }
    if (
      !redistributeSequenceSelfMessageColumns(svg, source, request.paperWidthPx)
    )
      throw Error("No safe whole-label lane");
    const after = measureSequenceMessageInk(svg),
      audit = auditSequenceMessageInk(svg, source);
    if (
      !after ||
      !audit ||
      audit.signature !== binding.signature ||
      audit.contacts.length !== 0 ||
      after.ink.size !== before.ink.size + 1 ||
      !after.ink.has(extension) ||
      [...pairs(after)].some((pair) => !previousPairs.has(pair)) ||
      !sequenceFrameInkNotWorse(svg, source, before, after) ||
      JSON.stringify(eventTimes()) !== times
    )
      throw Error("Final source, time or ink proof failed");
    const newExtent = extent(after),
      finalSize = svg.getBoundingClientRect();
    if (
      newExtent.left < oldExtent.left - 0.04 ||
      newExtent.right > oldExtent.right + 0.04 ||
      Math.abs(finalSize.width - physical.width) > 0.001 ||
      finalSize.height * 0.75 > request.maximumHeightPt ||
      text.some(
        ({ element, structure, size }) =>
          stableText(element) !== structure ||
          Math.abs(physicalSize(element) - size) > 0.001,
      )
    )
      throw Error("Final paper, text rows or physical type changed");
    for (const [element, appearance] of before.styles) {
      const stable = (value: string) =>
        element.localName === "path" && element.hasAttribute("data-et")
          ? value.split("|").slice(0, -1).join("|")
          : value;
      if (stable(after.appearance(element)) !== stable(appearance))
        throw Error("Existing appearance changed");
    }
    svg.setAttribute("data-zg-sequence-passive-header", owner);
    return true;
  } catch {
    svg.innerHTML = original;
    for (const attribute of [...svg.attributes])
      svg.removeAttributeNode(attribute);
    for (const attribute of attributes) svg.setAttributeNodeNS(attribute);
    return false;
  }
}
