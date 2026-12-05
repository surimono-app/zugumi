import { EngineError } from "./engines/types";

interface C4Call {
  name: string;
  args: string[];
  offset: number;
}

/** Read public C4 calls while leaving strings and comments opaque. Mermaid
 * remains responsible for validating their syntax and arguments. */
export function c4Calls(source: string): C4Call[] {
  const tokens = [
    ...source.matchAll(
      /%%[^\r\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[A-Za-z_$][\w$-]*|[(),]/gu,
    ),
  ].filter((token) => !token[0].startsWith("%%"));
  const calls: C4Call[] = [];
  for (let i = 0; i < tokens.length - 1; i++) {
    const name = tokens[i];
    if (!/^[A-Za-z]\w*$/u.test(name[0]) || tokens[i + 1][0] !== "(") continue;
    const args: string[] = [];
    let depth = 1;
    let start = tokens[i + 1].index + 1;
    for (i += 2; i < tokens.length; i++) {
      const token = tokens[i];
      if (token[0] === "(") depth++;
      if (token[0] === ")") depth--;
      if (!depth || (depth === 1 && token[0] === ",")) {
        args.push(source.slice(start, token.index).trim());
        start = token.index + 1;
      }
      if (!depth) break;
    }
    if (!depth) calls.push({ name: name[0], args, offset: name.index });
  }
  return calls;
}

/** Mermaid 12.2 replaces an earlier C4 relation with the same ordered pair.
 * Report the source location before it can become an apparently complete SVG. */
export function assertC4RelationsPreserved(source: string) {
  const seen = new Map<string, number>();
  for (const call of c4Calls(source)) {
    if (!/^(?:BiRel|Rel(?:Index|_\w+)?)$/iu.test(call.name)) continue;
    const offset = call.name.toLowerCase() === "relindex" ? 1 : 0;
    const ends = call.args.slice(offset, offset + 2).map((argument) => {
      const plain = argument
        .replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|%%[^\r\n]*/gu, (token) =>
          token.startsWith("%%") ? "" : token,
        )
        .trim();
      // Public C4 accepts quoted aliases and Unicode identifiers. Quotes do
      // not distinguish two nodes; preserve any interior escape literally.
      return /^(["'])[\s\S]*\1$/u.test(plain) ? plain.slice(1, -1) : plain;
    });
    if (ends.length !== 2 || ends.some((end) => !end || /[\s(),]/u.test(end)))
      continue;
    const key = JSON.stringify(ends);
    const line = source.slice(0, call.offset).split(/\r\n?|\n/u).length;
    const previous = seen.get(key);
    if (previous !== undefined)
      throw new EngineError(
        "c4-repeated-relation",
        `source.line${line}`,
        `${line}行目の ${ends[0]} → ${ends[1]} は${previous}行目と始点・終点が重複しています。公式C4描画で先の関係が失われるため、この原稿の呼出し順を保持できません。`,
      );
    seen.set(key, line);
  }
}

/** The C4 renderer reads its public layout statement. Keep an authored row
 * count and otherwise offer a bounded row width as a paper-fit alternative. */
export function c4CompactSource(source: string, columns = 2) {
  if (
    c4Calls(source).some(
      (call) => call.name.toLowerCase() === "updatelayoutconfig",
    )
  )
    return source;
  return `${source}\nUpdateLayoutConfig($c4ShapeInRow="${columns}", $c4BoundaryInRow="1")`;
}

/** Resolve explicit caption offsets against visible captions, never SVG order.
 * Colour-only styling does not constrain position. Duplicate visible captions
 * are all protected; an unrecognised expression or unmatched target retains the
 * former whole-diagram protection instead of moving an authored caption. */
export function c4CaptionLocks(
  source: string,
  captions: readonly (readonly string[])[],
): Set<number> | undefined {
  const withoutComments = (value: string) =>
    value
      .replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|%%[^\r\n]*/gu, (token) =>
        token.startsWith("%%") ? "" : token,
      )
      .trim();
  const calls = c4Calls(source).map((call) => ({
    ...call,
    args: call.args.map(withoutComments),
  }));
  const positioned = calls.filter(
    (call) =>
      call.name.toLowerCase() === "updaterelstyle" &&
      call.args.slice(2).some((argument, i) => {
        if (/^\$(?:textColor|lineColor)\s*=/iu.test(argument)) return false;
        return i >= 2 || argument.startsWith("$");
      }),
  );
  const locked = new Set<number>();
  if (!positioned.length) return locked;
  const plain = (argument: string | undefined) => {
    if (argument === undefined) return "";
    const match = /^(["'])([^\\]*?)\1$/u.exec(argument);
    if (!match) return undefined;
    const value = match[2].replace(/<br\s*\/?\s*>/giu, "");
    return /[<>&]/u.test(value) ? undefined : value;
  };
  const alias = (argument: string | undefined) => {
    if (!argument) return undefined;
    const value = withoutComments(argument);
    const name = /^["']/u.test(value) ? plain(value) : value;
    return name && /^[\p{L}\p{N}_-]+$/u.test(name) ? name : undefined;
  };
  const key = (runs: readonly string[]) =>
    JSON.stringify(runs.map((run) => run.replace(/\s/gu, "")));
  const relations = calls.filter((call) =>
    /^(?:BiRel|Rel(?:Index|_\w+)?)$/iu.test(call.name),
  );
  for (const style of positioned) {
    const from = alias(style.args[0]),
      to = alias(style.args[1]);
    if (!from || !to) return;
    const matches = relations.filter((relation) => {
      const offset = relation.name.toLowerCase() === "relindex" ? 1 : 0;
      return (
        alias(relation.args[offset]) === from &&
        alias(relation.args[offset + 1]) === to
      );
    });
    if (matches.length !== 1) return;
    const relation = matches[0];
    const offset = relation.name.toLowerCase() === "relindex" ? 1 : 0;
    const label = plain(relation.args[offset + 2]),
      technology = plain(relation.args[offset + 3]);
    if (label === undefined || technology === undefined) return;
    const target = key([
      ...(label ? [label] : []),
      ...(technology ? [`[${technology}]`] : []),
    ]);
    const indices = captions.flatMap((runs, i) =>
      key(runs.filter((run) => run.trim())) === target ? [i] : [],
    );
    if (!indices.length) return;
    for (const index of indices) locked.add(index);
  }
  return locked;
}
