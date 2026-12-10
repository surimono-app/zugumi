# Keep ordinary type in a short ER branch with a long identifier

A three-table, left-to-right ER branch can lose its ordinary 9 pt body size on
A4 even though its complete records can fit without shrinking. Its original
column layout reserves separate horizontal space for the type, identifier and
keys. One indivisible identifier dominates the hub table while the two leaf
tables need much less width. A request for a 10 pt minimum can overflow instead.

The additional candidate stacks the type and keys above the identifier within
each record and gives the hub and leaf rank different measured widths. The hub
stays on the left; the two leaves keep their vertical order. The complete long
identifier stays on one line. The candidate spends more page height to preserve
the requested body size and authored direction.

## Bounded behavior

Only a recognized, comment-free, authored-LR branch with one hub, two leaves and
two relationships is eligible. The hub's measured indivisible content must
exceed an equal rank share. Ordinary short-record branches therefore continue
through their existing layout path. Comment-bearing records, mirrored direction,
unsupported transforms or markers, and unproved source-to-drawing ownership do
not enter this candidate. The public renderer's existing wrapped-candidate,
fixed-layout and explicit-padding gates remain in force.

The adapter measures all three tables at the existing minimum record budget.
It then preserves the measured hub width and the wider leaf's minimum, and
distributes spare width toward the ordinary preferred size. The shared record
layout owns legal wrapping of shorter names. The long name, title and type/key
minimum widths are never reduced to manufacture a fit.

The existing conservative caption corridor remains unchanged. Both relationship
directions, endpoints, cardinality markers and original table ownership are
preserved. Final checks require separate relationship lanes, clear captions,
finite measured boxes, at least 2 pt physical glyph and heading gutters, and
width and height within the requested paper body. Node, caption and path writes
are checked immediately and again after the final viewport write.

Source records, paint, marker definitions and ownership must remain unchanged
through both shaping passes. A refusal or exception restores the original SVG
children and namespace-aware root attributes exactly. A second application to
an already accepted drawing makes no change.

## Target and remaining limit

The source fixture is
`fixtures/rc32-er-cases/branch-unbroken-control.mmd`. Its OPERATOR record contains
`UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS`. The A4 request with an 8 pt
minimum must fit at approximately 9 pt body size; the separate 10 pt request
must fit while retaining 10 pt. The latter is a distinct measured contract,
not an extrapolation from the smaller request.

A5 remains unchanged and still reports its existing overflow where the complete
identifier, leaf rank, marker corridor and gutters exceed the available width.
The extreme long-word chain is also an unchanged control. This change does not
introduce arbitrary table counts, mirrored reflow or automatic direction changes.

The separate [compound-key fallback](er-compound-key-branch.md) now handles an
A5 branch whose short identifiers fit but whose compound key expands the column
layout. It runs only after the ordinary column attempt refuses. The long-word
A5 controls described above remain unchanged.

## Evidence contract

`tests/inspect_er_plain_branch_width.py` declares 24 public conditions per
engine: the two A4 improvements, A5 and fixed target requests, explicit host and
required-theme padding, and A4/A5 controls for ordinary branches, mirrored
branches, keys, comments, authored breaks, heavy rules, the already improved
four-table continuation, and the extreme chain.

Its baseline is the unaccepted RC40 implementation checkpoint at public source
commit `4b1ca871fca5d8a34eb637a7e1d45376a435ac37`, with browser-core SHA-256
`0c5542a1f1ebb7113fc74d22f65b8bb2bcad9cda0ca58dd8fb6a300f4f0f62df`.
This checkpoint isolates the new three-table behavior from the preceding RC40
work. It supplements the inherited comparisons, including accepted RC39; it
does not change which release is accepted. The complete release input inventory
binds all four checkpoint JavaScript files, and this family checks its exact
browser-core and ES-module identities.

Each public SVG is saved and reopened. Measurements include source-owned records,
complete text and paint, markers, physical type, glyph gutters, table order,
relationship geometry and visibility. A document-order geometry-attribute
inventory, including each element's parent, binds both the live and reopened
measurements to the saved XML paths and transforms. Recalculating a file hash
after changing a path, table position or transform ancestry
cannot preserve the old geometry receipt.

The dedicated direct probe exercises 28 transaction controls. They cover a
successful layout and idempotence, insufficient paper dimensions, source and
geometry rejection, faults in each shaping pass, changed route/node/caption
writes, nonfinite measurements, insufficient gutters, late mutations and
namespace-aware restoration. The probe's original SVG must be the saved fixed
target drawing. Each injected fault must actually be reached, and refusal must
restore the exact serialized input.

```sh
python tests/inspect_er_plain_branch_width.py --browser chromium \
  --previous-dist /path/to/rc40-checkpoint/dist \
  --dist /path/to/current/dist --output /path/to/new/chromium-results
python tests/inspect_er_plain_branch_width.py --browser webkit \
  --previous-dist /path/to/rc40-checkpoint/dist \
  --dist /path/to/current/dist --output /path/to/new/webkit-results
```

`scripts/er_plain_branch_receipts.py` independently checks the complete request
matrix, source and bundle identities, saved XML, the stricter A4 geometry
contract, protected drawings and the reached transaction controls. The exact
`keys-A5` request additionally requires the compound-key geometry contract.
Its negative
unit tests reject stale path/transform measurements, false fit or font-size
claims, altered identifiers, missing gutters and incomplete restoration.

The inherited `inspect_er_branch_fit.py` comparison permits the changed shape
only for this source-bound A4 automatic request after the stricter geometry
contract passes. Its A5, fixed, explicit-setting and other retained cases still
require unchanged geometry. Focused evidence does not replace complete release
acceptance on one frozen source and build.
