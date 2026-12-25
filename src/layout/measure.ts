import {
  type Label,
  PaperLayoutError,
  type PrintFont,
  type TextMeasure,
} from "./types";

const opening = /[（〔［｛〈《「『【〖〘〚‘“([{]$/u;
const closing =
  /^[、。，．・：；？！ー々ヽヾゝゞ）〕］｝〉》」』】〗〙〛’”％‰℃!?.,:;%)\]}]/u;
const word = /^[\p{Script=Latin}\p{N}_]$/u;
const markedWord = /^[\p{Script=Latin}\p{N}_]\p{M}*$/u;
const segmenter = new Intl.Segmenter("ja", { granularity: "grapheme" });

const wordSegmenter = new Intl.Segmenter("ja", { granularity: "word" });
const japanese = /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u;

/** Short diagram labels can use the same word segmentation as decision
 * labels. Longer text retains the existing near-linear grapheme breaker.
 * Record UTF-16 offsets only at grapheme boundaries inside Japanese words. */
function japaneseWordCuts(text: string) {
  const cuts = new Set<number>();
  if (text.length > 512 || !japanese.test(text)) return cuts;
  for (const part of wordSegmenter.segment(text)) {
    if (!part.isWordLike || !japanese.test(part.segment)) continue;
    let offset = part.index;
    for (const character of segmenter.segment(part.segment)) {
      if (offset > part.index) cuts.add(offset);
      offset += character.segment.length;
    }
  }
  return cuts;
}

/** Letters composed from combining marks join a word only in the candidates
 * that keep Latin words whole. Other layouts retain their established breaks. */
function joinsWord(left: string, right: string, wholeWords: boolean) {
  const letter = wholeWords ? markedWord : word;
  return letter.test(left) && letter.test(right);
}

/** Offsets eligible for automatic breaks in a short decision label. Preserve
 * graphemes, punctuation pairs and Latin words; use the word segmenter only
 * to rank otherwise legal Japanese breaks. The first and final cuts are free. */
export function decisionBreaks(text: string, wholeWords = false) {
  const characters = Array.from(
    segmenter.segment(text),
    (part) => part.segment,
  );
  if (characters.length > 48) return [];
  const words = new Set(
    Array.from(wordSegmenter.segment(text), (part) => part.index),
  );
  const cuts = [{ offset: 0, penalty: 0 }];
  let offset = 0;
  for (let i = 1; i < characters.length; i++) {
    const left = characters[i - 1],
      right = characters[i];
    offset += left.length;
    if (
      opening.test(left) ||
      closing.test(right) ||
      joinsWord(left, right, wholeWords)
    )
      continue;
    const penalty =
      (words.has(offset) ? 0 : 0.65) +
      (/^[をがはにへとでの]/u.test(right) ? 0.7 : 0);
    cuts.push({ offset, penalty });
  }
  cuts.push({ offset: text.length, penalty: 0 });
  return cuts;
}

function balancePair(
  chars: string[],
  lines: string[],
  maxWidth: number,
  measure: (s: string) => number,
  keepWords = false,
  wholeWords = false,
): string[] {
  if (
    lines.length !== 2 ||
    chars.length > 180 ||
    measure(lines[1]) >= measure(lines[0]) * 0.7
  )
    return lines;
  const paragraph = chars.join("");
  const boundaries = new Set(
    Array.from(wordSegmenter.segment(paragraph), (part) => part.index),
  );
  const japaneseCuts = keepWords ? japaneseWordCuts(paragraph) : undefined;
  let result = lines,
    best = Number.POSITIVE_INFINITY,
    bestJapaneseSplit = Number.POSITIVE_INFINITY,
    offset = 0;
  for (let i = 1; i < chars.length; i++) {
    offset += chars[i - 1].length;
    if (
      opening.test(chars[i - 1]) ||
      closing.test(chars[i]) ||
      joinsWord(chars[i - 1], chars[i], wholeWords)
    )
      continue;
    const before = chars.slice(0, i).join(""),
      after = chars.slice(i).join("");
    const left = measure(before),
      right = measure(after);
    if (Math.max(left, right) > maxWidth) continue;
    // Prefer a measured word boundary, and keep short Japanese particles with
    // the preceding phrase. Hard line breaks never participate in this choice.
    const score =
      Math.abs(left - right) +
      (boundaries.has(offset) ? 0 : maxWidth * 0.22) +
      (/^[をがはにへとでの]/u.test(after) ? maxWidth * 0.22 : 0);
    const japaneseSplit = japaneseCuts?.has(offset) ? 1 : 0;
    if (
      japaneseSplit < bestJapaneseSplit ||
      (japaneseSplit === bestJapaneseSplit && score < best)
    ) {
      best = score;
      bestJapaneseSplit = japaneseSplit;
      result = [before, after];
    }
  }
  return result;
}

/** A short narrow label can leave one glyph on its third or fourth line.
 * Balance neighbouring lines from the end so the available room propagates
 * upward, without changing line count, explicit breaks or word boundaries.
 * Long paragraphs keep the near-linear greedy path. */
function balanceWrappedLines(
  chars: string[],
  lines: string[],
  maxWidth: number,
  measure: (s: string) => number,
  keepWords = false,
  wholeWords = false,
): string[] {
  if (lines.length <= 2)
    return balancePair(chars, lines, maxWidth, measure, keepWords, wholeWords);
  if (lines.length > 8 || chars.length > 180) return lines;
  const result = [...lines];
  for (let index = result.length - 2; index >= 0; index--) {
    const pair = result.slice(index, index + 2);
    const characters = Array.from(
      segmenter.segment(pair.join("")),
      (part) => part.segment,
    );
    const balanced = balancePair(
      characters,
      pair,
      maxWidth,
      measure,
      keepWords,
      wholeWords,
    );
    result[index] = balanced[0];
    result[index + 1] = balanced[1];
  }
  return result;
}

function decodeEntities(text: string): string {
  // Mermaid uses XML entities and its numeric #NN; notation for literal characters.
  const source = text.replace(
    /ﬂ°(°?)(\w+)¶ß/gu,
    (_m, numeric: string, name: string) => `&${numeric ? "#" : ""}${name};`,
  );
  return source.replace(
    /&(#x[\da-f]+|#\d+|[a-z][a-z\d]*);|#(\d+);/gi,
    (match, entity: string | undefined, numeric: string | undefined) => {
      const entities: Record<string, string> = {
        amp: "&",
        lt: "<",
        gt: ">",
        quot: '"',
        apos: "'",
        nbsp: "\u00a0",
      };
      if (entity && !entity.startsWith("#")) {
        if (Object.hasOwn(entities, entity)) return entities[entity];
        // The HTML parser knows the complete named-entity table. It receives
        // exactly one validated entity token inside a detached textarea.
        if (typeof document !== "undefined") {
          const textarea = document.createElement("textarea");
          textarea.innerHTML = `&${entity};`;
          const decoded = textarea.value;
          if (decoded !== match) return decoded;
        }
        throw new PaperLayoutError(
          "unsupported-entity",
          "label",
          `文字参照 ${match} を解決できません。`,
        );
      }
      const code = numeric
        ? Number(numeric)
        : entity?.toLowerCase().startsWith("#x")
          ? Number.parseInt(entity.slice(2), 16)
          : Number(entity?.slice(1));
      if (
        !Number.isInteger(code) ||
        code < 1 ||
        code > 0x10ffff ||
        (code >= 0xd800 && code <= 0xdfff)
      )
        throw new PaperLayoutError(
          "unsupported-label",
          "label",
          "文字参照がUnicodeの有効範囲外です。",
        );
      return String.fromCodePoint(code);
    },
  );
}

export function explicitLines(raw: string): string[] {
  const normalized = raw
    .replace(/<br\s*\/?\s*>/gi, "\n")
    .replace(/\r\n?/g, "\n");
  if (/<\/?[a-z][^>]*>/iu.test(normalized))
    throw new PaperLayoutError(
      "unsupported-label",
      "label",
      "改行以外のHTMLを含むラベルは、文字装飾や意味を保った静的化ができません。",
    );
  return decodeEntities(normalized).split("\n");
}

/** Prefer legal Japanese breaks and whole Latin words. The optional word-preserving
 * candidate also avoids splitting short Japanese words, even if it needs another
 * line. The caller still compares both paper axes before selecting that candidate.
 * An unbreakable grapheme or punctuation pair may exceed the width limit. */
export function breakLabel(
  raw: string,
  maxWidth: number,
  measure: (text: string) => number,
  keepWords = false,
  wholeWords = false,
): string[] {
  if (!Number.isFinite(maxWidth) || maxWidth <= 0)
    throw new PaperLayoutError(
      "invalid-label-width",
      "paperWidth",
      "ラベルの割り付け幅は正である必要があります。",
    );
  const lines: string[] = [];
  for (const paragraph of explicitLines(raw)) {
    if (measure(paragraph) <= maxWidth) {
      lines.push(paragraph);
      continue;
    }
    const chars = Array.from(
      segmenter.segment(paragraph),
      (part) => part.segment,
    );
    const japaneseCuts = keepWords ? japaneseWordCuts(paragraph) : undefined;
    const offsets = [0];
    if (japaneseCuts?.size)
      for (const char of chars)
        offsets.push(offsets[offsets.length - 1] + char.length);
    const wrapped: string[] = [];
    let start = 0;
    while (start < chars.length) {
      // A binary search avoids measuring every prefix of long Japanese paragraphs.
      let low = start + 1,
        high = low;
      // Grow only to the next line rather than slicing the entire remainder.
      // On a long label with narrow columns this keeps the work near linear.
      while (
        high < chars.length &&
        measure(chars.slice(start, high).join("")) <= maxWidth
      ) {
        low = high;
        high = Math.min(chars.length, start + (high - start) * 2);
      }
      while (low < high) {
        const middle = Math.ceil((low + high) / 2);
        if (measure(chars.slice(start, middle).join("")) <= maxWidth)
          low = middle;
        else high = middle - 1;
      }
      let end = low;
      if (end < chars.length) {
        let opportunity = end;
        while (
          opportunity > start &&
          (opening.test(chars[opportunity - 1]) ||
            closing.test(chars[opportunity]) ||
            japaneseCuts?.has(offsets[opportunity]) ||
            joinsWord(chars[opportunity - 1], chars[opportunity], wholeWords))
        )
          opportunity--;
        if (opportunity > start) end = opportunity;
        else {
          while (
            end > start + 1 &&
            (opening.test(chars[end - 1]) || closing.test(chars[end]))
          )
            end--;
          while (
            end < chars.length &&
            (opening.test(chars[end - 1]) || closing.test(chars[end]))
          )
            end++;
        }
      }
      wrapped.push(chars.slice(start, end).join(""));
      start = end;
    }
    lines.push(
      ...balanceWrappedLines(
        chars,
        wrapped,
        maxWidth,
        measure,
        keepWords,
        wholeWords,
      ),
    );
  }
  return lines;
}

/** Count only wrapping introduced by layout. Author-supplied breaks, including
 * empty lines, are allowed in labels and must not trigger a typography retry.
 * Japanese word splits are opt-in: native diagram adapters retain their existing
 * Latin-word acceptance criteria unless they explicitly request this metric. */
export function wrappingMetrics(
  raw: string,
  lines: string[],
  includeJapanese = false,
) {
  let addedBreaks = 0,
    wordSplits = 0,
    singleGlyphLines = 0;
  if (lines.length > 1) {
    const hardBreaks = new Set<number>();
    const japaneseCuts = new Set<number>();
    let offset = 0;
    for (const line of explicitLines(raw)) {
      if (includeJapanese)
        for (const cut of japaneseWordCuts(line))
          japaneseCuts.add(offset + cut);
      offset += line.length;
      hardBreaks.add(offset);
    }
    offset = 0;
    let followsSoftBreak = false;
    for (const [i, line] of lines.entries()) {
      offset += line.length;
      const soft = i + 1 < lines.length && !hardBreaks.has(offset);
      if (soft) {
        addedBreaks++;
        if (
          japaneseCuts.has(offset) ||
          (/[\p{Script=Latin}\p{N}_]\p{M}*$/u.test(line) &&
            /^[\p{Script=Latin}\p{N}_]/u.test(lines[i + 1]))
        )
          wordSplits++;
      }
      if ((soft || followsSoftBreak) && Array.from(line.trim()).length === 1)
        singleGlyphLines++;
      followsSoftBreak = soft;
    }
  }
  return { addedBreaks, wordSplits, singleGlyphLines };
}

export function brokenWords(raw: string, lines: string[]) {
  return wrappingMetrics(raw, lines).wordSplits;
}

/** Whether a tighter layout broke a label inside words that the other one kept. */
export function cutsMoreWords(label: Label, other: Label | undefined) {
  const raw = other?.lines.join("");
  return (
    raw !== undefined &&
    raw === label.lines.join("") &&
    brokenWords(raw, label.lines) > brokenWords(raw, other?.lines ?? [])
  );
}

/** A tighter optional edge caption should keep words and their trailing
 * nonbreaking punctuation together if the original line already did. */
export function widestIntactWord(label: Label, measure: TextMeasure) {
  return wordWidth(label.lines, label.font, measure);
}

export function wordWidth(
  lines: string[],
  font: PrintFont,
  measure: TextMeasure,
) {
  let widest = 0;
  for (const line of lines)
    for (const match of line.matchAll(
      /[\p{Script=Latin}\p{N}_][\p{Script=Latin}\p{M}\p{N}_]*/gu,
    )) {
      let text = match[0];
      for (const next of line.slice(match.index + text.length)) {
        if (!closing.test(next)) break;
        text += next;
      }
      widest = Math.max(widest, measure(text, font));
    }
  return widest;
}

/** Render-scoped, so the cache is discarded when paper or installed font data changes. */
export function measuredTextCache(measure: TextMeasure): TextMeasure {
  const fonts = new Map<string, Map<string, number>>();
  return (text, font) => {
    const key = JSON.stringify([font.family, font.size]);
    let entries = fonts.get(key);
    if (!entries) {
      entries = new Map();
      fonts.set(key, entries);
    }
    const found = entries.get(text);
    if (found !== undefined) return found;
    const width = measure(text, font);
    if (!Number.isFinite(width) || width < 0)
      throw new PaperLayoutError(
        "font-measure-failed",
        "font",
        "書体から有効な文字列幅を取得できませんでした。",
      );
    entries.set(text, width);
    return width;
  };
}

export function measureLabel(
  raw: string,
  font: PrintFont,
  maxWidth: number,
  measure: TextMeasure,
  keepWords = false,
  wholeWords = false,
): Label {
  const lines = breakLabel(
    raw,
    maxWidth,
    (text) => measure(text, font),
    keepWords,
    wholeWords,
  );
  const width = lines.reduce(
    (widest, line) => Math.max(widest, measure(line, font)),
    0,
  );
  const lineHeight = font.size * 1.24;
  return { lines, width, height: lineHeight * lines.length, lineHeight, font };
}
export function canvasMeasure(doc: Document): TextMeasure {
  const context = doc.createElement("canvas").getContext("2d");
  if (!context)
    throw new PaperLayoutError(
      "font-measure-failed",
      "font",
      "ローカル書体を計測するCanvasを利用できません。",
    );
  let active = "";
  return (text, font) => {
    const shorthand = `${font.size}px ${JSON.stringify(font.family)}`;
    if (active !== shorthand) {
      context.font = shorthand;
      active = shorthand;
    }
    return context.measureText(text).width;
  };
}
