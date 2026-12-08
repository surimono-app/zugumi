# Reduce ER comment rows before expanding table heights

At a reduced placement scale, an ER table containing a long, unbroken attribute
name can leave only two Japanese characters per comment row. The existing
padding pass then uses that table's required height as a common vertical
expansion for every table, relationship path and relationship caption. Adding
comment width after that expansion reduces wrapping but does not shorten the
resulting drawing.

The automatic padding pass now compares a joint width plan for two sibling
tables before calculating the common vertical expansion. It can use the unused
inner gap and a small slice of the sibling's width. It retains both outside
edges and the requested table gutter, and selects a trade only when the largest
required table-height ratio decreases. Font sizes do not change. The sibling's
comment may gain at most one row.

## Scope and safety boundaries

This bounded adjustment applies to the existing recognized three-table,
two-relationship layout when every attribute has a plain descriptive comment
and the requested placement scale is below one. It does not introduce another
public API setting. Existing fixed-layout and explicit-padding controls retain
their existing behavior.

The candidate must satisfy all of the following conditions:

- The sibling tables occupy the same vertical rank, with another table in a
  separate rank. A horizontal ER chain is not rotated to create eligibility.
- Both outside edges remain fixed. The inner gap retains at least one body em
  and the existing estimate corresponding to nine physical points.
- The donated width is bounded to six estimated physical points. The search
  uses 0.1875 pt steps and retains the first equally effective candidate, so it
  does not take extra width for an unchanged height result.
- The receiving and donating strips contain no measured relationship route,
  cardinality marker or caption ink. Unknown route or marker geometry prevents
  the optional adjustment.
- The donor's complete heading fits its new width with the same cell padding.
  Complete identifiers and comments remain associated with their original rows.
  Natural identifier boundaries may wrap, but an unbroken identifier is not
  divided or shortened.
- The selected widths are remeasured before writing geometry. The existing
  padding verifier checks final cell clearance and the outer width budget.

The pass transforms the original vertical geometry once. It does not compress
an already expanded SVG. A failure restores the previous body and every root
attribute, including namespaced attributes. Reapplying the padding helper to an
already padded drawing refuses without changing the drawing.

## Focused regression contract

`tests/inspect_er_comment_density.py` compares the public renderer with the exact
accepted RC39 JavaScript baseline. It checks eleven requests in each pinned
browser: reduced-scale A4/A5, standard scale, fixed layout, explicit and required
padding, a larger requested body-type floor, authored LR/TB directions, renamed
entities, and an authored comment line break.

The principal A5/0.8 and authored-TB cases must reduce the target comment from
eight rows to at most five, keep the sibling comment at no more than four rows,
and shorten the **final measured drawing** by at least 20 pt. The test separately
requires complete text and cell ownership, unchanged outer width and direction,
relationship ownership and marker paint, no new route/caption contacts, and
unchanged diagnostics. Body and heading text retain their 8 pt floor;
relationship labels retain their separate 7.5 pt floor.

The authored-LR control now validates the separate
[stacked comment-branch repair](er-comment-branch-fit.md): it must retain LR
ranks and fit A5 with complete records and physical gutters. It must not enter
the sibling-width path. Its width and overflow diagnostic may improve only
under that stronger branch-specific contract.

Every saved SVG is reopened. Table geometry, caption geometry, identifier
measurements, physical type and cell gutters must match the live renderer's
measurements. Representative A4 and A5 PNGs are produced for visual inspection.
These checks are not a replacement for the complete release plan or native
device and physical-print acceptance.

Eleven direct controls also replay a real unpadded renderer input. The positive
control must reach both joint table writes and then be idempotent. Source,
transform, route, marker and occupied-strip controls must preserve the input.
Injected final-measurement, namespaced-attribute, nonfinite-cell and write
failures must actually occur after the joint path has started and restore the
byte-identical input. Each before/after control SVG is saved with its hash.

To run a fresh focused comparison after building the candidate:

```sh
python tests/inspect_er_comment_density.py \
  --browser chromium \
  --dist /path/to/candidate-dist \
  --previous-dist /path/to/verified-rc39-dist \
  --output /path/to/new-er-density-chromium \
  --strict-environment
```

Repeat with `--browser webkit` and another new output directory. The producer
always requires the pinned browser/font environment. `--target-only` checks one
request and omits the direct controls; its receipt is explicitly partial.
Both the candidate and immutable baseline core/module hashes are recorded.
The complete runtime source, local measurement import closure, compiled probe
inputs and source fixtures are hash-bound at the start and end of each run.
