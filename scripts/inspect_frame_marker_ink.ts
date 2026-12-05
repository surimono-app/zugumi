import { crossesMarker } from "../src/layout/connected-frames";
import type { PrintLayout } from "../src/layout/types";

interface Sample {
  id: string;
  fold: string;
  rule: number;
  layout: PrintLayout;
}

const samples: Sample[] = JSON.parse(await Bun.stdin.text());
const result = samples.map(({ id, fold, rule, layout }) => ({
  id,
  paperFold: fold,
  collidesWithForeignMarkerAtInkWidth: crossesMarker(layout, rule),
  narrowLabels: layout.nodes
    .filter(({ label }) => {
      const singleGlyphs = label.lines.filter(
        (s) => [...s.trim()].length === 1,
      );
      return (
        label.lines.length >= 3 && singleGlyphs.length >= label.lines.length / 2
      );
    })
    .map((n) => n.id),
  nodeLines: layout.nodes.map((n) => n.label.lines.length),
  strokeWidthPx: rule,
}));
console.log(JSON.stringify(result));
