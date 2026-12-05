# Theme schema

A theme controls the fonts, physical ink sizes, colors and spacing of a diagram. It lets an application or publisher apply a consistent design without rewriting Mermaid source. The same validator handles built-in themes and host-supplied themes.

Pass a JSON string or a JSON data object as `renderDiagram({ theme, ... })`. Omitted design fields inherit the defaults below. Theme resolution does not install fonts, select page margins or guarantee that a diagram fits: those are separate parts of the [browser API](api.md).

## Define and validate a theme

The smallest valid definition is:

```json
{
  "schemaVersion": 1,
  "id": "publisher-diagrams",
  "version": "2026.12"
}
```

`schemaVersion` is the Zugumi schema version and must be the number `1`. `id` identifies the design, and `version` identifies a revision chosen by its author; semantic version syntax is not required. Both strings must be nonempty, have no leading or trailing whitespace, and contain no control characters.

`resolveTheme` validates a definition without rendering:

```js
const checked = Zugumi.resolveTheme(themeDefinition);
if (!checked.ok) {
  console.error(checked.diagnostics);
} else {
  console.log(checked.value.fonts, checked.value.sizes);
}
```

The resolved theme is an independent object with defaults filled in. Resolution does not modify the supplied definition. Unknown fields are rejected, including misspelled fields inside a group. Theme objects must contain ordinary enumerable JSON data properties; accessors, symbols, custom class instances and non-enumerable properties are not accepted. Arrays must be complete data arrays with no duplicate entries.

## Fonts

Each font role takes a nonempty array of literal local family names, in preference order. A name may contain Unicode letters, numbers and combining marks, spaces, periods, hyphens and underscores, and must contain at least one letter or number. Leading or trailing whitespace is not accepted. A value is one family name, not a CSS list, URL or quoted CSS expression.

| Field | Used for | Default candidate list |
| --- | --- | --- |
| `fonts.node` | Node labels and diagram body text | Japanese sans list |
| `fonts.edge` | Edge labels | Japanese sans list |
| `fonts.group` | Group headings | Japanese sans list |

The Japanese sans list is `Noto Sans CJK JP`, `Noto Sans JP`, `Hiragino Sans`, `Yu Gothic`, then `BIZ UDPGothic`. The serif presets use `Noto Serif CJK JP`, `Noto Serif JP`, `Hiragino Mincho ProN`, then `Yu Mincho`. Supplying a list does not load those fonts.

For an English application, a host can supply installed Latin families instead:

```js
const families = ["Arial", "Liberation Sans", "Helvetica"];
const theme = {
  schemaVersion: 1,
  id: "latin-reference",
  version: "1",
  fonts: { node: families, edge: families, group: families },
};
```

With `allowFontFallback: false` or omitted, an unavailable preferred family is a failure even if a later candidate is installed. Enabling fallback allows a later listed candidate, except that proof mode preserves a mandatory font. Viewing mode can also select a family from the host inventory when none of the theme's candidates is installed. A permitted substitution reports the actual family and a diagnostic.

Installed-family discovery and glyph coverage are separate checks. A Latin font can exist without covering Japanese text. A permitted glyph substitution triggers a fresh rendering with the substitute's actual metrics. Source-authored fonts are preserved in proof mode. See [font loading and host coverage checks](api.md#fonts) for `availableFonts`, `additionalFonts`, `registerDiagramFont` and `checkGlyphs`.

## Physical sizes and minimums

Theme lengths are points at the planned placement scale. Zugumi accounts for `paper.plannedScale` when choosing intrinsic text and line dimensions. A host's additional CSS or print scaling happens after that contract and must be checked separately.

| Field | Default | Accepted value and meaning |
| --- | ---: | --- |
| `sizes.nodePt` | 9 | Positive finite body or node text size |
| `sizes.edgePt` | 7.5 | Positive finite edge-label text size |
| `sizes.groupPt` | 9 | Positive finite heading text size |
| `sizes.rulePt` | 0.5 | Positive finite ordinary rule width |
| `sizes.paddingPt` | 4.5 | Nonnegative finite base padding inside nodes |
| `sizes.edgePaddingPt` | 2 | Nonnegative finite edge-label padding |
| `minimums.edgePt` | 7.5 | Positive finite minimum final edge-label size |
| `minimums.rulePt` | 0.5 | Positive finite minimum final ordinary rule width |

Padding is a layout input, rather than a promise of identical spacing in every direction or shape. The print layout also considers text, borders, orientation and the usable interior of shapes such as diamonds. Upstream engines do not reproduce every padding or heading option; inspect their diagnostics.

Automatic fitting may adjust eligible text and spacing. `minFontSizePt` is a separate request option for the final body and heading floor, with a supported range of 7–12 pt. Required theme sizes and explicit author styles restrict automatic changes. `paperFit: "fixed"` disables automatic paper-fit alternatives. A size that cannot meet the required minimum or page dimensions can produce a failure rather than silent shrinkage.

Theme validation checks the values' types and ranges. It does not render a diagram or prove that a combination such as `sizes.rulePt: 0.3` and `minimums.rulePt: 0.5` can pass output checks. Final placement is checked from the generated SVG.

## Colors and line appearance

All theme colors are opaque `#RGB` or `#RRGGBB` strings. Resolution normalizes them to lowercase six-digit hex. CSS color names, alpha channels, gradients and `url(...)` values are not theme colors.

| Field | Default | Meaning |
| --- | --- | --- |
| `colors.paper` | `#ffffff` | Paper, group ground and edge-label background |
| `colors.nodeFill` | Omitted | Node fill; inherits `colors.paper` when omitted |
| `colors.ink` | `#202326` | Text color |
| `colors.rule` | `#303437` | Ordinary rule color |
| `colors.band` | `#e2e4e5` | Heading-band color |
| `colors.accent` | `#404b51` | Accent color, including supported tabs and terminal markers |

An omitted `colors.nodeFill` remains omitted in the resolved object; the renderer applies paper-color inheritance. This distinction preserves the behavior of earlier schema-version-1 themes.

| Field | Values | Default |
| --- | --- | --- |
| `groupHeader` | `band`, `outline`, `tab` | `band` |
| `edgeFinish` | `native`, `round`, `bevel` | `native` |

`band` places a filled heading band, `outline` uses an underline, and `tab` uses a framed heading tab where the selected engine supports them. `native` preserves that engine's line finish. `round` requests round caps and joins; `bevel` requests flat caps and beveled joins. The renderer retains semantic line patterns, arrowhead kinds and node shapes from the manuscript.

The final output can include `appearance.low-contrast` for a measurable opaque node fill and text combination below a 4.5:1 contrast ratio. This is a diagnostic, not an automatic color rewrite or a guarantee about a physical printer. Transparent or otherwise incompletely measured paint needs visual inspection.

## Required design properties

`requiredProperties` is an optional array of leaf paths. Its default is `[]`. Valid paths are every listed `fonts.*`, `sizes.*`, `colors.*` and `minimums.*` field, plus `groupHeader` and `edgeFinish`. A group name such as `fonts`, an unknown path or a duplicate entry is rejected.

```js
const theme = {
  schemaVersion: 1,
  id: "publisher-proof",
  version: "1",
  colors: { rule: "#285560" },
  sizes: { edgePt: 8 },
  requiredProperties: ["colors.rule", "sizes.edgePt", "fonts.group"],
};
```

Supported manuscript styles still describe the authored drawing. When an authored property conflicts with a required theme property, proof mode fails with `theme.source-conflict`; viewing mode preserves the authored property and reports the conflict. When an engine reports `theme-unapplied`, proof rejects the candidate if that property is required. Viewing requires the host to explicitly permit the reported property through `allowThemeDifferences`.

Required properties do not authorize removal of labels, connections, arrowheads or author-defined grouping. They also do not turn an unsupported engine feature into a supported one.

## Per-request appearance overrides

`appearance` is a separate request object. It changes a validated copy of the selected theme for one render; omitted fields retain theme values.

| Request field | Theme field | Accepted value |
| --- | --- | --- |
| `appearance.rulePt` | `sizes.rulePt` | Positive finite points |
| `appearance.paddingPt` | `sizes.paddingPt` | Nonnegative finite points |
| `appearance.nodeFill` | `colors.nodeFill` | Opaque hex color |
| `appearance.edgeFinish` | `edgeFinish` | `native`, `round`, `bevel` |

An override that changes a required theme value fails with `appearance.theme-conflict`, including in viewing mode. Use the required value or remove the conflicting override. Explicit `paddingPt` also prevents automatic padding changes.

For a legacy theme with no `colors.nodeFill`, node fill inherits paper. A required `colors.paper` therefore protects that inherited node fill. Once `colors.nodeFill` is explicit or required, its own path governs node-fill conflicts; paper continues to describe the other paper-colored areas.

```js
const result = await Zugumi.renderDiagram({
  source: "flowchart LR\nA[Draft] ==> B{Review}\nB -.-> C[Revise]",
  mermaid,
  theme: Zugumi.builtinThemes.aizuri,
  appearance: { rulePt: 0.8, paddingPt: 7, nodeFill: "#eff3e9", edgeFinish: "round" },
  paper: Zugumi.paperPreset("A5"),
});
```

The accepted source-style subset includes `fill`, `stroke`, `color`, `stroke-width`, `font-family` and `font-size` where supported by the diagram adapter. Source styles take precedence over theme appearance, subject to the proof rules above. Source CSS lengths are intrinsic, while theme lengths describe planned placement: a source stroke of `1pt` placed at scale `0.8` is compared with a required theme stroke of `0.8pt`. Refer to [diagram compatibility](compatibility.md) for restrictions by family and engine.

## Built-in presets

All seven presets use schema version 1 and inherit unspecified fields from the same defaults.

| ID | Fonts and principal appearance |
| --- | --- |
| `sumikei` | Japanese sans; 9 pt body, 0.5 pt rules and a gray heading band |
| `shoseki` | Japanese serif body and edges, sans headings; 0.5 pt rules and underlined headings |
| `chohyo` | Japanese sans; 0.8 pt rules, white nodes and tab headings |
| `aizuri` | Japanese sans; 0.75 pt indigo rules, pale blue nodes and tab headings |
| `wakaba` | Japanese sans body and edges, serif headings; 0.65 pt green rules and round line finish |
| `benigara` | Japanese serif body and headings, sans edges; 0.7 pt terracotta rules and underlined headings |
| `senmei` | Japanese sans; 10 pt body, 8.5 pt edges, 1 pt rules and a gray heading band |

Presets are definitions, rather than necessarily expanded `ResolvedTheme` objects. Call `resolveTheme` before inspecting inherited values. A theme's `id` alone does not load a preset: pass `builtinThemes[id]` to the API, or use a supported `theme=` [manuscript option](manuscript-options.md).

## Implementation references

The maintained contract is implemented by [theme types](../src/theme/types.ts), [validation and appearance resolution](../src/theme/validation.ts), [presets](../src/theme/presets.ts), [font selection](../src/theme/fonts.ts), and [author-style precedence](../src/theme/styles.ts). [Browser API](api.md) describes results, cancellation and host placement responsibilities.
