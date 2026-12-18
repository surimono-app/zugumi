# RC42 supplementary browser checks

The [environment record](environment.json) is the approved, byte-identical join of the 21 formal intervals and 16 additional roles. The additional roles receive zero formal stages. The environment's publicationReady field is false because its producer verifies processes. Release approval also needs the accepted records and the separate publication checks.

The [candidate SDK preparation](sdk/prepared.json) and [guide proof](sdk/sdk-proof.json) identify the installed package and the A4/A5 SVG downloads for Chromium and WebKit. The [inventory](inventory.json) records both package versions and the hashes of their guides and extracted examples. Its `sdk.previous` entry records the preparation, proof and SVG hashes from rerunning RC41 in the RC42 environment. Those rerun files are omitted from this supplement. `acceptedInventorySHA256` and `acceptedPreparedSHA256` identify the accepted records in `evidence/rc41/supplement/`. The rerun and the accepted record agree on five preparation fields, `tgz`, `dist`, `installedPackage`, `guide` and `html`.

The RC41 implementation at `989eb600` predates the complete HTML example. Both installations used the same published guide. The `guideCommit` in the inventory identifies the RC41 release record at `4061c4c0` and the RC42 source at `3d59f6c0`, respectively. The `sourceCommit` and `sourceGuideSHA256` fields still identify each original implementation and its copy of the documentation. The installed example was read from the published guide.

To obtain the exact two package archives, open [the selected raw archive record](../raw-archive.json), follow its immutable archive README, and restore the registered archive. The files are sdk/zugumi-0.1.0-rc.41.tgz and sdk/zugumi-0.1.0-rc.42.tgz under the restored root. Compare their SHA-256 values with the inventory before use.

The [Chromium](lower/chromium/public.json) and [WebKit](lower/webkit/public.json) lower-continuation replays each cover 22 proof trials. The four PNGs per engine are view-mode illustrations. Native macOS WKWebView, physical printing and human assessment require separate evidence.
