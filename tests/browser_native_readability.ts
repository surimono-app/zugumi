import { inspectNativeLabelReadability } from "../src/native-label-readability";

Reflect.set(
  globalThis,
  "ZugumiNativeReadabilityProbe",
  inspectNativeLabelReadability,
);
