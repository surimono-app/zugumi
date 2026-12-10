/** A measured refusal of the existing stacked-record rank allocator. This is
 * a trial at its stated font and host scale, not a universal layout lower bound
 * or a measurement of the selected final SVG. All lengths are physical pt. */
export interface ErWidthBudget {
  version: 1;
  model: "separate-horizontal-ranks";
  scope: "refused-stacked-record-trial";
  topology: "three-table-branch" | "four-table-continuation";
  source: string;
  direction: "LR";
  units: "pt";
  plannedScale: number;
  requestedMinFontSizePt: number;
  measuredMinBodyPt: number;
  tables: ErWidthBudgetTable[];
  ranks: { index: number; tableNames: string[]; minimumWidthPt: number }[];
  corridors: ErWidthBudgetCorridor[];
  outerAllowancePt: number;
  availableWidthPt: number;
  requiredWidthPt: number;
  shortfallPt: number;
}

export interface ErWidthBudgetTable {
  name: string;
  rank: number;
  minimumWidthPt: number;
  /** Largest legal word segment used by the unchanged record shaper. */
  wholeWordMinimumPt: number;
  records: { type: string; name: string; keys: string; comment: string }[];
  /** Computed fonts of the measured source-matched text runs. */
  fonts: {
    family: string;
    sizePt: number;
    weight: string;
    style: string;
    role: "heading" | "body";
  }[];
}

export interface ErWidthBudgetCorridor {
  index: number;
  minimumWidthPt: number;
  policyMinimumPt: number;
  captionMinimumPt: number;
  markerMinimumPt: number;
}

export type ErWidthBudgetInput = Pick<
  ErWidthBudget,
  | "topology"
  | "source"
  | "plannedScale"
  | "requestedMinFontSizePt"
  | "measuredMinBodyPt"
  | "tables"
  | "corridors"
  | "outerAllowancePt"
  | "availableWidthPt"
>;

/** Internal observer invoked only after a refused mutation was fully restored. */
export interface ErWidthBudgetObserver {
  requestedMinFontSizePt: number;
  record: (budget: ErWidthBudget) => void;
}

/** Assemble finite, complete measurements without interpreting refusal as proof
 * that a different arrangement or a different physical type size cannot fit. */
export function makeErWidthBudget(
  input: ErWidthBudgetInput,
): ErWidthBudget | undefined {
  const count = input.topology === "three-table-branch" ? 3 : 4;
  const rankCount = count - 1;
  const positive = (value: number) => Number.isFinite(value) && value > 0;
  const nonnegative = (value: number) => Number.isFinite(value) && value >= 0;
  if (
    !["three-table-branch", "four-table-continuation"].includes(
      input.topology,
    ) ||
    !input.source.trim() ||
    input.tables.length !== count ||
    input.corridors.length !== rankCount - 1 ||
    ![
      input.plannedScale,
      input.measuredMinBodyPt,
      input.outerAllowancePt,
      input.availableWidthPt,
    ].every(positive) ||
    !Number.isFinite(input.requestedMinFontSizePt) ||
    input.requestedMinFontSizePt < 7 ||
    input.requestedMinFontSizePt > 12 ||
    input.measuredMinBodyPt + 1e-5 < input.requestedMinFontSizePt ||
    new Set(input.tables.map((table) => table.name)).size !== count
  )
    return;
  for (const table of input.tables) {
    if (
      !table.name ||
      !Number.isInteger(table.rank) ||
      table.rank < 0 ||
      table.rank >= rankCount ||
      !positive(table.minimumWidthPt) ||
      !nonnegative(table.wholeWordMinimumPt) ||
      table.wholeWordMinimumPt > table.minimumWidthPt + 1e-5 ||
      !table.records.length ||
      table.records.some((record) => !record.type || !record.name) ||
      !table.fonts.some((font) => font.role === "body") ||
      table.fonts.some(
        (font) =>
          !font.family ||
          !font.weight ||
          !font.style ||
          !["heading", "body"].includes(font.role) ||
          !positive(font.sizePt) ||
          font.sizePt + 1e-5 < input.requestedMinFontSizePt,
      )
    )
      return;
  }
  const measuredBody = Math.min(
    ...input.tables.flatMap((table) =>
      table.fonts
        .filter((font) => font.role === "body")
        .map((font) => font.sizePt),
    ),
  );
  if (Math.abs(measuredBody - input.measuredMinBodyPt) > 1e-5) return;
  const ranks = Array.from({ length: rankCount }, (_, index) => {
    const members = input.tables.filter((table) => table.rank === index);
    return {
      index,
      tableNames: members.map((table) => table.name),
      minimumWidthPt: Math.max(...members.map((table) => table.minimumWidthPt)),
    };
  });
  if (
    ranks.some((rank) => rank.tableNames.length !== (rank.index === 1 ? 2 : 1))
  )
    return;
  for (const [index, corridor] of input.corridors.entries()) {
    const components = [
      corridor.policyMinimumPt,
      corridor.captionMinimumPt,
      corridor.markerMinimumPt,
    ];
    if (
      corridor.index !== index ||
      !positive(corridor.minimumWidthPt) ||
      !components.every(nonnegative) ||
      Math.abs(corridor.minimumWidthPt - Math.max(...components)) > 1e-5
    )
      return;
  }
  const requiredWidthPt =
    ranks.reduce((sum, rank) => sum + rank.minimumWidthPt, 0) +
    input.corridors.reduce(
      (sum, corridor) => sum + corridor.minimumWidthPt,
      0,
    ) +
    input.outerAllowancePt;
  const shortfallPt = requiredWidthPt - input.availableWidthPt;
  if (!positive(requiredWidthPt) || !positive(shortfallPt)) return;
  return {
    ...input,
    version: 1,
    model: "separate-horizontal-ranks",
    scope: "refused-stacked-record-trial",
    direction: "LR",
    units: "pt",
    tables: input.tables.map((table) => ({
      ...table,
      records: table.records.map((record) => ({ ...record })),
      fonts: table.fonts.map((font) => ({ ...font })),
    })),
    ranks,
    corridors: input.corridors.map((corridor) => ({ ...corridor })),
    requiredWidthPt,
    shortfallPt,
  };
}
