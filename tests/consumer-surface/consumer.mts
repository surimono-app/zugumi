import type {
  AppearanceOptions,
  AppliedAppearance,
  Diagnostic,
  DiagramRequest,
  DiagramResult,
  EdgeFinish,
  Engine,
  ErWidthBudget,
  ErWidthBudgetCorridor,
  ErWidthBudgetTable,
  GlyphCoverage,
  ManuscriptInput,
  ManuscriptOptions,
  ManuscriptRule,
  MermaidInstance,
  NativeCandidateTrial,
  NativeDirection,
  NativeLabelReadabilityAudit,
  NativeLabelReadabilityDetail,
  NativeLabelReadabilityRole,
  NativeLayout,
  NativeOrientation,
  NativeOrientationStatus,
  NativeTrialStrategy,
  PaperFold,
  PaperFoldStyle,
  PaperFoldWhen,
  PaperInput,
  Placement,
  ResolvedTheme,
  StandardDiagramRequest,
  StandardDiagramResult,
  StandardDiagramType,
} from "zugumi";
import * as sdk from "zugumi";
import "zugumi/browser";
import "zugumi/surimono-bridge";
import "zugumi/beautiful";

// Keep all predecessor type imports in this compile-only consumer.
export type ImportedSDKType =
  | AppliedAppearance
  | AppearanceOptions
  | Diagnostic
  | DiagramRequest
  | DiagramResult
  | EdgeFinish
  | Engine
  | ErWidthBudget
  | ErWidthBudgetCorridor
  | ErWidthBudgetTable
  | GlyphCoverage
  | ManuscriptInput
  | ManuscriptOptions
  | ManuscriptRule
  | MermaidInstance
  | NativeCandidateTrial
  | NativeDirection
  | NativeLabelReadabilityAudit
  | NativeLabelReadabilityDetail
  | NativeLabelReadabilityRole
  | NativeLayout
  | NativeOrientation
  | NativeOrientationStatus
  | NativeTrialStrategy
  | PaperFold
  | PaperFoldStyle
  | PaperFoldWhen
  | PaperInput
  | Placement
  | ResolvedTheme
  | StandardDiagramRequest
  | StandardDiagramResult
  | StandardDiagramType;

const bridge = ZugumiSurimono.renderBlock;
const version: string = Zugumi.version;
const fallbackOrder: readonly Engine[] = ["mermaid"];
const fontInventory: readonly string[] = ["Document Font"];
console.log(bridge, version);
const request: DiagramRequest = {
  source: "flowchart TD\nA --> B",
  engine: "print",
  paper: sdk.paperPreset("A5"),
  fallbacks: fallbackOrder,
  availableFonts: fontInventory,
  signal: new AbortController().signal,
};
const result: DiagramResult = await sdk.renderDiagram(request);
if (result.ok) {
  const svg: string = result.svg;
  const budget: ErWidthBudget | undefined =
    result.nativeLayout?.trials[0]?.erWidthBudget;
  console.log(svg, budget?.shortfallPt);
} else {
  // @ts-expect-error A failure retains the manuscript without an SVG.
  console.log(result.svg);
}
const registrationPromise = sdk.registerDiagramFont({
  family: "Document Font",
  data: new ArrayBuffer(1),
});
const asynchronous: Promise<{ family: string }> = registrationPromise;
void asynchronous;
const registration = await registrationPromise;
registration.dispose();
