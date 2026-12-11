import { reflowErStaggeredContinuation } from "../src/engines/er-staggered-continuation-reflow";

Object.assign(globalThis, {
  ZugumiErStaggeredContinuationProbe: reflowErStaggeredContinuation,
});
