import { reflowErFourTable } from "../src/engines/er-four-table-reflow";
import { reflowErPlainBranch } from "../src/engines/er-plain-branch-reflow";

// Exercise the production observers on the supplied live SVG. Keeping this
// entry separate from the SDK makes the fault cases independent of selection.
Object.assign(globalThis, {
  ZugumiErWidthBudgetProbe: {
    branch: reflowErPlainBranch,
    continuation: reflowErFourTable,
  },
});
