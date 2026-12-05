import { inspectNativeLabelReadability } from "../src/native-label-readability";
import { reflowSequenceFragmentCaptions } from "../src/native-sequence-caption";

Reflect.set(globalThis, "ZugumiSequenceCaptionProbe", {
  reflow: reflowSequenceFragmentCaptions,
  readability: inspectNativeLabelReadability,
});
