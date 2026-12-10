# RC40 focused implementation evidence

The candidate adds an explicit staggered layout for supported three-table LR branches and a measured width explanation for refused separate-rank attempts. The existing default policy remains `separate`. This directory records successful implementation-focused validation; complete release acceptance is a separate next step.

Tested source: [`2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b`](https://github.com/surimono-app/zugumi/commit/2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b), tree `09fde67c763e1ce6792a0d2633f4aa590ad8c4d1`. The `zugumi.js` SHA256 is `c8568c4f26cccd5f10603c4e2f2de2a399c1e9c7481a265f66dc104081913c43`. Evidence-only follow-up commits do not change this tested source identity.

## Features

`erRankPolicy: 'staggered'` allows eligible three-table LR branches to use separate vertical bands while preserving source-owned LR centers, side ports, relationships, cardinalities and complete records. Physical font floors, unbroken identifiers, paint ownership and clearances remain acceptance constraints. Fixed fitting, explicit or required padding and unsupported structures retain their preceding separate-policy result. Omitting the option or selecting `separate` preserves the existing policy.

Optional `nativeLayout.trials[].erWidthBudget` metadata explains a measured, refused **separate-rank attempt**. A later staggered attempt may succeed while retaining that earlier explanation. The measured shortfall is specific to its attempted layout model and does not prove that every layout for the source is impossible.

## Measured results

The independent reader accepted one complete 36-stage focused run: **1,224 public conditions and 1,580 direct controls** across Chromium and WebKit. Each browser completed 18 stages. The selected A5 examples compare current separate controls with explicit staggered output; dimensions below are physical points.

| Browser | Requested body floor, pt | Separate width × height, pt | Staggered width × height, pt | Measured staggered body, pt |
| --- | ---: | ---: | ---: | ---: |
| Chromium | 8 | 501.014 × 125.333 | 316.174 × 365.439 | 9.000 |
| Chromium | 10 | 612.120 × 149.999 | 334.407 × 381.940 | 10.000 |
| WebKit | 8 | 498.042 × 125.396 | 315.705 × 365.508 | 9.000 |
| WebKit | 10 | 609.278 × 150.070 | 333.938 × 382.055 | 10.000 |

All four selected separate controls overflow the A5 body; all four corresponding staggered outputs fit. The eight exact saved PNGs were visually reviewed, and the observations are bound to their SHA256 values in `visual-review.json`. The selected SVG/PNG bytes and measurements are recorded in `selected-examples/metrics.json`. Visual inspection supplements the physical measurements and saved-SVG checks.

## Evidence

| Record | Result and scope |
| --- | --- |
| `source-gates-summary.json` | Six gates passed; 972 Bun tests, 21,357 assertions and 1,159 selected Python tests. The 47 historical Python exclusions were not run. Lint reported 26 warnings and 22 informational diagnostics, with no errors. |
| `default-equivalence-summary.json` and `.md` | 100 conditions against starting candidate `8889bc7`; 200 SVGs saved and reopened. Existing default output and metadata were preserved within the documented normalization and measurement rules; only the new width-budget metadata was excluded from metadata equality. |
| `focused-verification.json` | Independent verification of the successful 36-stage run, its frozen source/runtime inputs, stage receipts and every saved evidence file. |
| `focused-execution-history.json` | The first two attempts remain failed after 8 and 3 completed stages. Only the third complete run is accepted; earlier partial passes are not added to it. The failure causes remain unestablished. |
| `asset-restoration-summary.json` | Fresh retrieval of the project reference file failed. A pre-existing local archive matched the pinned SHA256 `f0743fe2b8ce49382f38930e4f30b35100d0f121a61562145d8564fbd797d137`; all 1,517 listed entries and the extracted copy were verified. Pinned tools, Japanese font faces and reference rebuilds are recorded. |
| `prototype-four-table/` | Selected experimental evidence and reproduction sources, with a byte-verified manifest. Four-table staggered layout is outside the shipping policy. |
| `width-budget-examples.json` | Selected breakdowns of refused `separate-horizontal-ranks` attempts, extracted from the accepted frozen receipts. They do not state the final drawing's minimum required width or prove general impossibility. |


The third focus run used the same frozen source, assertions and stage plan. It followed lossless archival of interrupted evidence and reuse of an identical dependency cache. A supported 60,000 ms browser timeout was used. Fresh reads of the first failed SVG and later memory monitoring are diagnostic observations; they do not establish why either earlier browser operation failed.

## Limits

The production staggered policy is restricted to supported three-table inputs. The four-table experiment retains its original Chromium 9 pt strict marker-sample failure. A separate measured-port construction passes that strict sample comparison for the tested input, but continuous marker-local clipping edges still differ by approximately 0.000015259 SVG units. The proposed width-phase increment was clamped by the existing shaper and was not exercised as a distinct construction. Production tolerances and graph support were not broadened by that experiment.

This selection preserves compact summaries, exact representative images and the scoped prototype evidence. Full raw receipts, logs and inventories remain at their recorded temporary or archived locations. Physical printing, macOS WKWebView and a cold installation are not claimed.

## Next exchange

Complete acceptance still requires the **86-stage release gate, 1,440-SVG catalogue and 80-page PDF report**. `main` integration and the shared Site update follow successful acceptance; neither is included in these records. The 13-file distribution pack is required only for a formal release or an explicit request, and is not part of the normal second exchange.
