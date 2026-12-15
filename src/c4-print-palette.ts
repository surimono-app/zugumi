import { c4Calls } from "./c4-source";
import { defaults } from "./theme/presets";
import { luminance } from "./theme/readability";
import { fontRoles, type ResolvedTheme } from "./theme/types";

const SVG_NS = "http://www.w3.org/2000/svg";
const stockBlue = "rgb(67, 141, 213)";
const stockOutline = "rgb(60, 127, 192)";
const paperBlue = "rgb(194, 222, 247)";
const readableInk = luminance(paperBlue) ?? 0;

interface C4PrintPaletteOptions {
  type: string;
  source: string;
  theme: ResolvedTheme;
  engine: string;
  mode: string;
  automatic: boolean;
  explicitAppearance: boolean;
}

function sameProperties(actual: object, expected: object) {
  return (
    Object.keys(actual).length === Object.keys(expected).length &&
    Object.entries(expected).every(
      ([key, value]) => Reflect.get(actual, key) === value,
    )
  );
}

function standardSumikei(theme: ResolvedTheme) {
  return (
    theme.schemaVersion === defaults.schemaVersion &&
    theme.id === defaults.id &&
    theme.version === defaults.version &&
    theme.edgeFinish === defaults.edgeFinish &&
    theme.groupHeader === defaults.groupHeader &&
    theme.requiredProperties.length === 0 &&
    sameProperties(theme.colors, defaults.colors) &&
    sameProperties(theme.sizes, defaults.sizes) &&
    sameProperties(theme.minimums, defaults.minimums) &&
    fontRoles.every(
      (role) =>
        theme.fonts[role].length === defaults.fonts[role].length &&
        theme.fonts[role].every((face, i) => face === defaults.fonts[role][i]),
    )
  );
}

/** The same RGB value does not identify paint ownership. Decline the entire
 * diagram if a public C4 styling or tag directive may supply any paint. */
export function hasAuthoredC4Paint(source: string) {
  return c4Calls(source).some(
    (call) =>
      /style|tag/iu.test(call.name) ||
      call.args.some((argument) =>
        /^\$(?:tags|bgColor|backgroundColor|borderColor|lineColor|textColor|fontColor)\s*=/iu.test(
          argument.replace(/^(?:\s*%%[^\r\n]*[\r\n]+)*/u, "").trim(),
        ),
      ) ||
      // The fifth positional argument starts the optional sprite/tag area.
      // Tag ownership cannot be proven without parsing that public variant.
      (/^Container(?:Db|Queue|_Ext|Db_Ext|Queue_Ext)?$/iu.test(call.name) &&
        call.args.length > 4),
  );
}

export function canUseC4PrintPalette(options: C4PrintPaletteOptions) {
  return (
    (options.type === "C4Container" || options.type === "C4Deployment") &&
    options.engine === "print" &&
    options.mode === "proof" &&
    options.automatic &&
    !options.explicitAppearance &&
    standardSumikei(options.theme) &&
    !hasAuthoredC4Paint(options.source)
  );
}

function opaquePaint(element: Element) {
  return ![...element.attributes].some(({ name, value }) => {
    if (["opacity", "fill-opacity"].includes(name)) return Number(value) !== 1;
    if (["filter", "mask", "clip-path"].includes(name)) return value !== "none";
    if (name === "visibility") return value !== "visible";
    if (name === "display") return value === "none";
    return (
      name === "style" &&
      /(?:^|;)\s*(?:fill|opacity|fill-opacity|filter|mask|clip-path|visibility|display)\s*:/iu.test(
        value,
      )
    );
  });
}

function supportedInk(shape: Element, container: Element) {
  if (!opaquePaint(shape)) return false;
  for (
    let current: Element | null = container;
    current;
    current = current.parentElement
  )
    if (!opaquePaint(current)) return false;
  const runs = [...container.querySelectorAll("text,tspan")].filter((node) =>
    node.textContent?.trim(),
  );
  return (
    runs.length > 0 &&
    runs.every((node) => {
      let value: string | null = null;
      for (
        let current: Element | null = node;
        current;
        current = current.parentElement
      ) {
        if (!opaquePaint(current)) return false;
        value ??= current.getAttribute("fill");
        if (current === container) break;
      }
      const ink = luminance(value ?? "");
      return (
        ink !== undefined &&
        ink < readableInk &&
        (readableInk + 0.05) / (ink + 0.05) >= 7
      );
    })
  );
}

/** Paint only the selected, already normalized native SVG. No candidate
 * ranking, layout measurements, source text, or geometry are changed. */
export function applyC4PrintPalette(
  svg: string,
  options: C4PrintPaletteOptions,
): string {
  if (!canUseC4PrintPalette(options)) return svg;
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  const root = doc.documentElement;
  if (
    root.namespaceURI !== SVG_NS ||
    root.localName !== "svg" ||
    root.getAttribute("aria-roledescription") !== "c4" ||
    root.querySelector("parsererror,style")
  )
    return svg;

  const changes: Element[] = [];
  for (const node of root.querySelectorAll(".c4-shape")) {
    if (node.closest("defs,marker,symbol,clipPath,mask,svg svg")) continue;
    const rect = node.classList.contains("c4-container");
    const db = node.classList.contains("c4-container_db");
    if (rect === db) continue;
    const bodies = [...node.children].filter(
      (child) =>
        child.namespaceURI === SVG_NS &&
        child.localName === (rect ? "rect" : "path") &&
        child.classList.contains("basic") &&
        child.classList.contains("label-container") &&
        (!db || child.classList.contains("outer-path")),
    );
    if (bodies.length !== 1) continue;
    const body = bodies[0];
    if (
      body.getAttribute("fill") === stockBlue &&
      body.getAttribute("stroke") === stockOutline &&
      supportedInk(body, node)
    )
      changes.push(body);
  }
  if (!changes.length) return svg;
  for (const body of changes) body.setAttribute("fill", paperBlue);
  return new XMLSerializer().serializeToString(root);
}
