import { fitSequenceRetainedTextBoxes } from "../src/native-sequence-participants";

Reflect.set(globalThis, "ZugumiSequenceParticipantProbe", {
  fit: fitSequenceRetainedTextBoxes,
});
