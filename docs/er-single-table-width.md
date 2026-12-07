# More usable width for an isolated ER table

A single ER table can fit A5 while using only part of the available width.
Its comments then occupy more lines than necessary, particularly after the
renderer reserves usable space between text and cell rules. RC37 compares one
additional native layout for a plain, unconnected table. The new candidate
spends available width on comments and is accepted only when the final measured
drawing becomes shorter while retaining physical text size and measured cell
insets.

The preceding compact and readable layouts remain available. A declined
candidate leaves the previous winner intact. This changes automatic fitting;
it does not add an API option or rewrite the manuscript returned by the API.

## Resulting behavior

The width planner recognizes exactly one plain entity with at most twelve
records and no relationships. It measures the type, attribute name, key and
title text, reserves the existing exterior and column allowance, and uses the
remaining requested paper width for comments. Unlike the preceding readable
profile, this candidate does not impose the same 180 px comment ceiling on an
unconnected table. The host's planned scale participates in that width budget.

Only display breaks inside plain comments are proposed. Entity and attribute
identifiers, type declarations, keys, record order, complete comments and the
authored direction remain intact. Existing cell-layout checks bind the saved
table to those source records and preserve its text paint. The accepted result
must retain measured cell clearance; adding width does not authorize a return
to text touching its cell rules.

The selection requires all of the following:

- The current request uses automatic fitting with no explicit or required
  padding override.
- The candidate fits at the caller's planned scale, uses no smaller text, and
  introduces no new label interference or lost source text.
- The actual comment-row count decreases and the physical drawing becomes
  shorter by more than the measurement tolerance.
- The existing native alternatives plus this candidate use at most five
  renderer calls. The source is parsed once.

An already fitting, unwrapped A4 table normally remains unchanged. A fixed
layout, explicit padding, connected graph, multiple isolated tables, authored
comment breaks, entity alias, source style directive or unknown source form
does not receive this new candidate. Ordinary host theme colors and fonts still
apply. Unmeasurable text, a failed native render or unsuccessful final cell
measurements retain the preceding result.

## Measured examples and limits

The eight-record `audit-table` specimen uses the same manuscript as the existing
development-catalogue audit table. On A5 its comments previously occupied three
rows each. The additional width allows two rows while keeping the same 9 pt
type and usable cell insets. The `event-log` specimen checks the same behavior
with distinct Japanese record descriptions, a primary key and a foreign key.
Their A4 drawings remain on the previous standard layout.

This width adjustment deliberately excludes connected ER layouts. Starting
with RC38, the existing `unbroken-name` A5 control can separately gain vertical
cell spacing while retaining its column widths and exact text rows. That
fallback removes contacts with horizontal rules; it does not certify the
remaining narrow horizontal gutters. It cannot satisfy this isolated-table
candidate's requirement for measured clearance on all four sides. Very long
indivisible fields can still exceed the paper body. Wider columns are not permission to change the requested direction,
truncate an identifier, reduce the accepted text floor or remove an authored
line break. See [ER cell spacing](er-unbroken-cell-padding.md) for those limits.

## Verification

`tests/inspect_er_single_table_width.py` compares the final RC36 distribution
with the candidate in both pinned browsers. Its 42 conditions cover eight
manuscripts on A4 and A5 in automatic and fixed layout, explicit and required
padding, a larger font floor, planned scales 0.8 and 1.2, a built-in alternate
theme, custom colors and strict proof. Injected fifth-render and late-measurement
failures prove that the existing winner remains usable.

Every saved SVG is reopened. The inspector checks table and record association,
complete cell text, per-character styles, selected direction, relationship
identity in excluded controls, physical text size, measured cell clearance,
comment rows, page fit and actual provider call counts. The two main fixtures
must improve; fixed layouts and other excluded controls retain their preceding
geometry. The connected `unbroken-name` control has a specific RC38 exception:
it must retain horizontal geometry and whole text rows, gain at least 1.5 pt
of measured vertical clearance, and preserve fit, type size and diagnostics.
Cell-clearance comparisons use the reopened standalone SVG. Live measurements
are also recorded: inherited HTML language can select different localized font
metrics from a standalone SVG, so identical live and reopened glyph bounds are
not assumed. Source records, text paint and drawn table geometry must still
match, and the delivered glyphs must satisfy the physical clearance checks.
Browser screenshots, digital PDF proofs, native macOS output and physical
printers remain separate forms of evidence.
