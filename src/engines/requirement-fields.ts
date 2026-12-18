import type { RequirementFields } from "../native-requirement-fields";

const svgNamespace = "http://www.w3.org/2000/svg";
const scaleAttribute = "data-zg-native-scale";
const translation = /^translate\(-?\d+(?:\.\d+)?, -?\d+(?:\.\d+)?\)$/u;
const xml = "http://www.w3.org/XML/1998/namespace";

function plain(
  node: Element,
  type: string,
  attrs: Record<string, string>,
  baseline: boolean,
) {
  return (
    node.namespaceURI === svgNamespace &&
    node.localName === type &&
    node.attributes.length === Object.keys(attrs).length + Number(baseline) &&
    (!baseline || node.getAttribute("baseline-shift") === "baseline") &&
    Object.entries(attrs).every(
      ([key, value]) => node.getAttribute(key) === value,
    )
  );
}

function field(
  label: Element,
  value: string,
  targets: Element[],
  scale: string,
) {
  const group = label.firstElementChild;
  const owner = group?.lastElementChild;
  const row = owner?.firstElementChild;
  if (
    !group ||
    !owner ||
    !row ||
    label.childNodes.length !== 1 ||
    group.localName !== "g" ||
    group.childNodes.length !== 2 ||
    group.firstElementChild?.localName !== "rect" ||
    group.firstElementChild.getAttribute("class") !== "background" ||
    owner.childNodes.length !== 1
  )
    return false;
  for (
    let el: Element | null = owner;
    el?.namespaceURI === svgNamespace;
    el = el.parentElement
  ) {
    if (
      el.hasAttributeNS(xml, "space") ||
      el.hasAttribute("style") ||
      !["normal", "nowrap"].includes(el.getAttribute("white-space") ?? "normal")
    )
      return false;
  }
  const baseline = owner.hasAttribute("baseline-shift");
  const transform = label.getAttribute("transform") ?? "";
  if (
    !translation.test(transform) ||
    !plain(
      label,
      "g",
      { class: "label", color: "rgb(32, 35, 38)", transform },
      baseline,
    ) ||
    !plain(group, "g", {}, baseline) ||
    !plain(group.firstElementChild, "rect", { class: "background" }, baseline)
  )
    return false;
  if (
    !plain(
      owner,
      "text",
      {
        y: "-10.1",
        "data-zg-role": "node",
        [scaleAttribute]: scale,
        display: "block",
        "font-size": "12px",
        "white-space": "nowrap",
      },
      baseline,
    ) ||
    !plain(
      row,
      "tspan",
      {
        class: "text-outer-tspan row",
        x: "0",
        y: "-0.1em",
        dy: "1.1em",
        "text-anchor": "start",
        [scaleAttribute]: scale,
      },
      baseline,
    )
  )
    return false;
  const words = value.split(" ");
  if (
    row.childNodes.length !== words.length ||
    row.children.length !== words.length
  )
    return false;
  for (let i = 0; i < words.length; i++) {
    const run = row.children[i];
    if (
      !plain(
        run,
        "tspan",
        {
          "font-style": "normal",
          class: "text-inner-tspan",
          "font-weight": "400",
          "text-anchor": "start",
          [scaleAttribute]: scale,
        },
        baseline,
      ) ||
      run.childNodes.length !== 1 ||
      run.firstChild?.nodeType !== 3 ||
      run.textContent !== (i ? " " : "") + words[i]
    )
      return false;
    if (i) targets.push(run);
  }
  return true;
}

/** Some standalone SVG readers drop the initial U+0020 at each nested run.
 * Retain only the receiving runs after matching every field to its owner.
 * A single unexpected row makes the entire frozen drawing ineligible. */
function receivingRuns(svg: SVGSVGElement, expected: RequirementFields) {
  if (
    svg.getAttribute("class") !== "requirementDiagram" ||
    svg.getAttribute("aria-roledescription") !== "requirement" ||
    svg.querySelector("style") ||
    svg.getAttribute("word-spacing") !== "0px" ||
    svg.getAttribute("letter-spacing") !== "normal" ||
    svg.getAttribute("white-space") !== "normal" ||
    svg.hasAttribute("transform")
  )
    return;
  // Both serializations occur in the pinned browsers. A second spelling in
  // the same drawing is not evidence for a unit coordinate system.
  const measured = [
    ...svg.querySelectorAll("text,tspan,[data-zg-rule],[data-zg-native-scale]"),
  ];
  if (svg.hasAttribute(scaleAttribute) || svg.hasAttribute("data-zg-rule"))
    measured.push(svg);
  const scale = measured[0]?.getAttribute(scaleAttribute);
  if (
    (scale !== "1" && scale !== "0.9999999999999999") ||
    !measured.every((el) => el.getAttribute(scaleAttribute) === scale)
  )
    return;
  const nodes = svg.querySelectorAll(".node");
  if (nodes.length !== expected.size) return;
  const targets: Element[] = [];
  const remaining = new Map(expected);
  for (const node of nodes) {
    const baseline = node.hasAttribute("baseline-shift");
    const transform = node.getAttribute("transform") ?? "";
    const id = node.getAttribute("id") ?? "";
    if (
      !id ||
      !translation.test(transform) ||
      !plain(
        node,
        "g",
        { class: "node default", "data-look": "classic", id, transform },
        baseline,
      )
    )
      return;
    const nodesGroup = node.parentElement;
    const rootGroup = nodesGroup?.parentElement;
    const container = rootGroup?.parentElement;
    if (
      !nodesGroup ||
      !rootGroup ||
      !container ||
      container.parentNode !== svg ||
      !plain(nodesGroup, "g", { class: "nodes" }, baseline) ||
      !plain(rootGroup, "g", { class: "root" }, baseline) ||
      !plain(container, "g", {}, baseline)
    )
      return;
    const [outline, stereotype, heading, ...body] = node.children;
    const name = heading?.textContent ?? "";
    const rows = remaining.get(name);
    const divider = body.pop();
    if (
      !rows ||
      outline?.getAttribute("class") !== "basic label-container outer-path" ||
      divider?.getAttribute("class") !== "divider" ||
      stereotype.textContent !== rows[0] ||
      [stereotype, heading, ...body].some(
        (n) => n.localName !== "g" || n.getAttribute("class") !== "label",
      ) ||
      body.length !== rows.length - 1
    )
      return;
    for (let i = 0; i < body.length; i++)
      if (!field(body[i], rows[i + 1], targets, scale)) return;
    remaining.delete(name);
  }
  if (remaining.size) return;
  return targets;
}

/** Keep the original serialized drawing on any rejection or late failure.
 * Attribute writes are limited to preflighted recipients with no xml:space. */
export function serializeRequirementFields(
  svg: SVGSVGElement,
  expected: RequirementFields,
  serializer = new XMLSerializer(),
) {
  const original = serializer.serializeToString(svg);
  const touched: Element[] = [];
  try {
    const targets = receivingRuns(svg, expected);
    if (!targets?.length) return original;
    for (const run of targets) {
      touched.push(run);
      run.setAttributeNS(xml, "xml:space", "preserve");
      if (run.getAttributeNS(xml, "space") !== "preserve")
        throw Error("Unable to preserve requirement field spacing");
    }
    return serializer.serializeToString(svg);
  } catch {
    for (const run of touched) {
      try {
        run.removeAttributeNS(xml, "space");
      } catch {
        // A rejecting host setter cannot invalidate the saved original SVG.
      }
    }
    return original;
  }
}
