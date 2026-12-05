import type { Diagnostic } from "./types";

export interface NodeColors {
  box: Set<string>;
  text: Set<string>;
}

// normalizeSvg freezes opaque sRGB paint as rgb(r, g, b). Gradients,
// translucent paints and compound multi-colour surfaces have no single ratio.
export function luminance(paint: string): number | undefined {
  const match = /^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$/.exec(
    paint,
  );
  if (!match) return;
  const channels = match.slice(1).map(Number);
  if (channels.some((v) => v > 255)) return;
  const [r, g, b] = channels.map((v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return r * 0.2126 + g * 0.7152 + b * 0.0722;
}

export function checkNodeReadability(
  samples: Map<string, NodeColors>,
): Diagnostic[] {
  const values = new Map<string, number | undefined>();
  const measured = (paint: string) => {
    if (!values.has(paint)) values.set(paint, luminance(paint));
    return values.get(paint);
  };
  const notes: Diagnostic[] = [];
  for (const [id, { box, text }] of samples) {
    if (box.size !== 1) continue;
    const bg = measured([...box][0]);
    if (bg === undefined) continue;
    let lowest = Infinity;
    for (const paint of text) {
      const fg = measured(paint);
      if (fg !== undefined)
        lowest = Math.min(
          lowest,
          (Math.max(bg, fg) + 0.05) / (Math.min(bg, fg) + 0.05),
        );
    }
    if (lowest < 4.5) {
      // Truncation keeps a failed 4.499... from appearing to equal 4.50.
      const display = (Math.floor(lowest * 100) / 100).toFixed(2);
      notes.push({
        code: "appearance.low-contrast",
        path: `nodes.${id}.contrast`,
        location: id,
        actual: lowest,
        expected: 4.5,
        message: `「${id}」の文字と箱の面色の比は ${display}:1 です。通常文字の画面表示の目安は 4.5:1 です。`,
      });
    }
  }
  return notes;
}
