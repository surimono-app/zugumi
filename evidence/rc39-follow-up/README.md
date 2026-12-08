# Follow-up candidates after the frozen RC39 implementation

Two separate experiments narrow the next implementation work. Neither changes
the shipped RC39 JavaScript or contributes to its 66 accepted browser stages.
The original project design remains complete; these are bounded renderer
extensions and their presentation tradeoffs.

| Candidate | Demonstrated change | Constraint or work still remaining |
|---|---|---|
| [Staggered passive participant heading](passive-header/README.md) | Removes six measured self-message contacts in four A5 / scale-0.75 browser/theme conditions, with unchanged outer width and event coordinates. | Moves one heading above the common row and adds a leading lifeline segment. The participant can appear to start earlier. It changes the existing presentation contract and needs a separate design decision. |
| [Joint ER table width allocation](er-density/README.md) | Reduces PAYMENT_ATTEMPT comments from eight to five rows in the two saved A5 / scale-0.8 drawings while retaining cell gutters and text sizes. | Retains the current total height. One WebKit donor comment grows from three to four rows. Public candidate selection and vertical recomputation remain unimplemented. |

The implementation baseline is the accepted RC39 source at
[`6c7ccfb0dd962f0cf78210da69df93ec1a88e26a`](https://github.com/surimono-app/zugumi/tree/6c7ccfb0dd962f0cf78210da69df93ec1a88e26a).
The experiments identify their original local execution commit and source
hashes without claiming that the public commit was rebuilt or tested again.
The release's public-source equivalence receipt binds the matching complete
Git tree and file modes.

The passive-heading directory is a public subset with the complete measured
browser JSON, implementation and representative SVGs. Its manifest describes
omitted PNGs and direct-control drawings. The full set is in the RC39 verification
archive at `delivery/next-step-evidence/`. The ER directory contains its complete
small experiment set, also carried at `delivery/er-density-next-step/`.

Read each candidate's scope and reproduction instructions before applying any
code. Passing its focused checks is not production acceptance or physical-print
verification. Keep the accepted renderer as the baseline for the next release.
