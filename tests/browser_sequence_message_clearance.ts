import { clearSequenceMessageInk } from "../src/native-sequence-message-clearance";

Reflect.set(globalThis, "SequenceMessageProbe", {
  clear: clearSequenceMessageInk,
});
