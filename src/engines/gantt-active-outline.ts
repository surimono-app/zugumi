// The provider derives these colors during initialize. Check the saved site
// profile and the actual input before either can be mistaken for an override.
const priorColors = {
  primaryColor: "#ECECFF",
  primaryBorderColor: "hsl(240, 60%, 86.2745098039%)",
  secondaryColor: "#ffffde",
  tertiaryColor: "hsl(80, 100%, 96.2745098039%)",
  taskBorderColor: "#534fbc",
  activeTaskBkgColor: "#bfc7ff",
  activeTaskBorderColor: "#534fbc",
};
const baseColors = {
  primaryColor: "#ffffff",
  primaryBorderColor: "#303437",
  secondaryColor: "#e2e4e5",
  tertiaryColor: "#ffffff",
};
const white = "rgb(255, 255, 255)";
const activeClass = /^task\s+milestone\s+active\d+$/u;

function hasColors(variables: unknown, expected: Record<string, string>) {
  return (
    !!variables &&
    typeof variables === "object" &&
    Object.entries(expected).every(
      ([name, value]) =>
        Object.hasOwn(variables, name) &&
        Reflect.get(variables, name) === value,
    )
  );
}
type Profile = { theme?: string; themeCSS?: string; themeVariables?: object };

export function canRequestActiveOutline(
  prior: Profile | undefined,
  input: Profile,
) {
  try {
    return (
      prior?.theme === "default" &&
      (prior.themeCSS == null || prior.themeCSS === "") &&
      hasColors(prior.themeVariables, priorColors) &&
      input.theme === "base" &&
      hasColors(input.themeVariables, baseColors) &&
      !!input.themeVariables &&
      !Object.hasOwn(input.themeVariables, "activeTaskBkgColor") &&
      !Object.hasOwn(input.themeVariables, "activeTaskBorderColor")
    );
  } catch {
    return false;
  }
}

export function effectiveActiveOutline(
  read: (() => Profile) | undefined,
  css: string,
) {
  try {
    const cfg = read?.();
    return (
      cfg?.theme === "base" &&
      cfg.themeCSS === css &&
      hasColors(cfg.themeVariables, {
        ...baseColors,
        taskBorderColor: "#303437",
        activeTaskBkgColor: "#ffffff",
        activeTaskBorderColor: "#ffffff",
      })
    );
  } catch {
    return false;
  }
}

function hasOnlyAttributes(element: Element, names: string[]) {
  return element.getAttributeNames().every((name) => names.includes(name));
}

type RuleDeclarations = Pick<
  CSSStyleDeclaration,
  "length" | "getPropertyPriority" | "getPropertyValue"
>;

function exactDeclarations(
  style: RuleDeclarations,
  expected: Record<string, readonly string[]>,
) {
  return (
    style.length === Object.keys(expected).length &&
    Object.entries(expected).every(
      ([key, values]) =>
        !style.getPropertyPriority(key) &&
        values.includes(style.getPropertyValue(key)),
    )
  );
}

export function stockActiveMarkerRule(
  prefix: string,
  selector: string,
  style: RuleDeclarations,
) {
  if (selector === `${prefix} .task`)
    return exactDeclarations(style, { "stroke-width": ["2", "2px"] });
  if (selector === `${prefix} .milestone`)
    return exactDeclarations(style, {
      transform: ["rotate(45deg) scale(0.8)", "rotate(45deg) scale(0.8, 0.8)"],
    });
  const activeSelector = [0, 1, 2, 3]
    .map((i) => `${prefix} .active${i}`)
    .join(",");
  return (
    selector === activeSelector &&
    exactDeclarations(style, {
      fill: ["#ffffff", white],
      stroke: ["#ffffff", white],
    })
  );
}

// Read the unmodified provider stylesheet before sanitization can discard
// declarations. Bind the result to the original IDs before normalizeSvg rekeys them.
export function stockActiveIds(root: Element) {
  try {
    const markers = [...root.querySelectorAll("rect.milestone")].filter((m) =>
      activeClass.test(m.getAttribute("class")?.trim() ?? ""),
    );
    if (
      !markers.length ||
      !root.id ||
      !hasOnlyAttributes(root, [
        "id",
        "xmlns",
        "xmlns:xlink",
        "width",
        "height",
        "viewBox",
        "role",
        "aria-roledescription",
      ])
    )
      return;
    const sheets = root.querySelectorAll("style");
    if (
      sheets.length !== 1 ||
      sheets[0].attributes.length ||
      sheets[0].parentElement !== root
    )
      return;
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(sheets[0].textContent ?? "");
    const prefix = `#${CSS.escape(root.id)}`;
    for (const marker of markers) {
      const group = marker.parentElement;
      if (
        !marker.id ||
        group?.localName !== "g" ||
        group.parentElement !== root ||
        group.attributes.length ||
        !hasOnlyAttributes(marker, [
          "id",
          "class",
          "rx",
          "ry",
          "x",
          "y",
          "width",
          "height",
          "transform-origin",
        ])
      )
        return;
      const seen = new Set<string>();
      for (const rule of sheet.cssRules) {
        if (rule instanceof CSSKeyframesRule) continue;
        if (!(rule instanceof CSSStyleRule) || rule.cssRules?.length) return;
        const selector = rule.selectorText;
        if (group.matches(selector)) return;
        if (root.matches(selector)) {
          if (
            selector !== prefix ||
            seen.has(prefix) ||
            rule.style.length !== 3 ||
            !rule.style.fontFamily ||
            !rule.style.fontSize ||
            rule.style.getPropertyPriority("fill") ||
            !["#202326", "rgb(32, 35, 38)"].includes(rule.style.fill)
          )
            return;
          seen.add(prefix);
        }
        if (!marker.matches(selector)) continue;
        const normalized = selector.replace(/,\s*/gu, ",");
        if (seen.has(normalized)) return;
        if (!stockActiveMarkerRule(prefix, normalized, rule.style)) return;
        seen.add(normalized);
      }
      if (seen.size !== 4) return;
    }
    const ids = new Set(markers.map((m) => m.id));
    return ids.size === markers.length ? ids : undefined;
  } catch {
    return;
  }
}

export interface ActiveOutline {
  markers: SVGRectElement[];
  accent: string;
}

// Confirm the actual paper and section fills after host configuration and
// freezing. Any contradictory marker in the set keeps the positioned export.
export function hasWhiteActivePaper(
  svg: SVGSVGElement,
  markers: SVGRectElement[],
) {
  try {
    const paper = svg.firstElementChild;
    if (
      !paper?.matches('rect[data-zg-role="paper"]') ||
      paper.getAttribute("fill") !== white ||
      getComputedStyle(paper).opacity !== "1" ||
      getComputedStyle(paper).fillOpacity !== "1"
    )
      return false;
    // An extra painted background or an overlapping task can change the
    // surface beneath the white diamond even with an unchanged paper rect.
    if (
      svg.querySelector(
        'rect:not(.section,.task,[data-zg-role="paper"]),path:not(.grid .domain),line:not(.grid .tick line,.today),circle,ellipse,polygon,polyline,use,image,mask,filter',
      )
    )
      return false;
    const tasks = [...svg.querySelectorAll<SVGRectElement>("rect.task")].map(
      (task) => ({
        task,
        bounds: task.getBoundingClientRect(),
      }),
    );
    for (const marker of markers) {
      const bounds = marker.getBoundingClientRect();
      if (
        !(bounds.width > 0 && bounds.height > 0) ||
        tasks.some(
          ({ task, bounds: other }) =>
            task !== marker &&
            bounds.left < other.right &&
            other.left < bounds.right &&
            bounds.top < other.bottom &&
            other.top < bounds.bottom,
        )
      )
        return false;
    }
    for (const section of svg.querySelectorAll(".section")) {
      if (
        section.localName !== "rect" ||
        getComputedStyle(section).fill !== white ||
        getComputedStyle(section).stroke !== "none" ||
        getComputedStyle(section).filter !== "none"
      )
        return false;
    }
    return (
      markers.length > 0 &&
      markers.every((marker) => {
        const cs = getComputedStyle(marker);
        return (
          cs.fill === white &&
          cs.stroke === white &&
          cs.strokeWidth === "2px" &&
          cs.fillOpacity === "1" &&
          cs.strokeOpacity === "1" &&
          cs.opacity === "1" &&
          cs.strokeDasharray === "none" &&
          cs.visibility === "visible" &&
          cs.display === "inline" &&
          cs.filter === "none" &&
          cs.clipPath === "none" &&
          cs.markerStart === "none" &&
          cs.markerMid === "none" &&
          cs.markerEnd === "none"
        );
      })
    );
  } catch {
    return false;
  }
}

export function serializeActiveOutline(
  svg: SVGSVGElement,
  positioned: string,
  markers: SVGRectElement[],
  accent: string,
  serializer: XMLSerializer,
) {
  const changed: SVGRectElement[] = [];
  try {
    if (
      !markers.length ||
      markers.some(
        (m) =>
          !activeClass.test(m.getAttribute("class")?.trim() ?? "") ||
          m.getAttribute("fill") !== white ||
          m.getAttribute("stroke") !== white ||
          m.getAttribute("stroke-width") !== "2px" ||
          m.getAttribute("stroke-dasharray") !== null,
      )
    )
      return positioned;
    for (const marker of markers) {
      changed.push(marker);
      marker.setAttribute("stroke", accent);
      marker.setAttribute("stroke-dasharray", "4 2.5");
      if (
        marker.getAttribute("stroke") !== accent ||
        marker.getAttribute("stroke-dasharray") !== "4 2.5"
      )
        throw Error("Active milestone outline was not applied");
    }
    return serializer.serializeToString(svg);
  } catch {
    for (const marker of changed) {
      restoreMarkerAttribute(marker, "stroke", white);
      restoreMarkerAttribute(marker, "stroke-dasharray", null);
    }
    return positioned;
  }
}

export function restoreMarkerAttribute(
  marker: SVGRectElement,
  key: string,
  value: string | null,
) {
  try {
    if (value === null) marker.removeAttribute(key);
    else marker.setAttribute(key, value);
  } catch {
    // A host setter can refuse rollback on the disposable DOM. Its saved
    // pre-change serialization is still the authoritative fallback.
  }
}
