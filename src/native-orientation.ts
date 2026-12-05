export type NativeDirection = "TB" | "BT" | "LR" | "RL";
export type NativeOrientation = "preserve" | "auto";
export type NativeOrientationStatus =
  | "preserved"
  | "fixed"
  | "source-limit"
  | "ambiguous-source"
  | "label-limit"
  | "not-needed"
  | "compared"
  | "candidate-unavailable"
  | "print-only";

export function supportsNativeOrientation(type: string | undefined) {
  return (
    type === "classDiagram" ||
    type === "stateDiagram-v2" ||
    type === "erDiagram"
  );
}

/** Read only public, standalone root direction statements. Mermaid remains the
 * grammar owner. A candidate changes one direction token (or inserts the default
 * root statement), retaining every authored label, nested direction and relation.
 * Ambiguous/compound statements are deliberately left to the native renderer. */
export function nativeOrientationCandidate(source: string, type: string) {
  if (!supportsNativeOrientation(type) || source.length > 8192) return;
  let quote = "",
    depth = 0,
    subgraphs = 0,
    note = false;
  let declarationEnd: number | undefined;
  let direction:
    | { start: number; end: number; value: NativeDirection }
    | undefined;
  let newline = "\n";
  for (const line of source.matchAll(/([^\r\n]*)(\r\n|[\r\n]|$)/gu)) {
    if (!line[0]) break;
    const raw = line[1],
      start = line.index;
    let code = "";
    for (let i = 0; i < raw.length; i++) {
      const c = raw[i];
      if (quote) {
        code += " ";
        if (c === "\\") {
          if (i + 1 < raw.length) {
            i++;
            code += " ";
          }
        } else if (c === quote) quote = "";
      } else if (c === '"' || c === "`") {
        quote = c;
        code += " ";
      } else if (c === "%" && raw[i + 1] === "%") {
        code += " ".repeat(raw.length - i);
        break;
      } else code += c;
    }
    const plain = code.trim();
    if (declarationEnd === undefined) {
      if (!plain) continue;
      if (
        !/^(?:classDiagram(?:-v2)?|stateDiagram-v2|erDiagram)\s*;?$/u.test(
          plain,
        )
      )
        return;
      declarationEnd = start + line[0].length;
      newline = line[2] || "\n";
      continue;
    }
    if (type === "stateDiagram-v2") {
      if (note) {
        if (/^end\s+note\s*;?$/u.test(plain)) note = false;
        continue;
      }
      if (/^note\s+(?:left|right)\s+of\s+[^\s:]+\s*$/u.test(plain)) {
        note = true;
        continue;
      }
    }
    if (!depth && !subgraphs && /^direction\b/u.test(plain)) {
      const match = /^(\s*direction\s+)(TB|BT|LR|RL)\s*;?\s*$/u.exec(code);
      if (!match || direction) return;
      direction = {
        start: start + match[1].length,
        end: start + match[1].length + 2,
        value: match[2] as NativeDirection,
      };
      continue;
    }
    if (type === "erDiagram") {
      if (/^subgraph\b/u.test(plain)) {
        subgraphs++;
        continue;
      }
      if (/^end\s*;?$/u.test(plain)) {
        subgraphs--;
        if (subgraphs < 0) return;
        continue;
      }
      // Crow's feet are relation markers, not attribute block delimiters.
      if (/[|o{}][.-]{2}[|o{}]/u.test(code)) continue;
    }
    // Free-form labels after a colon may contain literal braces.
    if (code.includes(":") && !/^\s*(?:class|namespace|state)\b/u.test(code))
      continue;
    for (const char of code) {
      if (char === "{") depth++;
      else if (char === "}") depth--;
    }
    if (depth < 0) return;
  }
  if (declarationEnd === undefined || depth || subgraphs || quote || note)
    return;
  const original: NativeDirection = direction?.value ?? "TB";
  const selected: NativeDirection =
    original === "LR" || original === "RL" ? "TB" : "LR";
  return {
    original,
    selected,
    source: direction
      ? source.slice(0, direction.start) +
        selected +
        source.slice(direction.end)
      : source.slice(0, declarationEnd) +
        (source.slice(0, declarationEnd).endsWith(newline) ? "" : newline) +
        `  direction ${selected}${newline}` +
        source.slice(declarationEnd),
  };
}
