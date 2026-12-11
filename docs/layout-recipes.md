# Readable diagrams on A4 and A5

Start with automatic layout, the manuscript's direction, and the minimum text
size you want to print. Inspect the returned dimensions and SVG before changing
those settings. A diagram that still overflows needs more usable space or a
different manuscript layout; reducing its size after rendering invalidates the
original physical-size checks.

## Use the actual text area

`paperPreset("A5", 15, 1)` describes a portrait A5 sheet with 15 mm margins and
placement at its intended size. The renderer receives the remaining text area:

| Preset | Sheet | Usable area |
| --- | --- | --- |
| A5, 15 mm margins | 148 × 210 mm | **118 × 180 mm** |
| A4, 15 mm margins | 210 × 297 mm | **180 × 267 mm** |

For a column or a page with headers, pass the smaller area actually available.
`PaperInput.widthPt` and `heightPt` are points, not millimetres or browser pixels.
Use `mmToPt` for custom dimensions. Keep `plannedScale: 1` when the host places
the SVG at its returned size. [Paper contract](api.md#paper-and-physical-dimensions)

## Render an inspection preview

This TypeScript function runs in a browser application using the
[built SDK package](package.md#es-module-entry). Pass the Mermaid 12.2.0 instance
already loaded by the host and a manuscript below as a string. The font
list uses installed faces; it does not download them.

```ts
import {
  builtinThemes, paperPreset, ptToMm, renderDiagram,
  type DiagramRequest, type MermaidInstance,
} from "zugumi";

export async function inspectA5(
  source: string,
  mermaid: MermaidInstance,
  changes: Partial<DiagramRequest> = {},
) {
  const fonts = ["Noto Sans CJK JP", "Noto Sans JP", "Arial", "Liberation Sans", "Helvetica"];
  const result = await renderDiagram({
    engine: "print",
    mode: "view",
    allowOverflow: true,
    theme: {
      ...builtinThemes.sumikei,
      fonts: { node: fonts, edge: fonts, group: fonts },
    },
    allowFontFallback: true,
    paper: paperPreset("A5", 15, 1),
    paperFit: "auto",
    nativeOrientation: "preserve",
    minFontSizePt: 9,
    ...changes,
    source,
    mermaid,
  });
  console.table(result.diagnostics);
  if (result.ok) {
    console.log({
      fits: result.fits,
      widthMm: ptToMm(result.placement.after.widthPt),
      heightMm: ptToMm(result.placement.after.heightPt),
      smallestTextPt: result.nativeLayout?.smallestTextPt,
      selectedDirection: result.nativeLayout?.selectedDirection,
    });
  }
  return result; // result.svg is available only when result.ok is true.
}
```

Mount or save `result.svg` only after checking `result.ok`. The exact manuscript
is returned as `result.source`, including on failure. Viewing with
`allowOverflow: true` lets you inspect an oversized drawing; it retains
`fits: false` and the overflow diagnostics. It is not approval to print it on
that page. [Fonts](api.md#fonts) · [Result fields](api.md#render-one-complete-diagram)

## Keep a branching ER diagram readable

Use this Mermaid source with the default options above:

```text
erDiagram
  direction LR
  OPERATOR ||--o{ AUDIT_EVENT : executes
  OPERATOR }o--|| DOCUMENT : targets
  OPERATOR {
    string operatorIdentifier PK
    string organizationIdentifier FK
  }
  AUDIT_EVENT {
    string auditEventIdentifier PK
    datetime operationRecordedAt
  }
  DOCUMENT {
    string documentIdentifier PK
    int currentRevisionNumber
  }
```

For a recognized horizontal branch with one common table and two leaves,
automatic layout can wrap identifiers at word boundaries and stack the leaf
tables vertically. It keeps the table columns, keys, relationship endpoints,
cardinality symbols and text associated with the same entities. Changing `LR`
to `RL` gives the corresponding right-to-left manuscript.

`nativeOrientation: "preserve"` keeps the authored direction while allowing
these spacing and wrapping changes. It does not freeze every box coordinate.
The final dimensions depend on the loaded font and your page settings.

The three-table refinement covers plain branches without comments. A separate
bounded adapter supports four tables with one continuation, as described below.
Other graph shapes and unfamiliar graphics keep their existing guarded paths.
A long identifier with no permitted word break may still require a wider page.
[Supported diagrams and limits](compatibility.md)

If a plain three-table LR star remains too wide on A5, an explicit
`erRankPolicy: "staggered"` can spend height while keeping LR center order and
source-owned side ports. Keep `nativeOrientation: "preserve"` and inspect
`nativeLayout.erStaggeredApplied`, the final dimensions and all diagnostics.
This is a different arrangement from separate horizontal ranks and is therefore
not enabled by default. See [the policy and boundaries](er-staggered-branch.md).

For exactly four plain tables where the original upper branch continues once,
`erRankPolicy: "staggered-continuation"` provides a separate explicit option.
It places the terminal table, upper branch, hub and lower branch in that vertical
order while preserving their LR center order and source-owned side ports. Keep
the placement scale at 1 and inspect the complete final output. The lower-child
continuation remains a refusal control. See the [four-table contract and
limits](er-staggered-continuation.md).

## Keep a fourth ER table and its complete records

A supported LR/RL branch can include one continuation: `ACCOUNT` connects to
`LEDGER` and `ARCHIVE`, and `LEDGER` connects to `REVIEW`. When the original
three-rank arrangement exceeds the paper width, automatic layout can put each
attribute's datatype and keys, full name and optional comment on separate lines
inside the same record boundary. It retains all three relationships and their
cardinality markers.

No special request option is needed. Keep `paperFit: "auto"` and inspect the
returned `fits`, diagnostics, physical text size and saved SVG. Comments must be
plain text, and the graph must match the recognized four-table shape. Authored
comment breaks, heavier rules, explicit padding and unfamiliar graphics keep
their prior paths. This does not extend fitting to arbitrary deeper graphs.

## Keep a measured return route around an ER cycle

A three-table cycle is supported when each table pair has one relationship and
the pinned provider draws one return route below the tables. Automatic layout
can use complete attribute records, preserving LR/RL direction and the return
relationship's endpoint sides, cardinality symbols and label. It reserves
height for that route instead of drawing it through another table.

Use the same automatic fitting request. Larger cycles, additional edges,
multiple detours, unfamiliar graphics and explicit padding remain protected.
Check the final SVG and diagnostics; a cycle that cannot fit safely is still
reported as a paper limit.

## Leave space for sequence conditions and self calls

Sequence diagrams use the same automatic fitting request. Keep
`nativeOrientation: "preserve"`; automatic direction comparison is supported
only for ER, class and state diagrams.

```text
sequenceDiagram
  participant Client
  participant API
  participant Inventory
  participant Billing
  Client->>API: submit
  activate API
  loop OrderService<br/><br/>is active
    API->>Billing: inspect
    Billing-->>API: inspected
    critical ReservationService<br/>is ready
      API->>API: validate
      API->>Inventory: reserve
      Inventory-->>API: reserved
    end
  end
  deactivate API
  API-->>Client: accepted
```

Recognized conditions can use spare participant-column space, including beside
a verified self call. Authored `<br/>` lines and the blank row in `<br/><br/>`
remain intentional. Inspect those rows, activation bars and arrowheads in the
returned SVG. A smaller screen preview can make good print spacing appear
tight, so also check the reported physical type size and an enlarged view.

When an A4 condition needs more room, a supported candidate can wrap plain
participant names while retaining the selected physical type. The names remain
inside padded boxes, and condition words and authored rows stay intact. The
choice is measured against the current result; it is not a forced text-size
reduction.

Use explicit breaks where the wording should have a particular structure.
Do not insert a break into every character to force a fit. The renderer retains
a guarded result when it cannot make a safe adjustment.
[Sequence spacing](sequence-message-columns.md)

## Keep a short state chain horizontal

This [fictional fixture](../fixtures/state-identifier-fit-cases/state-fit-unbroken-lr.mmd)
has two long identifiers and an explicit reading direction:

```text
stateDiagram-v2
  direction LR
  state "AUTHENTICATIONSERVICEREGISTRATION" as A
  state "AUTHORIZATIONVALIDATIONSERVICE" as B
  [*] --> A
  A --> B : accepted
  B --> [*]
```

Use `paperFit: "auto"` and `nativeOrientation: "preserve"`. When a recognized
two-state chain needs less width, an optional candidate places the initial
symbol above the first state and the final symbol below the last state. The
two named states and their connecting arrow remain horizontal. Changing `LR`
to `RL` preserves the corresponding right-to-left order. The complete labels,
authored text rows, arrowheads and endpoint owners remain associated with the
same states.

This placement exchanges width for height; it does not guarantee that the
required type size fits A5. The preview helper above requests a 9 pt minimum,
so inspect `fits`, physical dimensions and readability diagnostics before
printing. Use A4 if the required type does not fit.

Fixed layout and explicit padding retain their established paths. The optional
placement requires one flat chain with two distinct state labels, exactly three
transitions and no caption on the initial or final transition. Branches, cycles,
nested states, notes, source styles and unrecognized SVG geometry keep the
previous alternatives. [State terminal placement](state-terminal-layout.md)

## Keep repeated C4 calls in their original order

This [fictional fixture](../fixtures/c4-occurrence-cases/parallel-technology.mmd)
calls the same service twice. The second call intentionally omits a technology:

```text
C4Dynamic
  Container(api, "Order API", "Web", "Accept requests")
  Container(stock, "Stock service", "Worker", "Keep reservations")
  Rel(api, stock, "Reserve stock", "HTTP")
  Rel(api, stock, "Commit stock")
  UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
```

Use the print engine with a paper area and `paperFit: "auto"`. Each call keeps
its own numbered caption and arrow; the second call does not inherit `HTTP`.
Repeated connections use separate ports on the original node faces. The
authored row counts remain intact. Keep `nativeOrientation: "preserve"` because
C4 does not support automatic direction comparison.

The supported subset has 2–8 rectangular `Container`, `Component` or `System`
nodes, 2–12 plain `Rel` calls, and at most three calls for an ordered pair.
Labels must be ordinary quoted text. Parallel ports require measured horizontal
or vertical connections and enough space on the node faces. More general
topologies can still need a larger paper area.

Fixed layout, the official comparison engine, unsupported relation notation,
style calls, boundaries or unfamiliar geometry retain the original source with
`c4-repeated-relation`. Inspect that diagnostic rather than removing an earlier
call to make the drawing render. The established native behavior remains
available for diagrams whose endpoint pairs are unique.
[Repeated C4 calls and limits](c4-occurrences.md)

## Choose the next setting from the result

Pass changes as the third argument to `inspectA5`, or set the same fields in a
direct `renderDiagram` request.

| What you need | Request change | What to check |
| --- | --- | --- |
| A baseline with automatic fitting disabled | `{ paperFit: "fixed" }` | Overflow may remain. Source, theme and physical checks still apply. |
| Permission to compare a perpendicular ER direction | `{ nativeOrientation: "auto" }` | Read `sourceDirection` and `selectedDirection` in `nativeLayout`; the author direction may still win. |
| A larger usable area | `{ paper: paperPreset("A4", 15, 1) }` | Recheck width, height and labels at the new physical size. |
| A required inner-padding choice | `{ appearance: { paddingPt: 6 } }` | Explicit padding disables these ER-branch and sequence-column refinements. It can increase the required space. |
| A higher body/heading minimum | `{ minFontSizePt: 10 }` | Automatic candidates must respect that floor; more overflow can be the correct result. |
| Final strict acceptance | `{ mode: "proof", allowOverflow: false }` | Handle failure diagnostics, then inspect any successful SVG and its remaining diagnostics. |

Start without an explicit padding override when you want the automatic spacing
repairs. Explicit `appearance.paddingPt`, manuscript `paddingPt`, and a theme
that requires `sizes.paddingPt` restrict those repairs. Specifying a small
padding value is not a request to enable more fitting.

`minFontSizePt` defaults to 8 and accepts 7–12 pt. It is an automatic body and
heading floor, not a request to make every label the same size. Relationship
text and rules also have theme minimums. The preview above chooses 9 pt as its
body/heading requirement. [Layout options](api.md#layout-options) ·
[Manuscript options](manuscript-options.md)

For `paper.overflow`, inspect `path`, `expected` and `actual` to distinguish a
width problem from a height problem. Keep the intended type size and choose a
larger area, an allowed direction comparison, or separate diagrams with their
relationships explained. For `paper.below-minimum`, check the planned placement
scale and the applicable body, edge or rule minimum.

`ok: true`, `fits: true` and clear labels are separate observations. Review
`native-label-geometry`, `native-label-overflow` and `native-label-readability`
diagnostics even when the page dimensions pass. Proof mode does not certify
that every possible visual collision has been eliminated. If your host owns
pagination, `allowVerticalPagination` is available for height overflow only;
the host must check each final slice. [Acceptance policies](api.md#proof-and-viewing-policies)
