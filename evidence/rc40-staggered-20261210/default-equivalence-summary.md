# Default ER policy equivalence against the starting candidate

The 100 focused comparisons passed: 50 conditions in Chromium and the same 50 in WebKit. The candidate retained the existing default ER output and pre-existing metadata; the new width explanations were the only permitted metadata addition.

This record covers the omitted `erRankPolicy` option under explicit paper, fitting, direction and font requests. It is an exchange-1 regression result; complete release acceptance remains separate.

## Compared source and runtime

- Baseline: [8889bc74dd5bc28b7e9450afcea50c90b39f2580](https://github.com/surimono-app/zugumi/commit/8889bc74dd5bc28b7e9450afcea50c90b39f2580); tree `8e5df98f51c138e954c789f6e5cf2b017b2b0f0f`.
- Candidate: [2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b](https://github.com/surimono-app/zugumi/commit/2c4dfff95480cf2ac1bf33c8980a5efe76f6df1b); tree `09fde67c763e1ce6792a0d2633f4aa590ad8c4d1`.
- Both source checkouts matched their pinned commits for all TypeScript source, `package.json` and `bun.lock`.
- Each run checked all four baseline and candidate JavaScript outputs before and after execution.

| JavaScript output | Baseline SHA256 | Candidate SHA256 |
| --- | --- | --- |
| `zugumi.js` | `95922f382a667dfacc1d77198f6bae397e4bfc0d16eafbbbabfda8cced005160` | `c8568c4f26cccd5f10603c4e2f2de2a399c1e9c7481a265f66dc104081913c43` |
| `index.js` | `741394f3d0a32275efcefd9d2a3f4282f8fb48dce3b8e57b462d2e43ada42019` | `b8c87dd8894949d097996bef856a22661994ef44cb825cb9268d1ca7e20bfd8f` |
| `beautiful-1.1.3.js` | `42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8` | `42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8` |
| `surimono-bridge.js` | `0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5` | `0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5` |

## Results and scope

| Browser | Conditions | Saved/reopened SVGs | New width budgets | Result |
| --- | ---: | ---: | ---: | --- |
| Chromium 158.0.8127.0 | 50 | 100 / 100 | 13 | Passed |
| Webkit 26.5 | 50 | 100 / 100 | 13 | Passed |

All runs reported zero validation failures, page errors and external requests. The 200 saved SVG byte hashes were checked again when this summary was written.

- 16 conditions: three/four tables, A4/A5, 8/10 pt, automatic/fixed fitting.
- 16 conditions: the same table/paper/font combinations at placement scales 0.75 and 1.25.
- 6 protected conditions: explicit padding, mandatory theme padding and automatic direction comparison.
- 12 source controls: reversed direction, styled source and comments, on both paper sizes.

The comparison covers success/source preservation, fit, diagnostics, physical dimensions, complete text, table records and paint, captions, source-owned relationships and marker references, route measurements, font measurements, selected candidate and all pre-existing native trial metadata. Only `trials[].erWidthBudget` is removed before comparing the latter.

Numeric measurement comparisons use the existing 0.0001 tolerance. Complete SVG comparison normalizes generated IDs and references, only provably straight monotone cubic controls, and the known inherited Japanese host-language attribute. Source text, paint, ownership and other geometry remain in the comparison. The original SVG bytes are retained even when their noncanonical hashes differ.

Every saved SVG was reopened and its geometry attributes, tables/captions and physical font measurements were checked against the live drawing. The 26 width-budget records passed source, font, units, paper and arithmetic validation. Actual refused-trial snapshot verification belongs to the separate plain-branch and rank-width families. Timing and explicit staggered-policy behavior are outside this record.

## Source and measurement closure

- Baseline source input closure: 161 files; SHA256 `d0959654938884ba376d2404f9aff5273c95133135499db5f0cd85078c898a34`.
- Candidate source input closure: 165 files; SHA256 `6b46f448afcc5fed94672597966e7244e7a1a15bdc506efb0895ccb69e0d2ac6`.
- Measurement closure: 294 files; SHA256 `ac79603fb9a39902d050c07f4df4028f77c6fe5e2de620750c8fed005cd4edc8`. The browser inventories were identical and rechecked against the frozen files.
- Producer `tests/inspect_er_layout_width_budget_public.py`: SHA256 `93c8b1b78f44b8af0c0740bdb5ee7b8353f48959bda71e6dd2451bf5d5025fe3`.
- Source closure includes every `src/**/*.ts` file plus `package.json` and `bun.lock`. Closure hashes use sorted compact JSON of the complete relative-path/SHA256 map. The full measurement map remains in each receipt.
- Pinned Playwright 1.62.0 and the verified Japanese Noto Sans/Serif CJK faces were used. Font identities are retained in the JSON summary and receipts.

## Receipts and logs

### Chromium

- Receipt: `/tmp/zugumi-width-public-final-sequential-20261210/chromium/er-width-budget-public-chromium.json`.
- Receipt SHA256: `b10251257f2e42dd37874b249f3fa43de0bd80bc08fb75c50a2e599ba2f12ef5`.
- Standard-output log: `/tmp/zugumi-width-public-final-sequential-20261210/chromium.log`.
- Log SHA256: `3b8eead421b6cc9d900d264335edec0666de3f35aab8b973179dbc6211db3822`.

### Webkit

- Receipt: `/tmp/zugumi-width-public-final-sequential-20261210/webkit/er-width-budget-public-webkit.json`.
- Receipt SHA256: `cb6795756e8d4f786c4c42119c437f1eac590decd8f097ca9cb9bf600d7c1e4d`.
- Standard-output log: `/tmp/zugumi-width-public-final-sequential-20261210/webkit.log`.
- Log SHA256: `f56e8381ab921956feedfce37377c04ce44d432c612983c9ddd5e8c7888ee2dd`.

## Interrupted first attempt

The first attempt ran both engines while other browser-dependent source tests were active. Chromium crashed while opening a page for saved-SVG readback after 17 SVG saves; WebKit crashed during baseline rendering after 10 saves. These incomplete outputs were preserved and are excluded from the pass count. The cause was not established; concurrent resource pressure was suspected, while `/tmp` and `/dev/shm` had enough free space.

After the source gate finished, the unchanged source and condition inventory were rerun sequentially, Chromium followed by WebKit. Both completed successfully.

- Interrupted raw output: `/tmp/zugumi-width-public-final-20261210`.
- Interruption record SHA256: `342e68a332016024f4bda3a2a5b7b27555d11b34da4db5bf05313c0e8f480b04`.
- Accepted raw output: `/tmp/zugumi-width-public-final-sequential-20261210`.
- Raw SVGs, receipts and logs remain at their existing temporary paths; this summary creates no second raw-data copy.

Complete catalogue acceptance, `main` integration, publication and the shared Site update remain exchange-2 work.
