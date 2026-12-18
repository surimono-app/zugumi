# Diagram support and limitations

Zugumi uses pinned upstream renderers and validates the results it can understand. Supporting a declaration does not guarantee that every construct, theme, font, or page size in that diagram family can be rendered successfully.

## Integrating and upgrading the SDK

**Load one SDK entry per browser world.** Import named exports from `zugumi` or load the classic script and use `globalThis.Zugumi`. Supply Mermaid 12.2.0 for the official and print engines. Load the separate Beautiful adapter when using that engine. Rendering needs browser DOM, SVG, Canvas and font APIs. A Node.js import can check scalar helpers. For offline use, deliver the assets and fonts locally. [Package and entry points](package.md)

**Pass the usable page body.** `widthPt` and `heightPt` are points (72 per inch) after margins and reserved space. `paperPreset("A5", 15, 1)` takes its margin in millimeters and yields a 118 × 180 mm body. `plannedScale` is a positive multiplier. Invalid `paperPreset` arguments throw a synchronous `RangeError`. The 1.25 pixels per point used by `surimonoPaper` belongs to the Surimono print host. [Paper and physical dimensions](api.md#paper-and-physical-dimensions)

**Choose who controls each option.** For supported hints, an explicit host field takes precedence over matching manuscript rules, common manuscript settings and SDK defaults, in that order. Matching rules apply in source order. Appearance merges by field. Enabled hints are validated even when overridden. Supported source-authored styles take precedence over the corresponding theme styles. A conflict with a mandatory theme property can cause a proof refusal. [Manuscript options](manuscript-options.md#host-precedence)

**Branch on the render result.** `await renderDiagram(request)` returns the original input string and diagnostics on both branches. An unreadable source yields an empty string and `request.invalid`. On failure, keep the manuscript for editing. On success, use the complete `svg`, inspect `fits`, and handle diagnostic codes with a default for unfamiliar codes. Proof uses the requested engine. Viewing can try explicitly listed fallbacks. Explicit `allowVerticalPagination: true` can accept a height-only overflow in proof mode with `fits: false`. Check each final slice. Viewing mode can also accept overflow with `allowOverflow: true`. [Browser API](api.md#proof-and-viewing-policies)

**Keep the chosen fonts available through printing.** `availableFonts` supplies the exact inventory. Omit it to combine discovery with `additionalFonts`. Permitted fallback can change layout. Proof protects mandatory and source-authored fonts. `registerDiagramFont` can reject its promise; successful registration lasts until disposal and the SVG carries no registered font bytes. [Font handling](api.md#fonts)

**Check the output you ship.** Use the public request types for inputs. Optional layout trials and measured paths describe a render. Missing measurements mean coverage is unknown. Generated IDs, SVG nesting, route coordinates and pixels can change with layout or font metrics. For an upgrade, compile your consumer against the packed declarations, then render a representative manuscript with your provider, fonts and page body. Check labels, edges, diagnostics and physical size in the final output. Browser SVG, browser PDF, native WKWebView PDF and paper each need their own evidence. [Current limitations](#current-limitations)

## Rendering engines

| Engine | Intended use | Compatibility boundary |
| --- | --- | --- |
| `print` | Printed pages and measured layout | Custom flowchart placement plus diagram-specific adaptations of Mermaid output |
| `mermaid` | Official-layout reference | Mermaid 12.2.0 with Zugumi's static-output and acceptance checks |
| `beautiful` | Alternative flowchart appearance | A verified subset of Beautiful Mermaid 1.1.3 flowcharts |

The official instance is supplied by the host. The repository's comparison assets pin Mermaid 12.2.0. An untested replacement version can change parser behavior, SVG structure, geometry, or licenses; update the compatibility evidence before adopting one.

## Supported declaration families

| Purpose | Declarations |
| --- | --- |
| Process and dependencies | `flowchart`, with `graph` as an alias |
| UML and data models | `sequenceDiagram`, `classDiagram`, `stateDiagram-v2`, `erDiagram` |
| Architecture | `architecture-beta`, `C4Context`, `C4Container`, `C4Component`, `C4Dynamic`, `C4Deployment`, `block-beta` |
| Change, plans, and operations | `gitGraph`, `gantt`, `timeline`, `journey`, `requirementDiagram` |
| Classification and quantities | `mindmap`, `pie`, `quadrantChart`, `xychart-beta`, `sankey-beta`, `radar-beta`, `treemap-beta` |
| Protocols and work tracking | `packet-beta`, `kanban` |

The `xychart`, `sankey`, `packet`, and `treemap` aliases are normalized to their supported declarations. `beautiful` is restricted to flowcharts; a different engine is used only when the caller explicitly allows an appropriate viewing fallback.

Flowchart folding does not rearrange sequence participants, class inheritance, chart values, or other native diagram data. Asking those diagrams to use flowchart lanes produces a diagnostic. Orientation comparison is limited to class, state, and ER diagrams and must be explicitly enabled.

## Preserve meaning before accepting a drawing

Zugumi compares the structures and displayed text it can match to the source. Important controls include edge counts and endpoints, labels, arrowheads, line types, group membership, class or ER content, participant order, and explicitly authored breaks. Optional geometry transformations apply only to recognized source/SVG relationships and restore the previous drawing when validation fails.

Beautiful Mermaid 1.1.3 can lose an edge in a source line such as `A --> B; B --> C`. Zugumi rejects that incompatible form instead of accepting an incomplete drawing. Separating those statements onto two lines is supported when the rest of the manuscript is within the verified subset.

C4 has another upstream limitation: repeated relations with the same source and target can replace an earlier relation. The print engine preserves each occurrence in a bounded plain `C4Dynamic` source when it can verify all nodes, ordered captions, endpoints and routes. Fixed placement, unsupported shapes, relation styles, reverse pairs and other unrecognized forms still report `c4-repeated-relation`. The official-reference engine retains its existing refusal. See [C4 occurrence preservation](c4-occurrences.md) for the exact source contract and restoration checks.

## Input and output boundaries

The static rendering path rejects source constructs that cannot be represented safely and faithfully in standalone SVG. These include initialization directives, click handlers, image or icon extensions, unsupported styled HTML or mathematics, and unsupported author style operations. The renderer does not execute arbitrary manuscript JavaScript.

Supported source styles retain their precedence over the selected theme. Compound style targets that cannot be assigned unambiguously, unknown shapes in a restricted adapter, and missing SVG references receive diagnostics. Source-authored font overrides are not supported uniformly across non-flowchart families; use the theme's font roles for those diagrams.

Static SVG output fixes the supported drawing styles and local marker references and keeps text as SVG text. The core does not bundle general-purpose Japanese font data into the result. See [font handling](api.md#fonts) before moving an SVG between machines.

## Current limitations

- On stock A4 and A5 automatic Gantt output, portable SVG matrices cover recognized plain, critical, done, active, done-critical and active-critical milestones. The exporter keeps the previous drawing if any member fails the transform or geometry checks. The dashed active-only outline needs verified stock provider settings and white-on-white paint. Fixed layouts and sources with `excludes`, `includes`, `weekend`, `weekday`, `todayMarker`, `tickInterval`, `topAxis` or `inclusiveEndDates` keep the earlier milestone output. Styled milestones can retain their existing transform or paint. Compare milestone dates in the intended reader. [Gantt scope](releases/v1.md#drawings-affected)
- Requirement field word spaces are marked in eligible stock automatic A4 and A5 proof SVGs when receiving runs match the source. Supplying `availableFonts`, `additionalFonts`, `checkGlyphs` or `fallbacks`, or enabling `allowOverflow`, bypasses this adjustment. Styled or unmatched fields keep their existing behavior. Check the saved text in the destination reader. [Requirement field scope](releases/v1.md#drawings-affected)
- No algorithm can guarantee that an arbitrary manuscript fits one A5 page at a readable size. Some requests return `paper.overflow` or a font-size diagnostic.
- Geometry and readability audits are deliberately partial for unfamiliar structures. A missing or `null` measurement means unmeasured, not zero.
- ER cell-spacing repair requires source-matched plain tables and recognized relationship paths. When whole identifiers prevent full cell padding, a separate row-height repair is available for exactly three tables with a descriptive comment on every attribute. It may improve only vertical clearance while preserving the existing horizontal positions and widths. Other table counts and records without comments retain the previous candidates. Its success does not certify horizontal gutters or remove an authored-direction width overflow. Authored comment breaks, unfamiliar table children, unsupported path geometry and heavy rules retain their protected layouts. An explicit class-padding layout can report page overflow when preserving that space requires more height. See [ER spacing](er-unbroken-cell-padding.md).
- ER branch fitting recognizes a plain three-table LR/RL star, or a four-table branch with one continuation and three horizontal ranks. The four-table form can use stacked datatype/key, name and comment lines within complete records. A separate three-table cycle adapter retains one measured lower return route. Other multilevel graphs, larger or unfamiliar cycles, unknown cardinality paint and fixed or explicit-padding layouts keep their established paths.
- A supported sequence participant-wrap candidate preserves the selected physical type while creating condition space. Self-message column redistribution may trim an empty frame gutter only when the same participants, owned messages and markers remain enclosed and no new border or tab contact appears. Authored participant breaks, actor symbols and native directives retain their existing handling. Some sequence labels can still contact lifelines or activation bars when there is no safe measured space, including retained A5 placement-scale controls. Existing control cases retain their prior layout rather than losing or moving semantic content incorrectly. See [self-message clearance](sequence-self-label-clearance.md).
- A separate sequence tab-padding candidate improves measured room while retaining the preceding candidate, physical type, source labels and participant geometry. Conservative bounding-box insets exclude the beveled corner; a negative value alone does not establish visible glyph/stroke contact. A candidate that cannot improve spacing under the semantic and geometry checks is not selected.
- State terminal relocation is limited to a plain two-state LR/RL chain with initial, forward and final transitions. Branches, cycles, nested states, authored styles, fixed placement, explicit padding and unfamiliar marker geometry retain their existing paths. A candidate is also rejected if it reduces the previously selected physical text size, even when it would remove a word split. See [state terminal layout](state-terminal-layout.md).
- A separate C4Container candidate can increase node spacing around an authored relation caption. The recognized four-node boundary keeps its explicit two-column layout; an unconfigured two-node pair may compare one column. The caption's native relative position, source labels, endpoint ownership, arrowheads and physical type must survive. Unknown styles or shapes, fixed placement, explicit padding and candidates that exceed the paper retain the preceding result. See [authored C4 captions](c4-authored-captions.md).
- Some diagrams remain visually awkward despite passing the implemented checks. Inspect final SVG and PDF output when print quality matters.
- Browser font metrics can change whether a borderline diagram fits. Linux Chromium and Linux WebKit are checked separately; neither establishes macOS WKWebView behavior.
- A host's later scaling, pagination, or print conversion can invalidate otherwise correct physical dimensions. Verify the final host output.
- The comparison UI, existing diagnostic text, and original release reports are mainly Japanese. The maintained public guides and new contribution workflow use English.

The archived RC27 receipt (`evidence/rc27/verification.json` in the full-history handoff) records a known A4 ER browser difference and remaining sequence contacts. It is a baseline record, not a fresh test of later source. New release evidence must identify its own bundle, environment, and checks.

## Responding to diagnostics

| Diagnostic | Host response |
| --- | --- |
| `syntax-error`, `source-unsupported` | Show the original source and the reported location or unsupported construct |
| `engine-error` | Check the host's renderer initialization and drawing runtime; viewing mode may use an explicitly permitted engine fallback |
| `beautiful-incompatible` | Use supported syntax or explicitly allow a compatible viewing fallback |
| `theme-unapplied` | Decide whether that property is mandatory or an acceptable viewing difference |
| `font.source-unavailable` | Make the requested font available or ask the author to change it |
| `paper.overflow`, `paper.below-minimum` | Widen the text area, change the manuscript, or use a supported pagination policy |
| `paper-fold-unavailable` | Report the requested lanes, cause, and measured result; do not silently call the requested fold successful |
| `native-label-readability` | Explain the remaining label issue and inspect the selected candidate |
| `native-orientation-unsupported` | Preserve direction for that diagram family |
| `c4-repeated-relation` | Preserve the source and report the unsupported repeated-call form; inspect the documented C4Dynamic subset before changing the manuscript |
| `aborted` | Discard the superseded result while retaining the original source |

The full-history handoff retains the original detailed matrix and examples in `.docs/engine-support.md`; it describes the earlier release recorded there.
