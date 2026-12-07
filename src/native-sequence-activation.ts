/** Expand only the event-analysis view of Mermaid's activation shorthand.
 * The original manuscript still goes unchanged to the provider and result.
 * Mermaid records the message first, then activates its receiver for `+`
 * or deactivates its sender for `-`; each is a separate numbered event. */
export function sequenceAnalysisLines(source: string): string[] {
  return source.split(/\r?\n/u).flatMap((row) => {
    const line = row.trim();
    const message =
      /^([A-Za-z_][\w-]*?)\s*(-->>|->>|-->|->|--x|-x|--\)|-\))\s*([+-])\s*([A-Za-z_][\w-]*)\s*:\s*(\S.*)$/u.exec(
        line,
      );
    if (!message) return [line];
    const [, from, arrow, action, to, text] = message;
    return [
      `${from}${arrow}${to}: ${text}`,
      action === "+" ? `activate ${to}` : `deactivate ${from}`,
    ];
  });
}
