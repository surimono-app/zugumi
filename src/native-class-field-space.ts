import type { DiagramRequest } from "./contract";
import { stockTheme } from "./native-stock-a5-paint";
import { type PaperInput, paperPreset } from "./paper";
import type { ResolvedTheme } from "./theme/types";

const a5 = paperPreset("A5");

/** Only ordinary top-to-bottom declarations, two-token fields and named
 * associations. Unknown statements, modifiers or layout controls opt out. */
export function canPreserveReflowedClassSpaces(
  options: DiagramRequest,
  originalSource: string,
  paper: PaperInput,
  theme: ResolvedTheme,
  automatic: boolean,
) {
  if (
    !automatic ||
    originalSource !== options.source ||
    options.appearance !== undefined ||
    options.minFontSizePt !== undefined ||
    options.allowVerticalPagination !== undefined ||
    options.nativeOrientation !== undefined ||
    options.fillPaperHeight !== undefined ||
    options.paperFold !== undefined ||
    options.paperFoldWhen !== undefined ||
    options.paperFoldStyle !== undefined ||
    options.paperFoldLanes !== undefined ||
    options.erRankPolicy !== undefined ||
    paper.widthPt !== a5.widthPt ||
    paper.heightPt !== a5.heightPt ||
    paper.plannedScale !== 1
  )
    return false;
  const [header, direction, ...rows] = originalSource
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter(Boolean);
  if (
    header !== "classDiagram" ||
    direction !== "direction TB" ||
    !stockTheme(theme)
  )
    return false;
  let inside = false,
    fields = 0,
    relations = 0;
  for (const line of rows) {
    if (inside && line === "}") inside = false;
    else if (!inside && /^class [A-Za-z]\w* \{$/u.test(line)) inside = true;
    else if (inside && /^[+#~-][A-Za-z]\w* [A-Za-z]\w*$/u.test(line)) fields++;
    else if (
      !inside &&
      /^[A-Za-z]\w* --> [A-Za-z]\w* : [A-Za-z]\w*$/u.test(line)
    )
      relations++;
    else return false;
  }
  return !inside && fields > 0 && relations > 0;
}
