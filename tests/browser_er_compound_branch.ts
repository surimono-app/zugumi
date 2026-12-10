import { reflowErBranch } from "../src/engines/er-branch-reflow";
import { reflowErPlainBranch } from "../src/engines/er-plain-branch-reflow";
import type { PaperInput } from "../src/paper";

Object.assign(globalThis, {
  ZugumiErCompoundBranchProbe: (
    svg: SVGSVGElement,
    paper: PaperInput,
    source: string,
  ) => reflowErPlainBranch(svg, paper, source, "compound-key"),
  ZugumiErCompoundBranchFlowProbe: reflowErBranch,
});
