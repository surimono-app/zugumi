# Contributing to Zugumi

Zugumi turns Mermaid manuscripts into diagrams that can be assessed at their final printed size. A useful change improves that result while preserving what the author wrote: relationships, direction, grouping, labels, explicit line breaks, and intentional style.

## Start with the behavior

For a bug report, include the smallest manuscript that reproduces the problem, the selected engine and theme, the paper dimensions and margins, the font families, and the result or diagnostic. Include the generated SVG when possible. A screenshot alone cannot establish whether a label, arrow, or connection was lost.

Use fictional examples. Do not commit customer documents, credentials, access tokens, private URLs, or captured account data.

## Local setup

```sh
bun install --frozen-lockfile
bun run check
bun run build
```

Use the pinned Bun version in `package.json`. See [development setup](docs/development.md) for browser, font, and PDF tools. The repository intentionally has no mandatory hosted CI workflow; validation is performed locally and reported with the change.

## Make a change

1. Describe the failing behavior and the conditions under which it occurs. Add a focused regression that demonstrates the failure before changing the implementation.
2. Keep the transformation within a structure that can be matched to the original manuscript. Unknown syntax or ambiguous SVG structure must keep the prior result or return a diagnostic.
3. Preserve the fixed-layout path, explicit author options, and existing successful output outside the intended scope.
4. Run the relevant unit and browser checks. Inspect representative A4 and A5 output when the change affects geometry, typography, or routing.
5. Record what was actually checked, the bundle used, and any remaining limitation. Update the relevant English guide if the public behavior changes.

Do not add tests that only repeat implementation details. A geometry regression should assert a visible or semantic property, such as a label staying clear of an activation bar without changing the sender and receiver.

## Evidence and releases

Keep historical evidence immutable. Write newly generated results into a new release directory or an explicitly named temporary report; do not make old receipts appear to describe the current source. Record fresh measurements separately from inherited baseline results.

Separate these claims in review notes:

- Source tests, type checks, and build results.
- Browser measurements of the final SVG.
- Images that someone actually opened and inspected.
- PDFs produced by a browser's print path.
- PDFs produced by macOS WKWebView and AppKit.
- Physical paper that someone actually printed and read.

Passing one category is not evidence that the others passed. `ok: true` is also not a universal guarantee of collision-free output.

## Documentation and review

Write new source comments, maintained documentation, issue descriptions, and commit messages in English. Keep Japanese and other multilingual fixtures when the text itself is part of the layout test. Preserve historical reports in their original language.

A pull request should start with the user-visible problem, describe the resulting behavior, and state the affected scope and validation. Call out intended limitations and the cases that deliberately retain their previous layout. A maintainer may use direct commits for an authorized development batch.

## License and dependencies

Original contributions are made under the [MIT License](LICENSE). Preserve its copyright and permission notices, retain applicable third-party notices, and identify the origin and license of imported code or assets. The project license does not relicense vendored engines, fonts, or corresponding source archives.

Before changing a renderer dependency, update the lockfile, license inventory, bundled notices, relevant source archives, and compatibility evidence together. See [distribution and licensing](docs/licensing.md).
