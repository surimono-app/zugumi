# Sequence message spacing

Automatic paper layout can move unused space between participant columns to make room for a message beside a lifeline or activation. This addresses drawings where shifting the label alone cannot provide enough space, but another participant gap has unused width. The drawing keeps its outer width and text size; participant order, event order and authored text remain intact.

The pass runs only for automatic paper layout without an explicit padding setting. Fixed layout and explicit padding continue to use their existing geometry. The earlier caption column pass keeps its original behavior and remains a separate candidate-selection signal.

## How a move is accepted

The renderer first binds the measured drawing to a supported sequence source. Participant declarations, message event identifiers, endpoints, text, arrow types, activation count and control-frame identities must agree. Self messages must use a recognized single cubic curve attached to the correct participant or activation. Unsupported syntax or unfamiliar graphics leave the drawing untouched.

Each participant gap has a minimum width derived from actor boxes and neighboring message labels. A self curve also reserves its full width and room beside the next participant's activation. When an obstructed label needs more space, the planner takes space only from gaps above these minima. The first and last participant centers and the total actor span stay fixed. If the required gaps cannot fit inside that span, the pass retains the original drawing.

The renderer translates actor boxes, labels, lifelines and activations together. Ordinary arrows keep their source and target attachments. Self curves translate as rigid shapes: their control points, width, height and terminal tangents do not change. Control-frame edges follow their original outer participants, and a separate check confirms that each frame contains the same participants after the move. All vertical coordinates remain unchanged in this pass.

The existing message-clearance functions then place labels inside the newly available space. A final measurement must prove that fewer message labels touch lifelines or activations, that no new text-to-ink contact appeared, and that appearance, text widths, activation widths and self-curve widths stayed stable. A failed check or an exception restores the original SVG, including root attributes. The height pass may subsequently remove measured empty vertical space; that operation has its own shape and authored-row checks.

## Deliberate limits

This is a bounded adjustment, not a general sequence layout engine. It admits at most 12 declared participants, 128 messages and 32 control frames in a source of at most 8,192 characters. It does not infer geometry for notes, actor symbols, participant creation or destruction, arbitrary paths, custom markers or transformed shapes. Message text is never shortened or wrapped by this pass.

A long message may still touch another element when the diagram has no safe donor width. Such drawings retain their original output. A successful adjustment proves fewer measured message contacts and no newly introduced text-to-ink contact; it does not certify that every pre-existing contact in an arbitrary drawing has disappeared.

## Preserve larger type when participant names wrap

The fragment candidate can wrap plain participant aliases to make space for a
long condition. When the preceding result has larger physical type, the
candidate measures and renders the participant, message and condition roles at
a size that preserves that result after the planned placement scale. Actor
boxes and frame tabs reserve space around the enlarged text.

This candidate is separate from moving unused message-column space. It may
change participant heading rows and the drawing's dimensions, but it must keep
source text, participant order, event endpoints, activations, frame membership
and authored condition rows. The completed drawing still passes the existing
fit and text-to-ink checks. An exception keeps the preceding result.

The additional type-preserving path requires 2–12 plain, uniquely declared
participant aliases in a manuscript of at most 8,192 characters. It excludes
actor symbols, creation/destruction, authored participant breaks, native
initialization directives and explicit padding. Fixed layout retains its
existing path. The focused check in
`tests/inspect_sequence_participant_wrap.py` compares final RC32 with the
current build on A4 and A5, including themes, planned scales and candidate
failure controls.

## Regression evidence

`tests/inspect_sequence_message_columns.py` compares complete RC27 and current SDK output in Chromium and WebKit. It uses browser geometry and parsed SVG attributes independently of the production planner. Its product conditions cover A4 and A5, ordinary messages, self replies, alternate arrowheads, nested and parallel frames, fixed layout, explicit padding and width-tight controls. Direct controls also cover altered source/event identities, unknown graphics and marker geometry, unsupported transforms, oversized input, measurement failure and failures during mutation. Protected controls must retain an identical canonical SVG, and failed direct passes must retain the exact complete SVG.

The caption whitespace regression additionally covers authored blank caption rows and verifies that candidate selection does not reduce the physical minimum text size. This matters because caption redistribution and message redistribution have different selection constraints: the latter cannot expand the drawing and must not activate the former's caption-specific gate.

Run the focused browser checks against a freshly built distribution and a separately preserved RC27 distribution:

```sh
bun run build
python tests/inspect_sequence_message_columns.py \
  --browser chromium \
  --previous-dist /path/to/rc27/dist \
  --dist dist \
  --output /tmp/zugumi-message-columns-chromium
python tests/inspect_sequence_message_columns.py \
  --browser webkit \
  --previous-dist /path/to/rc27/dist \
  --dist dist \
  --output /tmp/zugumi-message-columns-webkit
```

The script records source and distribution hashes, complete before/after SVGs, independent geometry observations and representative screenshots. Browser SVG evidence is separate from browser print output, macOS WKWebView output and physical paper acceptance.
