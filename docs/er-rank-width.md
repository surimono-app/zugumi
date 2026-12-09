# Fit a long ER record without changing its authored direction

A small four-table ER diagram can overflow A4 because one table contains a
long identifier while the other ranks retain unused preferred width. The
four-table adapter now gives those ranks different widths when its ordinary
equal-width allocation fails. This preserves the complete identifier and the
author's left-to-right arrangement without reducing the requested type size.

The supported layout is an existing recognized fork with one continuation:
one first-rank table connects to two middle-rank tables, and one middle table
connects to a final-rank table. The final table stays beyond both middle tables,
and their original vertical order stays unchanged.

## Allocation and preservation

The adapter tries its existing allocation first. Only a measured width refusal
with unchanged source ownership and paint permits one further attempt. The
second attempt restores the original drawing, measures each rank at the
existing minimum record budget, and divides spare width between shorter ranks
up to their ordinary preference. The longest whole word, title and type/key
requirements are never reduced. The common record layout function still owns
legal wrapping and stacked type/key, name and comment rows.

This additional attempt is limited to plain, comment-free, authored-LR
continuations already recognized by the adapter. Mirrored direction, authored
line breaks, unsupported paint and geometry keep their prior behavior. Fixed
layout and the existing host/theme protection gates remain effective. Existing
successful allocations do not enter the new attempt.

After routing, the adapter checks physical cell and heading gutters, all
caption obstacles, marker lanes and final page dimensions. Every measured box
must be finite. It also checks complete text, ownership, effective paint and
relationship definitions before a retry and after the final viewport write.
A failure restores all original children and namespace-aware root attributes;
another call on a successful result is a no-op.

## Target and limits

The target is
`fixtures/rc33-er-cases/four-table-unbroken-control.mmd`. Its ACCOUNT table
contains `organizationidentifierwithoutanylegalwordboundary`. A4 with an 8 pt
minimum must fit at its ordinary approximately 9 pt body size. The separately
measured A4 request with a 10 pt minimum must fit while retaining 10 pt body
type. The single identifier remains one line in both cases; shorter camel-case
identifiers may wrap at their existing legal boundaries.

A5 remains a control, not a promised fit. The extreme long-word LR chain also
keeps its overflow diagnostic. This bounded change does not add new topology
recognition, change authored direction or lower a requested type floor.

## Verification

Build the candidate before using these checks. `inspect_er_rank_width.py`
compares 22 public conditions against the unchanged accepted RC39 build in
each engine. It saves and reopens the SVGs, measures physical type and gutters,
and exercises 26 direct transaction controls. These include idempotence,
unsupported source or geometry, early identity changes, faults after the
first restoration, route corruption, nonfinite cell measurements and final
viewport mutations and insufficient physical gutters. Rejected direct controls must restore exactly the original
serialized drawing and root attributes.

```sh
python tests/inspect_er_rank_width.py --browser chromium \
  --previous-dist /path/to/accepted-rc39/dist \
  --dist /path/to/current/dist --output /path/to/new/chromium-results
python tests/inspect_er_rank_width.py --browser webkit \
  --previous-dist /path/to/accepted-rc39/dist \
  --dist /path/to/current/dist --output /path/to/new/webkit-results
```

`scripts/er_rank_width_receipts.py` independently checks the request matrix,
source and bundle hashes, saved source records and relationship identities,
layout geometry, physical type, reopened measurements and fault evidence.
The producer's pass flag alone is insufficient.

The inherited RC32 comparison still contains all 65 public conditions and 37
direct controls per engine. Its former shape-retention requirement for this
one A4 target permits the new allocation only after the stricter rank-width
contract passes. Its A5, fixed, explicit-setting and other historical controls
are retained. Complete release acceptance additionally requires all maintained
stages on the final frozen source; these focused checks do not constitute it.

Protected public drawings are compared by measured geometry, complete text,
paint, marker definitions and diagnostics. Their SVG bytes need not match:
upstream Mermaid generates different IDs and random collinear Bezier control
points on otherwise identical straight rules. This differs from the exact
byte restoration required for a failed mutation of one supplied SVG.
