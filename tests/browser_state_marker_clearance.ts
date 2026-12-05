import { polygonTouchesBox, stateArrowPaint } from "../src/native-marker-ink";
import { protectStateLabelInk } from "../src/native-state-label-background";

Reflect.set(globalThis, "ZugumiStateMarkerProbe", {
  paint: stateArrowPaint,
  touches: polygonTouchesBox,
  protect: protectStateLabelInk,
});
