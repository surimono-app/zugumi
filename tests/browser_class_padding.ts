import { reflowClassChain } from "../src/engines/class-reflow";
import { hasExplicitClassPadding } from "../src/native-class-padding";

Object.assign(globalThis, {
  ClassPaddingProbe: { reflowClassChain, hasExplicitClassPadding },
});
