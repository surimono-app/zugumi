/** Mermaid stores UML member modifiers on the label group, while its generated
 * Markdown spans can explicitly reset italic to normal. Copy only that explicit
 * modifier intent to the painted runs. Presentation attributes also retain the
 * static-member underline through SVG style sanitization. */
export function restoreClassMemberModifiers(root: Element): void {
  for (const label of root.querySelectorAll<SVGGElement>(
    ".members-group > g.label,.methods-group > g.label",
  )) {
    const italic =
      (label.style.getPropertyValue("font-style") ||
        label.getAttribute("font-style")) === "italic";
    const underline = /\bunderline\b/u.test(
      label.style.getPropertyValue("text-decoration-line") ||
        label.getAttribute("text-decoration") ||
        "",
    );
    if (!italic && !underline) continue;
    for (const run of label.querySelectorAll<SVGElement>("text,tspan")) {
      const existingItalic =
        run.style.getPropertyValue("font-style") ||
        run.getAttribute("font-style");
      if (italic && (!existingItalic || existingItalic === "normal"))
        run.setAttribute("font-style", "italic");
      if (underline) {
        const own =
          run.style.getPropertyValue("text-decoration-line") ||
          run.getAttribute("text-decoration") ||
          "";
        const lines = new Set(
          own.match(/\b(?:underline|overline|line-through)\b/gu) ?? [],
        );
        lines.add("underline");
        run.setAttribute("text-decoration", [...lines].sort().join(" "));
      }
    }
  }
}

/** Native class labels use nested baseline offsets. After print typography is
 * applied those offsets can put text on a compartment rule, especially in the
 * compact profile. Center the complete name, attribute and method groups in
 * their existing compartments; the boxes, rules, connections and fonts stay
 * at their measured sizes. */
export function centerClassLabels(svg: SVGSVGElement) {
  for (const node of svg.querySelectorAll<SVGGElement>("g.node")) {
    const matrix = node.getScreenCTM();
    const outer = node.querySelector<SVGGraphicsElement>(
      ":scope > .label-container",
    );
    const rules = [
      ...node.querySelectorAll<SVGGraphicsElement>(":scope > .divider"),
    ];
    if (
      !outer ||
      rules.length !== 2 ||
      !matrix ||
      matrix.d <= 0 ||
      matrix.a <= 0 ||
      matrix.b ||
      matrix.c
    )
      continue;
    const box = outer.getBoundingClientRect();
    const limits = [
      box.top,
      ...rules
        .map((rule) => rule.getBoundingClientRect().top)
        .sort((a, b) => a - b),
      box.bottom,
    ];
    const selectors = [
      [".annotation-group", ".label-group"],
      [".members-group"],
      [".methods-group"],
    ];
    for (const [index, parts] of selectors.entries()) {
      const groups = parts.flatMap((part) => [
        ...node.querySelectorAll<SVGGElement>(`:scope > ${part}`),
      ]);
      const text = groups
        .flatMap((group) => [...group.querySelectorAll<SVGTextElement>("text")])
        .filter((label) => label.textContent?.trim());
      if (!text.length) continue;
      const painted = text.map((label) => label.getBoundingClientRect());
      const top = Math.min(...painted.map((label) => label.top));
      const bottom = Math.max(...painted.map((label) => label.bottom));
      const start = limits[index],
        end = limits[index + 1];
      if (bottom - top > end - start - matrix.d) continue;
      const shift = ((start + end) / 2 - (top + bottom) / 2) / matrix.d;
      if (Math.abs(shift) < 0.1) continue;
      for (const group of groups)
        group.setAttribute(
          "transform",
          `translate(0 ${shift}) ${group.getAttribute("transform") ?? ""}`.trim(),
        );
    }
  }
}

export function hasSingleClassWordGap(previous: string, current: string) {
  return (
    previous.length > 0 &&
    /[^\s]$/u.test(previous) &&
    /^ [^\s]+(?: [^\s]+)*$/u.test(current)
  );
}

const xmlSpaceNamespace = "http://www.w3.org/XML/1998/namespace";
const nativeRunAttributes = new Set([
  "class",
  "font-style",
  "font-weight",
  "baseline-shift",
  "text-decoration",
  "data-zg-native-scale",
]);

function onlyPrintFamily(element: Element) {
  const style = (element as SVGElement).style;
  return (
    style.length === 1 &&
    style.item(0) === "font-family" &&
    style.getPropertyPriority("font-family") === "important"
  );
}

function plainClassRun(run: Element, beforeFreeze = false) {
  if (
    !run.matches("tspan.text-inner-tspan") ||
    run.childNodes.length !== 1 ||
    run.firstChild?.nodeType !== Node.TEXT_NODE ||
    (run.nextSibling?.nodeType === Node.TEXT_NODE &&
      run.nextSibling.textContent) ||
    [...run.attributes].some(
      ({ name }) =>
        !nativeRunAttributes.has(name) &&
        !(beforeFreeze && name === "style" && onlyPrintFamily(run)),
    )
  )
    return;
  return run.textContent || undefined;
}

/** Legacy standalone SVG importers can drop the first literal space of an
 * unpositioned tspan. Mark just the existing single boundary spaces of
 * normalized Mermaid class labels. The conformant renderer uses the already
 * frozen normal/nowrap white-space declaration; no label metric is changed. */
export function preserveClassWordGaps(svg: SVGSVGElement) {
  for (const row of svg.querySelectorAll(
    "text[data-zg-role] > tspan.text-outer-tspan.row",
  )) {
    const owner = row.parentElement;
    if (
      !owner ||
      !["group", "edge", "node"].includes(
        owner.getAttribute("data-zg-role") ?? "",
      ) ||
      !["normal", "nowrap"].includes(owner.getAttribute("white-space") ?? "") ||
      row.hasAttribute("white-space") ||
      row.closest("defs,marker,clipPath,symbol")
    )
      continue;
    let inherited = false;
    for (let node: Element | null = row; node; node = node.parentElement) {
      if (node.hasAttributeNS(xmlSpaceNamespace, "space")) {
        inherited = true;
        break;
      }
    }
    if (inherited) continue;
    const runs = [...row.children];
    const texts = runs.map((run) => plainClassRun(run));
    for (let i = 1; i < runs.length; i++) {
      // Element.children skips DOM text and comments; the boundary must
      // actually join the two renderer-generated runs, not other content.
      if (runs[i - 1].nextSibling !== runs[i]) continue;
      const previous = texts[i - 1];
      const current = texts[i];
      if (previous && current && hasSingleClassWordGap(previous, current))
        runs[i].setAttributeNS(xmlSpaceNamespace, "xml:space", "preserve");
    }
  }
}

interface ClassFieldPair {
  previous: Element;
  prefix: string;
  suffix: string;
  row: Element;
  y: string | null;
  printFamily?: string;
  owner: SVGTextElement;
  node: Element;
}

export class ClassFieldPairs extends WeakMap<Element, ClassFieldPair> {
  readonly excludedOwners = new WeakSet<Element>();
}

export function conflictingClassWhitespace(
  style: Pick<CSSStyleDeclaration, "getPropertyValue">,
) {
  const shorthand = style.getPropertyValue("white-space");
  if (shorthand) return shorthand !== "normal" && shorthand !== "nowrap";
  return [
    "white-space-collapse",
    "white-space-trim",
    "text-wrap",
    "text-wrap-mode",
    "text-wrap-style",
  ].some((name) => !!style.getPropertyValue(name));
}

/** Read input declarations before the SVG style allowlist drops expanded CSS
 * longhands. ImportNode preserves the order of the still untouched owners. */
export function excludedClassOwners(
  root: Element,
  selectors: readonly string[],
) {
  const excluded: number[] = [];
  for (const [index, owner] of [
    ...root.querySelectorAll("g.members-group text"),
  ].entries()) {
    const leaves = [owner, ...owner.querySelectorAll("*")];
    if (
      leaves.some((leaf) => {
        for (let node: Element | null = leaf; node; node = node.parentElement) {
          if (
            ((node as SVGElement).style &&
              conflictingClassWhitespace((node as SVGElement).style)) ||
            selectors.some((selector) => node?.matches(selector))
          )
            return true;
        }
        return false;
      })
    )
      excluded.push(index);
  }
  return excluded;
}

const memberOwner =
  'g.node > g.members-group > g.label > g > text[data-zg-role="node"]';
const excludedContainers = "defs,marker,clipPath,mask,pattern,symbol";
const sourceRowAttributes = new Set(["class", "x", "y", "dy"]);
const savedRowAttributes = new Set(["class", "x", "y", "data-zg-native-scale"]);

export function allowedFrozenClassRowAttribute(
  name: string,
  value: string,
  printFamily?: string,
) {
  return (
    savedRowAttributes.has(name) ||
    (name === "font-family" && value === printFamily) ||
    (name === "baseline-shift" && value === "baseline")
  );
}

const ownerOffsets = [
  "x",
  "dx",
  "dy",
  "rotate",
  "transform",
  "textLength",
  "lengthAdjust",
];

function positionedOwner(owner: SVGTextElement, beforeReflow = false) {
  return (
    ownerOffsets.some((name) => owner.hasAttribute(name)) ||
    (owner.hasAttribute("y") &&
      !(beforeReflow && owner.getAttribute("y") === "-10.1")) ||
    getComputedStyle(owner).transform !== "none"
  );
}

/** A WebKit freeze can write its ordinary baseline keyword on every tspan.
 * Do not confuse an explicit baseline declaration with that generated value. */
function hasBaselineOverride(first: Element, second: Element) {
  for (const leaf of [first, second]) {
    for (let node: Element | null = leaf; node; node = node.parentElement) {
      if (
        node.hasAttribute("baseline-shift") ||
        (node as SVGElement).style.getPropertyValue("baseline-shift")
      )
        return true;
    }
  }
  const svg = first.closest("svg");
  if (!svg) return true;
  for (const sheet of svg.querySelectorAll<SVGStyleElement>("style")) {
    for (const rule of Array.from(sheet.sheet?.cssRules ?? [])) {
      if (
        rule instanceof CSSStyleRule &&
        rule.style.getPropertyValue("baseline-shift") &&
        (first.closest(rule.selectorText) || second.closest(rule.selectorText))
      )
        return true;
    }
  }
  return false;
}

function hasXmlSpace(element: Element) {
  for (let at: Element | null = element; at; at = at.parentElement)
    if (at.hasAttributeNS(xmlSpaceNamespace, "space")) return true;
  return false;
}

function stockWhitespace(element: Element) {
  const ordinary = (value: string | null) =>
    value === "normal" || value === "nowrap";
  for (let at: Element | null = element; at; at = at.parentElement) {
    const presentation = at.getAttribute("white-space"),
      inline = (at as SVGElement).style.getPropertyValue("white-space");
    if (
      (presentation !== null && !ordinary(presentation)) ||
      (inline && !ordinary(inline)) ||
      !ordinary(getComputedStyle(at).whiteSpace)
    )
      return false;
  }
  return true;
}

/** Register only two complete native leaves from the same original field.
 * Reflow can discard comments and split or move slices onto separate rows. */
export function recordClassFieldPair(
  pairs: ClassFieldPairs,
  owner: SVGTextElement,
  originalPrevious: Element,
  originalCurrent: Element,
  previous: Element,
  current: Element,
) {
  const sourceRow = originalCurrent.parentElement,
    row = current.parentElement;
  const node = owner.closest("g.node");
  if (
    !node ||
    !owner.matches(memberOwner) ||
    pairs.excludedOwners.has(owner) ||
    positionedOwner(owner, true) ||
    owner.closest(excludedContainers) ||
    !sourceRow?.matches("tspan.text-outer-tspan.row") ||
    sourceRow.parentNode !== owner ||
    owner.childNodes.length !== 1 ||
    sourceRow.childNodes.length !== 2 ||
    originalPrevious.nextSibling !== originalCurrent ||
    !row ||
    previous.nextSibling !== current ||
    sourceRow.getAttribute("x") !== "0" ||
    sourceRow.getAttribute("y") !== "-0.1em" ||
    sourceRow.getAttribute("dy") !== "1.1em" ||
    [...sourceRow.attributes].some(
      ({ name }) =>
        !sourceRowAttributes.has(name) &&
        !(name === "style" && onlyPrintFamily(sourceRow)),
    ) ||
    hasBaselineOverride(originalPrevious, originalCurrent) ||
    hasXmlSpace(originalPrevious) ||
    hasXmlSpace(originalCurrent) ||
    !stockWhitespace(originalPrevious) ||
    !stockWhitespace(originalCurrent) ||
    [sourceRow, originalPrevious, originalCurrent].some(
      (el) => getComputedStyle(el).transform !== "none",
    )
  )
    return;
  const prefix = plainClassRun(originalPrevious, true),
    suffix = plainClassRun(originalCurrent, true);
  if (
    !prefix ||
    !suffix ||
    previous.textContent !== prefix ||
    current.textContent !== suffix ||
    !hasSingleClassWordGap(prefix, suffix)
  )
    return;
  const printRuns = [sourceRow, originalPrevious, originalCurrent];
  const printFamily = getComputedStyle(sourceRow).fontFamily;
  const uniformPrintFamily = printRuns.every(
    (element) =>
      onlyPrintFamily(element) &&
      getComputedStyle(element).fontFamily === printFamily,
  );
  pairs.set(current, {
    printFamily: uniformPrintFamily ? printFamily : undefined,
    previous,
    prefix,
    suffix,
    row,
    y: row.getAttribute("y"),
    owner,
    node,
  });
}

/** Freezing an inherited value may erase a redundant inline declaration.
 * Inspect the live clone before the normalizer removes inline styles. */
export function discardOverriddenClassPair(
  current: SVGElement,
  pairs: ClassFieldPairs,
) {
  const pair = pairs.get(current);
  if (!pair) return;
  if (
    hasBaselineOverride(pair.previous, current) ||
    (pair.printFamily &&
      [pair.row, pair.previous, current].some(
        (element) =>
          !onlyPrintFamily(element) ||
          getComputedStyle(element).fontFamily !== pair.printFamily,
      ))
  ) {
    pairs.delete(current);
    return;
  }
  for (const element of [pair.row, pair.previous, current]) {
    if (
      element.hasAttribute("white-space") ||
      (element as SVGElement).style.getPropertyValue("white-space") ||
      getComputedStyle(element).whiteSpace !== "pre"
    ) {
      pairs.delete(current);
      return;
    }
  }
}

/** Called after style freezing. A restored native tree or a lookalike clone
 * cannot claim a registration from a discarded layout. */
export function preserveReflowedClassSpaces(
  svg: SVGSVGElement,
  pairs: ClassFieldPairs,
) {
  for (const current of svg.querySelectorAll("tspan.text-inner-tspan")) {
    const pair = pairs.get(current);
    if (!pair) continue;
    const { previous, prefix, suffix, row, owner, node } = pair;
    if (
      previous.nextSibling !== current ||
      current.parentElement !== row ||
      row.parentNode !== owner ||
      owner.closest("g.node") !== node ||
      !owner.matches(memberOwner) ||
      positionedOwner(owner) ||
      node.getAttribute("data-zg-class-reflow") !== "true" ||
      owner.closest(excludedContainers) ||
      owner.getAttribute("white-space") !== "pre" ||
      !row.matches("tspan.text-outer-tspan.row") ||
      row.getAttribute("x") !== "0" ||
      row.getAttribute("y") !== pair.y ||
      [...row.attributes].some(
        ({ name, value }) =>
          !allowedFrozenClassRowAttribute(name, value, pair.printFamily),
      ) ||
      hasXmlSpace(current) ||
      hasXmlSpace(previous) ||
      [owner, previous, current].some(
        (element) =>
          element.hasAttribute("baseline-shift") &&
          element.getAttribute("baseline-shift") !== "baseline",
      ) ||
      plainClassRun(previous) !== prefix ||
      plainClassRun(current) !== suffix ||
      !hasSingleClassWordGap(prefix, suffix)
    )
      continue;
    current.setAttributeNS(xmlSpaceNamespace, "xml:space", "preserve");
  }
}
