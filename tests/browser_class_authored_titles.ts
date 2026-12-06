import { reflowClassChain } from "../src/engines/class-reflow";

Object.assign(window, {
  ClassAuthoredTitleProbe: { reflowClassChain },
});
