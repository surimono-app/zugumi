# License and distribution

**Original Zugumi code is available under the MIT License (`MIT`).** Commercial use, modification, and redistribution are permitted, including use in proprietary applications. The copyright notice and permission notice must accompany copies or substantial portions of the software. The exact grant and warranty disclaimer are in [LICENSE](../LICENSE). Third-party engines, fonts, imported host assets, and their source archives retain their own licenses.

## Applying the project license

The project uses MIT for permissive reuse of its original implementation. Keep the complete root license with source packages and include the copyright and permission notices when redistributing the original browser scripts or incorporating substantial portions into another product. The license does not require an independently authored host application's source to be published under MIT.

Authoritative references: [Open Source Initiative](https://opensource.org/license/mit) and [SPDX identifier and text](https://spdx.org/licenses/MIT.html).

Unless a file or directory carries a different notice, the root license applies to original Zugumi code, documentation, tests, and synthetic examples. Preserve applicable author notices. This license choice does not grant additional rights in dependencies or override their conditions.

## What each distribution contains

| Asset | License or license family | Distribution notes |
| --- | --- | --- |
| Zugumi core, bridge, and original supporting code | MIT | Include the copyright and permission notices in copies or substantial portions; keep the root license with project packages |
| Beautiful Mermaid 1.1.3 | MIT | Keep its copyright and permission text |
| `entities` 7.0.1 in the Beautiful bundle | BSD-2-Clause | Keep its notices |
| elkjs 0.11.1 and ELK used by Beautiful | EPL-2.0 | Preserve notices and make the corresponding covered source available |
| Official Mermaid 12.2.0 | MIT plus bundled dependencies | Use the package-level inventory, not only Mermaid's top-level license |
| elkjs 0.9.3 and ELK within official Mermaid | EPL-2.0 | Keep the source corresponding to this version as well |
| EMF components within ELK workers | EPL-1.0 | Keep their notices, license, and corresponding source |
| Japanese preview fonts and Liberation fonts | SIL OFL 1.1 | Font redistribution follows their own notices and license |
| DejaVu fonts used in some historical PDFs | Bitstream Vera terms and public-domain modifications | Keep the supplied font notices for those materials |
| Pinned Surimono source assets under `integration/*/upstream/` | MIT | Preserve their local license and author notices |

[THIRD-PARTY-NOTICES.md](../THIRD-PARTY-NOTICES.md) maps these components to the actual files. [The inventories](../licenses/) pin versions, checksums, upstream locations, and included source archives. Do not describe a distribution containing all of these components as “MIT only.”

## EPL-covered components

EPL-2.0 section 3 requires recipients to be told that covered source is available under the EPL and how to obtain it; covered source distribution includes that license. Preserve the existing notices. If you modify covered code, provide source corresponding to the version you distribute. EPL-1.0 contains its own source-availability requirements for the EMF components. Read the applicable [EPL-2.0 text](https://www.eclipse.org/legal/epl/epl-v20.html) and [EPL-1.0 text](https://www.eclipse.org/legal/epl/epl-v10.html).

Zugumi's independent code calls renderer interfaces and is distributed separately from those engines. This supports keeping an independently authored host application under its own license, including a proprietary license. Copying or modifying EPL-covered code changes the analysis; the top-level MIT license does not relicense such code. A host's terms must preserve recipients' applicable rights in the included components.

The repository carries ELK/elkjs source archives and EMF source JARs in [licenses/elk-sources](../licenses/elk-sources/). A JAR can be opened as a ZIP. The inventory also records other Java and wrapper dependencies. Retain the relative links from the notices when copying these materials into a product.

## Fonts and output documents

The core renderer embeds two small, originally generated probe fonts used for glyph checks; they use the project's MIT license. It does not automatically embed the Japanese preview fonts in product SVG output.

The comparison workbench includes subsets of Noto Sans CJK JP and Noto Serif CJK JP under SIL OFL 1.1. SVGs exported with those font bytes carry their notices. Redistributing a font file requires its own notices and license; merely registering a user-supplied font does not confer redistribution rights.

OFL distinguishes the font software from documents created using it. A document does not have to adopt the font's license, but bundled or embedded font software remains subject to its conditions. See the [official OFL text](https://openfontlicense.org/open-font-license-official-text/) and the included [font notices](../licenses/preview-fonts-OFL.txt).

## Package the files actually shipped

1. Build and identify the exact renderer assets your product will ship. An existing Mermaid in a host is reusable only when its version and bytes match the audited asset; a different version needs its own inventory.
2. Keep the selected bundles, their notices, and corresponding covered source together. Expose the notices from the product's license screen or another accessible local document.
3. Include added fonts and imported material under their own applicable terms. Preserve upstream legal comments in compiled JavaScript.
4. Verify the resulting package, not just the repository's development tree. Keep an archive and hashes for the release actually distributed.

See [package formats](package.md) for the JavaScript package and browser runtime ZIP. The runtime's `--host-mermaid` mode omits the duplicate official bundle while retaining its relevant notices and source inventory.

## Scope of existing audits

Historical audits inspected the pinned Mermaid distribution, nested packages, ELK wrappers, and font usage. The JavaScript wrapper rebuilds matched the upstream bundles. Rebuilding the GWT worker itself from Java was blocked by unavailable upstream snapshot dependencies; the project does not claim a complete from-Java byte-for-byte rebuild. See [the recorded build attempt](../evidence/elk-gwt-build.json) and [wrapper rebuild](../evidence/elk-wrapper-rebuild.json).

Development-only tools are separate from the shipped browser runtime. In particular, PDF inspection scripts may use PyMuPDF; adopting those tools as product or service functionality requires considering their own license. The pinned host app's store agreements and an actual macOS distribution are outside the scope of these repository license inventories.

The original Japanese commercial distribution audit remains as historical evidence at `.docs/commercial-license.md` in the full-history handoff. Statements that Zugumi's own license had not yet been chosen describe the earlier candidate; the current source includes the [MIT License](../LICENSE).

The initial RC28 handoff used 0BSD. Its archived packages, Git commits, browser receipts, and printed evidence retain their original contents. The [RC28 MIT amendment](releases/rc28-mit.md) changes the current source and newly generated packages, without rewriting those earlier deliveries or presenting their original hashes as hashes of the amended bundles.
