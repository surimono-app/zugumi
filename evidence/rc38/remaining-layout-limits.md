# RC38 measured results and remaining limits

RC38 improves recognized sequence self-message spacing under theme changes and
adds a bounded vertical-spacing fallback for exactly three plain ER tables whose
attributes all have nonblank descriptive comments and complete identifiers.
The measurements below come from the completed RC38 acceptance records and the
saved drawings selected for the report. Paper fit, measured contacts, type size
and horizontal/vertical cell clearance are separate results.

## Selected saved drawings

| Specimen | Engine | Paper | Final size (pt) | Measured minimum type (pt) | Fits | Measured change |
|---|---|---|---:|---:|---|---|
| self-benigara | chromium | A4 | 494.108 × 421.500 | 12.000 | yes | message contacts 0 → 0; caption contacts 0; word splits 0 |
| self-benigara | chromium | A5 | 316.336 × 349.500 | 9.250 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-benigara | webkit | A4 | 494.062 × 421.500 | 12.000 | yes | message contacts 0 → 0; caption contacts 0; word splits 0 |
| self-benigara | webkit | A5 | 315.961 × 349.500 | 9.250 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | chromium | A4 | 494.108 × 404.250 | 12.000 | yes | message contacts 0 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | chromium | A5 | 316.336 × 322.500 | 9.250 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | webkit | A4 | 494.062 × 404.250 | 12.000 | yes | message contacts 0 → 0; caption contacts 0; word splits 0 |
| self-authored-frame | webkit | A5 | 315.961 × 322.500 | 9.250 | yes | message contacts 4 → 0; caption contacts 0; word splits 0 |
| er-unbroken-auto | chromium | A4 | 510.236 × 237.749 | 8.999 | yes | vertical gutter 2.249 → 2.249 pt; horizontal gutter 2.071 pt |
| er-unbroken-auto | chromium | A5 | 334.488 × 221.444 | 8.132 | yes | vertical gutter -0.364 → 1.988 pt; horizontal gutter 0.141 pt |
| er-unbroken-auto | webkit | A4 | 508.723 × 237.791 | 9.000 | yes | vertical gutter 2.238 → 2.238 pt; horizontal gutter 2.250 pt |
| er-unbroken-auto | webkit | A5 | 334.488 × 222.037 | 8.159 | yes | vertical gutter -0.336 → 2.016 pt; horizontal gutter 0.408 pt |

Measured ER type is the minimum saved cell type, while the report also retains
the native renderer's reported minimum. The values can differ slightly after
physical scaling. Neither identifier splitting nor smaller type is counted as
the vertical-spacing repair.

## Retained sequence keyword-tab clearance

The A4 visual review separately observed the descender of the keyword `loop`
at the lower tab rule in the two selected sequence specimens from both engines.
The table below binds that retained limitation to the exact before/after
manuscripts, requests and saved SVG measurements. `fragmentTabInsetPt` measures
the minimum fragment-tab inset; negative values report text bounds extending
beyond a tab edge. Message-ink and condition-caption contact counts do not
measure keyword-to-tab-border clearance, so their zero values do not resolve
this separate limitation.

| Exact selected condition | Engine | Tab inset RC37 (pt) | Tab inset RC38 (pt) | Retained | Message contacts RC37 → RC38 | Condition-caption contacts RC37 → RC38 |
|---|---|---:|---:|---|---:|---:|
| self-tight-benigara-scale-100-A4-auto | chromium | -1.957126638 | -1.957126638 | yes | 0 → 0 | 0 → 0 |
| self-tight-benigara-scale-100-A4-auto | webkit | -1.968750000 | -1.968750000 | yes | 0 → 0 | 0 → 0 |
| self-authored-frame-benigara-scale-100-A4-auto | chromium | -1.957126638 | -1.957126638 | yes | 0 → 0 | 0 → 0 |
| self-authored-frame-benigara-scale-100-A4-auto | webkit | -1.968750000 | -1.968750000 | yes | 0 → 0 | 0 → 0 |

Full precision, source/SVG hashes and complete requests are retained in
`verification.json` under `retainedSelectedSequenceTabInsets`. This release does
not claim to repair the existing keyword-tab contact.

## Automatic sequence controls with remaining contacts or overflow

| Exact condition | Engine | Message contacts RC37 → RC38 | Caption contacts | Final size (pt) | Fits |
|---|---|---:|---:|---:|---|
| self-tight-sumikei-scale-075-A5-auto | chromium | 6 → 6 | 0 | 331.053 × 314.438 | yes |
| self-tight-sumikei-scale-125-A5-auto | chromium | 4 → 4 | 0 | 334.488 × 387.222 | yes |
| self-tight-benigara-scale-075-A5-auto | chromium | 6 → 6 | 0 | 334.488 × 298.781 | yes |
| self-tight-benigara-scale-125-A5-auto | chromium | 4 → 4 | 0 | 334.488 × 389.554 | yes |
| self-tight-sumikei-scale-075-A5-auto | webkit | 6 → 6 | 0 | 331.053 × 314.438 | yes |
| self-tight-sumikei-scale-125-A5-auto | webkit | 4 → 4 | 0 | 334.488 × 387.795 | yes |
| self-tight-benigara-scale-075-A5-auto | webkit | 6 → 6 | 0 | 334.488 × 298.781 | yes |
| self-tight-benigara-scale-125-A5-auto | webkit | 4 → 4 | 0 | 334.488 × 390.083 | yes |

A successful fit result does not make a drawing free of contacts. Fixed layout
and explicit padding remain authored controls; they are not counted as automatic
repairs. Unsupported geometry, source membership changes, new contacts, or
unproved frame containment cause the optional candidate to restore the previous
drawing. No claim is made that every theme, scale or manuscript is repaired.

## ER horizontal clearance and paper limits

| Exact condition | Engine | Requested scale | Font floor (pt) | Vertical gutter (pt) | Horizontal gutter (pt) | Final size (pt) | Fits |
|---|---|---:|---:|---:|---:|---:|---|
| unbroken-auto-A5-auto | chromium | 1 | 8 | 1.988 | 0.141 | 334.488 × 221.444 | yes |
| unbroken-lr-A5-auto | chromium | 1 | 8 | 2.585 | 0.044 | 421.556 × 182.928 | no |
| unbroken-tb-A5-auto | chromium | 1 | 8 | 1.988 | 0.141 | 334.488 × 221.444 | yes |
| unbroken-limit-A4-auto | chromium | 1 | 8 | not measurable | not measurable | 1161.404 × 56.400 | no |
| unbroken-limit-A5-auto | chromium | 1 | 8 | not measurable | not measurable | 1105.003 × 78.000 | no |
| unbroken-auto-A5-auto-option-22 | chromium | 1 | 10 | 2.731 | 0.447 | 405.964 × 271.260 | no |
| unbroken-auto-A5-auto-option-23 | chromium | 0.8 | 8 | 2.010 | -0.063 | 334.488 × 218.787 | yes |
| unbroken-auto-A5-auto | webkit | 1 | 8 | 2.016 | 0.408 | 334.488 × 222.037 | yes |
| unbroken-lr-A5-auto | webkit | 1 | 8 | 2.576 | 0.400 | 420.198 × 182.869 | no |
| unbroken-tb-A5-auto | webkit | 1 | 8 | 2.016 | 0.408 | 334.488 × 222.037 | yes |
| unbroken-limit-A4-auto | webkit | 1 | 8 | not measurable | not measurable | 1161.014 × 55.612 | no |
| unbroken-limit-A5-auto | webkit | 1 | 8 | not measurable | not measurable | 1104.223 × 77.217 | no |
| unbroken-auto-A5-auto-option-22 | webkit | 1 | 10 | 2.714 | 0.438 | 403.428 × 271.003 | no |
| unbroken-auto-A5-auto-option-23 | webkit | 0.8 | 8 | 2.039 | 0.337 | 334.488 × 219.385 | yes |

A negative gutter denotes measured overlap. The fallback applies to the verified
three-table layout with a descriptive comment on every attribute. It preserves horizontal
positions, column widths and whole rows; improved vertical clearance does not
certify or repair horizontal clearance. An authored LR arrangement may still
exceed the paper width. A larger explicit type floor can preserve overflow.
An incomplete measurement is retained as a diagnostic control, not reported as
a successful clearance measurement.

## Complete retained catalogue

- chromium: 360 manuscripts; 720 A4/A5 conditions; 0 regressions; 0 new clean passes; 4 retained diagnostic conditions.
- webkit: 360 manuscripts; 720 A4/A5 conditions; 0 regressions; 0 new clean passes; 4 retained diagnostic conditions.

| Engine | Catalogue case | Paper | Fits | Final measured size (pt) | Diagnostic codes |
|---|---|---|---|---:|---|
| chromium | sequence-orientation-unsupported | A4 | None | not measurable × not measurable | native-orientation-unsupported |
| chromium | sequence-orientation-unsupported | A5 | None | not measurable × not measurable | native-orientation-unsupported |
| chromium | er-fit-unbroken-lr | A4 | False | 1161.398 × 56.391 | paper.overflow |
| chromium | er-fit-unbroken-lr | A5 | False | 1104.996 × 78.000 | paper.overflow |
| webkit | sequence-orientation-unsupported | A4 | None | not measurable × not measurable | native-orientation-unsupported |
| webkit | sequence-orientation-unsupported | A5 | None | not measurable × not measurable | native-orientation-unsupported |
| webkit | er-fit-unbroken-lr | A4 | False | 1161.012 × 55.605 | paper.overflow |
| webkit | er-fit-unbroken-lr | A5 | False | 1104.223 × 77.215 | paper.overflow |

Unsupported auto-orientation results and measured overflow are kept distinct in
the verification JSON. All earlier repair stages retain their original pinned
baselines; passing an older control is not a new RC38 improvement.

## Verification scope and continuation

The current-source gate records 889 successful Python tests
and 47 explicitly excluded historical methods.
10 original immutable inputs remain unavailable;
the historical suite and original full history are not represented as recovered.
Linux Chromium/WebKit and twelve digital PDF pages were checked. Native macOS
WKWebView and a physical printer were not checked. Continue with the pinned
browser/font setup and a fresh acceptance directory for any further layout change.
