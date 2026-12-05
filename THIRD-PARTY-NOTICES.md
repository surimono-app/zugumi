# Third-party software included with Zugumi

Original Zugumi code is licensed under [MIT](LICENSE). Include its copyright and permission notices in copies or substantial portions of that code. The third-party software and fonts listed below retain their own copyright notices, licenses, disclaimers, and conditions. The original texts in `licenses/` and the imported source directories govern those components; the project license does not replace them.

## Distributed assets

| Asset | Included components | Notices and source records |
| --- | --- | --- |
| `dist/zugumi.js`, `dist/index.js`, and the original Surimono bridge | Original Zugumi rendering, validation, layout, and adapter code; two originally generated probe fonts. Upstream rendering engines are loaded separately | [Project license](LICENSE), `src/`, and `scripts/build.ts` |
| `dist/beautiful-1.1.3.js` | Beautiful Mermaid 1.1.3 (MIT), elkjs 0.11.1 (EPL-2.0), and entities 7.0.1 (BSD-2-Clause) | [Beautiful](licenses/beautiful-mermaid-1.1.3-MIT.txt), [elkjs](licenses/elkjs-0.11.1-EPL-2.0.md), [entities](licenses/entities-7.0.1-BSD-2-Clause.txt), [pinned sources](licenses/sources.json) |
| `comparison/vendor/mermaid-12.2.0.min.js` | Official Mermaid 12.2.0 (MIT) and its bundled dependencies, including elkjs **0.9.3** | [Mermaid](licenses/mermaid-12.2.0-MIT.txt), [package inventory](licenses/mermaid-inventory.json), [individual notices](licenses/mermaid-packages/) |
| Preview fonts and historical print examples | Noto Japanese fonts; DejaVu Math TeX Gyre, Liberation Serif, and Liberation Sans in some PDFs | [Noto](licenses/noto-cjk-debian-copyright.txt), [DejaVu](licenses/pdf-dejavu-Bitstream-Vera.txt), [Liberation](licenses/pdf-liberation-OFL.txt) |
| Pinned Surimono integration sources | Source assets copied from identified upstream commits under MIT | [Surimono source license](integration/surimono/upstream/LICENSE), [macOS upstream assets](integration/macos/upstream/) |

## ELK, elkjs, and corresponding source

The covered elkjs and Eclipse Layout Kernel sources included in this distribution are available under **Eclipse Public License 2.0**. Obtain them from the local [elk-sources directory](licenses/elk-sources/). [elk-sources.json](licenses/elk-sources.json) identifies the fixed commits, original archive locations, selected projects, and SHA-256 checksums. These archives contain the Java, Xtend, JavaScript, configuration, and upstream notices recorded by the distribution audit. [EPL-2.0 text](licenses/elkjs-0.11.1-EPL-2.0.md)

| Consumer | elkjs version | Included source |
| --- | --- | --- |
| Beautiful Mermaid | 0.11.1 | [elkjs release source](licenses/elk-sources/elkjs-0.11.1.tar.gz), [ELK projects](licenses/elk-sources/elk-core-c831ba4613df-sources.zip) |
| Official Mermaid | 0.9.3 | [elkjs release source](licenses/elk-sources/elkjs-0.9.3.tar.gz), [ELK projects](licenses/elk-sources/elk-core-7ca51784e42a-sources.zip) |

ELK's JavaScript workers also contain code compiled from other Java libraries. The included EMF GWT `emf-common` and `emf-ecore` 2.12.4 source is provided under **Eclipse Public License 1.0**: [emf-common](licenses/elk-sources/emf-common-2.12.4-sources.jar) and [emf-ecore](licenses/elk-sources/emf-ecore-2.12.4-sources.jar). JAR files can be opened as ZIP archives. The [Java library inventory](licenses/elk-java/inventory.json) records GWT, Guava, Xtext, Xtend, versions, source locations, and checksums. [EPL-1.0](licenses/elk-java/EPL-1.0.txt) · [Apache-2.0](licenses/elk-java/Apache-2.0.txt)

### JavaScript wrapper components

The ELK wrappers include Browserify loader code (`browser-pack`), `umd`, `insert-module-globals`, Babel helpers under MIT, and `web-worker` under Apache-2.0. The [wrapper inventory](licenses/elk-wrappers/inventory.json) contains their notices and provenance. For elkjs 0.9.3, the relevant `web-worker` module body matched versions 1.0.0 through 1.3.0; the recorded reconstruction used 1.3.0. elkjs 0.11.1 uses 1.4.1. [Recorded wrapper rebuild](evidence/elk-wrapper-rebuild.json)

The repository's wrapper rebuilds use upstream published GWT workers. A complete byte-identical rebuild of those workers from Java is not claimed; [the upstream snapshot dependency limitation](evidence/elk-gwt-build.json) is retained in the release evidence.

## Official Mermaid bundle

Each entry in [mermaid-inventory.json](licenses/mermaid-inventory.json) identifies a package, version, source archive and integrity information, and its applicable notices. This includes the D3 ISC/BSD components, Dagre and Graphlib author notices, Chevrotain's Apache-2.0 terms, and DOMPurify's alternative licenses.

DOMPurify 3.4.12 is offered under `MPL-2.0 OR Apache-2.0`. The kit preserves both license texts and upstream headers. A downstream distributor may choose an offered alternative for that component, while the other components retain their independent conditions. [Apache option](licenses/mermaid-packages/dompurify@3.4.12--LICENSE) · [MPL option](licenses/mermaid-packages/dompurify@3.4.12--LICENSE-MPL) · [Upstream header](licenses/mermaid-packages/dompurify@3.4.12--src--license_header)

Keep legal comments in the official JavaScript, including nested notices for Cytoscape, DOMPurify, Lodash/Underscore, and other bundled code. The distribution includes the recorded patches for [fastdom](licenses/mermaid-packages/fastdom.patch), [Rough.js](licenses/mermaid-packages/roughjs.patch), and the Venn library's [fmin](licenses/mermaid-packages/venn-fmin.patch). Conditions apply to code distributed in a bundle even when a particular diagram family is not selected at runtime.

## Japanese preview fonts

`comparison/font-data.js` contains WOFF subsets derived from the Japanese faces of Noto Sans CJK JP Regular 2.004 and Noto Serif CJK JP Regular 2.003. The subsets cover the bundled manuscripts, interface text, and diagnostics and are provided under **SIL Open Font License 1.1**. Their data records the original TTC hash, WOFF hashes, and copyright statements. [OFL text and copyright notices](licenses/preview-fonts-OFL.txt) · [Generation script](scripts/make_preview_fonts.py)

When the workbench exports an SVG with these font bytes embedded, it includes the applicable font notices. The product runtime ZIP excludes these Japanese preview fonts. Registering or selecting a user's separate font does not supply permission to redistribute that font.

The font-upload example uses a WOFF2 subset of Noto Sans Mono CJK JP Regular from the same pinned sans-serif collection. Preserve its copyright and OFL text when redistributing the sample independently. The workbench identifies that sample by its data hash when including its notices in an embedded SVG. [Example font](evidence/rc8/fonts/surimono-font-demo.woff2) · [Example notices](evidence/rc8/fonts/surimono-font-demo-OFL.txt)

<a id="書体を含む配布物"></a>

## Original probe fonts

`Zugumi Probe Tight` (732 bytes) and `Zugumi Probe Wide` (724 bytes) are original TrueType probe fonts generated for glyph checks. The generator defines an empty missing glyph and a four-point rectangle, with different advances. No third-party font files or outlines are generator inputs. The data and generator are covered by the project's [MIT License](LICENSE). [Generator](src/theme/make_probe_fonts.py) · [Data](src/theme/probe-font-data.ts) · [Build audit](evidence/bundle-contents.json)

The probes are temporary Canvas candidates for coverage measurement. The core renderer's ordinary standalone SVG names the resolved font family; it does not automatically embed a general-purpose font.

## Fonts in historical PDF and SVG evidence

Historical print examples use Noto Japanese font subsets and, in specified examples, DejaVu Math TeX Gyre Regular 2.37, Liberation Serif Regular 2.1.5, or Liberation Sans Regular 2.1.5. The supplied [DejaVu notices](licenses/pdf-dejavu-Bitstream-Vera.txt) and [Liberation notices](licenses/pdf-liberation-OFL.txt) cover those materials. Per-PDF and glyph-level records are retained in [the RC3 font inventory](evidence/rc3/pdf-fonts.json), [RC5 font inventory](evidence/rc5/pdf-fonts.json), and [RC9 output font audit](evidence/rc9/output-fonts.json).

The RC9 A5 book uses Noto Japanese faces for Japanese text, Liberation Sans for measurements and page information, and Liberation Serif in selected heading numerals. Earlier release records preserve the exact scope checked for their own outputs; these are historical observations, not a new audit of every later PDF.

Font software retains its own license when bundled or embedded. OFL's requirement for the font to remain under OFL does not require a document created with it to adopt OFL. Preserve the notices that accompany embedded font data. [Official OFL text](https://openfontlicense.org/open-font-license-official-text/)

## Downstream distribution

The maintained [license and distribution guide](docs/licensing.md) explains which notices and sources accompany the browser assets, how the host can reuse its own audited Mermaid, and which build tools are outside the shipped runtime. Always assess the actual files distributed, including any added fonts or modified upstream components.
