import { breakLabel, wrappingMetrics } from "./layout/measure";

const simpleMessage =
  /^\s*(\S+?)\s*(?:<<-->>|<<->>|-->>|->>|-->|->|--x|-x|--\)|-\))\s*[+-]?([^\s:]+)\s*:/u;

/** Estimate the remaining lane budget from adjacent arrows. Mermaid can add
 * further clearance for notes and self-messages, so this is only a bounded
 * candidate; the rendered geometry still decides whether it can be used. */
function fragmentActorMargin(
  source: string,
  participants: string[],
  width: number,
  paperWidthPx: number,
  wrapPadding: number,
  textFloor: number,
  measure: (text: string) => number,
) {
  const steps = Array<number>(participants.length - 1).fill(width);
  const messageWidth = Math.max(96, textFloor * 4);
  for (const line of source.split("\n")) {
    const edge = simpleMessage.exec(line);
    if (!edge) continue;
    const from = participants.indexOf(edge[1]);
    const to = participants.indexOf(edge[2]);
    if (Math.abs(from - to) !== 1) continue;
    const label = line.slice(edge[0].length).trim();
    // Authored breaks are separate measured rows. Other markup/entities are
    // deliberately left to Mermaid and keep the conservative spacing plan.
    if (/<(?!br\s*\/?\s*>)[^>]*>|&(?:#\w+|\w+);|#\d+;/iu.test(label)) return 3;
    const rows = label.split(/<br\s*\/?\s*>/iu).flatMap((row) => {
      const lines = breakLabel(row, messageWidth, measure);
      return wrappingMetrics(row, lines).wordSplits ? [row] : lines;
    });
    const inkWidth = Math.max(0, ...rows.map(measure));
    if (!Number.isFinite(inkWidth)) return 3;
    const index = Math.min(from, to);
    steps[index] = Math.max(steps[index], inkWidth + 2 * wrapPadding);
  }
  const available =
    (paperWidthPx - 16 - width - steps.reduce((sum, value) => sum + value, 0)) /
    // Native spanning notes reserve another actorMargin at the far end.
    // Budget it as one more gap instead of letting a fitting note force shrink.
    (steps.length + Number(/^\s*Note\s+over\s+[^,:\s]+\s*,/imu.test(source)));
  // Three-glyph caption rows need more than the dense 3px lane gap after the
  // native 50px fragment tab. Restore a small, measured gap where paper allows
  // it, while avoiding gratuitous whitespace on a wider sheet.
  return Math.max(3, Math.min(textFloor + 4, Math.floor(available)));
}

/** One bounded column plan for diagrams with explicit participant declarations.
 * It changes box/label space, never participant order or message endpoints. */
export function sequencePaperColumns(
  source: string,
  paperWidthPx: number,
  measure?: (text: string) => number,
  profile: "standard" | "fragments" = "standard",
) {
  if (
    profile === "fragments" &&
    (source.length > 8192 ||
      !/^\s*(?:alt|opt|loop|par|critical|break)\s+\S/gmu.test(source))
  )
    return;
  const declarations = [
    ...source.matchAll(
      /^[ \t]*(?:create\s+)?(?:participant|actor)\s+([^\s@;]+)[^\r\n]*$/gmu,
    ),
  ];
  if (declarations.some(([line]) => line.includes(";"))) return;
  const participants = [...new Set(declarations.map((match) => match[1]))];
  const count = participants.length;
  if (
    count < (profile === "fragments" ? 2 : 4) ||
    count > 12 ||
    !Number.isFinite(paperWidthPx) ||
    paperWidthPx <= 0
  )
    return;
  for (const line of source.split("\n")) {
    if (/^\s*%%/u.test(line)) continue;
    const message = simpleMessage.exec(line);
    if (
      message &&
      (!participants.includes(message[1]) || !participants.includes(message[2]))
    )
      return;
    if (!message && /^\s*\S+[-.=][^\s:]*\s*:/u.test(line)) return;
    const life = /^\s*(?:activate|deactivate|destroy)\s+(\S+)/u.exec(line);
    if (life && !participants.includes(life[1])) return;
  }
  const lane = (paperWidthPx - 24) / count;
  // Keep at least two Japanese characters together using the actual face.
  // A hard 24px threshold can split a nominally 24px pair into single letters
  // when canvas measurement is fractionally wider.
  const measuredPair = measure?.("担当") ?? 24;
  const textFloor = Number.isFinite(measuredPair)
    ? Math.max(24, measuredPair)
    : 24;
  let width = Math.max(textFloor + 12, Math.min(84, lane - 12));
  let actorMargin = 8;
  let diagramMarginX = 12;
  let wrapPadding = 6;
  // Only tighten whitespace when the ordinary column plan already exceeds
  // the paper. Preserve the established spacing of diagrams that fit.
  if (width * count + actorMargin * (count - 1) + 24 > paperWidthPx) {
    actorMargin = 3;
    diagramMarginX = 8;
    wrapPadding = 4;
    // Mermaid may add message clearance beyond the declared actor widths.
    // Use the smallest two-character box in this dense candidate and leave
    // the remaining budget to that clearance before reducing physical type.
    width = textFloor + 2 * wrapPadding;
  }
  // Keep the two-character box but trade horizontal padding for wider short
  // messages. Native fragment captions derive usable width from their arrows;
  // shortening every message can force one-character caption columns.
  if (profile === "fragments") {
    if (!Number.isFinite(measuredPair) || measuredPair <= 0) return;
    wrapPadding = 2;
    width = textFloor + 2 * wrapPadding;
    actorMargin = measure
      ? fragmentActorMargin(
          source,
          participants,
          width,
          paperWidthPx,
          wrapPadding,
          textFloor,
          measure,
        )
      : 3;
    diagramMarginX = 8;
    if (width * count + actorMargin * (count - 1) + 16 > paperWidthPx) return;
  }
  return {
    participants,
    width,
    actorMargin,
    diagramMarginX,
    wrapPadding,
    actorTextWidth: Math.max(textFloor, width - 2 * wrapPadding),
    messageTextWidth:
      profile === "fragments"
        ? Math.max(96, textFloor * 4)
        : Math.max(42, Math.min(96, lane - 24)),
  };
}

/** Wrap only display text in line-oriented sequence notation. Mermaid still
 * parses the actors, messages and fragments and owns their order and geometry.
 * Existing breaks and statement separators retain the author's layout. The
 * fragment profile also gives Latin condition words bounded display breaks
 * and tab clearance; native geometry and text checks decide its acceptance. */
export function sequenceCandidate(
  source: string,
  paperWidthPx: number,
  measure: (text: string) => number,
  profile: "standard" | "fragments" = "standard",
) {
  const participants =
    source.match(/^\s*(?:create\s+)?(?:participant|actor)\s+/gmu)?.length ?? 3;
  const columns = sequencePaperColumns(source, paperWidthPx, measure, profile);
  const actorWidth =
    columns?.actorTextWidth ??
    Math.max(
      72,
      Math.min(140, (paperWidthPx - 28) / Math.max(2, participants) - 34),
    );
  const messageWidth =
    columns?.messageTextWidth ?? Math.max(96, Math.min(140, actorWidth));
  return source
    .split("\n")
    .map((line) => {
      if (line.includes(";") || /<\/?[a-z][^>]*>/iu.test(line)) return line;
      const condition =
        profile === "fragments" &&
        columns &&
        /^([ \t]*(?:alt|else|opt|loop|par|and|critical|option|break)\s+)(.+)$/u.exec(
          line,
        );
      if (
        condition &&
        condition[2].length <= 512 &&
        /^[\p{Script=Latin}\p{N}\s_\-'’.,:!?()[\]]+$/u.test(condition[2])
      ) {
        const widest = Math.max(
          ...condition[2].split(/\s+/u).filter(Boolean).map(measure),
        );
        const width = Math.max(messageWidth, widest);
        if (Number.isFinite(width) && width <= paperWidthPx - 48) {
          const rows = breakLabel(condition[2], width, measure);
          if (
            rows.length > 1 &&
            rows.length <= 8 &&
            !wrappingMetrics(condition[2], rows).wordSplits
          ) {
            // Native captions share their first baseline with the fragment tab.
            // Reserve two display rows for that tab and clearance; the SVG
            // adapter reflows the same words into this heading space. The
            // ordinary semantic/geometry gate rejects a candidate if it cannot
            // remove these temporary rows safely.
            const heading = /^\s*(?:alt|opt|loop|par|critical|break)\s/u.test(
              condition[1],
            );
            return (
              condition[1] + (heading ? "<br/><br/>" : "") + rows.join("<br/>")
            );
          }
        }
        return line;
      }
      const actor =
        /^([ \t]*(?:create\s+)?(?:participant|actor)\s+[^\s@]+\s+as\s+)(.+)$/u.exec(
          line,
        );
      const message =
        /^([ \t]*[^\s:]+[-.=][^\s:]*[ \t]*:[ \t]*)(.+)$/u.exec(line) ??
        /^([ \t]*Note\s+(?:over|left of|right of)\s+[^:]+:[ \t]*)(.+)$/iu.exec(
          line,
        );
      const match = actor ?? message;
      if (!match) return line;
      const label = match[2];
      // Entity-bearing labels require preserving their original spelling while
      // inserting breaks. Leave them to the standard layout for this candidate.
      if (/&(?:#\w+|\w+);|#\d+;/u.test(label)) return line;
      let width = actor ? actorWidth : messageWidth;
      if (!actor && columns) {
        const note = /^\s*Note\s+over\s+([^\s,:]+)\s*,\s*([^\s,:]+)\s*:/iu.exec(
          line,
        );
        if (note) {
          const left = columns.participants.indexOf(note[1]);
          const right = columns.participants.indexOf(note[2]);
          if (left >= 0 && right >= 0) {
            const span = Math.abs(left - right);
            // An over-note covers all intervening participant columns. Preserve
            // its endpoints and use that actual budget instead of one lane.
            width = Math.max(
              width,
              Math.min(
                // Native over-notes also reserve adjacent-arrow clearance.
                // Cap the line at ten measured glyphs to avoid widening those
                // lanes so much that otherwise legible text must shrink.
                Math.max(96, Math.min(240, measure("担当") * 5)),
                paperWidthPx - 48,
                (span + 1) * columns.width +
                  span * columns.actorMargin -
                  2 * columns.wrapPadding,
              ),
            );
          }
        }
        const edge = simpleMessage.exec(line);
        const span = edge
          ? Math.abs(
              columns.participants.indexOf(edge[1]) -
                columns.participants.indexOf(edge[2]),
            )
          : 0;
        if (span > 1)
          width = Math.min(
            240,
            paperWidthPx - 48,
            messageWidth + (span - 1) * (columns.width + columns.actorMargin),
          );
      }
      let lines = breakLabel(label, width, measure);
      if (lines.length > 2) {
        const balancedWidth = Math.min(
          width,
          (measure(label) / lines.length) * 1.12,
        );
        const balanced = breakLabel(label, balancedWidth, measure);
        if (
          balanced.length === lines.length &&
          Math.min(...balanced.map(measure)) > Math.min(...lines.map(measure))
        )
          lines = balanced;
      }
      if (lines.length <= 1 || wrappingMetrics(label, lines).wordSplits)
        return line;
      return match[1] + lines.join("<br/>");
    })
    .join("\n");
}

/** Remove only line-end hyphens that the native wrapper introduced and whose
 * removal recovers the exact authored fragment caption. Authored hyphens are
 * consumed as part of that caption, including when they fall at a line end. */
export function restoreSequenceLineBreaks(
  lines: string[],
  original: string,
): string[] | undefined {
  const expected = [...original.replace(/\s/gu, "")];
  let offset = 0;
  const restored: string[] = [];
  for (const line of lines) {
    let value = "";
    const characters = [...line];
    for (const [index, char] of characters.entries()) {
      if (/\s/u.test(char)) value += char;
      else if (char === expected[offset]) {
        value += char;
        offset++;
      } else if (
        !(
          char === "-" &&
          !characters
            .slice(index + 1)
            .join("")
            .trim()
        )
      )
        return;
    }
    restored.push(value);
  }
  return offset === expected.length ? restored : undefined;
}

export function preserveSequenceFragmentText(
  svg: SVGSVGElement,
  source: string,
) {
  const originals = [
    ...source.matchAll(
      /^\s*(?:alt|else|opt|loop|par|and|critical|option|break)\s+([^\r\n]+)$/gmu,
    ),
  ].map((match) => `[${match[1]}]`);
  const groups: Array<Array<SVGTextElement | SVGTSpanElement>> = [];
  let pending: Array<SVGTextElement | SVGTSpanElement> = [];
  for (const label of svg.querySelectorAll<SVGTextElement>(
    "text.loopText,text.sectionTitle",
  )) {
    const spans = [...label.querySelectorAll<SVGTSpanElement>("tspan")];
    const runs = spans.length ? spans : [label];
    if (label.textContent?.trim().startsWith("[")) pending = [];
    pending.push(...runs);
    if (label.textContent?.trim().endsWith("]")) {
      groups.push(pending);
      pending = [];
    }
  }
  for (const runs of groups) {
    const lines = runs.map((run) => run.textContent ?? "");
    if (!lines.some((line) => /-\s*$/u.test(line))) continue;
    for (const original of originals) {
      const restored = restoreSequenceLineBreaks(lines, original);
      if (!restored) continue;
      runs.forEach((run, index) => {
        if (run.textContent !== restored[index])
          run.textContent = restored[index];
      });
      break;
    }
  }
}
