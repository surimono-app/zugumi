import { inspectNativeLabelReadability } from "../src/native-label-readability";
import { reflowSequenceFragmentCaptions } from "../src/native-sequence-caption";
import { sequenceCaptionsAvoidSequenceInk } from "../src/native-sequence-caption-ink";
import { repairSequenceFragmentCaptions } from "../src/native-sequence-caption-repair";

Reflect.set(globalThis, "ZugumiSequenceCaptionReadabilityProbe", {
  repair: repairSequenceFragmentCaptions,
  reflow: reflowSequenceFragmentCaptions,
  readability: inspectNativeLabelReadability,
  clear: sequenceCaptionsAvoidSequenceInk,
});
