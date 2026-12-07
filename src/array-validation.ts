/** Capture every own array slot once, without host iterators, copy methods or
 * species constructors. Validation and later use then see the same values. */
export function captureDenseArray(
  value: unknown,
  accepts: (item: unknown) => boolean = () => true,
): unknown[] | undefined {
  try {
    if (!Array.isArray(value)) return;
    const length = value.length;
    // Reject large sparse inputs without walking their declared length.
    // Extra properties cannot conceal a missing index in the check below.
    if (Object.getOwnPropertyNames(value).length - 1 < length) return;
    const captured: unknown[] = [];
    for (let index = 0; index < length; index += 1) {
      if (!Object.hasOwn(value, index)) return;
      const item: unknown = value[index];
      if (!accepts(item)) return;
      captured.push(item);
    }
    return value.length === length ? captured : undefined;
  } catch {
    // An unreadable host accessor is an invalid inventory or policy.
    return;
  }
}

export function denseArrayEvery(
  value: unknown,
  accepts: (item: unknown) => boolean,
): boolean {
  return captureDenseArray(value, accepts) !== undefined;
}
