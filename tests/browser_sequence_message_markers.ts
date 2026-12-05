import {
  clearSequenceMessageInk,
  measureSequenceMessageInk,
} from "../src/native-sequence-message-clearance";

Reflect.set(globalThis, "SequenceMessageMarkerProbe", {
  clear: clearSequenceMessageInk,
  measure: (svg: SVGSVGElement) => {
    const snapshot = measureSequenceMessageInk(svg);
    if (!snapshot) return null;
    const nodes = [...svg.querySelectorAll("*")];
    return {
      markers: snapshot.markerInk,
      ink: [...snapshot.ink].map(([element, box]) => ({
        nodeIndex: nodes.indexOf(element),
        box,
      })),
    };
  },
});
