# Remaining limits and follow-up checks

Start with the [1.0.0 release notes](releases/v1.md) and [diagram support guide](compatibility.md). When a drawing still looks wrong, retain its manuscript and the exact saved SVG, along with the renderer and provider versions, selected fonts, paper body, placement scale and diagnostics. These details make it possible to distinguish a layout difference from a viewer, font or print issue.

## Check the destination drawing

- **Small paper.** An A5 body can be too narrow for a diagram at its minimum readable type size. Keep the width or readability diagnostic and compare with a wider body before judging the layout.
- **Milestone marks.** Check date, task row and outline in the viewer that will use the SVG. The portable adjustments require verified source, geometry and provider styling. Fixed or explicitly styled diagrams, custom paper, and unrecognized geometry can retain an earlier transform or paint. A thin dashed outline can also lose contrast on paper.
- **Requirement labels.** Inspect the whole field text, including word gaps and explicit breaks. The verified correction is narrow, and other native-reader or authored-text combinations may still render differently.
- **Crowded native diagrams.** Check a specific visible collision or ambiguous path at the intended size. Candidate selection is conservative when it cannot verify endpoints, text ownership, or remaining clearance. Keep fixed layout and authored styles as comparison controls.

## Preserve the comparison

Compare before and after with the same source, fonts, provider, paper and scale. Reopen final A4 and A5 output as appropriate. Record browser SVG, browser PDF, [native WKWebView PDF](../integration/macos/README.md), and physical printing separately. The [RC42 evidence index](../evidence/rc42/README.md) and [acceptance procedure](rc42-acceptance.md) explain the frozen historical comparisons. Keep those archives and records intact, and bind any new record to its own source, runtime and environment.
