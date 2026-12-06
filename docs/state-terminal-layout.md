# Horizontal state chains on narrow paper

A short state diagram can still exceed A5 when its two state names are long,
indivisible identifiers. The initial symbol, final symbol and transition label
each consume a horizontal rank in the native drawing. Reducing the font or
splitting a word cannot always recover that space while respecting the host's
minimum text size.

Zugumi can compare a compact placement for a recognized two-state chain. The
states retain their complete labels, dimensions and authored left-to-right or
right-to-left order. The initial symbol moves above the first state and the
final symbol moves below the last state. The transition between the states
remains horizontal; its caption moves above the connection. The result uses
more vertical space to recover horizontal room.

The original source is unchanged. The normal physical-size checks still apply
to the final SVG, including a host's planned scale and minimum font size. A
larger minimum can therefore keep a diagram in overflow even when this
placement reduces its width.

Candidate selection also preserves the prior physical text size. A layout
with fewer word splits is not adopted when it would require smaller text than
the selected candidate. Such a diagram can retain a readability diagnostic;
the presence of an optional placement does not imply that every long-label
variant is resolved.

## Scope and preservation

The optional pass accepts one flat, explicitly horizontal chain with two named
states and three transitions: initial to first state, first to second state,
and second state to final. Initial and final transitions must have no captions.
Named states must have distinct visible labels. Authored line breaks remain in
their original text elements.

| Condition | Behavior |
| --- | --- |
| The existing candidate fits the available width | Keep its existing placement. |
| `paperFit: "fixed"` | Preserve the native drawing. |
| Explicit host padding or mandatory theme padding | Preserve the requested padding path. |
| Branches, cycles, nested states, notes or source styles | Retain the established native alternatives. |
| Unsupported shapes, marker paint or transforms | Decline the optional placement. |
| The final viewport or endpoint check fails | Restore the preceding SVG and its view box. |

The adapter matches actual SVG state labels and each transition's endpoint
owners to the source. It retains the existing shapes and arrowhead definitions.
The postcondition checks the same labeled topology, node overlap, edge
crossings and unrelated-node passages. An unfamiliar provider output does not
receive an optimistic geometry result.

## Verification

`tests/native-state-terminals.test.ts` covers source recognition, both horizontal
directions, width allocation, caption clearance and invalid measurements.
`tests/inspect_state_terminals.py` renders the previous and current distributions
in a pinned browser environment, saves the final SVGs, and checks their labels,
relationships, physical text sizes and page fit. It also protects fixed layout,
explicit padding, authored line breaks, supported scales, custom text floors,
malformed SVG inputs and atomic rollback.

```sh
python tests/inspect_state_terminals.py \
  --browser chromium \
  --previous-dist /path/to/rc33/dist \
  --dist dist \
  --output evidence/rc34/state-terminals/chromium
```

Run the corresponding `webkit` command into a separate output directory. Keep
each receipt and its SVGs with the exact bundle hashes it identifies. Browser
measurements and screenshots do not establish native macOS WKWebView or
physical-printer acceptance.
