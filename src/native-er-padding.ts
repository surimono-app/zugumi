/** Stretch only the coordinates of a recognized native relationship path.
 * Its marker definition and stroke remain unchanged. A positive common
 * vertical scale preserves the route topology and endpoint ordering. */
export function stretchErPathY(path: string, scale: number, offset: number) {
  if (
    !Number.isFinite(scale) ||
    scale < 1 ||
    scale > 2 ||
    !Number.isFinite(offset) ||
    Math.abs(offset) > 1e7 ||
    path.length > 8192
  )
    return;
  const tokens = path.match(
    /[MLQC]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:e[-+]?\d+)?/gu,
  );
  if (
    !tokens?.length ||
    path
      .replace(/[MLQC]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:e[-+]?\d+)?/gu, "")
      .replace(/[\s,]/gu, "")
  )
    return;
  const output: string[] = [];
  let index = 0;
  while (index < tokens.length) {
    const command = tokens[index++];
    const count =
      command === "M" || command === "L"
        ? 2
        : command === "Q"
          ? 4
          : command === "C"
            ? 6
            : 0;
    if (!count || (output.length === 0) !== (command === "M")) return;
    const values = tokens.slice(index, index + count).map(Number);
    if (
      values.length !== count ||
      values.some((value) => !Number.isFinite(value) || Math.abs(value) > 1e7)
    )
      return;
    output.push(
      command +
        values
          .map((value, i) =>
            i % 2 ? (value + offset) * scale - offset : value,
          )
          .join(","),
    );
    index += count;
  }
  return output.length > 1 ? output.join(" ") : undefined;
}
