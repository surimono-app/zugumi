# Broader keyword-tab fixtures

These fictional manuscripts exercise native sequence keywords that can cross
their tab border at retained type size. They supplement the existing `alt` and
`critical` branch fixtures in `sequence-caption-cases`.

| Manuscript | Intended observation |
| --- | --- |
| `opt-six.mmd` | Retain a complete optional-frame keyword and condition. |
| `break-six.mmd` | Fit the wider `break` keyword without moving events. |
| `critical-wide.mmd` | Fit `critical` while retaining both branches and activation ownership in a sufficiently wide frame. |
| `par-six.mmd` | Preserve both parallel branches and their divider. |
| `nested-short.mmd` | Repair two nested tabs while retaining their independent frames. |
| `nested-four.mmd` | Repair nested tabs on A4 and A5 while the native viewport already fits both papers. |
| `nested-repeated.mmd` | Distinguish nested source identities when both keywords and conditions are equal. |
| `sibling.mmd` | Repair adjacent frames without changing event order or enclosure. |
| `nested-triple.mmd` | Keep a tightly nested layout when safe tab expansion cannot be established. |

The focused producer is `tests/inspect_sequence_nested_keyword_tabs.py`. It
compares the final public-API SVG with RC39 at A4 and A5, protects fixed layout
and explicit padding, and applies direct source/frame and transaction controls.
The controls deliberately use repeated headings so that text matching alone
cannot establish nested frame identity.
