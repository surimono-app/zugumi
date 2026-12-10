# Fit comment-bearing ER branches while preserving LR ranks

A short three- or four-table ER branch can exceed A5's available width even when its
complete identifiers would fit. Four side-by-side attribute columns combine
the widths of the type, identifier, keys and description. Reducing the type or
turning an authored LR diagram would hide the actual layout problem.

An automatic, explicitly preserved LR branch can now use stacked attribute
records. The type and keys share one line, the complete identifier follows,
and the comment stays below it in the same record. The hub remains on the left
and its two or three children keep their vertical order on the right. Relationship
end ownership, cardinality, identifying/dashed style and caption text are
unchanged. Each branch caption occupies a measured area outside its route and
marker band.

## Admission and width allocation

This is a conservative optional candidate. It requires a complete two-rank fan-out
of three tables and two relationships, or four tables and three relationships,
an explicit `direction LR`, and the
`preserve` orientation policy. At least one attribute must have a nonempty
plain comment; other attributes or complete tables may omit comments. The
normal renderer must already have wrapped a comment and still
exceed the requested width in its ordinary wrapped trial. The later
`er-readable` trial keeps its existing behavior. These restrictions let a
naturally fitting A4 candidate keep its existing layout.

Three-leaf admission is explicit; the older comment-free branch helper still
defaults to two leaves. A chain, cycle, duplicate relationship, extra rank, or
overlapping leaf order is not admitted. The three-leaf extension does not turn
an arbitrary four-table graph into a star.

Fixed layout, explicit padding, required theme padding, authored comment line
breaks, RL/vertical directions and automatic orientation retain their previous
paths. The separate reduced-scale sibling-width repair can still choose a
vertical orientation automatically.

The two horizontal ranks initially receive equal table budgets after reserving
the relationship corridor and outer margins. A leaf's indivisible identifier
may need a slightly larger rank. In that case the hub receives the remaining
budget and is remeasured. A second bounded trial can reduce the leaf rank if
the hub establishes a larger minimum. Every width change recomputes the
corresponding record heights. A candidate is discarded if the combined ranks,
route corridor and margins do not fit; the algorithm does not divide or shrink
an indivisible identifier to force acceptance.

For three leaves, the hub follows the middle leaf's center even when an outer
leaf has more records. The combined hub and leaf bounds determine the height
budget. Centering the hub on the entire stack would move the middle route into
its neighbor's band when the two outer leaves have different heights.
Every adjacent relationship band must remain disjoint. A caption is placed
above or below its complete route and marker band according to the leaf's
center relative to the hub; the centered middle route uses the upper side.
All captions are checked against every table, route, marker and other caption
after placement. A contact rejects that trial. When a four-table graph has
omitted comments, its shorter hub can place the middle caption too close to a
neighboring route. Only this measured caption-contact failure permits up to
two additional trials with four or eight native pixels of extra hub padding.
Every trial restores the original SVG and root attributes first, then repeats
all source, geometry, type and paper checks. Other failures stop immediately.
This bounded strategy does not change caption sides or move an authored rank.

The final checks require measured table and cell clearance, disjoint route
bands, horizontal endpoint tangents, caption clearance from tables, strokes
and marker ink, and finite paper dimensions. The final bounds include all
existing paint. An extremely long LR chain whose identifiers alone exceed the
paper remains an honest overflow; that separate lower bound is covered by
`tests/inspect_er_authored_width_limits.py`.

## Complete source and paint preservation

Before mutation, the source parser binds each ordered table record and every
relationship's endpoints, cardinality, dashed style and caption. A second
identity check runs after the last measurement and viewBox write. It compares
all stable element ownership, every non-layout attribute, effective paint,
and each text character's leaf style. Only the layout-owned paths,
translations, row-layout markers and automatic whitespace presentation may
change. Root opacity, marker definitions, identifiers, descriptions, caption
owners and type sizes remain part of the invariant.

Each generated relationship path is read back immediately after its write and
checked again before acceptance. The body snapshot precedes the geometry audit,
so a route changed during a cell measurement cannot be mistaken for the intended
layout or hidden by the mixed-comment padding retry. The same snapshot remains
in force through the final root measurement and viewBox write. Any
failed check or write restores the complete original body and root attributes,
including their namespaces. Reapplying the successful helper refuses without
changing the drawing.

## Focused regression and inherited contracts

`tests/inspect_er_comment_branch.py` compares thirty-three public requests against
the immutable RC39 core and module. A5 at the normal and reduced placement
scales, an explicit 10 pt body floor, renamed entities, and alternative
cardinality/dashed relationships must fit. A4 and the fixed, explicit-padding,
required-padding, auto-orientation, authored-break and RL controls retain their
previous geometry. The four-table specimen adds A4/A5, 8/10 pt floors, reduced
scale, fixed/explicit settings, and upper-only/lower-only extra record rows.
Its fitting A4 default may use larger readable type and less width; the
original three-table A4 control retains its preceding layout.
Ten further conditions cover a three-table graph with mixed commented and
uncommented attributes, and a four-table graph containing a table without
comments. Both include A4/A5, an explicit 10 pt floor, fixed layout and explicit
padding. Their naturally fitting A4 presentations remain unchanged.

The measurements independently check complete records, unbroken identifiers,
cell ownership, relationship endpoints, marker paint, route intersections,
body/heading type of at least 8 pt (10 pt when requested), relationship type of
at least 7.5 pt, and physical record gutters of at least 1.48 pt. Every saved
SVG is reopened to compare tables, identifiers, physical type, record gutters
and branch routes. Representative A4/A5 images are saved for visual review.

Thirty-four direct controls for two leaves and forty-two for three leaves
replay real unmodified RC39 renderer inputs through the candidate helper.
They cover source and paint admission, disabled and
insufficient-height controls, idempotence, and faults after mutation starts.
Late record, comment, caption, type, cardinality, marker-definition, ownership,
paint, opacity and final-measurement/write mutations must be rejected and
restore byte-identical SVGs.
Two route controls shorten a relationship within the existing drawing bounds,
once during the path write and once during a later record measurement. Both
must reach the mutation and restore the input; the page-width check alone cannot
detect this lost connection.

Eight mixed-record controls and eleven mixed-table controls additionally preserve
empty fields and complete source ownership. The four-table matrix injects an
empty-comment mutation during the retry, after the first four table writes
have already been rolled back. It requires restoration of the complete
original input, so a later successful-looking trial cannot hide that mutation.
A final-write fault after retry also verifies the original viewport and every
root attribute. Restoration attaches fresh attribute clones, keeping the
original snapshot immutable across trials. The complete branch focus contains
95 direct controls per browser.

The third relationship is independently exercised for endpoint, cardinality
and dashed-style mismatches. A write failure after the third table changes,
and late mutations to the third caption or marker, must restore the entire
drawing. The independent receipt reader receives the expected table count
from the named fixture contract: a four-table result cannot omit a leaf,
relationship or marker while retaining a successful summary. Historical
three-table receipt callers retain their original exact count.

A taller, tightly spaced middle caption is an actual geometry rejection
control. It reaches all four table writes, touches another relationship's ink
after placement, and restores the complete preceding SVG. This control does
not inject a geometry exception or simulate a failed measurement.

The earlier unbroken-padding, identifier-clearance and horizontal-clearance
stages recognize this improvement only for the existing
`unbroken-lr-A5-auto` request with preserved orientation and no explicit
appearance. Their other geometry and padding expectations stay in force.
`scripts/er_comment_branch_receipts.py` validates the complete source, paint,
route, physical-size and saved-measurement contract for that exception.

At the RC40 release boundary, `scripts/rc40_er_legacy_receipts.py` also binds
every before/after drawing in those three retained stages to the saved SVG.
It checks the point dimensions and viewport scale against the request and
reported dimensions, and compares source records, visible field text,
relationship ownership, markers and actual physical text sizes. Older phases
without the separate role inventory still need complete table-field and
relationship-font measurements. Changing a saved title or viewport and merely
updating its file hash cannot preserve a successful receipt. The historical
baseline-specific improvement contracts remain in force.

```sh
python tests/inspect_er_comment_branch.py \
  --browser chromium \
  --dist /path/to/candidate-dist \
  --previous-dist /path/to/verified-rc39-dist \
  --output /path/to/new-er-comment-branch-chromium \
  --strict-environment
```

Repeat with WebKit and a separate new output directory. Both this producer and
the comment-density producer hash the complete runtime source, local Python
import closure, compiled probe inputs, pinned browser setup and source
fixtures at the start and end of the run. Focused receipts do not replace the
complete release plan, native print inspection or physical-paper acceptance.
