import { padErTableCells } from "../src/engines/er-cell-padding";

(
  globalThis as unknown as { ZugumiErCellPaddingProbe: typeof padErTableCells }
).ZugumiErCellPaddingProbe = padErTableCells;
