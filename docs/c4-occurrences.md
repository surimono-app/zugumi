# Repeated C4 dynamic calls

The pinned Mermaid C4 renderer identifies a relationship by its ordered source
and target. A second call between those endpoints can replace the first call,
including its label. Zugumi previously refused every such diagram because a
successful SVG could otherwise omit part of the manuscript.

For a bounded `C4Dynamic` diagram, the print engine can now retain each `Rel`
call independently. The resulting SVG keeps the source order and the renderer's
numbered captions, including repeated captions with identical text. Each call
has its own arrow and its own optional technology label. Omitting a technology
does not inherit the preceding call's value. The original source and an authored
`UpdateLayoutConfig` statement remain unchanged.

This behavior is available with a paper area and automatic fitting. Fixed
layout, the official comparison engine, and unsupported repeated-relation
forms continue to return `c4-repeated-relation` with the original source.

## Supported source and drawing

The source adapter accepts `C4Dynamic` with 2–8 distinct rectangular
`Container`, `Component`, or `System` nodes and 2–12 plain `Rel` calls. An ordered
endpoint pair can appear at most three times. Labels, descriptions and optional
technology names must be ordinary quoted strings without embedded markup,
entities, escapes or authored line breaks. Simple Unicode aliases are supported.

| Condition | Behavior |
| --- | --- |
| An ordered pair occurs once | Keep the established native path. |
| A pair occurs two or three times | Retain each call and separate its ports on the original node faces. |
| Explicit row counts | Preserve the source's `UpdateLayoutConfig`. |
| `BiRel`, `RelIndex`, directional relations, self-relations or a reverse pair | Keep the source-preserving refusal. |
| Relation or element style calls, boundaries, person or database shapes | Keep the source-preserving refusal. |
| Unrecognized provider fields, paths, transforms or endpoint ownership | Keep the source-preserving refusal. |

Port separation requires a horizontal or vertical native connection between
recognized rectangular faces, sufficient straight-edge room away from rounded
corners, and a measurable gap between nodes. Diagonal or curved repeated paths
are not converted speculatively. Existing C4 caption placement and node-avoidance
routing still run after the repeated ports have been prepared.

## Preservation and isolation

The adapter runs inside the existing Mermaid instance transaction. It temporarily
captures parser relation calls and retains an independent copy of each supported
relation. The official parser still validates the source and constructs its
relation data. The adapter does not rewrite the manuscript into another diagram
or change its endpoint aliases.

The temporary provider methods are restored when rendering succeeds, throws,
or settles after cancellation. A second request using the same Mermaid instance
remains queued until this work and restoration finish. The adapter checks the
known provider data shape before returning a drawing; an unfamiliar provider
does not receive an optimistic preservation result.

SVG preparation is atomic. A failed geometry check restores the preceding SVG
before the caller reports the refusal. Final checks match node names, types and
descriptions, relationship count and order, numbered captions, optional
technology labels, arrowhead references and actual endpoint owners. Occurrence
metadata survives output ID namespacing, but it does not replace these checks
on the visible drawing.

The accepted regression diagrams fit A4 and A5 without reducing their smallest
text below the configured floor. This is bounded support, not a claim that every
C4 diagram fits every paper size or that every relation-to-relation crossing is
eliminated.

## Verification

`tests/c4-occurrences.test.ts` protects source recognition, independent call
records, provider incompatibility and restoration after failure.
`tests/c4-occurrence-routes.test.ts` tests the pure port planner used in production.
`tests/inspect_c4_occurrences.py` compares the previous and current distributions
in a pinned browser environment, saves each final SVG, reopens it in a separate
page, and checks its content, endpoint ownership, physical text size and fit.

The focused browser check includes the original three-call reservation example,
horizontal calls with an omitted second technology, three identically labeled
calls, and upward calls between a component and a system. Protected forms retain
the previous refusal. Malformed SVG and injected mutation failures exercise
rollback, while an actual provider failure and cancellation with a queued second
request exercise instance isolation.

```sh
python tests/inspect_c4_occurrences.py \
  --browser chromium \
  --previous-dist /path/to/rc33/dist \
  --dist dist \
  --output evidence/rc34/c4-occurrences/chromium
```

Run the corresponding `webkit` command into a separate, new output directory.
The runner verifies the pinned RC33 core hash and records unchanged source and
bundle hashes before and after execution. Browser SVG checks and inspected
screenshots are separate from browser PDF checks, native macOS WKWebView, and
physical-printer acceptance.
