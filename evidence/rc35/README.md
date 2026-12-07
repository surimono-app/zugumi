# RC35 verified release evidence

RC35 clears an authored C4 caption on A5, recognizes inline sequence activation notation for the existing layout repairs, and rejects malformed rendering requests before provider work. The original design and ZG-01 through ZG-12 remain complete.

## Recorded result

- All **44 acceptance stages** passed on pinned Chromium and Linux WebKit.
- Each browser checked **360 manuscripts / 720 A4–A5 conditions**: **zero regressions**, one new clean condition and four retained diagnostic conditions.
- **870 Bun tests** and **776 self-contained Python tests** passed. Type checking, bundle isolation and isolated SDK consumers passed.
- An independent checkout fetched from GitHub rebuilt all **146 distribution files**, including 142 type declarations, byte-for-byte.
- All **20 digital proof pages** were visually reviewed. A5 includes two explicit overflow pages; A4 includes two retained readability-warning pages.
- A separate **eight-condition host-setting study** verifies that the new nested activation control fits A5 with explicitly selected 10 mm margins and an 8 pt floor. The default 15 mm settings are unchanged.

The [final verification receipt](verification.json) binds these records. The [complete stage-record archive](acceptance-records.tar.xz) contains every final stage receipt, log and browser probe. Its [manifest](acceptance-records-manifest.json) identifies every member. Complete raw SVGs, raster images, pinned comparison distributions and runtime are preserved in the delivered continuation and verification archives.

## Review

- [Shared comparison reader and exact-size PDFs](https://zugumi-paper-routing.phyten.chatgpt.site/evidence/rc35/review-1/online.html)
- [Source checks and their scope](source-checks.json)
- [Independent public-source reproduction](public-source-reproduction.json)
- [Remaining conditions and explicit host choices](remaining-layout-limits.md)
- [Development and reproduction guide](../../docs/development.md)

The original full-history attachment was unavailable. Forty-seven historical Python methods are explicitly excluded from the current-source gate; the complete historical suite is not claimed as passing. The public-history archive contains the actual public Git repository history, not a reconstructed original development history.

These Linux browser and digital-proof checks do not establish native macOS WKWebView or physical-printer acceptance.
