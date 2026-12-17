import { nativeRootBox } from "./engines/class-reflow";
import { stockTheme } from "./native-stock-a5-paint";
import { type PaperInput, paperPreset } from "./paper";
import type { ResolvedTheme } from "./theme/types";

const a5 = paperPreset("A5");

/** Only unstyled horizontal declarations, simple fields / methods and named
 * relationships with multiplicities. No aliases, hard breaks or directives. */
export function canTryWholeClassWords(
  source: string,
  paper: PaperInput,
  theme: ResolvedTheme,
) {
  if (
    paper.widthPt !== a5.widthPt ||
    paper.heightPt !== a5.heightPt ||
    paper.plannedScale !== 1 ||
    !stockTheme(theme)
  )
    return false;
  const [header, direction, ...rows] = source
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter(Boolean);
  return (
    header === "classDiagram" &&
    /^direction\s+(?:RL|LR)$/u.test(direction) &&
    rows.every(
      (row) =>
        /^class\s+[a-zA-Z]\w*\s*\{$|^\}$|^\+[a-zA-Z]\w*(?:\(\))?\s+[a-zA-Z]\w*$/u.test(
          row,
        ) ||
        /^\w+\s+"[0-9.*]+"\s+(?:o--|-->)\s+"[0-9.*]+"\s+\w+\s*:\s*[a-zA-Z]\w*$/u.test(
          row,
        ),
    )
  );
}

export function countClassWordSplits(lines: string[]) {
  let count = 0;
  let offset = 0;
  const text = lines.join("");
  for (const line of lines.slice(0, -1)) {
    offset += line.length;
    const a = text[offset - 1] ?? "",
      b = text[offset] ?? "",
      c = text[offset + 1] ?? "";
    if (!/[A-Za-z0-9]/u.test(a) || !/[A-Za-z0-9]/u.test(b)) continue;
    if (/[A-Z]/u.test(b) && (/[a-z0-9]/u.test(a) || /[a-z]/u.test(c))) continue;
    count++;
  }
  return count;
}

interface Proof {
  key: string;
  splits: number;
  lanes: number[];
}

type Presentation = ReadonlyMap<Element, readonly string[]>;

/** Use the serializer's complete presentation vectors, captured after the
 * paper and late CSS are present but before local IDs are rewritten. Reflow
 * changes tspan counts. Compare their effect per character, including every
 * ancestor (e.g. non-inheriting opacity), instead of comparing line counts. */
function frozenPaintKey(svg: SVGSVGElement, presentation: Presentation) {
  const styles = new Map<string, number>();
  const shape: unknown[] = [];
  function style(node: Element) {
    const values = presentation.get(node);
    if (!values) throw Error("Unknown class presentation");
    const packed = JSON.stringify(values);
    if (!styles.has(packed)) styles.set(packed, styles.size);
    return styles.get(packed);
  }
  for (const node of [svg, ...svg.querySelectorAll<SVGElement>("*")]) {
    // Frozen style attributes contain CSS geometry. Painted text outlines,
    // effects and unrecognized shapes have no trustworthy bbox-only proof.
    if (
      node.style.length ||
      node.matches(
        '[filter]:not([filter="none"]), [mask]:not([mask="none"]), [clip-path]:not([clip-path="none"]), [marker-mid]:not([marker-mid="none"])',
      )
    )
      return;
    if (!node.closest("defs,linearGradient,marker")) {
      if (
        !node.matches(
          'g, text, tspan, path.relation, .label-container > path, .divider > path, rect.background, rect[data-zg-role="paper"]',
        ) &&
        node !== svg
      )
        return;
      if (
        node.matches("text,tspan") &&
        (getComputedStyle(node).stroke !== "none" ||
          node.hasAttribute("transform"))
      )
        return;
      if (
        node.matches("path.relation") &&
        getComputedStyle(node).strokeWidth !== "1px"
      )
        return;
      if (
        node.matches("g.node rect.background") &&
        (node as SVGRectElement).getBBox().width > 0
      )
        return;
      if (
        !node.matches("path.relation") &&
        node.matches(
          '[marker-start]:not([marker-start="none"]),[marker-end]:not([marker-end="none"])',
        )
      )
        return;
    }
    if (node.localName === "tspan") continue;
    shape.push(node.localName, style(node));
    if (node.localName !== "text") continue;
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    const chars: unknown[] = [];
    for (let child = walker.nextNode(); child; child = walker.nextNode()) {
      const ancestry = [];
      for (
        let t: Element | null = child.parentElement;
        t && t !== node;
        t = t.parentElement
      )
        ancestry.push(style(t));
      for (const _ of child.textContent ?? "") chars.push(ancestry);
    }
    shape.push(node.textContent, chars);
  }
  return [shape, [...styles.keys()]];
}

// A marker can reach inside the smaller inset even when the shaft is
// unchanged. Accept only the two verified, untransformed stock path shapes.
function knownMarker(marker: SVGMarkerElement, start: boolean) {
  const path = marker.firstElementChild;
  return (
    marker.childElementCount === 1 &&
    path?.localName === "path" &&
    !marker.hasAttribute("viewBox") &&
    !marker.hasAttribute("transform") &&
    !path.hasAttribute("transform") &&
    getComputedStyle(path).strokeWidth === "1px" &&
    marker.getAttribute("markerUnits") === "userSpaceOnUse" &&
    marker.getAttribute("orient") === "auto" &&
    marker.getAttribute("refY") === "7" &&
    marker.getAttribute("refX") === (start ? "18" : "13") &&
    marker.getAttribute("markerWidth") === (start ? "190" : "20") &&
    marker.getAttribute("markerHeight") === (start ? "240" : "28") &&
    path.getAttribute("d") ===
      (start ? "M 18,7 L9,13 L1,7 L9,1 Z" : "M 18,7 L9,13 L14,7 L9,1 Z")
  );
}

/** Read after style freezing in the isolated normalization tree. Keep every
 * terminal, label and shaft stationary relative to its two adjacent sides. */
export function readClassProof(
  svg: SVGSVGElement,
  presentation: Presentation,
): Proof | undefined {
  try {
    const box = (e: SVGGraphicsElement | null) => {
      const b = e && nativeRootBox(e, svg);
      if (!b || ![b.x, b.y, b.width, b.height].every(Number.isFinite))
        throw Error("Unmeasurable class geometry");
      return b;
    };
    const nodes = [...svg.querySelectorAll<SVGGElement>("g.node")]
      .map((node) => ({
        node,
        frame: box(node.querySelector(":scope > .label-container")),
      }))
      .sort((a, b) => a.frame.x - b.frame.x);
    if (nodes.length !== 3) return;
    let splits = 0;
    const paint = frozenPaintKey(svg, presentation);
    if (!paint) return;
    const key: unknown[] = [paint];
    for (const { node, frame } of nodes) {
      if (node.getAttribute("data-zg-class-reflow") !== "true") return;
      const rules = [
        ...node.querySelectorAll<SVGPathElement>(
          ":scope > .label-container > path, :scope > .divider > path",
        ),
      ];
      const dividers = [
        ...node.querySelectorAll<SVGGElement>(":scope > .divider"),
      ];
      if (
        dividers.length !== 2 ||
        rules.length !== 4 ||
        rules.some(
          (r) =>
            r.hasAttribute("transform") ||
            getComputedStyle(r).strokeWidth !== "1px",
        ) ||
        dividers.some((divider) => {
          const b = box(divider);
          return (
            Math.abs(b.x - frame.x) > 0.05 ||
            Math.abs(b.width - frame.width) > 0.05 ||
            b.height > 0.01
          );
        })
      )
        return;
      const levels = [
        frame.y,
        box(dividers[0]).y,
        box(dividers[1]).y,
        frame.y + frame.height,
      ];
      const groups = [".label-group", ".members-group", ".methods-group"];
      for (const [i, group] of groups.entries()) {
        const texts = [
          ...node.querySelectorAll<SVGTextElement>(`${group} text`),
        ];
        for (const t of texts) {
          const b = box(t);
          if (!(b.width > 0 && b.height > 0)) return;
          // Frame/divider ink consumes 0.5px per side, leaving >=2.5px clear.
          if (
            Math.min(
              b.x - frame.x,
              frame.x + frame.width - b.x - b.width,
              b.y - levels[i],
              levels[i + 1] - b.y - b.height,
            ) < 3
          )
            return;
          splits += countClassWordSplits(
            [...t.children].map((span) => span.textContent ?? ""),
          );
        }
        key.push(texts.map((t) => t.textContent));
      }
    }
    const lanes: number[] = [];
    const elements = [
      ...svg.querySelectorAll<SVGGraphicsElement>(
        "path.relation, g.edgeTerminals, g.edgeLabel",
      ),
    ];
    if (
      elements.length !== 8 ||
      svg.querySelectorAll("path.relation").length !== 2
    )
      return;
    const counts = [
      { shaft: 0, label: 0, terminals: 0 },
      { shaft: 0, label: 0, terminals: 0 },
    ];
    for (const e of elements) {
      const b = box(e),
        x = b.x + b.width / 2;
      const i = nodes.findIndex(({ frame: f }, j) => j > 0 && x <= f.x);
      if (i < 1) return;
      const prev = nodes[i - 1].frame,
        next = nodes[i].frame;
      const left = prev.x + prev.width,
        cy = next.y + next.height / 2;
      // Endpoints touch the frame; tolerate float quantization, not
      // a move through the node or a change of level.
      if (
        b.x < left - 0.05 ||
        b.x + b.width > next.x + 0.05 ||
        Math.abs(cy - prev.y - prev.height / 2) > 0.05
      )
        return;
      lanes.push(i, next.x - left, b.x - left, b.y - cy, b.width, b.height);
      if (!e.matches("path")) {
        if (!(b.width > 0 && b.height > 0)) return;
        if (e.matches("g.edgeLabel")) counts[i - 1].label++;
        else counts[i - 1].terminals++;
      } else {
        counts[i - 1].shaft++;
        if (e.hasAttribute("marker-start") === e.hasAttribute("marker-end"))
          return;
        const path = e as SVGPathElement;
        const start = path.getPointAtLength(0),
          end = path.getPointAtLength(path.getTotalLength());
        if (b.height > 0.01 || b.width <= 0) return;
        key.push(e.getAttribute("data-id"), Math.sign(end.x - start.x));
        for (const attr of ["marker-start", "marker-end"]) {
          const ref = e.getAttribute(attr);
          const marker =
            ref &&
            [...svg.querySelectorAll("marker")].find(
              (m) => ref === `url(#${m.id})`,
            );
          if (ref) {
            const atStart = attr === "marker-start";
            if (!marker || !knownMarker(marker, atStart)) return;
            const atLeft = atStart === end.x > start.x;
            // The farthest vertices are 17px and 5px from the reference
            // points. Permit frame contact, not displacement into a cell.
            const room = atLeft ? b.x - left : next.x - b.x - b.width;
            if (room < (atStart ? 17 : 5) - 0.05) return;
          }
          key.push(marker ? marker.outerHTML.replace(marker.id, "id") : null);
        }
      }
    }
    if (counts.some((c) => c.shaft !== 1 || c.label !== 1 || c.terminals !== 2))
      return;
    return { key: JSON.stringify(key), splits, lanes };
  } catch {
    // Optional geometry information must never invalidate the original.
    return;
  }
}

export function betterClassWords(before: Proof, after: Proof | undefined) {
  return (
    after !== undefined &&
    before.splits > 0 &&
    after.splits === 0 &&
    before.key === after.key &&
    before.lanes.length === after.lanes.length &&
    before.lanes.every((v, i) => Math.abs(after.lanes[i] - v) < 0.05)
  );
}
