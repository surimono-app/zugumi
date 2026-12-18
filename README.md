# Zugumi 1.0.0

Zugumi lays out a Mermaid diagram for a measured page body. The browser measures the text and returns a standalone SVG. Your application chooses a paper size, places the result and handles printing.

## Open the example offline

1. Download [the bundled runtime](zugumi-1.0.0-runtime.zip) and [the example page](index.html). Use the raw file downloads on GitHub.
2. Extract the ZIP. Put `index.html` beside the extracted `dist/` folder.
3. Open the page in a browser. The diagram reads *Draft → Review → Print*. The page warns you if a fallback font is used. Keep the output together with its diagnostics.

The bundled archive supplies Mermaid 12.2.0. No local server or package installation is needed. Keep the licenses, notices and corresponding sources from the archive when redistributing it.

## Choose another integration

- [Host runtime](zugumi-1.0.0-runtime-host.zip) for a web view with the audited Mermaid script already available. Compare the script digest with `runtime.json` and load the provider before rendering.
- [Local SDK](zugumi-1.0.0.tgz) for ES modules and TypeScript. In an empty project, run `npm install --offline --ignore-scripts --no-audit --fund=false ./zugumi-1.0.0.tgz`. Supply the provider separately. The [package guide](https://github.com/surimono-app/zugumi/blob/f5a214d8ea259a3cdde586ada2bef44a8336cd4a/docs/package.md) covers browser and module use. The package remains private in its metadata and has no registry release.

## Inspect the figures

- [Gantt milestones](Zugumi-Gantt.pdf) shows the authored date and row of each event. Check the outline of a white active milestone as well as its position.
- [Requirement fields](Zugumi-Requirement.pdf) shows the spaces between words after the SVG is reopened. Check the spaces following the field names and inside the value.
- [Offline comparison](zugumi-1.0.0-comparison.zip) contains both PDFs and magnified crops. Extract the folder and open `OPEN.html`.
- [Paper review](zugumi-1.0.0-review.zip) includes 25 other manuscripts. Extract the folder and open `index.html` to see the A4 and A5 sheets. Some sheets explain a refusal to fit. Such a page carries a diagnostic and is not a successful drawing.

The [change notes](https://github.com/surimono-app/zugumi/blob/f5a214d8ea259a3cdde586ada2bef44a8336cd4a/docs/releases/v1.md) describe the supported automatic layouts and protected controls. Browser print, standalone PDF conversion and native WKWebView are separate checks. Physical printing and Surimono application integration remain untested here.

## Verify the download

Use [SHA256SUMS.txt](SHA256SUMS.txt) from the same immutable revision. For a single download, compare its `shasum -a 256` value with the matching row. With all eleven files in a directory, run `shasum -a 256 -c SHA256SUMS.txt`. Each runtime and proof ZIP has its own inventory. [release.json](release.json) binds this set to the implementation, guide, source tests and browser receipt.
