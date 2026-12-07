# RC37 measured results, retained limits and continuation scope

RC37 improves complete self-message labels and isolated ER comment layout only
when the final saved SVG satisfies the preserved source, geometry and readability
contract. The table below comes from the exact accepted pairs used by the report.
Fit is a physical paper result; it does not imply universal collision-free layout.

## Selected saved drawings

| Specimen | Drawing engine | Paper | Final size (pt) | Minimum type (pt) | Fits | Measured detail |
|---|---|---|---:|---:|---|---|
| self-tight | chromium | A4 | 494.108 × 432.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-tight | chromium | A5 | 334.367 × 349.500 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| self-tight | webkit | A4 | 494.062 × 432.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-tight | webkit | A5 | 333.992 × 349.500 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| self-markers | chromium | A4 | 494.108 × 432.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-markers | chromium | A5 | 334.367 × 349.500 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| self-markers | webkit | A4 | 494.062 × 432.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-markers | webkit | A5 | 333.992 × 349.500 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | chromium | A4 | 494.108 × 414.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | chromium | A5 | 334.367 × 311.250 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | webkit | A4 | 494.062 × 414.750 | 12.000 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | webkit | A5 | 333.992 × 311.250 | 9.000 | yes | message contacts 5 → 0; caption contacts 0; word splits 0 |
| audit-table | chromium | A4 | 391.374 × 253.312 | 9.000 | yes | comment rows 8 → 8; cell clearance 5.044 pt |
| audit-table | chromium | A5 | 313.997 × 274.994 | 9.000 | yes | comment rows 24 → 16; cell clearance 2.100 pt |
| audit-table | webkit | A4 | 390.949 × 253.418 | 9.000 | yes | comment rows 8 → 8; cell clearance 5.044 pt |
| audit-table | webkit | A5 | 313.324 × 275.022 | 9.000 | yes | comment rows 24 → 16; cell clearance 2.238 pt |
| event-log | chromium | A4 | 444.237 × 146.062 | 9.000 | yes | comment rows 4 → 4; cell clearance 5.044 pt |
| event-log | chromium | A5 | 313.737 × 153.458 | 9.000 | yes | comment rows 12 → 8; cell clearance 2.029 pt |
| event-log | webkit | A4 | 443.449 × 146.121 | 9.000 | yes | comment rows 4 → 4; cell clearance 5.044 pt |
| event-log | webkit | A5 | 312.949 × 153.478 | 8.999 | yes | comment rows 11 → 8; cell clearance 2.238 pt |

The self-message candidate keeps each source word and authored line intact. It
requires recognized participant, activation, frame and marker geometry and rejects
new contacts. Fixed layout and explicit padding retain their preceding contract.
The ER width candidate applies to one plain, unconnected table. It must reduce
comment rows and height without reducing type, violating cell clearance, changing
keys/records, or changing authored direction. Connected tables and authored comment
line breaks remain outside this additional candidate's scope.

Language metadata now accompanies a saved SVG when the measured document supplies
a language context. This preserves that context when reopened with the same fonts;
it does not bundle system fonts or establish rendering equivalence on an untested
platform. The A4/A5 language comparison and its direct DOM controls are formal
acceptance stages, separate from the five selected proof specimens.

## Complete retained catalogue

- chromium: 360 manuscripts, 720 A4/A5 conditions, 4 conditions retain diagnostics; 0 measured regressions.
- webkit: 360 manuscripts, 720 A4/A5 conditions, 4 conditions retain diagnostics; 0 measured regressions.

The following unbroken-identifier catalogue cases still exceed their paper body.
RC37 does not shorten identifiers or silently change their authored direction.

| Drawing engine | Catalogue case | Paper | Final size (pt) | Minimum type (pt) |
|---|---|---|---:|---:|
| chromium | er-fit-unbroken-lr | A4 | 1161.398 × 56.391 | 7.999 |
| chromium | er-fit-unbroken-lr | A5 | 1104.996 × 78.000 | 8.000 |
| webkit | er-fit-unbroken-lr | A4 | 1161.012 × 55.605 | 7.999 |
| webkit | er-fit-unbroken-lr | A5 | 1104.223 × 77.215 | 8.000 |

The final `development-*.json` and `catalogue-comparison-*.json` records identify
every retained diagnostic. Earlier RC36 supplemental candidate-retention and host
studies remain historical evidence; they are not new RC37 executions.

Native macOS WKWebView and physical-printer acceptance have not been performed.
The original unavailable history inputs and the 47 explicitly excluded historical
Python methods remain outside the current-source gate. Continue with the pinned
browser/font setup and a new output directory for any further layout change.

## Additional reviewed release notes

## RC37 improvements and retained limits

### Self-message labels

The standard `self-tight`, `self-markers` and `self-authored-frame` specimens now have zero measured message-label contacts with lifelines or activation boxes in all 12 combinations of A4/A5 and Chromium/WebKit. These results use automatic paper fit, the `sumikei` theme, planned scale 1 and no explicit padding. Contacts fall from four to zero on A4 and from five to zero on A5. The complete identifiers, event order, markers, activation intervals and frame membership are preserved. The drawings fit their requested paper, with approximately 12 pt text on A4 and 9 pt on A5.

The following automatic-layout controls retain their preceding drawing and contacts in both engines:

| Condition | Message contacts before → after |
|---|---:|
| A5, `benigara` theme | 4 → 4 |
| A5, planned scale 0.75 | 6 → 6 |
| A5, planned scale 1.25 | 4 → 4 |
| A4, explicitly authored message rows | 6 → 6 |
| A5, explicitly authored message rows | 7 → 7 |

These controls fit the paper but are not contact-free. Condition-caption contacts are a separate measurement and remain zero in these controls. Fixed layout and explicit padding also retain the preceding drawing. The improved authored frame-condition specimen does not establish that explicitly authored message rows have been repaired.

### Shorter isolated ER tables on A5

The additional width candidate uses available horizontal room to reduce wrapped comment rows while retaining approximately 9 pt text. All four A5 results below fit the paper. Heights are physical points at the delivered SVG size.

| Specimen | Chromium height, RC36 → RC37 | WebKit height, RC36 → RC37 |
|---|---:|---:|
| `audit-table` | 377.317 → 274.994 pt; 27.12% shorter | 377.364 → 275.022 pt; 27.12% shorter |
| `event-log` | 203.215 → 153.458 pt; 24.48% shorter | 191.101 → 153.478 pt; 19.69% shorter |

Audit-table comment rows fall from 24 to 16 in both engines. Event-log comment rows fall from 12 to 8 in Chromium and from 11 to 8 in WebKit. The A4 specimens retain their prior dimensions and row counts. Connected tables, authored comment breaks, fixed layout and explicit padding remain protected conditions.

The separate `unbroken-name-A5-auto` control remains unchanged. It fits the paper, but its measured minimum top cell clearance is still negative: −0.364 pt in Chromium and −0.336 pt in WebKit. It is not a repaired internal-clearance result. Paper fit alone does not establish that text is clear of table borders, lifelines or activation boxes.

### Language context in saved SVGs

Saved SVGs retain the effective language inherited during layout. In the Benigara audit-table comparisons, live and reopened glyph measurements now agree for A4 and A5 in both engines. The 12 language controls per engine preserve explicit, empty and XML language declarations and nested overrides. This does not imply identical glyph measurements across different browser engines.

### Earlier WebKit process failure

An earlier WebKit browser-API run passed 25 checks before `Page.goto` reported `Page crashed` while opening the comparison screen. An isolated replay using the identical frozen source and core passed all 26 checks. The cause of the earlier crash remains unestablished; neither an OOM kill nor a reproducible product defect was demonstrated. The failed receipt remains preserved as a failure.

A subsequent complete run on the same frozen source passed all 56 stages, including all 26 WebKit browser-API checks and both 720-condition catalogue comparisons. This new complete receipt is the RC37 acceptance result; the isolated replay is not substituted for a missing stage. The earlier crash remains recorded separately.
