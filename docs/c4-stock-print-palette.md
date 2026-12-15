# Stock C4 containers on default paper proofs

On Sumikei A5 print proofs the stock C4 container fill is saturated enough
that a small dark caption competes with its background. Preserve the node's
outline, the relationship labels, and the selected layout. Give only the
recognizable stock container body a pale blue fill when the observed dark
label is at least 7:1 against that fill. That color choice changes the sample
dark ink's nominal contrast from about 4.5:1 to 11.3:1. It is not a claim about
all browser or paper combinations.

This palette only applies to automatic native C4Container and C4Deployment in
proof mode with the exact built-in Sumikei appearance. It never runs for
view or fixed layout, explicit appearance/minimum font requests, white or
custom/night themes, or the official Mermaid route. A C4 source with any
potential author/tag paint opts out as a whole. A matching RGB value alone
cannot tell us which part of a mixed diagram the author chose to color.
Unknown stock surface shapes, inline style/opacity overrides, and dark-canvas
or light-text variants are preserved, not recolored. No new renderer setting
or public API is added.

After building a baseline and this source into separate distribution folders,
compare both browser engines using fresh output folders:

```sh
python tests/inspect_c4_print_palette.py --browser chromium --strict-environment \
  --paper A5 --previous-dist /path/to/baseline/dist --dist dist \
  --output /path/to/fresh/chromium-evidence
```

Repeat for WebKit and A4; omitting `--strict-environment` permits font fallback
for a workstation observation, not acceptance. The focused probe checks two
public synthetic diagrams and four protected controls. It compares source,
layout/diagnostic metadata, canonical SVG, and the rendered PNGs before and
after. It does not substitute for the full release matrix, PDF printing,
macOS WKWebView, physical paper review, or application integration testing.
