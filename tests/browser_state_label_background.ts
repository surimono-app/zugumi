import { auditStateGeometry } from "../src/native-state-geometry";
import { protectStateLabelInk } from "../src/native-state-label-background";

Reflect.set(globalThis, "ZugumiStateLabelBackgroundProbe", {
  protect: protectStateLabelInk,
  audit: auditStateGeometry,
});
