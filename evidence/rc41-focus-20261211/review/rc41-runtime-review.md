# RC41 upper-continuation runtime review

The runtime review found one required paint guard, which the implementation owner has now added. No other confirmed runtime defect was found in the reviewed scope. Validation of the updated build belongs to the owner's fresh matrix; the observations below used the retained matrix-2 probe and are not new release acceptance.

Counts: one `[must]` finding corrected in source; zero `[should]`, `[want]`, or `[nits]`; one `[FYI]` measurement-contract observation. Runtime approval is conditional on the corrected build passing its focused controls.

## [must] Refuse filled relationship paths before rerouting

**Target:** `src/engines/er-staggered-continuation-reflow.ts`, immediately after `inspectErRecordGraph` succeeds.

**Problem and effect:** A relationship with an effective non-`none` fill was accepted and rewritten to a six-point orthogonal path. SVG also fills the implicit closing polygon of an open path. The adapter checked stroke segments and cardinality bounds, so it did not establish preservation or clearance of that filled region. An unsupported painted input could therefore be changed instead of retained.

**Observed evidence:** A direct Chromium check using the saved nominated A5/10 pt control and retained matrix-2 probe set one relationship's fill to `rgb(255, 0, 0)`. The adapter returned `true`, wrote three routes, and changed the serialized SVG. The unmodified positive input also succeeded, confirming that the probe exercised the intended path. Evidence is in `rc41-runtime-paint-review.json` and its `review-route-fill-before.svg` / `review-route-fill-after.svg` files.

**Correction:** Refuse the candidate whenever any relationship path's computed `fill` is not `none`, before the first reshape or write. Preserve the preceding SVG and add an explicit filled-path refusal control.

**Source readback:** The implementation owner added the computed-fill guard at lines 54–57 of the adapter. Its refusal occurs before reshaping. The owner is running matrix-3 validation of that corrected source; this review does not substitute older matrix-2 passes for it.

## [FYI] Small nonunit text transforms enter a translation-based measurement helper

The adapter strictly checks table-outer and relationship transforms, while inherited `nativeRootBox` accepts matrix deviations up to `0.001` and evaluates a box by translation only. A retained text-only `scale(1.0009)` or `scale(0.9991)` can therefore be accepted. This is a narrower measurement contract than a blanket statement that all nonunit transforms are refused.

The targeted long-identifier checks reconstructed physical gutters with the full actual screen CTM. Both transformed cases retained at least 2.603 pt of gutter in the nominated input; no missing paint or padding violation was reproduced. This observation is not counted as a confirmed defect. A future expansion of transform support should either apply the same strict unit-translation guard to every measured text/caption element or use complete affine bounds with corresponding proof controls. Evidence is in `rc41-runtime-text-scale-review.json`.

## Scope examined

The review covered the separate four-table planner and adapter, source-directed upper-continuation classification, preserved LR center order, the scale-1 bound, source-owned endpoint and marker clipping checks, default/fixed/explicit-padding dispatch, request snapshotting, source and paint identity, late geometry checks, and restoration of serialized content plus namespaced root attributes. The original three-table topology guard remains unchanged.

The endpoint allowance is computed per actual Float32 write with a `1/8192` refusal ceiling. The clipping comparison uses continuous conservative rectangles, not equal sample counts. No global tolerance increase or silent endpoint-shift acceptance was found in that code path.

The reviewer did not modify the repository. All additional probes and observations are confined to the review scratch directory. Complete acceptance, final proof review, main integration, and Site publication remain separate decisions.
