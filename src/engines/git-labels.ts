import type { EngineTheme } from "./types";

const NS = "http://www.w3.org/2000/svg";
interface Tag {
  elements: SVGGraphicsElement[];
  box: DOMRect;
}
interface CommitTags {
  x: number;
  y: number;
  top: number;
  tags: Tag[];
  left: number;
  right: number;
  bottom: number;
  shift: number;
}

/** Keep the Git history at Mermaid's coordinates. Top-row release tags that
 * overlap get individual callouts, with a visible line back to their commit.
 * Rotated tags and tags between branches use their original native geometry. */
export function fitGitLabels(svg: SVGSVGElement, theme: EngineTheme) {
  const labels = [...svg.querySelectorAll<SVGTextElement>("text.tag-label")];
  if (labels.length < 2 || labels.length > 200) return;
  const commits = new Map<string, { x: number; y: number; top: number }>();
  for (const bullet of svg.querySelectorAll<SVGGraphicsElement>(
    ".commit-bullets circle.commit,.commit-bullets rect.commit",
  )) {
    if (bullet.closest("[transform]")) continue;
    const b = bullet.getBBox();
    const x = b.x + b.width / 2,
      y = b.y + b.height / 2;
    const key = `${x}/${y}`;
    const previous = commits.get(key);
    if (!previous || b.y < previous.top) commits.set(key, { x, y, top: b.y });
  }
  if (!commits.size) return;
  const topRow = Math.min(...[...commits.values()].map((c) => c.y));
  const backgrounds = new Map(
    [...svg.querySelectorAll<SVGPolygonElement>("polygon.tag-label-bkg")].map(
      (shape) => [shape, shape.getBBox()],
    ),
  );
  const groups = new Map<string, CommitTags>();
  for (const label of labels) {
    const hole = label.previousElementSibling;
    if (
      !hole?.matches("circle.tag-hole") ||
      label.closest("[transform]") ||
      hole.closest("[transform]")
    )
      continue;
    const text = label.getBBox();
    const center = text.x + text.width / 2;
    const commit = [...commits.values()].find(
      (c) => Math.abs(c.x - center) < 0.75 && c.y === topRow,
    );
    if (!commit || text.y + text.height >= commit.y) continue;
    const point = (hole as SVGCircleElement).cx.baseVal.value;
    let shape: SVGPolygonElement | undefined,
      nearest = Infinity;
    for (const [candidate, b] of backgrounds) {
      if (candidate.parentElement !== label.parentElement) continue;
      const offset = Math.abs(point - b.x);
      if (
        b.x <= text.x + 0.5 &&
        b.x + b.width >= text.x + text.width - 0.5 &&
        b.y <= text.y + 0.5 &&
        b.y + b.height >= text.y + text.height - 0.5 &&
        offset < nearest
      ) {
        shape = candidate;
        nearest = offset;
      }
    }
    if (!shape) continue;
    backgrounds.delete(shape);
    const box = shape.getBBox();
    const key = `${commit.x}/${commit.y}`;
    let group = groups.get(key);
    if (!group) {
      group = {
        ...commit,
        tags: [],
        left: box.x,
        right: box.x + box.width,
        bottom: box.y + box.height,
        shift: 0,
      };
      groups.set(key, group);
    }
    group.tags.push({
      elements: [shape, hole as SVGGraphicsElement, label],
      box,
    });
    group.left = Math.min(group.left, box.x);
    group.right = Math.max(group.right, box.x + box.width);
    group.bottom = Math.max(group.bottom, box.y + box.height);
  }
  const ordered = [...groups.values()].sort((a, b) => a.x - b.x);
  if (ordered.length < 2) return;
  let right = -Infinity;
  const gap = Math.max(5, theme.nodeSizePx * 0.45);
  for (const group of ordered) {
    group.shift = Math.max(0, right + gap - group.left);
    right = group.right + group.shift;
  }
  if (!ordered.some((group) => group.shift > 0.5)) return;
  const raise = Math.max(...ordered.map((g) => g.bottom - g.top)) + 8;
  const view = svg.viewBox.baseVal;
  let top = view.y,
    left = view.x,
    far = view.x + view.width;
  for (const group of ordered) {
    const labelGroup = svg.ownerDocument.createElementNS(NS, "g");
    labelGroup.setAttribute("transform", `translate(${group.shift},${-raise})`);
    labelGroup.setAttribute("data-zg-git-commit", `${group.x},${group.y}`);
    for (const tag of group.tags) {
      for (const element of tag.elements) labelGroup.append(element);
      top = Math.min(top, tag.box.y - raise - 2);
      left = Math.min(left, tag.box.x + group.shift - 2);
      far = Math.max(far, tag.box.x + tag.box.width + group.shift + 2);
    }
    const line = svg.ownerDocument.createElementNS(NS, "path");
    line.setAttribute(
      "d",
      `M ${group.x} ${group.top} L ${group.x + group.shift} ${group.bottom - raise}`,
    );
    line.setAttribute("data-zg-git-leader", "true");
    line.setAttribute("data-zg-git-commit", `${group.x},${group.y}`);
    line.setAttribute("data-zg-rule", "line");
    line.style.setProperty("stroke", theme.stroke, "important");
    line.style.setProperty(
      "stroke-width",
      `${theme.strokeWidthPx}px`,
      "important",
    );
    line.style.setProperty("fill", "none", "important");
    svg.append(line, labelGroup);
  }
  svg.setAttribute(
    "viewBox",
    [left, top, far - left, view.y + view.height - top].join(" "),
  );
}
