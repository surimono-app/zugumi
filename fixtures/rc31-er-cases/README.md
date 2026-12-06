# ER cell clearance controls

These fictional manuscripts derive from
[`er-comment-direction.mmd`](../paper-cases/er-comment-direction.mmd),
the unchanged long-comment example used for the RC31 spacing regression.
The original manuscript is tested directly as well as through these variants.

| Manuscript | Purpose |
| --- | --- |
| `branch-lr` | Request left-to-right layout while retaining the same records, comments and relationship semantics. |
| `branch-cycle` | Keep a cyclic relationship graph intact while adjusting recognized table cells. |
| `branch-styled` | Preserve author colors and two-pixel rules while reserving space around text. |
| `authored-comment-control` | Preserve an author's explicit comment line break. |
| `heavy-rule-control` | Retain the native result for a rule wider than the bounded repair supports. |
| `unbroken-name-control` | Keep an opaque lowercase identifier intact when natural-boundary wrapping cannot free column space. |

The focused browser inspector compares A4, A5 and fixed output against RC30.
It reopens the saved SVGs to measure physical clearance from text bounds to
painted rules, and checks record ownership, type sizes, caption contacts,
relationship endpoints and cardinality-marker paint separately.
