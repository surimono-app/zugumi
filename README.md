# Zugumi

**Paper-aware Mermaid diagrams for browsers and desktop web views.**

Zugumi lays out diagrams for a real text area, such as an A4 or A5 page, while preserving the source's labels, connections, arrowheads, groups, and explicit line breaks. It returns a standalone SVG with physical dimensions, measured typography, and diagnostics that a host can use before printing.

The project is a **v0.1 release candidate**. It runs offline after its JavaScript assets and fonts are available. A host application does not need Node.js, Bun, a server, or a remote rendering service at runtime.

[Host API](docs/api.md) · [Layout recipes](docs/layout-recipes.md) · [Diagram support](docs/compatibility.md) · [Architecture](docs/architecture.md) · [Development](docs/development.md) · [Packages](docs/package.md) · [License and distribution](docs/licensing.md) · [RC41 changes](docs/releases/rc41.md)

**RC41** improves small-paper readability. In the [SVG comparisons](evidence/rc41/README.md),
three Journey participants have space around their markers and the A5 class example
keeps identifiers intact with an explicit `minFontSizePt: 10`. [Try the offline example](docs/package.md#render-save-and-print-from-the-installed-es-module)
to render, save and print a diagram with a 15 mm margin.

## What it does

- Measures the selected fonts in the browser and uses their actual dimensions for layout.
- Fits and folds flowcharts into the available width and height. The default folded reading order returns to the start of each new row or column.
- Handles flowcharts, UML, ER, C4, architecture, planning, and several quantitative diagram families through a pinned Mermaid adapter.
- Compares a bounded set of layouts, preserving authored semantics and reporting remaining limitations.
- Exports SVG with searchable text, local marker references, and dimensions in points.
- Separates strict proof requests from explicitly permitted viewing substitutions.
- Lets the host keep control of fonts, page margins, placement scale, pagination, and printing.

`ok: true` means that the implemented acceptance checks passed for the returned result. It does not guarantee that every possible label collision has been eliminated. Check `diagnostics`, `fits`, the final measurements, and the visual result. See [current limitations](docs/compatibility.md#current-limitations).

## Build and try it

The development toolchain is pinned to **Bun 1.3.14**. The first install needs registry access or a populated local package cache.

The public repository contains the complete source, fixtures, pinned assets, licenses, and contributor tooling. Its initial import corresponds to the MIT-amended RC28 source at local commit `b3b91103c94f130c2408a3a75c9ea3d0aa958b7d`. The recovered development history and large historical rendering evidence remain available in the separate full-history handoff. The public Git history starts with this source import; the separate recovered history has different commit identifiers.

```sh
git clone https://github.com/surimono-app/zugumi.git
cd zugumi
bun install --frozen-lockfile
bun run check
bun run build
```

Open [examples/browser.html](examples/browser.html) directly in a browser after building for an English playground. Edit Mermaid source, choose A4 or A5, compare engines and themes, inspect physical dimensions and diagnostics, and save the exact manuscript or an accepted standalone SVG. It uses installed Latin or Japanese fonts, works offline, and distinguishes strict proof checks from viewing with permitted style differences. Editing any input invalidates the previous download.

The larger [comparison workbench](comparison/index.html) compares A4 and A5 side by side and exposes more layout settings. Its UI and historical example books currently use Japanese. Its bundled Japanese preview fonts work without installing a Japanese system font.

The generated `dist/` directory is excluded from Git. Build it before opening the workbench or using the browser API. The build creates the core renderer, optional Beautiful adapter, Surimono bridge, and TypeScript declarations. See [package usage](docs/package.md) for the ESM entry and installable package archive; no npm registry publication is implied.

## Embed a diagram

Load the pinned Mermaid bundle and Zugumi in the same browser document or web-view world:

```html
<script src="comparison/vendor/mermaid-12.2.0.min.js"></script>
<script src="dist/zugumi.js"></script>
<div id="diagram"></div>
```

```js
const fontFamilies = ["Arial", "Liberation Sans", "Helvetica"];
const result = await Zugumi.renderDiagram({
  source: "flowchart LR\nA[Draft] --> B{Review}\nB -->|Accepted| C[Print]\nB -.->|Revise| A",
  mermaid: globalThis.mermaid,
  engine: "print",
  mode: "proof",
  theme: {
    ...Zugumi.builtinThemes.aizuri,
    fonts: {
      node: fontFamilies,
      edge: fontFamilies,
      group: fontFamilies,
    },
  },
  paper: Zugumi.paperPreset("A5", 15, 1),
  paperFold: "auto",
  allowFontFallback: true,
});

if (result.ok && result.fits) {
  const parsed = new DOMParser().parseFromString(result.svg, "image/svg+xml");
  document.getElementById("diagram").replaceChildren(
    document.importNode(parsed.documentElement, true),
  );
  console.log(result.fits, result.placement.after, result.diagnostics);
} else {
  document.getElementById("diagram").replaceChildren();
  console.error(result.diagnostics);
}
```

The example uses an installed Latin font from its explicit candidate list. For Japanese content, use the built-in Japanese font candidates or register an appropriate font with `registerDiagramFont`. Font availability and glyph coverage are checked; supplying a font name does not install that font. See [font handling](docs/api.md#fonts).

### Three rendering engines

| `engine` | Behavior | Required assets |
| --- | --- | --- |
| `print` | Paper-aware flowchart layout and diagram-specific improvements | `zugumi.js` and an injected Mermaid 12.2.0 instance |
| `mermaid` | The pinned official layout as a reference, with Zugumi's output checks | `zugumi.js` and an injected Mermaid 12.2.0 instance |
| `beautiful` | Checked flowchart subset through Beautiful Mermaid 1.1.3 | `zugumi.js` and `beautiful-1.1.3.js` |

The adapters do not implement interchangeable coverage of all Mermaid syntax. [The support guide](docs/compatibility.md) describes the supported declarations, rejected constructs, and explicit fallback policy.

## Keep layout preferences with a manuscript

Zugumi reads optional Mermaid comments in the preamble. Ordinary Mermaid treats them as comments.

```mermaid
flowchart LR
  %% zugumi: fold=auto style=return fit=auto
  %% zugumi: [width<=125mm] lanes=3
  A[Requirements] --> B[Design] --> C[Implement]
  C --> D[Test] --> E[Review] --> F[Release]
```

Explicit host options take precedence over manuscript options. Page dimensions, font loading, and the final print scale remain under host control. [Manuscript option reference](docs/api.md#manuscript-options)

## Development and evidence

[CONTRIBUTING.md](CONTRIBUTING.md) describes the change and review workflow. [The development guide](docs/development.md) separates fast source checks, browser regressions, printed PDFs, and actual macOS or printer acceptance.

The source repository retains the development fixtures and license sources. The RC27 baseline includes 26 supported declaration families and 360 engineering manuscripts. Historical acceptance reports, original design documents, and large rendered artifacts remain in the full-history handoff. These earlier records describe their own releases only; they are not a claim that later source changes reran those checks.

RC41 used one [90-stage browser plan](docs/rc41-acceptance.md) for 360 manuscripts
on A4 and A5 in Chromium and WebKit. The [verification record](evidence/rc41/verification.json)
separates the 1,440 conditions from the two baseline comparisons. The [A4](evidence/rc41/review-2/proof-A4.pdf)
and [A5](evidence/rc41/review-2/proof-A5.pdf) proof books show the selected drawings
at their measured sizes or give the reason a drawing cannot fit.

See the [current-source Python gate](docs/python-source-checks.md), [continuation guide](docs/public-handoff.md),
[next implementation work](docs/next-steps.md) and the [RC39 baseline](docs/releases/rc39.md).
Earlier [RC38](docs/releases/rc38.md), [RC37](docs/releases/rc37.md), [RC36](docs/releases/rc36.md), [RC35](docs/releases/rc35.md), [RC34](docs/releases/rc34.md), [RC33](docs/releases/rc33.md), [RC32](docs/releases/rc32.md), [RC31](docs/releases/rc31.md), [RC30](docs/releases/rc30.md), [RC29](docs/releases/rc29.md), and [RC28](docs/releases/rc28.md) records remain specific to their own releases.

Maintained guides and new contributions use English. Japanese layout fixtures remain in the source repository. Original Japanese design and release records remain unchanged in the historical handoff.

<a id="開発キットを検証する"></a>

The fast `bun run check` suite uses the source checkout. The complete Python historical acceptance suite reads immutable SVG, PDF, and measurement records from earlier release kits and therefore requires the full-history handoff. Do not interpret missing archive inputs as new rendering failures.

### Verify an archived development kit

Historical source ZIPs carry a file manifest and patch provenance. From the extracted `zugumi` directory, run:

```sh
python3 scripts/check_archive.py /path/to/zugumi-0.1.0-rc.27.zip
```

The optional `--baseline-repo`, `--previous-candidate`, and `--rebuild` checks require the matching historical inputs and pinned toolchain. [Archive verification details](docs/development.md#historical-archives)

## Surimono integration

Zugumi was developed for [Surimono](https://github.com/phyten/surimono), but the browser renderer is independent of the host application. The optional bridge accepts the host's measured content area and preserves the complete source diagram while the host paginates it. Font size and page margins remain configurable through the theme and paper contract. [Integration responsibilities](docs/api.md#host-integration) · [Pinned Surimono integration](integration/surimono/README.md) · [macOS acceptance procedure](integration/macos/README.md)

## License

Original Zugumi code is licensed under the **[MIT License](LICENSE)**. It permits commercial use, modification, and redistribution, including use in proprietary applications. Include the copyright notice and permission notice in copies or substantial portions of the software.

Bundled third-party software and fonts keep their own licenses. In particular, the Mermaid and Beautiful distributions include ELK/elkjs and EMF components with EPL source-availability obligations. Preserve the relevant notices and corresponding sources when distributing those assets. [Third-party notices](THIRD-PARTY-NOTICES.md) · [Distribution guide](docs/licensing.md)

The initial RC28 handoff used 0BSD. The [MIT amendment](docs/releases/rc28-mit.md) changes the current source and new packages; earlier delivered versions and their verification records retain their original contents.
