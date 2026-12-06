/** Validate current metadata without permitting edits to source or identity. */
export function releaseOverrides(
  version: string,
  ids: Iterable<string>,
  value: unknown,
): Map<string, { caption?: string }> {
  const overlay = value as {
    schemaVersion?: number;
    version?: string;
    cases?: Record<string, Record<string, unknown>>;
  } | null;
  if (
    overlay?.schemaVersion !== 1 ||
    overlay.version !== version ||
    !overlay.cases ||
    typeof overlay.cases !== "object" ||
    Array.isArray(overlay.cases)
  )
    throw new Error(
      "Release metadata must identify the current package version",
    );
  const known = new Set(ids);
  const result = new Map<string, { caption?: string }>();
  for (const [id, changes] of Object.entries(overlay.cases)) {
    if (
      !known.has(id) ||
      !changes ||
      typeof changes !== "object" ||
      Array.isArray(changes) ||
      Object.keys(changes).some(
        (key) =>
          ![
            "caption",
            "expectedWarnings",
            "expectedDiagnostics",
            "allowPaperOverflow",
          ].includes(key),
      )
    )
      throw new Error(
        `Release metadata may change only known manuscript expectations: ${id}`,
      );
    if (changes.caption !== undefined && typeof changes.caption !== "string")
      throw new Error("Release captions must be strings");
    if (
      changes.allowPaperOverflow !== undefined &&
      (!Array.isArray(changes.allowPaperOverflow) ||
        changes.allowPaperOverflow.some(
          (paper) => paper !== "A4" && paper !== "A5",
        ))
    )
      throw new Error("Release overflow expectations must name A4 or A5");
    for (const field of ["expectedWarnings", "expectedDiagnostics"]) {
      const diagnostics = changes[field];
      if (
        diagnostics !== undefined &&
        (!diagnostics ||
          typeof diagnostics !== "object" ||
          Array.isArray(diagnostics) ||
          Object.entries(diagnostics).some(
            ([paper, codes]) =>
              !["A4", "A5"].includes(paper) ||
              !Array.isArray(codes) ||
              codes.some((code) => typeof code !== "string"),
          ))
      )
        throw new Error(
          "Release diagnostic expectations must contain paper-specific code lists",
        );
    }
    result.set(id, { caption: changes.caption as string | undefined });
  }
  return result;
}
