# Manuscript layout options

Optional `%% zugumi:` comments keep layout preferences with a Mermaid manuscript. A host can open the same source in different page sizes without saving a separate copy for each layout. These comments select existing Zugumi options; they do not alter Mermaid's grammar or give a manuscript control over host permissions.

```mermaid
flowchart LR
  %% zugumi: fold=auto style=return fit=auto
  %% zugumi: [width<=125mm] lanes=3
  A[Requirements] --> B[Design] --> C[Implement]
  C --> D[Test] --> E[Review] --> F[Release]
```

At 15 mm margins, A5 portrait has a usable width of 118 mm and matches the conditional line; A4 portrait has 180 mm and does not. The renderer uses the host's actual text-area dimensions, independently of page names or screen width. A requested layout still needs to pass structural and physical checks.

## Where comments are read

Write a standalone comment before the diagram declaration, or immediately after the declaration and before the first node, participant, class or other body statement. Blank lines and ordinary comments can appear between these lines. A declaration such as `flowchart LR` must occupy its own line if options follow it.

Use one or more `key=value` pairs per option line, separated by spaces or tabs. Keys and symbolic values are case-sensitive. Numeric values are unsigned decimal text, such as `8` or `8.25`; do not include a unit, exponent or leading plus sign unless the syntax explicitly requires `mm` in a condition.

The reader stops when the diagram body starts. It does not interpret a similar string inside a multiline label or a later ordinary comment. It skips the contents of Mermaid frontmatter and initialization directives rather than treating them as Zugumi options. Those Mermaid constructs may still be rejected by the static rendering policy; successfully reading layout comments does not approve arbitrary Mermaid configuration.

In Markdown or Org, put the option comments inside the Mermaid code block.

## Supported options

| Comment key | Values | Request field and behavior |
| --- | --- | --- |
| `fold` | `off`, `auto`, `linear`, `branches` | `paperFold`; disable folding or select a supported flowchart folding policy |
| `lanes` | Safe integer, at least 2 | `paperFoldLanes`; request that many rows for a horizontal flow or columns for a vertical flow |
| `style` | `return`, `snake`, `auto` | `paperFoldStyle`; start each new lane in the same direction, alternate direction, or compare both |
| `when` | `overflow`, `elongated` | `paperFoldWhen`; consider only overflow, or also an eligible slender chart that already fits |
| `fit` | `auto`, `fixed` | `paperFit`; compare bounded paper-fit alternatives or keep the specified layout policy |
| `orientation` | `preserve`, `auto` | `nativeOrientation`; preserve the root direction or compare an orthogonal candidate for class, state and ER diagrams |
| `minFontPt` | 7–12, inclusive | `minFontSizePt`; final body and heading floor for automatic fitting |
| `theme` | A built-in theme ID | `theme`; select one of the seven preset definitions |
| `paddingPt` | 0–144, inclusive | `appearance.paddingPt`; base inner padding in points |
| `rulePt` | Greater than 0, at most 12 | `appearance.rulePt`; ordinary rule width in points |
| `nodeFill` | `#RGB` or `#RRGGBB` | `appearance.nodeFill`; opaque node fill |
| `edgeFinish` | `native`, `round`, `bevel` | `appearance.edgeFinish`; line caps and joins |

The theme IDs are `sumikei`, `shoseki`, `chohyo`, `aizuri`, `wakaba`, `benigara` and `senmei`. Custom theme objects belong in the host request. See the [theme schema](theme-schema.md) for appearance, font and mandatory-property behavior.

If no folding hints are present, the public API defaults to `fold=off`; the comparison workbench chooses automatic folding initially, and a host can set `defaultPaperFold` without overriding a manuscript that states its folding. Folded layouts default to `style=return`. `fold=auto` considers eligible elongated charts by default, while the other folding modes default to overflow unless `when` is explicit.

The following shorthand is supported:

- `lanes=3` without `fold` means `fold=branches lanes=3`.
- `style=return` or `when=elongated` without `fold` means `fold=auto`.
- `fold=off` together with `lanes`, `style` or `when` in the same common settings or conditional line is invalid.

Folding applies to the print flowchart engine. It does not rearrange sequence participants or turn a class inheritance graph into flowchart lanes. `minFontPt` does not replace edge-label and rule minimums from the theme. Authored sizes and required theme properties still restrict fitting, and a diagram can remain too large for its text area.

## Conditional text-area rules

A condition must begin the option line and use exactly one of these forms:

```mermaid
flowchart LR
  %% zugumi: fold=auto style=return
  %% zugumi: [width<=125mm] lanes=3 minFontPt=8.5
  %% zugumi: [height<=80mm] fold=off fit=fixed
  A[Draft] --> B[Review] --> C[Print]
```

The threshold must be a positive finite decimal number in millimeters. The condition includes equality. There is no `>=`, bare `<`, page-name selector, combined condition or other unit syntax. Pass a validated `paper` value in points; `paperPreset` or `resolvePaper` can prepare it. The condition tests usable width or height and does not multiply that area by `plannedScale`.

Conditional lines may use only `fold`, `lanes`, `style`, `when`, `fit`, `minFontPt` and `orientation`. Put theme, color and other appearance choices in unconditional lines. Page dimensions, margins, scale, font files, engines and acceptance permissions remain host inputs.

All common settings are collected first. Matching conditional lines then apply in their source order, with a later matching value replacing an earlier value. Every line is validated even if its condition does not match the current page.

Changing folding policy also clears incompatible inherited hints:

- A matching line containing `fold` or `lanes` clears an earlier lane count before applying its own values.
- A matching `lanes` without `fold` selects `branches`, even if the common policy was `linear` or `off`.
- A matching `fold=auto` clears a previously requested exact lane count.
- A matching `fold=off` clears the earlier lane count, style and condition.
- A matching `style` or `when` enables `auto` if the effective fold policy was missing or `off`.

Within a conditional line, each key may occur only once. Separate conditional lines may override one another. Common keys may occur only once across all unconditional option lines.

## Host precedence

For each supported field, the order is explicit host request, effective manuscript setting, then renderer default. Appearance merges field by field, so overriding the rule width does not erase a manuscript's padding.

```js
const result = await Zugumi.renderDiagram({
  source: "flowchart LR\n%% zugumi: paddingPt=7 rulePt=0.8\nA-->B",
  mermaid,
  paper: Zugumi.paperPreset("A5"),
  appearance: { rulePt: 1 },
});
```

This request uses 1 pt rules from the host and 7 pt padding from the manuscript. An explicit host `theme` takes precedence over a manuscript theme. Host fields are still validated; `null` is not a way to request normal defaults.

Manuscript options cannot set `mode`, `engine`, `fallbacks`, `allowOverflow`, `allowVerticalPagination`, font inventories or font-loading behavior. Theme requirements and normal output checks remain active after options are merged. An explicit host setting does not hide an invalid manuscript option: the source is parsed and validated before precedence is applied.

To ignore the hints completely, pass `useManuscriptOptions: false`. Recognized preamble option lines are omitted from the display source without applying or validating their key/value contents. The saved source remains unchanged.

## Inspect options without rendering

`readManuscriptOptions` returns a result object and does not modify its input string:

```js
const parsed = Zugumi.readManuscriptOptions(source, Zugumi.paperPreset("A5"));
if (!parsed.ok) {
  console.error(parsed.diagnostics);
} else {
  console.log(parsed.value.options);
  console.log(parsed.value.rules);
}
```

| Returned field | Meaning |
| --- | --- |
| `value.options` | Effective common and matching conditional options when paper is supplied; common options alone when omitted |
| `value.rules` | Optional conditions in source order, with `dimension`, `maximumMm` and their request-field options |
| `value.source` | Display source with recognized option lines emptied while retaining line endings and diagnostic line positions |
| `diagnostics` | Parse failures, each identifying the invalid option and original source line |

`value.source` is intended for an adapter, not for replacing the user's saved manuscript. `renderDiagram` returns the exact original string in `result.source` on success and failure, including comments, whitespace and line endings.

The low-level `renderStandardDiagram` helper reads paper-fit and orientation hints when a paper area is supplied. Use `renderDiagram` for the full theme, appearance, font, acceptance and source-preservation contract.

## Diagnostics and acceptance

Malformed syntax, unknown keys, unsupported values, duplicates and contradictory fold declarations produce `manuscript-option.invalid`. Its `path` identifies `manuscriptOptions.<key>` when possible, and `location` identifies `source.line[n]`. Existing human-readable diagnostic messages are primarily Japanese; host logic should use structured fields.

```text
%% zugumi: lanes=1                 invalid lane count
%% zugumi: minFontPt=7e0           exponent syntax is not accepted
%% zugumi: fold=off style=return   contradictory fold hints
%% zugumi: [width<125mm] lanes=3   condition must use <=
%% zugumi: mode=view              acceptance is a host decision
```

An exact lane request can be structurally impossible or fail physical limits. If the original layout fits, `renderDiagram` can return an accepted SVG with `paper-fold-unavailable`; `ok: true` alone does not mean that the requested lane count was achieved. A host requiring that count must reject or flag this diagnostic.

| `foldCause` | Meaning |
| --- | --- |
| `node-count` | The requested count exceeds the number of nodes |
| `section-count` | Preserving closed branch/join or cyclic sections leaves too few usable sections |
| `topology` | The requested policy cannot identify suitable consecutive sections |
| `frame-candidates` | No accepted candidate preserves the relevant enclosing frames and connections |
| `no-fit` | The structure can fold, but no candidate satisfies the current physical constraints |

`paper-fold-unavailable` reports the requested count as `expected` and `"unfolded"` as `actual`; applicable structural diagnoses can also include `maximumLanes`. A separate `paper.overflow` reports the measured width or height and available area in points. Keep these conditions distinct: requesting more lanes does not guarantee that text, rules or arrowheads can be placed legibly.

For class, state and ER diagrams, `orientation=auto` compares a bounded orthogonal layout while preserving the saved source, nested directions and relationships. `fit=fixed` suppresses these automatic alternatives. Unsupported families return `native-orientation-unsupported`. A candidate with incomplete measurements is not treated as collision-free; inspect the returned `nativeLayout` measurements and final SVG.

## Implementation references

The comment grammar, precedence and conditional rules live in [the manuscript option reader](../src/manuscript-options.ts). [Request validation](../src/request.ts) applies host constraints, and [the public render entry](../src/index.ts) retains the exact original source. [Browser API](api.md) and [diagram compatibility](compatibility.md) describe supported engines and acceptance limits.
