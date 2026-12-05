/** A path identifies a theme field, an input option or an item in the diagram. */
export interface Diagnostic {
  /** Present when the diagnostic was produced by an individual rendering candidate. */
  engine?: "print" | "mermaid" | "beautiful";
  code: string;
  path: string;
  message: string;
  expected?: unknown;
  actual?: unknown;
  /** Effective physical measurement when an author style is scaled by the host. */
  effectivePt?: number;
  /** Why an exact physical folding request has no accepted candidate. */
  foldCause?:
    | "node-count"
    | "section-count"
    | "frame-candidates"
    | "topology"
    | "no-fit";
  /** A structural upper bound, independent of paper dimensions. */
  maximumLanes?: number;
  location?: string;
}

export type Result<T> =
  | { ok: true; value: T }
  | { ok: false; diagnostics: Diagnostic[] };

export type Mode = "proof" | "view";
export const fontRoles = ["node", "edge", "group"] as const;
export type FontRole = (typeof fontRoles)[number];
export type FontMap<T> = Record<FontRole, T>;

export type EdgeFinish = "native" | "round" | "bevel";

/** Per-render choices for a host's line and box controls. Physical lengths
 * are measured at the planned placement scale, like the theme's sizes. */
export interface AppearanceOptions {
  rulePt?: number;
  paddingPt?: number;
  nodeFill?: string;
  edgeFinish?: EdgeFinish;
}

export interface ResolvedTheme {
  schemaVersion: 1;
  id: string;
  version: string;
  fonts: FontMap<string[]>;
  sizes: {
    nodePt: number;
    edgePt: number;
    groupPt: number;
    rulePt: number;
    paddingPt: number;
    edgePaddingPt: number;
  };
  colors: {
    paper: string;
    /** Inherits paper when omitted, as in schema version 1 themes. */
    nodeFill?: string;
    ink: string;
    rule: string;
    band: string;
    accent: string;
  };
  edgeFinish?: EdgeFinish;
  groupHeader: "band" | "outline" | "tab";
  minimums: { edgePt: number; rulePt: number };
  requiredProperties: string[];
}

/** Values are kept as authored so every engine applies the same declaration. */
export interface SourceStyle {
  target: string;
  targetRole?: "node" | "group";
  property: string;
  value: string;
  location?: string;
}
