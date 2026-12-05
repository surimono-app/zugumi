import { clearSequenceSelfMessageInk } from "../src/native-sequence-self-clearance";

Reflect.set(globalThis, "SequenceSelfProbe", {
  clear: clearSequenceSelfMessageInk,
});
