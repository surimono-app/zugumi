# Working on Zugumi

Zugumi is a browser library for paper-aware Mermaid rendering. Read [README.md](README.md), [the architecture guide](docs/architecture.md), and the acceptance record for the area you change. The original design and ZG-01–ZG-12 are complete; continue from the current implementation instead of restarting the project.

## Implementation

- Preserve source text, labels, connections, arrowheads, groups, authored line breaks, and intentional style. Keep uncertain transformations conservative and retain a recoverable original result.
- Add a focused behavior regression before changing a layout defect. Use the same pure layout functions in production and unit tests where applicable.
- Keep fixed layout and explicit host or author settings stable unless the requested change specifically concerns them.
- Maintain local lint, type checks, and tests. Do not add hosted CI unless requested. Browser-only runtime code must work offline without invoking Node.js or Bun.
- Treat built-in and user themes through the same contract. Report unsupported syntax, substitutions, physical-size limits, and incomplete measurements honestly.
- Use fictional manuscripts. Do not publish private documents, credentials, access tokens, or personal account metadata.

## Validation

- Build before testing changed distribution JavaScript. Validate the final SVG, not only an intermediate layout.
- For visual changes, inspect representative A4 and A5 output and preserve the semantic and fixed-layout controls relevant to the change.
- Keep machine checks, opened images, browser print PDFs, macOS WKWebView PDFs, and actual paper acceptance separate in reports.
- Preserve historical receipts and fixtures. Add fresh release evidence instead of overwriting old results or counting them as new executions.
- Record concrete remaining limitations. A successful proof result is not a claim that every visual collision has been eliminated.

## Documentation and delivery

- Write new source comments, maintained guides, issue or PR text, and commit messages in English. Keep multilingual fixtures and original historical reports when their content is evidence.
- Lead documents with the problem and resulting behavior; include scope, exceptions, reasons, and verification needed by a new maintainer.
- Keep changes reviewable in focused commits. GitHub publication and direct commits are permitted when authorized by the current user request.
- Original project code uses [MIT](LICENSE). Include its copyright and permission notices in distributed copies or substantial portions. Preserve third-party notices and corresponding source obligations described in [the distribution guide](docs/licensing.md).
- Do not assume that an external reviewer or model is available. Report only reviews that actually occurred.
