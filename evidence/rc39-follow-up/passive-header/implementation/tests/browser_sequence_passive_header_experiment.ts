import { auditSequenceMessageInk } from "../src/native-sequence-caption-messages";
import { measureSequenceMessageInk } from "../src/native-sequence-message-clearance";
import { tryPassiveHeaderExperiment } from "../src/native-sequence-passive-header-experiment";

Reflect.set(globalThis, "ZugumiSequenceSelfLabelProbe", {
  repair: tryPassiveHeaderExperiment,
  audit: auditSequenceMessageInk,
});
Reflect.set(globalThis, "SequenceExperimentAudit", measureSequenceMessageInk);
