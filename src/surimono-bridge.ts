import type { DiagramRequest, DiagramResult } from "./contract";
import type { Diagnostic } from "./theme";

export interface SurimonoBlockOptions {
  /** Actual printed body dimensions from the host, at 1.25 CSS px per pt. */
  widthPx: number;
  heightPx: number;
  plannedScale?: number;
  /** Print controls including paperFold apply to the measured content area,
   * before the host paginates. Omitted options inherit manuscript print hints. */
  request?: Omit<DiagramRequest, "source" | "paper">;
}

export interface MountedSurimonoDiagram {
  ok: true;
  svg: SVGSVGElement;
  result: Extract<DiagramResult, { ok: true }>;
}

export interface SurimonoPlacement {
  ok: boolean;
  source: string;
  /** Present once, only after the bridge reconciles and retires its own stale attempt. */
  stalePlacementReconciled?: true;
  strips: number;
  /** Smallest observed artwork scale relative to planned placement. */
  additionalScale: number | null;
  widthsPx: number[];
  heightsPx: number[];
  diagnostics: Diagnostic[];
}

/** Available after loading surimono-bridge.js into the host's retained world. */
declare global {
  var ZugumiSurimono: {
    renderBlock(
      pre: Element,
      options: SurimonoBlockOptions,
    ): Promise<MountedSurimonoDiagram | Extract<DiagramResult, { ok: false }>>;
    finishPlacement(attempt: MountedSurimonoDiagram): SurimonoPlacement;
  };
}
