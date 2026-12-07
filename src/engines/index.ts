import { renderMermaidSVG } from "beautiful-mermaid";
import { abortable } from "../cancel";
import type { PrintLayout } from "../layout";
import { renderOfficial } from "./official";
import {
  referenceLimitations,
  styleReference,
  verifyBeautifulSvg,
  verifyStyleTargets,
} from "./presentation";
import { inspectBeautiful, validateSource } from "./source";
import { normalizeSvg } from "./svg";
import {
  aborted,
  type Engine,
  type EngineDiagnostic,
  EngineError,
  type EngineRequest,
  type EngineResult,
} from "./types";

export { extractSourceStyles, validateSource } from "./source";
export { normalizeSvg } from "./svg";
export type {
  Engine,
  EngineDiagnostic,
  EngineRequest,
  EngineResult,
  EngineTheme,
  MermaidInstance,
} from "./types";

function diagnostic(error: unknown): EngineDiagnostic {
  if (error instanceof EngineError) return error.diagnostic;
  if (
    error instanceof Error &&
    "code" in error &&
    typeof error.code === "string" &&
    "path" in error &&
    typeof error.path === "string"
  )
    return { code: error.code, path: error.path, message: error.message };
  return {
    code: "engine-error",
    path: "engine",
    message: error instanceof Error ? error.message : String(error),
  };
}
async function single(req: EngineRequest, engine: Engine) {
  const { source, theme } = req;
  const { styles, statements } = validateSource(source);
  const diagnostics: EngineDiagnostic[] = [];
  let graph: ReturnType<typeof inspectBeautiful> | undefined;
  let layout: PrintLayout | undefined;
  let raw: string;
  if (engine === "beautiful") {
    graph = inspectBeautiful(source, statements);
    raw = renderMermaidSVG(source, {
      bg: theme.paper,
      fg: theme.ink,
      line: theme.stroke,
      accent: theme.accent,
      muted: theme.ink,
      surface: theme.nodeFill,
      border: theme.stroke,
      font: theme.nodeFont,
      interactive: false,
    });
  } else {
    const official = await renderOfficial(req, engine === "print");
    raw = official.svg;
    layout = "layout" in official ? official.layout : undefined;
  }
  if (req.signal?.aborted) throw aborted();
  const normalized = normalizeSvg(raw, {
    background: theme.paper,
    configure(svg) {
      if (graph) verifyBeautifulSvg(svg, graph);
      if (engine !== "print") {
        styleReference(svg, engine, theme, styles);
        diagnostics.push(...referenceLimitations(engine, svg));
      }
      verifyStyleTargets(svg, styles);
    },
  });
  return { ...normalized, diagnostics, layout, engine };
}

export async function renderEngine(req: EngineRequest): Promise<EngineResult> {
  try {
    if (req.signal?.aborted) throw aborted();
    const result = await abortable(() => single(req, req.engine), req.signal);
    return { ok: true, ...result };
  } catch (error) {
    return { ok: false, source: req.source, diagnostics: [diagnostic(error)] };
  }
}
