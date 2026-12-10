# Explain a refused ER width allocation

An ER diagram can remain wider than the paper even after its records have been
reflowed. The host needs to distinguish a measured failure of one layout from a
claim that the manuscript cannot fit in any layout. A refused allocation within
a native trial now optionally reports its actual width budget in
`nativeLayout.trials[].erWidthBudget`.

The SVG, selected candidate, `fits` value and existing diagnostics keep their
established behavior. The budget describes an intermediate, refused candidate.
It does not describe the final selected SVG or an optimum at the requested font
floor. Its `scope` is therefore `refused-stacked-record-trial` and its `model` is
`separate-horizontal-ranks`.

The same native trial can subsequently succeed with the explicit staggered
policy. It may therefore be selected and fit the page while retaining the
earlier separate-rank allocation's refusal budget.

## When a budget is available

The current observer supports a source-matched, comment-free LR branch with
three tables and a four-table continuation. It runs only for automatic fitting
with preserved source direction and no explicit padding. The underlying
allocator must have reached its measured minimum-width attempt and refused it
because that attempt exceeds the available width.

An explanation is published only after the complete preceding SVG, including
root attributes and namespaces, has been restored and checked. Unsupported
source, incomplete font or marker measurements, a failed identity check or a
failed restoration produces no explanation. Absence of the field does not mean
that the diagram fits or that width is not the limiting factor.

All lengths are physical points at the requested `paper.plannedScale`. The
record contains:

| Field | Meaning |
| --- | --- |
| `source`, `topology`, `direction` | The complete source and recognized LR graph |
| `plannedScale`, `requestedMinFontSizePt` | The host placement and requested body/heading floor |
| `measuredMinBodyPt` | The smallest measured body run in this attempted candidate |
| `tables` | Table ownership, complete records, measured font identities, actual minimum attempted widths and largest legal word segments |
| `ranks` | Every table's rank and the largest table width required in that rank |
| `corridors` | The maximum of policy spacing, caption width allowance and marker/endpoint spacing between each adjacent rank |
| `outerAllowancePt` | Both exterior allowances and the retained rule reserve |
| `availableWidthPt` | The usable paper width |
| `requiredWidthPt`, `shortfallPt` | The independently recomputable width sum and its positive excess |

For each rank, the allocator can place its tables at different heights while
retaining a shared horizontal range. The required width is the sum of those
rank widths, adjacent corridors and exterior allowance. The three-table model
has two ranks; the four-table continuation has three. A different arrangement,
such as the explicit [staggered policy](er-staggered-branch.md), can use a
different width budget.

## Read the explanation without changing the result

```ts
const refusedWidths = result.nativeLayout?.trials
  ?.filter((trial) => trial.erWidthBudget !== undefined)
  .map((trial) => ({ strategy: trial.strategy, ...trial.erWidthBudget }));
```

Show the measured font size with the shortfall. For example, an attempt measured
at 9 pt in response to an 8 pt minimum is a 9 pt attempt. Reporting it as a proof
that no 8 pt drawing can fit would be incorrect. A host should continue using
the ordinary result diagnostics for its final rendering decision.

## Evidence and failure controls

The existing plain-branch and four-table browser families now capture the actual
refused stacked-record SVG immediately before rollback. They retain the
restored original as well, associate both with the exact renderer call and
trial ordinal, save their bytes, and reopen them in the same browser engine.
An independent probe measures complete fields, fonts, legal word segments,
caption bounds, marker projections, endpoint gaps and rule widths. It does not
call the production allocation or width-budget functions.

The receipt reader checks the saved rectangular paths, source ownership,
supported font cascade, raw capture identities, renderer order, and width sums.
It does not choose a snapshot because its numbers happen to match the budget.
The four-table attempt must contain its preceding equal-width attempt followed
by its minimum-width attempt; an omitted or extra snapshot is a failure.

Each family also has direct faults for source changes, unknown paths and
transforms, missing markers, nonfinite bounds, unavailable fonts, observer
exceptions and damaged rollback writes. These controls must establish which
fault was reached and bind the saved before/after SVGs. The complete release
gate remains separate from these focused checks.
