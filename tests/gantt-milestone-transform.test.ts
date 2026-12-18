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
    { class: "task vert milestone task1" },
    { class: "task milestone done" },
    { class: "task milestone crit-1" },
    { class: "task milestone crit1 done1" },
    { class: "task milestone activeDone1" },
    { class: "task milestone donecrit1" },
    { class: "task milestone activeCrit1.5" },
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

// Both pinned browsers emit one task/status token with a section index.
const statuses = ["crit1", "done1", "active1", "doneCrit1", "activeCrit1"];
test.each([
  "stock",
  "mixed",
  "active-outline",
  "unknown-last",
  "drift",
  "exception",
  "write-error",
  "rollback-error",
  "serialization-error",
  ...statuses,
])(
  "serialize all milestones together or keep the original (%s)",
  (condition) => {
    const attrs: Record<string, string>[] = [
      { ...stock },
      {
        ...stock,
        id: "release",
        x: "531.5",
        y: "218",
        "transform-origin": "542px 228.5px",
        fill: "rgb(255, 255, 255)",
        stroke: "rgb(255, 136, 136)",
        "stroke-width": "2px",
      },
    ];
    if (condition === "unknown-last") {
      attrs[0].class = "task milestone  done1";
      attrs[1].class = "task milestone  custom1";
    }
    if (condition === "mixed") attrs[1].style = "rotate: 45deg;";
    if (statuses.includes(condition))
      attrs[1].class = `task milestone  ${condition} `;
    if (condition === "active-outline") {
      attrs[1].class = "task milestone  active1";
      attrs[1].stroke = attrs[1].fill;
    }
    const serializer = {
      serializeToString: () => {
        if (condition === "serialization-error" && attrs[0].transform)
          throw new Error("Could not serialize transformed SVG");
        return JSON.stringify(attrs);
      },
    };
    const original = serializer.serializeToString();
    const identity = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };
    let writes = 0;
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
        writes++;
        delete data[key];
      },
      setAttribute: (key: string, value: string) => {
        writes++;
        if (
          condition === "rollback-error" &&
          index === 1 &&
          ["transform", "style"].includes(key)
        )
          throw Error("Rejected write");
        if (condition === "write-error" && key === "transform" && index === 1)
          throw new Error("Could not set transform");
        data[key] = value;
      },
    }));
    const svg = {
      querySelectorAll: () => rects,
      getCTM: () => ({
        inverse: () => ({ multiply: (m: typeof identity) => m }),
      }),
    } as unknown as SVGSVGElement;
    const result = serializeGanttMilestones(
      svg,
      serializer,
      condition === "active-outline"
        ? {
            markers: [rects[1] as unknown as SVGRectElement],
            accent: "#404b51",
          }
        : undefined,
    );
    if (condition === "active-outline") {
      const converted = JSON.parse(result);
      expect(converted[0].transform).toMatch(/^matrix\(/u);
      expect(converted[0]["stroke-dasharray"]).toBeUndefined();
      expect(converted[1].stroke).toBe("#404b51");
      expect(converted[1]["stroke-dasharray"]).toBe("4 2.5");
      return;
    }
    if (condition === "stock" || statuses.includes(condition)) {
      expect(result).not.toBe(original);
      const previous = JSON.parse(original) as Record<string, string>[];
      const converted = JSON.parse(result) as Record<string, string>[];
      expect(converted).toHaveLength(previous.length);
      for (const [index, attrs] of converted.entries()) {
        const expected = { ...previous[index] };
        delete expected.style;
        delete expected["transform-origin"];
        expect(attrs.transform).toMatch(/^matrix\(/u);
        expect(attrs).toEqual({ ...expected, transform: attrs.transform });
      }
      expect(serializeGanttMilestones(svg, serializer)).toBe(result);
    } else {
      expect(result).toBe(original);
      if (condition !== "rollback-error")
        expect(attrs).toEqual(JSON.parse(original));
      if (condition === "unknown-last" || condition === "mixed") {
        expect(writes).toBe(0);
        expect(serializer.serializeToString()).toBe(original);
      }
    }
  },
);
