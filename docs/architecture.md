# Architecture

Zugumi prepares one complete diagram for a measured text area. It owns rendering, diagram layout, and checks on the resulting SVG. It does not own a document editor, page imposition, printer selection, or a host application's file lifecycle.

The design keeps the original manuscript separate from display-only changes. Every accepted result reports the input source, actual rendering engine, resolved fonts, physical placement, and any remaining diagnostic.

## Rendering flow

```mermaid
flowchart TD
  Request["Source, theme, and text area"] --> Validate["Validate options and resolve fonts"]
  Validate --> Family{"Diagram family"}
  Family -->|Flowchart| Flow["Measure labels and place graph"]
  Family -->|Other| Native["Render and compare bounded candidates"]
  Flow --> SVG["Prepare standalone SVG"]
  Native --> SVG
  SVG --> Accept{"Check meaning and physical output"}
  Accept -->|Accepted| Result["SVG, measurements, and diagnostics"]
  Accept -->|Rejected| Failure["Original source and diagnostics"]
```

This is a high-level responsibility map. Individual adapters perform semantic checks both before and after drawing; optional transformations can be rejected without discarding an already valid earlier candidate.

## Main modules

| Area | Responsibility |
| --- | --- |
| `src/index.ts`, `src/contract.ts` | Public request/result contract, dispatch, cancellation, and permitted fallbacks |
| `src/theme/`, `src/fonts.ts`, `src/font-registration.ts` | Theme validation, author-style precedence, font discovery, registration, and glyph checks |
| `src/paper/`, `src/output.ts` | Physical dimensions, placement scale, output preparation, and minimum-size checks |
| `src/layout/` | Flowchart measurement inputs, placement, group geometry, folding, and routing |
| `src/engines/` | Upstream adapters, compatibility checks, presentation, and static SVG handling |
| `src/native-*.ts`, `src/c4-*.ts` | Diagram-specific candidate generation, semantic matching, geometry, and readability checks |
| `src/manuscript-options.ts` | Optional preamble comments and explicit-host-option precedence |
| `integration/surimono/` | Host-specific mounting, print preparation, and pagination integration |
| `comparison/`, `engineering/` | Browser workbench and editable example catalog |
| `scripts/`, `tests/`, `fixtures/`, `evidence/` | Build and verification tools, regression inputs, and release-specific records |

## Flowcharts

The print engine uses Mermaid's parser and external layout registration API. It measures text in the browser and passes those measurements to layout functions shared with unit tests. The layout maintains node shape, edge endpoints and markers, group membership, explicit line breaks, and supported author styles.

Routing considers ordinary edges, merges, group boundaries, return edges, self-loops, and folded lanes. Folding keeps connected sections together where their semantics can be preserved. The default `return` reading order starts each lane in the same direction; `snake` and automatic comparison are explicit alternatives.

The official and Beautiful adapters are comparison or alternative paths. They do not silently inherit the custom layout engine's coverage or geometry guarantees.

## Other diagram families

Native diagram handling starts with the pinned official renderer. It evaluates a bounded set of standard, compact, or diagram-specific alternatives using the actual page area and font size. Examples include class label wrapping, ER width redistribution, C4 caption clearance, and sequence condition or message spacing.

Changes to an SVG need an unambiguous mapping to the original diagram. Unknown paths, transforms, marker forms, source constructs, or inconsistent measurements prevent the affected transformation. Where a transformation starts mutating a recognized drawing, a failed postcondition restores the preceding SVG and view box.

Candidate comparison protects the displayed text and semantic relationships and avoids worsening the measurements it can completely evaluate. An incomplete measurement is recorded as incomplete. It is not treated as a collision-free result. The selected candidate can still exceed the paper when type-size floors rule out further shrinking.

## Fonts and scaling

Font selection is part of layout. Substitution changes text width, so a permitted substitution causes the entire diagram to be laid out again. The core renderer registers no general-purpose font automatically and does not fetch remote font files.

Paper dimensions are separate from themes. The theme expresses ink sizes, spacing, colors, and required properties; the host supplies the final text area and expected scale. SVG measurements are checked after transformations. If a host scales or paginates later, it must verify its final output again.

Surimono's bridge has a host-specific pixel/point conversion. A generic browser embed should use the public physical-unit contract instead of copying that conversion.

## Runtime boundaries

The core bundle excludes the official Mermaid implementation and loads an injected instance. Beautiful Mermaid is a separate optional bundle with its own dependencies and notices. This keeps the host's existing Mermaid instance reusable and makes distribution responsibilities explicit.

The runtime performs no package installation and needs no server. Build tools, browser automation, PDF inspectors, and the large historical evidence corpus are development resources. See [package contents](package.md) and [third-party distribution](licensing.md).

## Change policy

A new layout strategy needs a concrete failing manuscript, a semantic control, and a fixed-layout control when applicable. Validate the final SVG rather than only intermediate coordinates. Record browser measurements, inspected images, printed PDFs, and physical-device checks separately.

Historical records under `.docs/` and `evidence/` explain the development of these constraints. They remain useful provenance, but the current source and fresh release evidence determine present behavior.
