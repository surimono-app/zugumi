# RC40 exchange-1 work record

RC40 is an **unaccepted work-branch candidate**. This record preserves the
implementation's focused measurements and representative saved drawings.
RC39 remains accepted; the full source gate, 76-stage release acceptance,
A4/A5 proof-PDF review and compact Site publication belong to exchange 2.
No full release acceptance or Site update was performed in this exchange.

## Measured improvements

All final comparisons below used RC40 core
`98a0bc4e6e74cc7dde61b18face97f4d0e3b8f961ed3a3e41071e0528a6c60f4`
and accepted RC39 core
`9ac261c0c58f262e51616d4c098a9985b4b9bd20b3ff70c7249cbd32604d09b2`.
The pinned Chromium and Linux WebKit/font environments were verified.
An earlier intermediate build with a stale RC39 runtime version is excluded.

| Condition | Chromium, before → after | WebKit, before → after |
| --- | --- | --- |
| ER density, A5 at scale 0.8 | Height 335.906 → 235.102 pt | Height 336.949 → 235.805 pt |
| Same density target | Target comment 8 → 5 rows; width 334.477 pt unchanged | Target comment 8 → 5 rows; width 334.477 pt unchanged |
| Same-row self-call, A5 at scale 0.75 | 6 → 0 message ink contacts in both themes | 6 → 0 message ink contacts in both themes |
| Self-call horizontal envelope | Sumikei 331.053 pt; Benigara 334.488 pt, unchanged | Same envelope, unchanged |
| Nested four-participant tab, A5 | Minimum keyword inset −2.133 → 3.000 pt | Minimum keyword inset −2.145 → 3.000 pt |
| Same nested target | 304.5 × 370.5 pt, 12 pt type unchanged | Same size and type unchanged |
| Authored LR branch, A5 | Width 421.556 → 334.451 pt, fits | Width 420.198 → 334.451 pt, fits |
| Authored LR branch, A5 with 10 pt floor | Width 514.243 → 334.451 pt, floor retained | Width 511.708 → 334.451 pt, floor retained |

The ER density improvement allocates width before global height expansion.
Its body/heading size is unchanged (about 8.39 pt in Chromium and 8.42 pt in
WebKit); relationship captions retain their separate 7.5 pt floor. The donor
comment gains at most one line. The self-call repair adds about 14 pt above the
old heading bottoms while retaining the common heading top, event times,
lifelines, activations and readable type. These are different geometric changes.

Keyword tabs improve in 20 conditions per engine across supported broad/nested
forms. New scope is limited to native candidates that already fit both paper
axes at the requested placement scale. Wide A5, fixed and explicit-setting
controls retain their previous drawing. The authored-LR branch also improves
an A4 automatic 10 pt condition; normal A4 and fixed controls are retained.

Long indivisible identifiers in an authored-LR chain still overflow. The retained
width bound applies to the measured font at the requested floor and
nonoverlapping LR ranks. It is not a universal impossibility claim about other
presentation models. Those cases remain visible as overflow diagnostics.
The reduced-scale self-call specimen also retains its preceding loop-tab inset
of about -1.4 pt; its six resolved self-message contacts do not imply that this
separate keyword-tab limit was repaired.

## Focused verification

| Family | Public API conditions per engine | Direct controls per engine | Baseline |
| --- | ---: | ---: | --- |
| ER comment density | 11 | 11 | RC39 |
| ER comment branch | 12 | 32 | RC39 |
| Same-row headings | 36 | 84 | RC39 |
| Nested keyword tabs | 78 | 25 | RC39 |
| Authored-LR width limits | 12 | 0 | RC39 |
| Inherited ER horizontal clearance | 24 | 21 | RC38 |
| Inherited ER identifier clearance | 24 | 19 | RC37 |
| Inherited ER unbroken padding | 24 | 13 | RC35 |
| Inherited scaled self-message clearance | 48 | 21 | RC38 |
| Inherited single-loop keyword clearance | 24 | 20 | RC38 |

Both engines ran these conditions. Direct controls include idempotence,
unsupported inputs and injected write/measurement faults. Unexpected changes
to source text, event times, ownership, marker paint, attributes or the viewport
must reject the repair and restore the exact preceding SVG. Saved SVGs are
reopened and measured, and independent receipt validation checks their binding
to source, requests and physical geometry.

Source checks: lint and type checking passed; the complete Bun run passed
916 tests and 21,126 assertions. The full build and bundle audit reproduced all
four shipping JS files exactly. Lint returned informational/warning diagnostics,
recorded in [summary.json](summary.json). The related Python run passed 79 methods; its results and final
receipt-validator identities are recorded there as well. The maintained Python
selection is regenerated for the current tests; generation is not execution of
the full selected gate. The current selection contains 972 methods, not yet run as a complete gate.
The same 47 historical exclusions remain explicit.

## Selected exact drawings

[Selected measurements and SHA-256 identities](selected-cases.json) bind
14 cases (seven in each engine) to 28 original before/after SVGs. Five Chromium
PNG previews are also retained. These are selected records, not a complete raw
acceptance archive. The producers and source fixtures reproduce the full
focused sets; the next acceptance reruns them on one frozen source.

| Selection | Chromium | WebKit |
| --- | --- | --- |
| ER density A5 | [Before](selected/chromium/density/before.svg) / [after](selected/chromium/density/after.svg) | [Before](selected/webkit/density/before.svg) / [after](selected/webkit/density/after.svg) |
| LR branch A5 | [Before](selected/chromium/branch/before.svg) / [after](selected/chromium/branch/after.svg) | [Before](selected/webkit/branch/before.svg) / [after](selected/webkit/branch/after.svg) |
| Same-row self-call A5 | [Before](selected/chromium/self/before.svg) / [after](selected/chromium/self/after.svg) | [Before](selected/webkit/self/before.svg) / [after](selected/webkit/self/after.svg) |
| Nested tabs A5 | [Before](selected/chromium/tabs/before.svg) / [after](selected/chromium/tabs/after.svg) | [Before](selected/webkit/tabs/before.svg) / [after](selected/webkit/tabs/after.svg) |
| Critical tab A4 | [Before](selected/chromium/tabs-a4/before.svg) / [after](selected/chromium/tabs-a4/after.svg) | [Before](selected/webkit/tabs-a4/before.svg) / [after](selected/webkit/tabs-a4/after.svg) |
| LR branch A4, 10 pt | [Before](selected/chromium/branch-a4/before.svg) / [after](selected/chromium/branch-a4/after.svg) | [Before](selected/webkit/branch-a4/before.svg) / [after](selected/webkit/branch-a4/after.svg) |
| Retained LR limit A4 | [Before](selected/chromium/width-limit/before.svg) / [after](selected/chromium/width-limit/after.svg) | [Before](selected/webkit/width-limit/before.svg) / [after](selected/webkit/width-limit/after.svg) |

### ER density after integration

![ER density after integration](selected/chromium/density/after.png)

### Same-row self-call headings

![Self-call with aligned headings](selected/chromium/self/after.png)

### Nested keyword clearance

![Nested keyword tabs](selected/chromium/tabs/after.png)

## Next acceptance and publication

Use [the RC40 acceptance plan](../../docs/rc40-acceptance.md). It preserves all
66 inherited stages and adds ten focused stages. The 1,440 catalogue conditions
are already included. A compact Site additionally requires historical archive
and URL/MIME preservation, payload measurement and link verification. Full
acceptance must pass before advancing public main or publishing that Site.
