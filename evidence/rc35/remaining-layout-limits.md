# RC35 remaining layout limits

The unchanged catalogue has four retained diagnostic conditions per browser, with no new regression. New focused controls and optional host settings below are counted separately. Paper fit, readable text, preserved meaning and visual intersections are distinct questions.

## Unchanged catalogue

| Manuscript | Paper | Retained result | Available action |
| --- | --- | --- | --- |
| `er-fit-unbroken-lr` | A4 and A5 | The authored left-to-right layout with long unbroken identifiers exceeds the body width. Strict proof remains unsuccessful. | Use a larger body or explicitly choose an alternative source layout. The renderer does not silently replace the authored direction or shorten identifiers. |
| `sequence-orientation-unsupported` | A4 and A5 | The source asks for automatic orientation, which is supported only for class, state and ER diagrams. | Remove that request or use `orientation=preserve` / `nativeOrientation: "preserve"`. |

The earlier `c4-one-authored-caption` A5 contact is resolved in this release and is not in this remaining list.

## New focused controls

`inline-branches` remains 256 × 529.333 pt on A5 with 15 mm margins and an 8 pt type floor. The body height is 510.236 pt. The two A5 proof pages for this control therefore report `paper.overflow` instead of presenting a reduced drawing.

The same control fits A4 at 400.473 × 756.850 pt, with minimum type about 11.566 pt, but retains two native word breaks and `native-label-readability`. A4 proof pages 5 and 10 show those breaks and name the diagnostic. They are not diagnostic-free success examples.

The long captions in the `inline-tight-control` remain complete while native activation/lifeline strokes pass behind their spans. The frame-preservation control keeps its enclosed participants; it does not certify that every possible visual intersection has been eliminated.

## Explicit A5 host setting

A separate eight-condition study checked the same `inline-branches` manuscript in both pinned browsers. This is outside the 44-stage acceptance and outside the default 15 mm PDF books.

| Host choice | Size (pt) | Minimum type (pt) | Result in both browsers |
| --- | --- | --- | --- |
| A5, 15 mm margins | 256.000 × 529.333 | 8.000 | Height overflow |
| A5, 12 mm margins | 256.000 × 529.333 | 8.000 | Height overflow |
| A5, 10 mm margins | 260.473 × 538.583 | 8.140 | Strict proof succeeds; no diagnostics |
| A4, 15 mm margins | 400.473 × 756.850 | 11.566 | Fits; two word breaks remain |

For a document whose page design permits 10 mm margins, the host can choose:

```ts
{
  paper: Zugumi.paperPreset("A5", 10, 1),
  paperFit: "auto",
  minFontSizePt: 8,
  mode: "proof"
}
```

The 10 mm result retains the exact source, event order, frame membership, activation order and marker shapes. The saved SVG has no word splits or stacked labels. Changing the host's page body is explicit; the library's default 15 mm margins remain unchanged.

See [the complete optional study](optional-inline-a5/host-margin-study.json) and [its saved-image review](optional-inline-a5/visual-review.json). The comparison reader preserves the original default-setting results.

## Verification boundaries

Linux Chromium and WebKit, saved SVGs and digital PDF proofs were checked. Native macOS WKWebView and physical printing were not checked.

The self-contained Python gate passed all 776 selected tests. Forty-seven historical methods are explicitly excluded from that gate. Complete historical discovery remains incomplete because ten immutable old evidence inputs were unavailable with the missing original full-history attachment. The exclusion list and failed historical discovery logs remain available; no original history was invented or reconstructed.
