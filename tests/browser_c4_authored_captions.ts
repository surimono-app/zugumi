import {
  c4AuthoredCaptionPlan,
  captureC4AuthoredCaptions,
  sameC4AuthoredDrawing,
} from "../src/c4-authored-captions";
import { normalizeSvg } from "../src/engines/svg";

export const c4AuthoredProbe = {
  plan: c4AuthoredCaptionPlan,
  capture: captureC4AuthoredCaptions,
  same: sameC4AuthoredDrawing,
  native(svg: string, source: string, columns?: 1 | 2) {
    const plan = c4AuthoredCaptionPlan(source);
    if (!plan) return;
    if (columns) plan.columns = columns;
    let result: ReturnType<typeof captureC4AuthoredCaptions>;
    normalizeSvg(svg, {
      nativeType: "C4Container",
      configure: (drawing) => {
        result = captureC4AuthoredCaptions(drawing, plan, true);
      },
    });
    return result;
  },
};

Object.assign(globalThis, { ZugumiC4AuthoredProbe: c4AuthoredProbe });
