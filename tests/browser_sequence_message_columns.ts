import { redistributeSequenceMessageColumns } from "../src/native-sequence-caption-columns";

Reflect.set(globalThis, "SequenceMessageColumnsProbe", {
  redistribute: redistributeSequenceMessageColumns,
});
