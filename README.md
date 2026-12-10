# Immutable RC39 Site archive

This branch preserves the original files of the Zugumi Site at source commit `655a55d7db45754a28a08ed486688ad7854712b1`, before its compact RC40 migration. It is archival storage, not an accepted RC40 renderer or the maintained development branch.

All 5,312 original files, including 4,042 historical evidence files, remain byte-identical. The 261,894,153 original bytes are content-deduplicated into 4,848 independently gzipped members in 33 packs (132,836,794 bytes). `original-files.json` records each original path, length, SHA-256 and Git blob identity; `original-history.json` identifies the historical subset. Every pack and reconstructed member was verified against the original Site checkout before publication.

## Restore or verify

Download this branch at an immutable commit, retaining the files under `archive/rc39/`. Run Python 3.12 or later:

```sh
python restore_site_archive.py --archive . --restore ../restored-rc39 --receipt ../restoration.json
```

Omit `--restore` to validate without writing extracted originals. The destination must be absent. `--source PATH` additionally checks all restored bytes against another original `dist` directory. No package manager, browser, network connection or external Python dependency is used by the verifier.

`manifest.json` intentionally has an unbound `baseURL`. A deployed reader supplies this archive commit's exact immutable raw-GitHub URL in a separate delivery manifest. The original manifest is never rewritten to create a circular self-reference. Local restoration is independent of HTTP availability, MIME types, redirect rules and Site deployment. Those checks are recorded by the migration, separately from this byte-preservation record.

Original license notices, fonts, source obligations and prior release records are preserved within the archive. Original Zugumi code is MIT; third-party assets retain their own notices. Do not infer a new license for any archived third-party file from this README. Do not rewrite this archival branch or treat a moving branch URL as an immutable asset identity.
