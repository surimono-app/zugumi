import { expect, test } from "bun:test";
import {
  portableMilestone,
  serializeGanttMilestones,
} from "../src/engines/gantt-milestone";

// Frozen rect from the A4 release-window export in Chromium and WebKit.
const stock = {
  class: "task milestone  task1",
  style: "transform: matrix(0.565685, 0.565685, -0.565685, 0.565685, 0, 0);",
  "transform-origin": "615px 144.5px",
  x: "604.5",
  y: "134",
  width: "21",
  height: "21",
  rx: "3",
  ry: "3",
};

function marker(attributes: Record<string, string>) {
  return { getAttribute: (key: string) => attributes[key] ?? null };
}

test("keep all four corners of the frozen milestone around its date and row", () => {
  for (const [cx, cy] of [
    [615, 144.5],
    [400, 144.5],
    [615, 200.5],
    [400, 200.5],
  ]) {
    const rect = marker({
      ...stock,
      x: String(cx - 10.5),
      y: String(cy - 10.5),
      "transform-origin": `${cx}px ${cy}px`,
    });
    const plan = portableMilestone(rect);
    if (!plan) throw new Error("Expected portable date marker");
    const [a, b, c, d, e, f] = plan.transform
      .slice(7, -1)
      .split(" ")
      .map(Number);
    for (const [dx, dy] of [
      [0, 0],
      [-10.5, -10.5],
      [-10.5, 10.5],
      [10.5, -10.5],
      [10.5, 10.5],
    ]) {
      expect(a * (cx + dx) + c * (cy + dy) + e).toBeCloseTo(
        cx + 0.565685 * (dx - dy),
        9,
      );
      expect(b * (cx + dx) + d * (cy + dy) + f).toBeCloseTo(
        cy + 0.565685 * (dx + dy),
        9,
      );
    }
  }
});

test("leave unknown geometry, author classes, CSS and previously converted markers alone", () => {
  for (const override of [
    { "transform-origin": "615px 144px" },
    { "transform-origin": "50% 50%" },
    { x: "604.5px" },
    { height: "22" },
    { width: "" },
    { rx: "0" },
    { class: "task milestone task1 custom" },
    { transform: "rotate(45)" },
    { "transform-box": "fill-box" },
    { style: `${stock.style} transform-box: fill-box;` },
    { style: stock.style.replace("-0.565685", "0.565685") },
    { style: stock.style.replace("0, 0)", "0, 1)") },
  ] as Record<string, string>[]) {
    expect(
      portableMilestone(marker({ ...stock, ...override })),
    ).toBeUndefined();
  }
});

test("serialize all milestones together or return the original bytes", () => {
  // Mermaid's Gantt renderer emits the status followed by the section index.
  const statuses = ["crit1", "done1", "active1", "doneCrit1", "activeCrit1"];
  for (const condition of [
    "stock",
    "mixed",
    "drift",
    "exception",
    ...statuses,
  ]) {
    const attrs: Record<string, string>[] = [{ ...stock }, { ...stock }];
    if (condition === "mixed") attrs[1].style = "rotate: 45deg;";
    if (statuses.includes(condition))
      attrs[1].class = `task milestone  ${condition} `;
    const serializer = { serializeToString: () => JSON.stringify(attrs) };
    const original = serializer.serializeToString();
    const identity = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };
    const rects = attrs.map((data, index) => ({
      ...marker(data),
      localName: "rect",
      get ownerSVGElement() {
        return svg;
      },
      getCTM() {
        if (index === 1 && data.transform) {
          if (condition === "exception") throw new Error("No CTM");
          if (condition === "drift") return { ...identity, e: 0.001 };
        }
        return identity;
      },
      removeAttribute: (key: string) => {
        delete data[key];
      },
      setAttribute: (key: string, value: string) => {
        data[key] = value;
      },
    }));
    const svg = {
      querySelectorAll: () => rects,
      getCTM: () => ({
        inverse: () => ({ multiply: (m: typeof identity) => m }),
      }),
    } as unknown as SVGSVGElement;
    const result = serializeGanttMilestones(svg, serializer);
    if (condition === "stock") {
      expect(result).not.toBe(original);
      for (const attrs of JSON.parse(result)) {
        expect(attrs.transform).toMatch(/^matrix\(/u);
        expect(attrs.style).toBeUndefined();
        expect(attrs["transform-origin"]).toBeUndefined();
      }
      expect(serializeGanttMilestones(svg, serializer)).toBe(result);
    } else {
      expect(result).toBe(original);
      if (statuses.includes(condition)) {
        expect(serializer.serializeToString()).toBe(original);
      }
    }
  }
});
