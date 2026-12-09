import { clearSequenceCriticalActivation } from "../src/native-sequence-critical-activation";
import { measureSequenceMessageInk } from "../src/native-sequence-message-clearance";
import { measureSequenceTabInsets } from "../src/native-sequence-tabs";

Object.assign(globalThis, {
  ZugumiCriticalActivationProbe: {
    repair: clearSequenceCriticalActivation,
    ink: measureSequenceMessageInk,
    tabs: measureSequenceTabInsets,
  },
});
