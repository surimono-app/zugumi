import { measureSequenceMessageInk } from "../src/native-sequence-message-clearance";
import { fitSequenceRetainedTextBoxes } from "../src/native-sequence-participants";
import {
  measureSequenceTabInsets,
  preferSequenceTabCandidate,
} from "../src/native-sequence-tabs";

Reflect.set(globalThis, "ZugumiSequenceTabProbe", {
  fit: (svg: SVGSVGElement, source: string) =>
    fitSequenceRetainedTextBoxes(svg, source, "tabs"),
  measure: measureSequenceTabInsets,
  ink: measureSequenceMessageInk,
  prefer: preferSequenceTabCandidate,
});
