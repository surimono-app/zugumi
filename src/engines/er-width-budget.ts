import {
  type ErWidthBudget,
  type ErWidthBudgetCorridor,
  type ErWidthBudgetTable,
  makeErWidthBudget,
} from "../native-er-width-budget";
import type { PaperInput } from "../paper";
import { nativeLabelWordWidth } from "./class-reflow";
import type { ErTable } from "./er-reflow";

/** Read an already refused minimum-width trial. Callers must recheck source
 * identity after these measurements and restore the original SVG before
 * publishing the record. Nothing in this helper accepts a layout. */
export function measureErWidthBudget(
  source: string,
  paper: PaperInput,
  requestedMinFontSizePt: number,
  topology: ErWidthBudget["topology"],
  tables: ErTable[],
  rankForTable: number[],
  corridors: ErWidthBudgetCorridor[],
): ErWidthBudget | undefined {
  const pt = 0.75 * paper.plannedScale;
  const measuredTables: ErWidthBudgetTable[] = tables.map((table, index) => {
    const fonts: ErWidthBudgetTable["fonts"] = [];
    for (const [cell, role] of [
      [table.title, "heading"],
      ...table.rows.flat().map((cell) => [cell, "body"] as const),
    ] as const) {
      if (!cell.text.textContent?.trim()) continue;
      const leaves = [
        ...cell.text.querySelectorAll<SVGTSpanElement>("tspan"),
      ].filter((element) => !element.children.length && element.textContent);
      for (const element of leaves.length ? leaves : [cell.text]) {
        const style = getComputedStyle(element);
        const font = {
          family: style.fontFamily,
          sizePt: Number.parseFloat(style.fontSize) * pt,
          weight: style.fontWeight,
          style: style.fontStyle,
          role,
        };
        if (
          !fonts.some((entry) => JSON.stringify(entry) === JSON.stringify(font))
        )
          fonts.push(font);
      }
    }
    const wordWidths = [table.title, ...table.rows.flat()].map((cell) =>
      cell.data
        ? nativeLabelWordWidth(cell.data)
        : cell.text.textContent?.trim()
          ? cell.text.getBBox().width
          : 0,
    );
    if (!wordWidths.every((width) => Number.isFinite(width) && width >= 0))
      throw Error("ER width-budget word measurement unavailable");
    return {
      name: table.title.text.textContent ?? "",
      rank: rankForTable[index],
      minimumWidthPt: table.width * pt,
      wholeWordMinimumPt: Math.max(...wordWidths) * pt,
      records: table.rows.map((row) => ({
        type: row[0].text.textContent ?? "",
        name: row[1].text.textContent ?? "",
        keys: (row[2].text.textContent ?? "").replace(/\s+/gu, ""),
        comment: row[3].text.textContent ?? "",
      })),
      fonts,
    };
  });
  return makeErWidthBudget({
    topology,
    source,
    plannedScale: paper.plannedScale,
    requestedMinFontSizePt,
    measuredMinBodyPt: Math.min(
      ...measuredTables.flatMap((table) =>
        table.fonts
          .filter((font) => font.role === "body")
          .map((font) => font.sizePt),
      ),
    ),
    tables: measuredTables,
    corridors: corridors.map((corridor) => ({
      index: corridor.index,
      minimumWidthPt: corridor.minimumWidthPt * pt,
      policyMinimumPt: corridor.policyMinimumPt * pt,
      captionMinimumPt: corridor.captionMinimumPt * pt,
      markerMinimumPt: corridor.markerMinimumPt * pt,
    })),
    outerAllowancePt: 21 * pt,
    availableWidthPt: paper.widthPt,
  });
}
