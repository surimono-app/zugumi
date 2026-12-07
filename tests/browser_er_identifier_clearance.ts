import { padErTableRows } from "../src/engines/er-cell-padding";

(
  globalThis as unknown as { ZugumiErCellPaddingProbe: typeof padErTableRows }
).ZugumiErCellPaddingProbe = padErTableRows;
