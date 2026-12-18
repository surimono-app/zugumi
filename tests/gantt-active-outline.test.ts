import { expect, test } from "bun:test";
import {
  canRequestActiveOutline,
  effectiveActiveOutline,
  serializeActiveOutline,
  stockActiveMarkerRule,
} from "../src/engines/gantt-active-outline";

const prior = {
  theme: "default",
  themeVariables: {
    primaryColor: "#ECECFF",
    primaryBorderColor: "hsl(240, 60%, 86.2745098039%)",
    secondaryColor: "#ffffde",
    tertiaryColor: "hsl(80, 100%, 96.2745098039%)",
    taskBorderColor: "#534fbc",
    activeTaskBkgColor: "#bfc7ff",
    activeTaskBorderColor: "#534fbc",
  },
};
const input = {
  theme: "base",
  themeCSS: "text{font-size:12px}",
  themeVariables: {
    primaryColor: "#ffffff",
    primaryBorderColor: "#303437",
    secondaryColor: "#e2e4e5",
    tertiaryColor: "#ffffff",
  },
};
const effective = {
  ...input,
  themeVariables: {
    ...input.themeVariables,
    taskBorderColor: "#303437",
    activeTaskBkgColor: "#ffffff",
    activeTaskBorderColor: "#ffffff",
  },
};

test("require the factory state, the unmodified input and the resolved stock paint", () => {
  expect(canRequestActiveOutline(prior, input)).toBe(true);
  for (const previous of [
    undefined,
    { ...prior, themeCSS: "rect{opacity:1}" },
    {
      ...prior,
      themeVariables: {
        ...prior.themeVariables,
        activeTaskBorderColor: "#ffffff",
      },
    },
  ])
    expect(canRequestActiveOutline(previous, input)).toBe(false);
  for (const key of ["activeTaskBkgColor", "activeTaskBorderColor"])
    expect(
      canRequestActiveOutline(prior, {
        ...input,
        themeVariables: { ...input.themeVariables, [key]: "#ffffff" },
      }),
    ).toBe(false);
  const read = () => effective;
  expect(effectiveActiveOutline(read, input.themeCSS)).toBe(true);
  for (const getter of [
    undefined,
    () => {
      throw Error("getter");
    },
    () => ({ ...effective, themeCSS: "other" }),
    () => ({
      ...effective,
      themeVariables: {
        ...effective.themeVariables,
        activeTaskBkgColor: "#fefefe",
      },
    }),
  ])
    expect(effectiveActiveOutline(getter, input.themeCSS)).toBe(false);
});

test.each([
  "success",
  "late-color",
  "active-critical",
  "bar",
  "late-width",
  "late-dash",
  "late-write",
  "late-serialize",
  "failed-rollback",
])(
  "commit only the two outline attributes on a positioned export (%s)",
  (condition) => {
    const white = "rgb(255, 255, 255)";
    const attrs: Record<string, string>[] = [0, 1].map((i) => ({
      class: `task milestone  active${i}`,
      transform: "matrix(1 0 0 1 0 0)",
      fill: white,
      stroke: white,
      "stroke-width": "2px",
    }));
    if (condition === "active-critical")
      attrs[1].class = "task milestone  activeCrit1";
    if (condition === "bar") attrs[1].class = "task active1";
    if (condition === "late-width") attrs[1]["stroke-width"] = "1px";
    if (condition === "late-color") attrs[1].stroke = "#346f71";
    if (condition === "late-dash") attrs[1]["stroke-dasharray"] = "3 1";
    const positioned = JSON.stringify(attrs);
    const markers = attrs.map((a, i) => ({
      getAttribute: (key: string) => a[key] ?? null,
      setAttribute(key: string, value: string) {
        if (
          i === 1 &&
          key === "stroke-dasharray" &&
          ["late-write", "failed-rollback"].includes(condition)
        )
          throw Error("write");
        if (
          i === 1 &&
          key === "stroke" &&
          value === white &&
          condition === "failed-rollback"
        )
          throw Error("rollback");
        a[key] = value;
      },
      removeAttribute(key: string) {
        delete a[key];
      },
    })) as unknown as SVGRectElement[];
    const serializer = {
      serializeToString: () => {
        if (condition === "late-serialize") throw Error("serialization");
        return JSON.stringify(attrs);
      },
    };
    const result = serializeActiveOutline(
      {} as SVGSVGElement,
      positioned,
      markers,
      "#404b51",
      serializer,
    );
    if (condition === "success") {
      expect(JSON.parse(result)).toEqual(
        JSON.parse(positioned).map((a: Record<string, string>) => ({
          ...a,
          stroke: "#404b51",
          "stroke-dasharray": "4 2.5",
        })),
      );
    } else {
      expect(result).toBe(positioned);
      if (condition !== "failed-rollback")
        expect(attrs).toEqual(JSON.parse(positioned));
    }
  },
);

test("recognize only the three upstream selectors and their complete declarations", () => {
  const prefix = "#diagram";
  const selector =
    "#diagram .active0,#diagram .active1,#diagram .active2,#diagram .active3";
  function style(values: Record<string, string>, important = false) {
    return {
      length: Object.keys(values).length,
      getPropertyPriority: () => (important ? "important" : ""),
      getPropertyValue: (key: string) => values[key] ?? "",
    };
  }
  const paint = { fill: "#ffffff", stroke: "rgb(255, 255, 255)" };
  expect(stockActiveMarkerRule(prefix, selector, style(paint))).toBe(true);
  expect(
    stockActiveMarkerRule(
      prefix,
      "#diagram .task",
      style({ "stroke-width": "2px" }),
    ),
  ).toBe(true);
  expect(
    stockActiveMarkerRule(
      prefix,
      "#diagram .milestone",
      style({ transform: "rotate(45deg) scale(0.8)" }),
    ),
  ).toBe(true);
  for (const other of [
    "#diagram .active1",
    `${selector},.custom`,
    "#diagram .task.active1",
  ]) {
    expect(stockActiveMarkerRule(prefix, other, style(paint))).toBe(false);
  }
  for (const altered of [
    style(paint, true),
    style({ fill: paint.fill }),
    style({ ...paint, opacity: "1" }),
    style({ ...paint, stroke: "#fffefe" }),
  ]) {
    expect(stockActiveMarkerRule(prefix, selector, altered)).toBe(false);
  }
});
