# Isolated ER width controls

These fictional manuscripts exercise the additional RC37 width candidate.
The source text remains authoritative; the browser inspector compares saved
before/after SVGs against final RC36.

- `audit-table.mmd`: the existing eight-record Japanese audit-table manuscript,
  copied without changes so its A5 comment-row and height tradeoff is explicit.
- `event-log.mmd`: four distinct record descriptions with PK/FK keys; the A5
  table may gain width while retaining all record roles and physical type.
- `authored-rows.mmd`: an explicit comment break excludes the new candidate.
- `two-tables.mmd`: two disconnected entities must not be treated as one table.
- `no-comments.mmd`: a table without comments has no new width alternative.
- `long-identifier.mmd`: long indivisible names leave no safe width budget.

The inspector also reuses the unchanged connected `unbroken-name` and
`unbroken-reference` fixtures from earlier releases. Fixed layout remains a
geometry-preservation control for both positive manuscripts; the audit table
also receives explicit and required-padding controls.
