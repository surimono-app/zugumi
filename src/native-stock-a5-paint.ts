import { type PaperInput, paperPreset } from "./paper";
import { defaults } from "./theme/presets";
import { fontRoles, type ResolvedTheme } from "./theme/types";

const a5 = paperPreset("A5");

export interface StockA5PaintContext {
  type: string;
  source: string;
  engine: string;
  automatic: boolean;
  explicitAppearance: boolean;
  paper: PaperInput;
  theme: ResolvedTheme;
}

function sameProperties(actual: object, expected: object) {
  return (
    Object.keys(actual).length === Object.keys(expected).length &&
    Object.entries(expected).every(
      ([key, value]) => Reflect.get(actual, key) === value,
    )
  );
}

function stockTheme(theme: ResolvedTheme) {
  return (
    theme.schemaVersion === defaults.schemaVersion &&
    theme.id === defaults.id &&
    theme.version === defaults.version &&
    theme.edgeFinish === defaults.edgeFinish &&
    theme.groupHeader === defaults.groupHeader &&
    theme.requiredProperties.length === 0 &&
    sameProperties(theme.sizes, defaults.sizes) &&
    sameProperties(theme.colors, defaults.colors) &&
    sameProperties(theme.minimums, defaults.minimums) &&
    fontRoles.every((role) => {
      const faces = theme.fonts[role];
      return (
        faces.length === defaults.fonts[role].length &&
        faces.every((face, i) => face === defaults.fonts[role][i])
      );
    })
  );
}

export function canPaintStockA5(options: StockA5PaintContext, family: RegExp) {
  const header = options.source
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .find((line) => line && !line.startsWith("%%"));
  return (
    options.engine === "print" &&
    options.automatic &&
    !options.explicitAppearance &&
    sameProperties(options.paper, a5) &&
    stockTheme(options.theme) &&
    family.test(header ?? "") &&
    !/^\s*---\s*$|%%\{|<\/?[a-z]|^\s*(?:classDef|class|cssClass|style|linkStyle)\s/imu.test(
      options.source,
    )
  );
}
