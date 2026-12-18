# Zugumi 1.0.0 site assets

[Release evidence](https://github.com/surimono-app/zugumi/tree/0d3709f1b71f3642f772271da57e850cc8d7ff87/evidence/v1) · [Site](https://zugumi-paper-routing.phyten.chatgpt.site/) · [Previous edition](https://zugumi-paper-routing.phyten.chatgpt.site/history/rc42/)

This immutable revision contains the additions to the RC42 site. Resolve the relative manifest base within this revision. The deployed reader uses the absolute URL at the exact published SHA. No personal files, credentials or worker configuration are required to decode the new pack.

1. Resolve a URL path against [routes.json](routes.json). Redirects retain the query. If the path has no entry, the earlier delivery still serves it. All previous routes also have an edition under `/history/rc42`.
2. Look up the physical file in [manifest.json](manifest.json). The key `p` names a pack. Verify the pack SHA-256 before taking `c` bytes at zero-based offset `o`.
3. Decompress that one gzip member. Compare the decoded byte count with `n` and its SHA-256 with `s`. The original content type is `t`.

[The migration map](route-map.json) records all 245 active rules. Its immutable references identify the former gzip bytes for each file shadowed by the stable edition. Of the 57,465 recorded paths and routing checks, 80 serve updated content at their existing URL. The stable edition adds 44 paths in its own layer. The historical aliases retain their content, redirect behavior and media types.

This pack is an input to publication. A deployment and live readback have separate records.
