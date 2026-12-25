# Browser API

A host supplies Mermaid source, the usable text area, a theme, and an acceptance policy. Zugumi returns one complete SVG or a set of diagnostics. The host remains responsible for storing manuscripts, choosing pages, paginating, exporting PDFs, and printing.

Load the classic scripts shown in the [README](../README.md#open-a-diagram-offline), or use the [ESM package entry](package.md). Both expose the same rendering contract. Rendering needs a browser DOM, SVG measurement, Canvas, and font APIs; the renderer is not a headless Node.js layout engine.

## Render one complete diagram

```js
const result = await Zugumi.renderDiagram({
  source,
  mermaid: globalThis.mermaid,
  engine: "print",
  mode: "proof",
  theme: Zugumi.builtinThemes.sumikei,
  paper: Zugumi.paperPreset("A5", 15, 1),
});
```

`result.source` is the exact input string on both success and failure. Display-only changes and parsed `%% zugumi:` comments do not replace the saved manuscript.

Each render captures its source, theme, paper, appearance, and font or policy arrays before asynchronous work begins. Editing the request object while that render waits for fonts or another Mermaid job affects later calls only. The original `AbortSignal` remains live: aborting its controller still cancels that render. A cancelled provider can finish its cleanup before the next job uses the same Mermaid instance, and a late provider rejection is handled.

The manuscript is read once, including when the host supplies an accessor.
The direct native entry also validates the same captured options that it later
queues. If `renderDiagram` cannot read the manuscript at all, it returns
`request.invalid` at `source` with an empty source string.

Array entries are read once into ordinary arrays before validation. Host array
copy methods and iterators do not run. Missing or unreadable entries produce a
diagnostic before provider work: `font.inventory` for `availableFonts`, or
`request.invalid` for a font-addition or policy array. A readable accessor uses
the value captured for that call, even if a later read would return another
value.

Cancellation listeners are registered before font, coverage or provider work
starts. A signal whose listener registration fails returns `request.invalid`
at `signal`; it cannot leave a hidden provider job running. Signals from another
window remain supported. If host listener removal throws after work settles,
the completed result is preserved and no unhandled rejection escapes.

The lower-level `renderStandardDiagram` entry validates cancellation signals and
the optional 7–12 pt body-size floor before it accesses the Mermaid provider.
A malformed signal or a non-finite or out-of-range floor returns
`request.invalid` at `signal` or `minFontSizePt`; it does not enqueue a hidden
rendering job after reporting that error. Omit the option when it is not needed.

| Result | Important fields |
| --- | --- |
| `ok: false` | `source`, `diagnostics`; no SVG is returned |
| `ok: true` | `source`, `svg`, `engine`, `requestedEngine`, `fonts`, `paper`, `viewBox`, `placement`, `fits`, `diagnostics` |
| Flowchart details | Optional `layout`, including the selected fold and graph geometry |
| Other diagram details | Optional `nativeLayout`, including candidate trials and available measurements |

Each diagnostic has `code`, `path`, and `message`; it can also carry `expected`, `actual`, a source `location`, or an `engine`. Use codes and structured measurements for application logic. Existing human-readable diagnostics are primarily Japanese.

Success does not require an empty diagnostic list. For example, a requested fold can be unavailable while the original layout still fits. If the exact lane count is a requirement, also reject `paper-fold-unavailable` rather than relying only on `ok`.

## Paper and physical dimensions

`paper` describes the **usable text area**, after the host has subtracted its margins, columns, padding, and reserved space. All values are points; `plannedScale` is a positive unitless multiplier.

```js
const paper = {
  widthPt: Zugumi.mmToPt(118),
  heightPt: Zugumi.mmToPt(180),
  plannedScale: 1,
};
```

`paperPreset("A4", 15, 1)` yields 180 × 267 mm. `paperPreset("A5", 15, 1)` yields 118 × 180 mm. Both presets are portrait. Supply an explicit text area for landscape pages, multiple columns, or custom sizes.

`placement.before` is the intrinsic size used for placement; `placement.after` is the effective size after the recorded scale. `placement.samples` records the measured edge text and rule widths used for the final minimum-size checks. Anonymous sample paths identify those pre-paint measurements; they are not selectors into the returned SVG. `nativeLayout.smallestTextPt`, when available, describes the final native diagram's smallest text.

If a host applies another scale after rendering, recheck it against the original measurements:

```js
const placement = Zugumi.inspectPlacement(
  result.paper,
  result.placement.before,
  result.placement.samples,
  result.minimums,
  extraScale,
);
```

This validates the recorded edge-text and rule minimums and the available text area. It does not replace inspection of all text roles or validation of the host's final PDF. Do not shrink a successful SVG in CSS and assume its original proof result remains valid.

## Layout options

| Option | Default | Meaning |
| --- | --- | --- |
| `engine` | `"print"` | `print`, `mermaid`, or `beautiful`; see [support](compatibility.md) |
| `mode` | `"proof"` | Strict acceptance, or `view` with explicitly allowed substitutions |
| `paper` | A4, 15 mm margins, scale 1 | Final usable area and planned placement scale |
| `paperFit` | `"auto"` | Compare bounded layout candidates; `fixed` preserves the specified layout policy |
| `paperFold` | `"off"` | Flowcharts: `off`, `auto`, `linear`, or `branches`; see the note below for unspecified values |
| `defaultPaperFold` | Unspecified | The host's folding for flowcharts that state none; `paperFold`, authored folding hints and `fixed` fitting win over it |
| `paperFoldStyle` | `"return"` | Return to each lane's start, alternate with `snake`, or compare with `auto` |
| `paperFoldLanes` | Unspecified | Request an integer number of rows or columns, at least 2 |
| `paperFoldWhen` | Depends on fold mode | `overflow`, or also slender charts with `elongated`; auto folding considers slender charts by default |
| `nativeOrientation` | `"preserve"` | Opt into an orthogonal candidate with `auto` for class, state, and ER diagrams only |
| `erRankPolicy` | `"separate"` | Print ER with preserved direction: `"staggered"` for a three-table LR branch, `"staggered-continuation"` for an upper four-table continuation, or experimental `"staggered-lower-continuation"` for a lower four-table continuation. |
| `minFontSizePt` | 8 | Automatic body and heading floor, from 7 to 12 pt |
| `fillPaperHeight` | `false` | Expand vertical flowchart rank spacing toward available height without enlarging ink |
| `useManuscriptOptions` | `true` | Read supported preamble comments |
| `signal` | None | `AbortSignal`; an aborted request returns the original source and `aborted` |

The workbench chooses `paperFold: "auto"` initially; the API itself defaults to `off`. When `paperFold` is unspecified and automatic fitting would still break a Latin word, the renderer also compares a layout with several rows. An explicit `"off"` keeps the single row. Explicit padding and mandatory theme dimensions restrict automatic changes. The renderer does not move authored content merely because an unmeasured structure appears to have spare room.

The [staggered ER policy](er-staggered-branch.md) is an API opt-in. Fixed fitting
and explicit padding retain their preceding drawing. An explicit staggered
request reports `nativeLayout.erRankPolicy` and whether the selected candidate
used it in `nativeLayout.erStaggeredApplied`.

The [upper four-table policy](er-staggered-continuation.md) requires the
original upper child to continue to a terminal table. A lower continuation
in the upper-policy verification fixture is a refusal control for that option.

The [experimental lower four-table policy](er-staggered-lower-continuation-experiment.md)
requires a separate `erRankPolicy: "staggered-lower-continuation"` request.
Both four-table policies require a plain LR branch, automatic fitting,
preserved direction, and placement scale 1. Fixed fitting and explicit padding
preserve the preceding drawing.

The lower policy retries the wrapped drawing only when the original lower child
continues to the terminal table. The standard, compact and wrapped trials must
retain the same measured text, pass their label and output checks, and all
exceed the usable width even at the requested body-size floor. The wrapped
allocator must also report a width shortfall for this source. The retry must
preserve relationships and pass geometry, type-size and placement checks.
An existing fit or an ineligible trial retains the ordinary result.

A refused plain ER allocator can report a source-bound
[`erWidthBudget`](er-width-budget.md) on its native trial. This describes the
actual failed candidate at its measured font size and placement scale, not the
selected SVG or a proof that all layouts at the requested minimum are impossible.

## Themes and one-off appearance

`theme` accepts a JSON string or an object. Built-in and external themes use the same schema, identified by `schemaVersion: 1`, `id`, and `version`.

Built-in themes are `sumikei`, `shoseki`, `chohyo`, `aizuri`, `wakaba`, `benigara`, and `senmei`. They describe fonts, text and rule sizes, colors, spacing, edge finish, group headers, and physical minimums.

```js
const theme = {
  ...Zugumi.builtinThemes.aizuri,
  sizes: { nodePt: 10, groupPt: 10, edgePt: 8 },
  requiredProperties: ["sizes.edgePt"],
};

const result = await Zugumi.renderDiagram({
  source,
  mermaid,
  theme,
  appearance: { paddingPt: 5, rulePt: 0.8, edgeFinish: "round" },
});
```

Corresponding source-authored styles take precedence over the theme. If a mandatory theme property conflicts with the source, proof mode returns a diagnostic. A theme cannot erase semantic arrowheads, change a node's meaning, or remove significant dashed lines. See the [theme schema](theme-schema.md) for every supported field.

For recognized class chains, automatic member wrapping reserves an explicit
`appearance.paddingPt` inside the painted rules on both axes. The accepted
explicit-padding layout is not uniformly shrunk again to make it fit: a diagram
that is still too tall reports the normal page overflow. The host's
`paper.plannedScale` still applies to its physical dimensions. Default class
padding and fixed layouts retain their existing behavior. With
`nativeOrientation: "auto"`, a fitting direction can win at the same text
size when both explicit-padding candidates pass the existing quality guards.
The automatic ER
cell-spacing repair is enabled only when no explicit padding is supplied;
unsupported native structures keep their guarded result.

## Fonts

A font must be present in the rendering document and cover the required glyphs. The default themes prefer Japanese families such as Noto Sans CJK JP, Noto Sans JP, Hiragino Sans, and Yu Gothic. An English-only host can supply its own candidate lists, as the README example does.

- `availableFonts` is an exact host-verified inventory. Supplying it disables automatic discovery and ignores `additionalFonts`.
- `additionalFonts` adds already loaded `FontFace` families to discovered local fonts.
- `allowFontFallback` permits the documented substitution policy. In proof mode it cannot replace a mandatory font or a source-authored font.
- `checkGlyphs` can provide a host's coverage check. The default uses browser measurements; `browserGlyphCoverage(document)` exposes that default checker for delegation.

To use a font file supplied by the host:

```js
const registration = await Zugumi.registerDiagramFont({
  family: "Document Font",
  data: fontBytes,
});

try {
  const fonts = [registration.family];
  const result = await Zugumi.renderDiagram({
    source,
    mermaid,
    theme: {
      ...Zugumi.builtinThemes.sumikei,
      fonts: { node: fonts, edge: fonts, group: fonts },
    },
    additionalFonts: fonts,
  });
  // Keep the registration alive until the host has finished displaying,
  // paginating, and printing the resulting SVG.
} finally {
  registration.dispose();
}
```

The registration helper throws on invalid input or an unsupported font. It does not fetch a font, persist it, or embed its bytes in `renderDiagram` output. When transporting an SVG to another environment, the host must preserve access to the font or explicitly embed a font whose license permits that redistribution. The comparison workbench has a separate embedding workflow and bundled preview fonts.

## Proof and viewing policies

Proof mode uses the requested engine. It rejects unsupported source, an unpreserved semantic structure, mandatory appearance conflicts, unavailable required fonts, and invalid physical placement. Known visual limitations that are not fully covered by these checks can still remain; inspect diagnostics and the saved SVG.

Viewing mode can try the engines in `fallbacks`, in order, for the whole diagram. It does not splice different engines into one drawing. `allowThemeDifferences` identifies which adapter-specific appearance differences are acceptable. `allowOverflow` permits an oversized result while keeping `fits: false`. These permissions do not authorize silent deletion of labels or relationships.

For native diagrams, a parser rejection produces `syntax-error` (or a more
specific source-limit diagnostic). A provider initialization or drawing failure
produces `engine-error`; it does not establish that the manuscript is invalid.
Viewing mode may then try an explicitly allowed fallback. Proof mode retains
the requested engine, and syntax errors, source limits, and cancellation still
stop substitution.

`allowVerticalPagination: true` allows a height-overflowing diagram to be returned, including in proof mode, when the host will split it into pages. Width, type size, rules, and other checks still apply. `fits` remains false; the host must verify every final slice and retain the complete original SVG.

## Manuscript options

Place `%% zugumi:` comments before the declaration or immediately after it, before diagram definitions. Explicit host values override matching manuscript values.

| Comment key | Values |
| --- | --- |
| `fold`, `style`, `when` | `off/auto/linear/branches`, `return/snake/auto`, `overflow/elongated` |
| `lanes` | Integer at least 2 |
| `fit`, `orientation` | `auto/fixed`, `preserve/auto` |
| `minFontPt` | 7–12 |
| `theme` | A built-in theme ID |
| `paddingPt`, `rulePt` | 0–144 pt padding; positive rule width up to 12 pt |
| `nodeFill`, `edgeFinish` | Hex color; `native/round/bevel` |

A conditional line can start with `[width<=125mm]` or `[height<=80mm]`. It uses the host's text area, includes the boundary value, and can override folding, fitting, font floor, or orientation. Theme and color options belong in unconditional lines.

`readManuscriptOptions(source, paper)` returns the effective parsed options. Without `paper`, it returns common options and conditional rules. Duplicate keys, unknown keys, invalid values, and contradictory folding declarations are diagnosed. See the [manuscript guide](manuscript-options.md) for precedence and rejection examples.

## Host integration

Requests sharing one Mermaid instance are serialized by Zugumi. Direct host calls to that same instance should join the same queue or use a separate browser world. The pinned official instance exposes configuration retrieval, allowing Zugumi to restore its previous configuration; a reduced custom wrapper must manage configuration restoration itself.

`surimonoPaper(widthPx, heightPx, plannedScale)` follows the pinned Surimono print world's **1.25 pixels per point** convention. It is not a generic conversion for browser CSS pixels. Other hosts should pass an explicit `PaperInput` or use physical-unit conversion.

The optional `ZugumiSurimono` bridge remeasures a manuscript block within its surrounding content, calls the renderer, and mounts only a result still belonging to the same source request. The host owns document pagination and PDF output. Read the [pinned integration contract](../integration/surimono/README.md) before adopting the bridge; the included Linux checks do not replace [macOS acceptance](../integration/macos/README.md).
