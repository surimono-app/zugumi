import {
  compactSequenceHeight,
  sequenceHeightSource,
} from "../src/native-sequence-height";

Reflect.set(globalThis, "ZugumiSequenceHeightProbe", {
  compact: compactSequenceHeight,
  source: sequenceHeightSource,
});
