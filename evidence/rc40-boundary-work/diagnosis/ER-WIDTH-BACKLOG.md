# ER width work after the RC40 focus

Keep the extremely long authored-LR chain as a measured overflow. Its verified
words already exceed the available width before padding, keys, rules or routes
are counted. The useful next implementation targets are two shorter,
comment-free controls: a four-table continuation on A4, then a two-leaf branch
that reaches the type floor on A5. Supplementary observations now reproduce
both limitations on the exact completed RC40 focus core. A successful repair
remains unproved. Start with the bounded four-table task in
[NEXT-ER-TASK.md](NEXT-ER-TASK.md).

This is a follow-up backlog, separate from RC40 release acceptance. The saved
observations document current behavior; they do not demonstrate a new layout
candidate or add a requirement to the frozen RC40 implementation.

## Evidence boundary

The target focus is bound to source
`4f8e538cbe215810b8a81ba5ce8afa6882fc9b22`, core
`29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f`,
and module
`9ca964d915852c89bb5622b9a8a270bd5bd5e659668b6550c8f142f3cea2ad58`.
The completed focus directory is `results/final-focused-3`. Its checkpoint has
`status="passed"`, `passed=true`, 22 selected stages and 22 passed steps with
zero exit codes. It explicitly retains `completeAcceptance=false`; the full
release requires 76 stages. The external reader validated twelve authored-width
conditions per engine and all 48 saved before/after SVGs with the maintained
independent width contract. [er-width-final.json](er-width-final.json) records
both receipt hashes, complete source-input inventory checks and the target
core/module identities, bound to that completed checkpoint.

The six supplementary requests below were then completed on each engine.
[Chromium observations](er-width-final-chromium/observations.json) and
[WebKit observations](er-width-final-webkit/observations.json) both have
`passed=true`, no page errors, no external requests, and matching source/core/
module identities. Each request preserves source text and has a saved SVG whose
reopened table, identifier, type and gutter measurements match the live result.
Here `passed` means the probe and its consistency checks completed; several
drawings correctly report `fits=false` with `paper.overflow`.

`er-width-initial.json` and the intermediate `er-width-current-both.json`
preserve earlier or incomplete-focus observations. They are not the authoritative
current result. Historical RC39 comparisons are not counted as new executions.

The current authored-width family contains only two manuscripts, each on A4
and A5 with auto/8 pt, auto/10 pt and fixed/8 pt: twelve conditions per engine.
The three-table comment branch is already an improvement target. The other
manuscript is the extreme four-rank chain described below. The shorter
comment-free examples come from inherited ER branch/continuation controls,
not from those twelve authored-width conditions.

## 1. Four-table continuation: a bounded allocation candidate

Fixture: `fixtures/rc33-er-cases/four-table-unbroken-control.mmd`.

ACCOUNT connects to LEDGER and ARCHIVE, and LEDGER continues to REVIEW. The
author selected LR. ACCOUNT must remain in the first rank, LEDGER and ARCHIVE
in the middle rank with their existing vertical order, and REVIEW beyond both
middle tables. The continuation must not be reinterpreted as a three-leaf star.

The completed current-core probe reports the following at an 8 pt requested
floor. Physical type values are rounded; the JSON retains the measured values.

| Engine | A4 result | A5 result | Final body minimum | Whole long name at 8 pt |
| --- | --- | --- | ---: | ---: |
| Chromium | 630.006 x 110.667 pt; overflow | same dimensions; overflow | 8.000 pt | 197.117 pt |
| WebKit | 625.260 x 110.719 pt; overflow | same dimensions; overflow | 8.000 pt | 196.781 pt |

The final saved tables still use type/name/key columns and have no four-table
reflow marker. The selected wrapped trial is 708.757 / 703.418 pt wide before
the final uniform scale of 8/9. The A4 body is 510.236 pt wide. An A4 request
with a 10 pt floor also overflows: 763.521 / 757.848 pt, with measured body type
approximately 10 pt. These observations establish the outstanding problem;
they do not identify the exact internal refusal point.

The indivisible name is
`organizationidentifierwithoutanylegalwordboundary`, the second ACCOUNT
attribute, with type `string` and key `FK`. Its complete character sequence and
owner must remain unchanged. The first ACCOUNT record and all LEDGER, ARCHIVE
and REVIEW records must remain distinct. A type/key line followed by the name
is acceptable only inside the same original record box; moving keys to another
attribute or deleting empty comment fields is not.

**Confirmed from current code:** `er-four-table-reflow.ts` already uses stacked
records, but initially gives the three ranks equal budgets. `reshapeErRecords`
will enlarge a rank to preserve a long word even if it exceeds that equal share.
The complete candidate is then refused if the sum no longer fits. There is no
second allocation that donates width from the middle/end ranks to ACCOUNT.
The public probe does not instrument the helper, so attributing this particular
refusal to the equal budget remains a code-based hypothesis.

**Estimated opportunity:** normalize the saved wrapped SVG back to its ordinary
9 pt body size. Whole names, the existing 2-unit word allowance and minimum
8-unit record padding suggest widths of 229.257 / 77.233 / 74.446 pt for the
three ranks in Chromium, or 228.879 / 76.500 / 73.723 pt in WebKit. The saved
caption widths require corridors of at least 48 and about 53.75 pt before the
actual marker projections are considered. With the existing 15 pt outer
allowance, this illustrative allocation totals 497.684 / 495.844 pt, leaving
only 12.552 / 14.392 pt in A4. Titles and metadata are smaller than the chosen
whole-name widths in these saved measurements. Actual marker corridors, rule
padding, row heights and final ink checks may consume or invalidate that
remaining space. This is a candidate worth measuring, not a fit proof. The
derivation and implementation conditions are in [NEXT-ER-TASK.md](NEXT-ER-TASK.md).

**Implementation hypothesis:** keep the existing exact topology recognizer and
try one additional allocation on A4. Measure the minimum complete-word and
metadata width for each rank; reserve the existing marker/caption corridors and
outer margins; allocate ACCOUNT its measured minimum and distribute the
remaining width to the middle and final ranks. Recompute every affected record
height, route endpoint, marker band, caption box and final paper bound. Limit
the number of trials and restore a detached attribute snapshot before retry.
Do not lower the floor or force an A5 success.

**First decision:** capture why the ordinary helper candidate is refused, then
measure the exact rank minima and marker/caption corridors in the same trial.
If A4 has a genuine remaining width budget, implement and test a bounded second
allocation. If it does not, retain overflow. The 197 pt word by itself does not
prove either the whole drawing's feasibility or impossibility.

## 2. Comment-free two-leaf branch: a separate record-layout candidate

Fixture: `fixtures/rc32-er-cases/branch-unbroken-control.mmd`.

OPERATOR is the left hub; AUDIT_EVENT and DOCUMENT are the ordered right-hand
leaves. The second OPERATOR record contains the indivisible uppercase name
`UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS`, type `string`, key `FK`.
No attribute has a comment. The two relationships, endpoint ownership,
cardinalities and captions `executes` / `targets` must be preserved.

| Engine | A4 width and physical minimum | A5 width and physical minimum |
| --- | --- | --- |
| Chromium, current core | 510.236 pt; fits after scaling to 8.146526 pt | 501.014 pt; overflow at about 8.000 pt |
| WebKit, current core | 510.236 pt; fits after scaling to 8.195547 pt | 498.042 pt; overflow at about 8.000 pt |

The A5 fixed controls remain on the single standard trial, at 681.765 /
661.547 pt wide and approximately 9 pt body type. The supplementary probe
confirms that observation but is not an exact before/after fixed-control test
for a proposed implementation.

**Confirmed from current code:** the older comment-free branch path retains
side-by-side type/name/key columns and equal initial rank budgets. The new RC40
comment branch requires an actual nonempty comment and an already wrapped
comment. This fixture cannot enter that new path. Simply removing that guard
would change candidate selection for a much larger set of drawings.

**Implementation hypothesis:** add a separately gated optional stacked-record
trial for this exact three-table, comment-free topology. Its first objective
should be retaining ordinary-size type on A4, where the existing result fits
only after scaling. Measure an asymmetric hub/leaf budget before considering
A5. If the existing corridor is the limiting term, a later trial may derive
the necessary corridor from actual marker and caption ink, as the continuation
path already does; it must recheck all cross-route contacts and cannot simply
reduce the constant.

**First decision:** retain these current A4/A5 observations as the baseline and
measure a separately gated stacked-record trial. Do not claim A5 will fit:
the long hub word is approximately 231 pt at an 8 pt body floor,
and the leaf minimum, marker/caption corridor, record gutters and outer margins
still have to fit in A5's 334.488 pt body width. Fit and larger physical type
are separate useful outcomes.

## 3. Extreme LR chain: retain the proven limit

Fixture: `fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd`.

The source chain is CUSTOMER -> PURCHASE -> SHIPMENT -> TRACKING_EVENT. Each
entity has its own `string` / name / `PK` record. The saved selected SVGs retain
the 110-character `x` name in CUSTOMER and the 100-character `y` name in
PURCHASE, each in one line. SHIPMENT and TRACKING_EVENT retain their separate
camel-case names. Inspection of the saved SVG structure confirmed those exact
owners and rows; neither long name was moved, duplicated or truncated.

The current-core A4 auto/8 pt evidence establishes this lower bound under its
retained-font, nonoverlapping LR-rank model:

| Engine | CUSTOMER word | PURCHASE word | Sum of these two words | A4 body width |
| --- | ---: | ---: | ---: | ---: |
| Chromium | 438.411 pt | 416.803 pt | 855.214 pt | 510.236 pt |
| WebKit | 437.875 pt | 416.458 pt | 854.333 pt | 510.236 pt |

The other two names, all types and keys, padding, rules and relationship gaps
contribute zero to this lower bound. A5's body is 334.488 pt; even each of the
two long words separately exceeds it at the same 8 pt floor. Thus stacking type
and key rows cannot make this A5 case fit.

All automatic long-chain conditions were validated on the target core:

| Engine | Auto condition | Complete width | Two-word lower bound | Page body |
| --- | --- | ---: | ---: | ---: |
| Chromium | A4, 8 pt | 1161.404 pt | 855.214 pt | 510.236 pt |
| WebKit | A4, 8 pt | 1161.014 pt | 854.333 pt | 510.236 pt |
| Chromium | A5, 8 pt | 1105.003 pt | 855.074 pt | 334.488 pt |
| WebKit | A5, 8 pt | 1104.223 pt | 854.240 pt | 334.488 pt |
| Chromium | A4, 10 pt | 1414.611 pt | 1068.781 pt | 510.236 pt |
| WebKit | A4, 10 pt | 1414.611 pt | 1068.510 pt | 510.236 pt |
| Chromium | A5, 10 pt | 1363.055 pt | 1068.769 pt | 334.488 pt |
| WebKit | A5, 10 pt | 1363.055 pt | 1068.487 pt | 334.488 pt |

Every row preserves LR, complete source-bound words, the requested floor and
`paper.overflow`. For A4/10 pt, the two whole-word minima are 547.901 / 520.880 pt
in Chromium and 547.650 / 520.861 pt in WebKit; each individually exceeds the
A4 body. The two fixed chain controls per engine retain their preceding
output. The six corresponding comment-branch conditions per engine also pass:
supported automatic branches fit, and fixed outputs remain protected. No
unproven branch is labeled geometrically impossible.

**Acceptance decision:** keep LR, the requested floor and the overflow
diagnostic. Do not generalize this proof to every graph, font or rank model.
The reader deliberately assigns zero to legally wrappable camel-case names
rather than overstating the lower bound. The final release gate still has to
accept the complete frozen candidate.

**Possible later product work:** an explicitly selected multi-panel or
multi-page presentation could be investigated for A4/8 pt, because each long
word individually fits A4. That changes the rank/presentation model and needs
a separate specification for cross-panel relationships and row ownership.
It is not an automatic repair under the current authored-LR contract. It also
does not solve the individual word limits measured on A5/8 pt or A4/10 pt.

## Reproduction and evidence boundaries

`er_width_backlog.py` is a browser-free reader. Supply the final focus directory
and its explicit expected core, with a fresh output filename. It checks the
current distribution and module against the checkpoint. If a complete width
receipt exists, it binds its saved pairs and runs the maintained independent
`validate_width` contract. Missing receipts remain pending; stale core/module
or source-input hashes are errors.

```sh
python "$ZUGUMI_WORKSPACE/next-diagnosis/er_width_backlog.py" \
  --source "$ZUGUMI_SOURCE" \
  --focus "$ZUGUMI_RESULTS/final-focused-3" \
  --expected-core 29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f \
  --output "$ZUGUMI_WORKSPACE/next-diagnosis/er-width-final.json"
```

Update the directory and expected core together if source was changed and the
focus restarted. This analysis remains distinct from full 76-stage acceptance.

`probe_er_width_candidates.py` completed both engine runs after the final
22-stage checkpoint passed. It makes only
six public requests: both shorter specimens on A4/A5 auto/8 pt, the two-leaf
A5 fixed control, and the continuation on A4 auto/10 pt. It requires an explicit
core/module hash pair and a new external output directory, saves SVGs, and reopens them to
compare table/identifier/type/gutter measurements. Its 181 source/measurement
inputs match the frozen focus inventory.
It records the focus's source commit and checks the same input hashes again
after rendering. Its entry guard requires `status="passed"`, `passed=true`,
`completeAcceptance=false`, the exact ordered 22-stage selection and 22 matching
steps with passed status and zero exit codes. The recorded failed second focus
and running third focus were both refused before browser initialization.
Browser and reopened-SVG page errors are recorded in `observations.json`; a
page error, external request or incomplete request set makes the observation
fail. This prevents a completed-looking summary from hiding browser errors.
Any repetition must run Chromium and WebKit serially when no acceptance run
owns the browser. Its results
are development observations, not candidate-helper or transaction acceptance.

### Exact supplementary conditions

All six requests retain `orientation="preserve"`. The source fixtures explicitly
select `direction LR`; no source directive is replaced.

| Probe condition | Fixture | Paper | Fit | Body floor |
| --- | --- | --- | --- | ---: |
| `two-leaf-long-word-A4-auto-8` | `fixtures/rc32-er-cases/branch-unbroken-control.mmd` | A4 | auto | 8 pt |
| `two-leaf-long-word-A5-auto-8` | same two-leaf source | A5 | auto | 8 pt |
| `continuation-long-word-A4-auto-8` | `fixtures/rc33-er-cases/four-table-unbroken-control.mmd` | A4 | auto | 8 pt |
| `continuation-long-word-A5-auto-8` | same continuation source | A5 | auto | 8 pt |
| `two-leaf-long-word-A5-fixed-8` | same two-leaf source | A5 | fixed | 8 pt |
| `continuation-long-word-A4-auto-10` | same continuation source | A4 | auto | 10 pt |

The completed receipts are under `er-width-final-chromium` and
`er-width-final-webkit`. Their observation SHA256 values are respectively
`0de87077626eaa4fb44fe24023262ac2a1c116663e245610eaf0f7ee03029f2a` and
`36c775ee42832b32ee5e8e980420216d4b7616d4d4a218d5907f95b2778d0c00`.
Both used probe SHA256
`95797a763b97c19b5af818f6c806535c8cb14a5904a29ac71dfd3c63a42d11eb`.

The following loop is a reproduction command with new output directory names.
It runs one engine at a time and must start only when the browser is available.
Keep the existing receipts immutable.

```sh
for engine in chromium webkit; do
  python "$ZUGUMI_WORKSPACE/next-diagnosis/probe_er_width_candidates.py" \
    --source "$ZUGUMI_SOURCE" \
    --dist "$ZUGUMI_SOURCE/dist" \
    --focus "$ZUGUMI_RESULTS/final-focused-3" \
    --expected-core 29efec05c0d78acf331965f431e9bf357b4d89fd8fd21a56451a1b2cd74b8f9f \
    --expected-module 9ca964d915852c89bb5622b9a8a270bd5bd5e659668b6550c8f142f3cea2ad58 \
    --browser "$engine" \
    --output "$ZUGUMI_WORKSPACE/next-diagnosis/er-width-repeat-$engine"
done
```

## Exchange-2 boundary

Exchange 2 should first establish whether the existing RC40 changes pass all
76 stages, the current-source Python selection and final proof inspection on
one frozen build. Preserve the long-chain diagnostic in that accepted result.
The current-core probes confirm two outstanding practical limitations, but
their repairs are not new RC40 release promises. Select one bounded
implementation for a later implementation exchange, starting with the
four-table A4 allocation described in `NEXT-ER-TASK.md`. Any adopted candidate
needs focused tests before
the edit, complete source/paint/route ownership checks, explicit/fixed controls,
idempotence and failures at each retry/final-write boundary.
