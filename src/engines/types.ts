import type {
  LayoutRegistration,
  PaperLayoutOptions,
  PrintLayout,
} from "../layout";

import type { EdgeFinish } from "../theme/types";

export type Engine = "mermaid" | "beautiful" | "print";
export interface EngineTheme {
  nodeFont: string;
  edgeFont: string;
  headingFont: string;
  nodeSizePx: number;
  edgeSizePx: number;
  headingSizePx: number;
  strokeWidthPx: number;
  paper: string;
  ink: string;
  stroke: string;
  nodeFill: string;
  edgeFinish?: EdgeFinish;
  headerFill: string;
  accent: string;
}
export interface MermaidInstance {
  initialize(config: object): void;
  parse(source: string): Promise<unknown>;
  render(
    id: string,
    source: string,
    element?: Element,
  ): Promise<{ svg: string }>;
  registerLayoutLoaders?: (loaders: LayoutRegistration[]) => void;
  mermaidAPI?: {
    getSiteConfig?: () => object;
    getDiagramFromText?: (source: string) => Promise<unknown>;
  };
}
export interface EngineRequest {
  engine: Engine;
  source: string;
  mermaid?: MermaidInstance;
  mode: "proof" | "view";
  theme: EngineTheme;
  signal?: AbortSignal;
  paperLayout?: PaperLayoutOptions;
}
export interface EngineDiagnostic {
  code: string;
  path: string;
  message: string;
}
export class EngineError extends Error {
  readonly code: string;
  readonly path: string;
  constructor(code: string, path: string, message: string) {
    super(message);
    this.code = code;
    this.path = path;
  }
  get diagnostic(): EngineDiagnostic {
    return { code: this.code, path: this.path, message: this.message };
  }
}
export type EngineResult =
  | {
      ok: true;
      svg: string;
      engine: Engine;
      viewBox: [number, number, number, number];
      diagnostics: EngineDiagnostic[];
      layout?: PrintLayout;
    }
  | { ok: false; source: string; diagnostics: EngineDiagnostic[] };
export function aborted() {
  return new EngineError("aborted", "signal", "描画を中断しました。");
}
