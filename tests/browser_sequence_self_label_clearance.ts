import { redistributeSequenceSelfMessageColumns } from "../src/native-sequence-caption-columns";
import { auditSequenceMessageInk } from "../src/native-sequence-caption-messages";

Reflect.set(globalThis, "ZugumiSequenceSelfLabelProbe", {
  repair: redistributeSequenceSelfMessageColumns,
  audit: auditSequenceMessageInk,
});
