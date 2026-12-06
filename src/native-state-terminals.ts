import {
  auditStateGeometry,
  safeStateAlternative,
} from "./native-state-geometry";
import type { PaperInput } from "./paper";

interface Size {
  width: number;
  height: number;
}
interface Box extends Size {
  x: number;
  y: number;
}
interface StateTerminalSource {
  direction: "LR" | "RL";
  first: { id: string; label: string };
  last: { id: string; label: string };
  caption: string;
}

const plain = (text: string) =>
  text.replace(/<br\s*\/?\s*>/giu, "").replace(/\s/gu, "");

/** A deliberately small source contract: two named states, one initial
 * transition, one forward transition and one final transition. Author styles,
 * notes, repeated relations and ambiguous labels retain the native layout. */
export function stateTerminalSource(
  source: string,
): StateTerminalSource | undefined {
  if (source.length > 8192) return;
  let header = false;
  let direction: "LR" | "RL" | undefined;
  const names = new Map<string, string>();
  const edges: Array<{ from: string; to: string; label: string }> = [];
  for (const raw of source.split(/\r?\n/u)) {
    const line = raw.trim();
    if (!line) continue;
    if (/^%%/u.test(line)) {
      if (/^%%\s*\{/u.test(line)) return;
      continue;
    }
    if (line === "stateDiagram-v2") {
      if (header) return;
      header = true;
      continue;
    }
    const orientation = /^direction\s+(LR|RL)$/u.exec(line);
    if (orientation) {
      if (direction) return;
      direction = orientation[1] as "LR" | "RL";
      continue;
    }
    const alias = /^state\s+"([^"\\]+)"\s+as\s+([\p{L}\p{N}_-]+)$/u.exec(line);
    if (alias) {
      if (
        names.has(alias[2]) ||
        names.size >= 2 ||
        alias[1].length > 512 ||
        /[<>&]/u.test(alias[1].replace(/<br\s*\/?\s*>/giu, "")) ||
        !plain(alias[1])
      )
        return;
      names.set(alias[2], alias[1]);
      continue;
    }
    const edge =
      /^([\p{L}\p{N}_-]+|\[\*\])\s*-->\s*([\p{L}\p{N}_-]+|\[\*\])(?:\s*:\s*([^;\\<>&]+))?$/u.exec(
        line,
      );
    if (!edge || edges.length >= 3) return;
    edges.push({ from: edge[1], to: edge[2], label: edge[3]?.trim() ?? "" });
  }
  if (!header || !direction || names.size !== 2 || edges.length !== 3) return;
  const initial = edges.filter((edge) => edge.from === "[*]");
  const final = edges.filter((edge) => edge.to === "[*]");
  const middle = edges.filter(
    (edge) => edge.from !== "[*]" && edge.to !== "[*]",
  );
  if (
    initial.length !== 1 ||
    final.length !== 1 ||
    middle.length !== 1 ||
    initial[0].label ||
    final[0].label ||
    initial[0].to !== middle[0].from ||
    final[0].from !== middle[0].to ||
    middle[0].from === middle[0].to
  )
    return;
  const first = names.get(middle[0].from);
  const last = names.get(middle[0].to);
  if (!first || !last || plain(first) === plain(last)) return;
  return {
    direction,
    first: { id: middle[0].from, label: first },
    last: { id: middle[0].to, label: last },
    caption: middle[0].label,
  };
}

/** Reclaim the two terminal ranks while preserving the horizontal state row.
 * A transition caption sits above its unchanged horizontal connection. Neither
 * state is narrowed, and the caller still enforces physical text-size floors. */
export function planStateTerminals(input: {
  direction: "LR" | "RL";
  first: Size;
  last: Size;
  start: Size;
  end: Size;
  caption: Size;
  availableWidth: number;
  originalWidth: number;
  ruleWidth: number;
}) {
  const { first, last, start, end, caption } = input;
  if (
    !["LR", "RL"].includes(input.direction) ||
    ![input.availableWidth, input.originalWidth, input.ruleWidth].every(
      (value) => Number.isFinite(value) && value > 0,
    ) ||
    input.ruleWidth > 4 ||
    [first, last, start, end].some(
      (box) =>
        ![box.width, box.height].every(
          (value) => Number.isFinite(value) && value > 0 && value <= 2048,
        ),
    ) ||
    ![caption.width, caption.height].every(
      (value) => Number.isFinite(value) && value >= 0 && value <= 2048,
    ) ||
    input.originalWidth <= input.availableWidth + 0.5 ||
    Math.max(start.width, start.height, end.width, end.height) > 24 ||
    first.width < start.width + 4 ||
    last.width < end.width + 4
  )
    return;
  const margin = Math.max(4, input.ruleWidth / 2 + 2);
  const gap = Math.max(16, input.ruleWidth * 2 + 12);
  const terminalGap = Math.max(20, input.ruleWidth * 2 + 16);
  const rowHeight = Math.max(first.height, last.height);
  const rowY =
    margin + Math.max(start.height + terminalGap, caption.height + 6);
  const width = margin * 2 + first.width + last.width + gap;
  if (width >= input.originalWidth - 1) return;
  const firstBox = {
    ...first,
    x: margin,
    y: rowY + (rowHeight - first.height) / 2,
  };
  const lastBox = {
    ...last,
    x: margin + first.width + gap,
    y: rowY + (rowHeight - last.height) / 2,
  };
  const startBox = {
    ...start,
    x: firstBox.x + (first.width - start.width) / 2,
    y: firstBox.y - terminalGap - start.height,
  };
  const endBox = {
    ...end,
    x: lastBox.x + (last.width - end.width) / 2,
    y: lastBox.y + last.height + terminalGap,
  };
  const captionBox = {
    ...caption,
    x: firstBox.x + first.width + gap / 2 - caption.width / 2,
    y: rowY - 6 - caption.height,
  };
  if (
    captionBox.x < margin ||
    captionBox.x + caption.width > width - margin ||
    (caption.width > 0 &&
      captionBox.x < startBox.x + start.width + 4 &&
      captionBox.x + caption.width > startBox.x - 4 &&
      captionBox.y < firstBox.y + 4 &&
      captionBox.y + caption.height > startBox.y - 4)
  )
    return;
  const mirror = (box: Box) =>
    input.direction === "RL" ? { ...box, x: width - box.x - box.width } : box;
  return {
    width,
    height:
      Math.max(
        firstBox.y + first.height,
        lastBox.y + last.height,
        endBox.y + end.height,
      ) + margin,
    first: mirror(firstBox),
    last: mirror(lastBox),
    start: mirror(startBox),
    end: mirror(endBox),
    caption: mirror(captionBox),
  };
}

const finiteBox = (box: Box) =>
  [box.x, box.y, box.width, box.height].every(Number.isFinite) &&
  box.width > 0 &&
  box.height > 0;
const center = (box: Box) => ({
  x: box.x + box.width / 2,
  y: box.y + box.height / 2,
});

/** This optional pass only touches a fully source-matched native chain. Any
 * unfamiliar paint, transform, endpoint or failed postcondition restores the
 * original SVG and viewBox before returning false. */
export function compactStateTerminals(
  svg: SVGSVGElement,
  source: string,
  paper: PaperInput,
) {
  const contract = stateTerminalSource(source);
  const root = svg.getCTM();
  if (!contract || !root || svg.hasAttribute("data-zg-state-terminals"))
    return false;
  const before = auditStateGeometry(svg);
  if (
    !before.complete ||
    before.nodeOverlaps ||
    before.edgeCrossings ||
    before.edgeNodeCrossings
  )
    return false;
  const matrix = (element: SVGGraphicsElement) => {
    const current = element.getCTM();
    const currentRoot = svg.getCTM();
    if (!current || !currentRoot) return;
    const value = currentRoot.inverse().multiply(current);
    if (
      Math.abs(value.a - 1) > 1e-6 ||
      Math.abs(value.d - 1) > 1e-6 ||
      Math.abs(value.b) > 1e-6 ||
      Math.abs(value.c) > 1e-6
    )
      return;
    return value;
  };
  const bounds = (element: SVGGraphicsElement): Box | undefined => {
    const transform = matrix(element);
    if (!transform) return;
    const local = element.getBBox();
    const box = {
      x: local.x + transform.e,
      y: local.y + transform.f,
      width: local.width,
      height: local.height,
    };
    return finiteBox(box) ? box : undefined;
  };
  const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")];
  const paths = [
    ...svg.querySelectorAll<SVGPathElement>('path[data-edge="true"]'),
  ];
  if (nodes.length !== 4 || paths.length !== 3) return false;
  const matching = (label: string) =>
    nodes.filter(
      (node) =>
        plain(
          [...node.querySelectorAll("text")]
            .map((text) => text.textContent ?? "")
            .join(""),
        ) === plain(label),
    );
  const firstMatches = matching(contract.first.label);
  const lastMatches = matching(contract.last.label);
  const startMatches = nodes.filter((node) =>
    node.querySelector(":scope > circle.state-start"),
  );
  if (
    firstMatches.length !== 1 ||
    lastMatches.length !== 1 ||
    startMatches.length !== 1
  )
    return false;
  const [first, last, start] = [
    firstMatches[0],
    lastMatches[0],
    startMatches[0],
  ];
  const endMatches = nodes.filter(
    (node) => ![first, last, start].includes(node),
  );
  if (endMatches.length !== 1) return false;
  const end = endMatches[0];
  if (
    !first.querySelector(":scope > rect.basic.label-container") ||
    !last.querySelector(":scope > rect.basic.label-container") ||
    end.querySelector("text,rect,circle,ellipse,polygon,foreignObject") ||
    !end.querySelector(":scope > g.outer-path > path")
  )
    return false;
  const ordered = [first, last, start, end];
  const boxes = ordered.map(bounds);
  if (boxes.some((box) => !box)) return false;
  const [firstBox, lastBox, startBox, endBox] = boxes as Box[];
  const sign = contract.direction === "LR" ? 1 : -1;
  if (
    sign * (center(lastBox).x - center(firstBox).x) <= 0 ||
    Math.abs(center(firstBox).y - center(lastBox).y) > 0.5
  )
    return false;
  const primitives = [
    ...svg.querySelectorAll<SVGGraphicsElement>(
      "g,path,rect,circle,ellipse,polygon,line,polyline,text",
    ),
  ].filter((element) => !element.closest("defs,marker"));
  let ruleWidth = 1;
  for (const element of primitives) {
    const style = getComputedStyle(element);
    const width =
      style.stroke === "none" ? 0 : Number.parseFloat(style.strokeWidth);
    if (
      !matrix(element) ||
      !Number.isFinite(width) ||
      width > 4 ||
      style.filter !== "none" ||
      style.clipPath !== "none" ||
      style.mask !== "none" ||
      style.vectorEffect !== "none" ||
      style.display === "none" ||
      style.visibility === "hidden"
    )
      return false;
    ruleWidth = Math.max(ruleWidth, width);
  }
  const owner = (point: DOMPoint) => {
    const distances = (boxes as Box[]).map((box, index) => ({
      index,
      distance: Math.hypot(
        Math.max(box.x - point.x, point.x - box.x - box.width, 0),
        Math.max(box.y - point.y, point.y - box.y - box.height, 0),
      ),
    }));
    distances.sort((a, b) => a.distance - b.distance);
    return distances[0].distance <= 2 &&
      distances[1].distance - distances[0].distance > 0.1
      ? distances[0].index
      : -1;
  };
  const relationKeys: string[] = [];
  const labels: SVGGElement[] = [];
  for (const path of paths) {
    const local = matrix(path);
    const length = path.getTotalLength();
    const style = getComputedStyle(path);
    const id = /^url\(["']?#([^"')]+)["']?\)$/u.exec(style.markerEnd)?.[1];
    const marker = id
      ? svg.querySelector<SVGMarkerElement>(`marker[id="${CSS.escape(id)}"]`)
      : null;
    const tip = marker?.firstElementChild as SVGPathElement | undefined;
    if (
      !local ||
      !Number.isFinite(length) ||
      length <= 0 ||
      length > 512 ||
      style.markerStart !== "none" ||
      style.markerMid !== "none" ||
      marker?.getAttribute("orient") !== "auto" ||
      marker.getAttribute("markerUnits") !== "userSpaceOnUse" ||
      marker.getAttribute("refX") !== "19" ||
      marker.getAttribute("refY") !== "7" ||
      marker.getAttribute("markerWidth") !== "20" ||
      marker.getAttribute("markerHeight") !== "14" ||
      marker.hasAttribute("viewBox") ||
      marker.hasAttribute("transform") ||
      getComputedStyle(marker).transform !== "none" ||
      marker.children.length !== 1 ||
      tip?.localName !== "path" ||
      tip.hasAttribute("transform") ||
      getComputedStyle(tip).transform !== "none" ||
      tip.getAttribute("d")?.replace(/[\s,]/gu, "") !== "M197L913L147L91Z"
    )
      return false;
    for (const element of [marker, tip]) {
      const paint = getComputedStyle(element);
      if (
        paint.filter !== "none" ||
        paint.clipPath !== "none" ||
        paint.mask !== "none" ||
        paint.vectorEffect !== "none" ||
        Number.parseFloat(paint.strokeWidth) > 2 ||
        !["miter", "bevel", "round"].includes(paint.strokeLinejoin) ||
        Number.parseFloat(paint.strokeMiterlimit) > 4
      )
        return false;
    }
    const points = Array.from({ length: 17 }, (_, index) =>
      path.getPointAtLength((length * index) / 16).matrixTransform(local),
    );
    if (
      points.some(
        (point, index) =>
          Math.abs(point.y - points[0].y) > 0.5 ||
          (index > 0 && sign * (point.x - points[index - 1].x) < -0.1),
      )
    )
      return false;
    const key = `${owner(points[0])}:${owner(points[16])}`;
    if (!["2:0", "0:1", "1:3"].includes(key) || relationKeys.includes(key))
      return false;
    const edgeId = path.getAttribute("data-id");
    const candidates = [
      ...svg.querySelectorAll<SVGGElement>("g.edgeLabel"),
    ].filter(
      (group) =>
        group.querySelector("g.label")?.getAttribute("data-id") === edgeId,
    );
    if (
      !edgeId ||
      candidates.length !== 1 ||
      plain(candidates[0].textContent ?? "") !==
        (key === "0:1" ? plain(contract.caption) : "")
    )
      return false;
    relationKeys.push(key);
    labels.push(candidates[0]);
  }
  const caption = labels[relationKeys.indexOf("0:1")];
  const captionBox = contract.caption ? bounds(caption) : undefined;
  if (contract.caption && !captionBox) return false;
  const view = svg.viewBox.baseVal;
  const plan = planStateTerminals({
    direction: contract.direction,
    first: firstBox,
    last: lastBox,
    start: startBox,
    end: endBox,
    caption: captionBox ?? { width: 0, height: 0 },
    availableWidth: paper.widthPt / (0.75 * paper.plannedScale),
    originalWidth: view.width,
    ruleWidth,
  });
  if (!plan) return false;
  // All parents must remain translation-only when the local transform changes.
  const moving = [...ordered, ...(captionBox ? [caption] : [])];
  if (
    moving.some((element) => {
      const parent = element.parentElement as unknown as SVGGraphicsElement;
      return !matrix(parent) || element.transform.baseVal.numberOfItems > 1;
    })
  )
    return false;
  const original = svg.innerHTML;
  const originalViewport = svg.getAttribute("viewBox");
  const move = (element: SVGGElement, old: Box, next: Box) => {
    const current = element.transform.baseVal.consolidate()?.matrix;
    element.setAttribute(
      "transform",
      `translate(${(current?.e ?? 0) + next.x - old.x},${(current?.f ?? 0) + next.y - old.y})`,
    );
  };
  try {
    for (const [index, key] of ["first", "last", "start", "end"].entries())
      move(
        ordered[index],
        (boxes as Box[])[index],
        plan[key as "first" | "last" | "start" | "end"],
      );
    if (captionBox) move(caption, captionBox, plan.caption);
    const endpoints = {
      "2:0": [
        { x: center(plan.start).x, y: plan.start.y + plan.start.height },
        { x: center(plan.first).x, y: plan.first.y },
      ],
      "0:1": [
        {
          x: plan.first.x + (sign > 0 ? plan.first.width : 0),
          y: center(plan.first).y,
        },
        {
          x: plan.last.x + (sign > 0 ? 0 : plan.last.width),
          y: center(plan.last).y,
        },
      ],
      "1:3": [
        { x: center(plan.last).x, y: plan.last.y + plan.last.height },
        { x: center(plan.end).x, y: plan.end.y },
      ],
    };
    for (const [index, path] of paths.entries()) {
      const transform = matrix(path);
      if (!transform) throw Error("State edge transform changed.");
      const pair = endpoints[relationKeys[index] as keyof typeof endpoints].map(
        (point) => ({ x: point.x - transform.e, y: point.y - transform.f }),
      );
      path.setAttribute(
        "d",
        `M${pair[0].x},${pair[0].y} L${pair[1].x},${pair[1].y}`,
      );
      path.setAttribute("data-points", btoa(JSON.stringify(pair)));
    }
    svg.setAttribute("viewBox", `0 0 ${plan.width} ${plan.height}`);
    if (!safeStateAlternative(before, auditStateGeometry(svg)))
      throw Error("State terminal endpoint ownership changed.");
    const finalBoxes = moving.map(bounds);
    if (
      finalBoxes.some(
        (box) =>
          !box ||
          box.x < 1 ||
          box.y < 1 ||
          box.x + box.width > plan.width - 1 ||
          box.y + box.height > plan.height - 1,
      )
    )
      throw Error("State terminal ink exceeds the planned viewport.");
    svg.setAttribute("data-zg-state-terminals", "compact");
    return true;
  } catch {
    svg.innerHTML = original;
    if (originalViewport === null) svg.removeAttribute("viewBox");
    else svg.setAttribute("viewBox", originalViewport);
    return false;
  }
}
