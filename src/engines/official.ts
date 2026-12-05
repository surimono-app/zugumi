import {
  paperLayoutName,
  registerPaperLayout,
  withPaperLayout,
} from "../layout";
import { diagramId } from "./svg";
import {
  aborted,
  EngineError,
  type EngineRequest,
  type MermaidInstance,
} from "./types";

// initialize()/render() share mutable state in a Mermaid instance. Keep aborted
// work inside its own transaction until Mermaid itself settles and cleanup runs.
const tails = new WeakMap<MermaidInstance, Promise<void>>();

function configuration(
  req: EngineRequest,
  custom: boolean,
): Record<string, unknown> {
  const t = req.theme;
  return {
    startOnLoad: false,
    securityLevel: "strict",
    htmlLabels: false,
    suppressErrorRendering: true,
    look: "classic",
    theme: "base",
    layout: custom ? paperLayoutName : "elk",
    fontFamily: JSON.stringify(t.nodeFont),
    themeVariables: {
      fontFamily: JSON.stringify(t.nodeFont),
      fontSize: `${t.nodeSizePx}px`,
      background: t.paper,
      primaryColor: t.nodeFill,
      primaryTextColor: t.ink,
      primaryBorderColor: t.stroke,
      lineColor: t.stroke,
      edgeLabelBackground: t.paper,
      clusterBkg: t.paper,
      clusterBorder: t.stroke,
    },
    themeCSS: `.edgeLabel text,.edgeLabel tspan{font-family:${JSON.stringify(t.edgeFont)};font-size:${t.edgeSizePx}px}.cluster-label text,.cluster-label tspan{font-family:${JSON.stringify(t.headingFont)};font-size:${t.headingSizePx}px}`,
    flowchart: {
      htmlLabels: false,
      useMaxWidth: false,
      diagramPadding: custom ? 0 : 8,
    },
  };
}

function check(req: EngineRequest) {
  if (req.signal?.aborted) throw aborted();
}

/** A parser that stops at its limit cannot count the rest of the document.
 * Report the stated limit, never the number of edges in the whole source. */
export function officialParseError(error: unknown): EngineError {
  const message =
    typeof error === "object" &&
    error !== null &&
    "message" in error &&
    typeof error.message === "string"
      ? error.message
      : String(error);
  const firstLine = message.split(/\r?\n/u, 1)[0].trim();
  if (/^Edge limit exceeded\.(?:\s|$)/u.test(firstLine)) {
    const match =
      /^Edge limit exceeded\.\s+\d+ edges found, but the limit is (\d+)\.$/u.exec(
        firstLine,
      );
    const limit =
      match && Number.isSafeInteger(Number(match[1]))
        ? `（${Number(match[1])}本）`
        : "";
    return new EngineError(
      "source-edge-limit",
      "source.edges",
      `このMermaidが一つの図で解析できる辺数の上限${limit}を超えました。原稿を複数の図に分けてください。`,
    );
  }
  return new EngineError("syntax-error", "source", message);
}

async function officialTransaction(
  req: EngineRequest,
  api: MermaidInstance,
  custom: boolean,
) {
  check(req);
  const old = api.mermaidAPI?.getSiteConfig?.();
  const holder = document.createElement("div");
  holder.style.cssText =
    "position:fixed;left:-100000px;top:0;pointer-events:none;visibility:visible";
  document.body.append(holder);
  const id = diagramId();
  try {
    if (custom && (!api.registerLayoutLoaders || !req.paperLayout))
      throw new EngineError(
        "engine-unavailable",
        "engine.print",
        "印刷向け配置には公式Mermaidのレイアウト登録APIと本文領域が必要です。",
      );
    api.initialize(configuration(req, custom));
    try {
      const parsed = await api.parse(req.source);
      if (parsed === false) throw new Error("構文が無効です。");
    } catch (error) {
      check(req);
      throw officialParseError(error);
    }
    check(req);
    if (custom && api.registerLayoutLoaders && req.paperLayout) {
      registerPaperLayout(api as Parameters<typeof registerPaperLayout>[0]);
      const { result, layout } = await withPaperLayout(
        id,
        req.paperLayout,
        () => api.render(id, req.source, holder),
      );
      check(req);
      return { svg: result.svg, layout };
    }
    const result = await api.render(id, req.source, holder);
    check(req);
    return { svg: result.svg };
  } finally {
    holder.remove();
    if (old) api.initialize(old);
  }
}

export async function renderOfficial(req: EngineRequest, custom: boolean) {
  const api = req.mermaid;
  if (
    !api ||
    typeof api.render !== "function" ||
    typeof api.parse !== "function" ||
    typeof api.initialize !== "function"
  )
    throw new EngineError(
      "engine-unavailable",
      "mermaid",
      "互換版の公式Mermaidインスタンスを渡してください。",
    );
  return withMermaidInstance(api, () => officialTransaction(req, api, custom));
}

export function withMermaidInstance<T>(
  api: MermaidInstance,
  task: () => Promise<T>,
) {
  const previous = tails.get(api) ?? Promise.resolve();
  const run = previous.then(task);
  const settled = run.then(
    () => {},
    () => {},
  );
  tails.set(api, settled);
  void settled.then(() => {
    if (tails.get(api) === settled) tails.delete(api);
  });
  return run;
}
