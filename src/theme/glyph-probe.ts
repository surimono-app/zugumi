import { probeFontData } from "./probe-font-data.ts";

/** Return true only when the named face supplies the given label or grapheme. */
export type GlyphCoverage = (
  family: string,
  text: string,
) => boolean | Promise<boolean>;

const probes = new WeakMap<Document, Promise<GlyphCoverage>>();
let serial = 0;

async function createProbe(doc: Document): Promise<GlyphCoverage> {
  const ctx = doc.createElement("canvas").getContext("2d");
  if (!ctx || !doc.fonts || typeof FontFace === "undefined")
    throw new Error("利用できる字形検査機能がありません。");
  const prefix = `ZugumiGlyphProbe${++serial}_`;
  const names = [`${prefix}Tight`, `${prefix}Wide`];
  // The two original local fonts map the same Unicode ranges to the same
  // single glyph, with different advance widths. No data: URL or network.
  const faces = await Promise.all(
    probeFontData.map(async (b64, index) => {
      const bytes = Uint8Array.from(atob(b64), (char) => char.charCodeAt(0));
      return new FontFace(names[index], bytes).load();
    }),
  );
  for (const face of faces) doc.fonts.add(face);
  function width(families: string, text: string): number {
    if (!ctx) throw new Error("Canvasを利用できません。");
    ctx.font = `64px ${families}`;
    return ctx.measureText(text).width;
  }
  if (Math.abs(width(names[1], "日") - width(names[0], "日")) < 16)
    throw new Error("このブラウザーの代替フォントを検証できません。");
  return (family, text) => {
    // Width cannot prove that an optional variation/ZWJ glyph was selected.
    // Hosts with native shaping information may implement GlyphCoverage.
    if (/[\u200d\ufe00-\ufe0f\u{e0100}-\u{e01ef}]/u.test(text)) return false;
    const quoted = JSON.stringify(family);
    const tight = width(`${quoted}, ${names[0]}`, text);
    const wide = width(`${quoted}, ${names[1]}`, text);
    return Math.abs(tight - wide) < 0.001;
  };
}

export function browserGlyphCoverage(doc: Document): Promise<GlyphCoverage> {
  const existing = probes.get(doc);
  if (existing) return existing;
  const probe = createProbe(doc).catch((error) => {
    probes.delete(doc);
    throw error;
  });
  probes.set(doc, probe);
  return probe;
}
