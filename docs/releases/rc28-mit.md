# RC28 MIT license amendment

This amendment changes the license for original Zugumi code from 0BSD to MIT.
The runtime version remains `0.1.0-rc.28`; it introduces no rendering or API
feature changes. The current source, package metadata, original-code build
notices, maintained documentation and newly generated distribution packages
identify MIT as the project license.

## Distribution requirements

MIT permits commercial use, modification and redistribution, including use in
proprietary applications. Include the copyright notice and permission notice
in copies or substantial portions of the software. The complete grant and
warranty disclaimer are in [LICENSE](../../LICENSE).

Bundled engines, fonts and corresponding source archives retain their own
licenses. The [distribution guide](../licensing.md) explains the notices and
sources that accompany Mermaid, Beautiful, ELK, EMF and the other components.
The project license does not replace those terms.

## Verification and earlier deliveries

The [amendment verification record](../../evidence/rc28/license-mit/verification.json)
binds the newly generated packages to their license and distribution hashes.
Its bundle comparison checks that the executable JavaScript payload matches
the original RC28 build after excluding the leading project-license comment.
Third-party bundles retain their original bytes and notices. The revised
packaging checks cover the MIT license and notice files actually delivered.

The original RC28 browser comparisons and physical-size PDFs remain historical
evidence for their recorded builds. Their source files, earlier package
versions and hashes are preserved; a changed license comment produces a new
bundle hash and is not silently substituted into the old receipts. The
amendment record identifies the checks performed for the revised delivery
separately from the earlier rendering checks.

The initial handoff used 0BSD. This amendment describes the current source and
new packages without rewriting earlier copies or the terms recorded in them.
