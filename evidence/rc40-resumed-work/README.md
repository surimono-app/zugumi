# RC40 resumed first-exchange work

This record describes an **unaccepted RC40 work-branch candidate** after the
owner resumed implementation following an interrupted second exchange. The
source is commit `478af29266b2d813272c61c331813d711dfed256`; the later records
commit adds these selected results without changing the renderer. Accepted
RC39 remains on public main. Complete acceptance and Site publication remain
second-exchange work.

## What changed in the resumed implementation

The existing RC40 density reduction and same-row heading work were retained.
This exchange adds three related improvements:

1. **Preserve ER character paint through rewrapping.** Row-dependent color,
   opacity, decoration and visibility can change when automatic text rows are
   rebuilt, even if source text and leaf attributes stay equal. The optional
   layout now verifies effective character paint and ownership, refuses
   unmeasured ancestor effects, and checks the final content, attributes and
   viewport. Unsupported input or late mutation restores the original SVG.
2. **Clear the remaining scale-0.75 same-row keyword overhang.** A successful
   wrapped-heading result may also enlarge its source-bound keyword tab. It
   retains the selected placement, physical text, event coordinates, frames,
   activations and lifelines. Saved-SVG evidence now binds the keyword and
   polygon geometry, ancestors, glyph measurement and physical scale.
3. **Fit a bounded four-table authored-LR branch.** Three ordered children can
   use the existing vertical record presentation while retaining horizontal
   ranks, complete identifiers, relationship ownership, cardinality and dash
   styles. Unequal outer-child heights keep the hub aligned to the middle
   child. Every route band, caption, marker, glyph gutter and final paper
   budget must pass before the candidate is adopted.

The asymmetric child fixtures exposed a real lane-overlap rejection during
implementation. Centering the hub on the middle child fixed it without changing
the algebraic two-child placement or relaxing its geometry checks. A separate
real caption/route contact control proves complete rollback after four tables
have already been moved.

## Focused verification

All final executions use core
`460f48142c8dcf771101f99d1de1943c7ac910549dd1921f80858e86a33f0b42`
and module
`95048d8ff590cb6cc85476d45d6fec65d1e080aa61f9097cb5a426adf1fd6b38`.
[The compact summary](summary.json) records exact baseline and receipt hashes.

| Family | Public conditions per engine | Direct controls per engine | Baseline |
| --- | ---: | ---: | --- |
| ER comment density | 11 | 32 | RC39 |
| ER comment branch | 23 | 72 | RC39 |
| Same-row sequence headings and tab | 36 | 122 | RC39 |
| Broader and nested keyword tabs | 78 | 25 | RC39 |
| Authored-LR width limits | 12 | 0 | RC39 |
| Inherited scaled self-message clearance | 48 | 21 | RC38 |
| Inherited ER horizontal clearance | 24 | 21 | RC38 |
| Inherited single-loop keyword clearance | 24 | 20 | RC38 |
| Inherited ER identifier clearance | 24 | 19 | RC37 |
| Inherited ER unbroken padding | 24 | 13 | RC35 |
| **Per engine** | **304** | **345** | |

The Chromium and Linux WebKit runs total **20 focused stages, 608 public API
conditions and 690 direct controls**. Direct controls include source/ownership
mismatches, protected settings, unsupported paint, idempotence and measurement
or write failures. The four-table and same-row tab groups are counted explicitly;
counting only the original `directControls` field would omit them.

The runner bound 1,617 source, distribution and comparison-input hashes, checked
that they did not change, and independently validated saved results using the
maintained receipt readers. Three partial attempts (WebKit comment branch and Chromium horizontal/identifier clearance)
crashed before writing complete receipts. They were retained separately,
excluded from the pass counts and rerun from fresh directories. Passing receipts from older cores were
not combined with this candidate.

Source checks passed: lint and type checking; **919 Bun tests / 21,140 assertions**;
the full build; and a separate build reproducing the four shipping JS files
exactly. Lint retains 26 warnings and 22 informational diagnostics. Related
Python tests passed **71 methods**, with assertions enabled and no failures,
errors or skips. The current selection was regenerated to **980 selected
methods**, retaining all 47 named historical exclusions. Generation and focused
testing do not constitute execution of that complete Python gate.

## Selected measurements and drawings

The following records preserve exact original SVG bytes and concise measurements:

- [ER selected measurements](selected/er/summary.json): 8 conditions per engine,
  including density, the original three-table branch, four-table A4/A5 at
  default and 10 pt floors, and unequal upper/lower children.
- [Sequence selected measurements](selected/sequence/summary.json): 5 conditions
  per engine, including both A5 themes at scale 0.75, the retained A4 example,
  the four-participant nested frame and a wider critical frame.
- [Final-image review](visual-review.json): actual final PNGs inspected in the
  pinned Japanese font environment. These are digital images, not PDF or
  physical-printer acceptance.

The density target still reduces its comment from eight to five rows and its
final A5 height from about 336 pt to 235–236 pt without changing outer width or
physical type. The A5 self-call target retains its six-to-zero message-contact
improvement and now also has a positive keyword inset in both themes. The new
four-table branch fits A5 at the requested default and explicit 10 pt body
floors. Exact per-engine numbers are in the selected measurement files.

### Representative final images

The selected records contain 52 unchanged before/after SVGs and four PNG
previews. The PNGs retain the actual locked-font rendering used for inspection.

![Reduced ER comment height on A5](selected/er/chromium/reduced-A5/after.png)

![Four-table authored-LR branch on A5](selected/er/chromium/lr-three-leaves-A5/after.png)

![Aligned self-call headings with a cleared keyword tab](selected/sequence/chromium/sumikei-A5-0.75-auto/after.png)

![Nested keyword tabs on A5](selected/sequence/chromium/nested-four-sumikei-A5-auto/after.png)

These are bounded improvements. Long indivisible identifiers in authored-LR
chains can still exceed the retained-font, nonoverlapping-rank width budget.
The A4 Benigara scale-0.75 specimen retains its preceding negative conservative
keyword gutter outside the wrapped-heading gate. A passing regression result
does not mean every diagram or every existing diagnostic is contact-free.

## Limited performance observations

A serial Chromium comparison used the preceding RC40 WIP and this candidate,
with one warmup and five recorded API calls per build and condition (24 calls
overall). The density result retained the same selected geometry; the four-table
result intentionally changed its layout. Median API time was 1,916.6 → 1,733.8 ms
for the density target and 558.3 → 429.3 ms for four-table A4.

[The measurements](performance-spot-check.json) retain all samples, order,
source/build identities and the exact scope. This small shared-host observation
found no slowdown in these two conditions; it is not a general performance
claim or a pass against a release latency threshold.

## Interruption recovery

The previous candidate `aae6c26a01260f2795f0e0a437d1f623113792c5` completed
41 of 76 stages before the session stopped. Its 1,559 source bindings, 4,497
saved files and 41 completed receipts were rechecked with its original reader.
That run never completed, and its core differs from this candidate. It remains
historical recovery evidence, not a current acceptance pass.

The earlier work record at `evidence/rc40-work/` is preserved unchanged. Its
numbers and limits belong to the old core stated there. The immutable attached
ZIP remains unchanged; all 1,518 members and the RC39 reference's four shipping
JS hashes were verified while restoring this session.

## Second-exchange acceptance

Follow [the maintained RC40 plan](../../docs/rc40-acceptance.md). Freeze one
clean source/build and complete all **76 stages**, preserving all 66 inherited
stages, the latest RC39 comparison and all ten individual historical baselines.
The 360 manuscripts × A4/A5 × two engines = **1,440 catalogue conditions** are
already included and should not be executed twice merely to satisfy two
wordings of the same requirement.

Run the complete 980-method current-source Python selection, other maintained
source gates, receipt validation and A4/A5 proof-PDF inspection. Before Site
publication, verify compact packaging, historical route/MIME/content behavior,
archive identity, expanded size and links. Publish accepted source and records
to main, then update the Site from those exact records. This first exchange
neither advanced main nor updated the Site or generated a thirteen-file pack.
