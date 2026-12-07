# Sequence activation shorthand in automatic paper layout

Automatic paper layout recognizes Mermaid's inline activation markers when it
matches a sequence manuscript to the rendered drawing. A message such as
`Client->>+Service: request` can now use the same bounded message-clearance,
height and tab-padding adjustments as a message followed by `activate Service`. This allows
supported drawings to recover unused space without changing their event order,
activation ownership, message text or arrowheads.

These forms already render through Mermaid. The change extends the source
analysis used by Zugumi's existing geometry adjustments; it does not introduce
a different sequence grammar or guarantee that every sequence will fit on A5.
Fixed layout and explicit padding retain their existing paths.

## Event order and ownership

Each inline marker represents two events. The message comes first. The
activation or deactivation follows it and receives its own event identifier.

| Source statement | First event | Second event |
| --- | --- | --- |
| `Client->>+Service: request` | Send the request from Client to Service. | Activate the receiver, Service. |
| `Service-->>-Client: reply` | Send the reply from Service to Client. | Deactivate the sender, Service. |
| `Service->>+Service: inspect` | Send a self message at the current activation depth. | Add one activation level to Service. |
| `Service-->>-Service: inspected` | Send a self reply at the current activation depth. | Remove one activation level from Service. |

The sender owns a `-` operation even when the receiver is a different
participant. Deactivating the receiver would associate the closing activation
with the wrong lifeline. Applying either operation before the message would
also change which activation edge owns a self-message endpoint.

For example, the following manuscript starts Service's outer activation,
performs a nested self call, closes that inner activation, and finally replies
before closing the outer activation:

```mermaid
sequenceDiagram
    participant Client
    participant Service
    Client->>+Service: request
    Service->>+Service: inspect
    Service-->>-Service: inspected
    Service-->>-Client: reply
```

Its analysis is equivalent to the explicit form below. Users do not need to
replace their shorthand with this form:

```text
sequenceDiagram
    participant Client
    participant Service
    Client->>Service: request
    activate Service
    Service->>Service: inspect
    activate Service
    Service-->>Service: inspected
    deactivate Service
    Service-->>Client: reply
    deactivate Service
```

Explicit `activate` and `deactivate` statements may be mixed with shorthand.
Both forms contribute to the same activation stack and event sequence. Blank
lines and whole-line comments contribute no events. A `+` or `-` in message
text remains ordinary text.

## The original manuscript remains the source of truth

`sequenceAnalysisLines` expands shorthand only in an internal analysis view.
That view is used by the height source binder, message and self-message source
binder, and message-label matching. The tab-padding audit also uses those bound
events. The analysis is never substituted for the manuscript
submitted to Mermaid or for the original `source` returned by the public API.
Source formatting, comments, line endings and the authored marker spelling are
therefore preserved.

The analysis records the same message, activation and control-frame event
positions that the native renderer exposes. Subsequent geometry passes must
still bind those events to the measured SVG. Recognizing a marker does not by
itself authorize moving an element. The existing checks for text, endpoint
ownership, arrow geometry, activation geometry and control-frame membership
continue to apply.

This distinction matters for self calls. The opening call uses the activation
depth before `+`; its matching closing call uses the depth before `-`. The
analysis preserves those depths and the separate start and end event
identifiers, including inside supported nested frames.

A native rerender for larger frame tabs must also preserve which participant
lifelines each frame visibly encloses. This includes a lifeline that happens to
lie inside the frame even when it has no message in that source block. The
final tab audit records source-bound frame identifiers and the enclosed
participant identifiers in drawing coordinates. A candidate that changes that
membership is rejected, even if its tab padding improves and all event text
remains identical.

## Bounded support and retained behavior

The common source binder accepts a deliberately limited sequence subset:

- The manuscript starts with `sequenceDiagram` and declares 2–12 unique
  `participant` entries before its events. Identifiers use letters, digits,
  underscores and hyphens, start with a letter or underscore, and match
  `[A-Za-z_][\w-]*`. Plain `as` aliases are supported.
- Messages use `->`, `-->`, `->>`, `-->>`, `-x`, `--x`, `-)` or `--)`, with at
  most one inline `+` or `-` immediately before the receiving identifier. Each
  message occupies one source line and has nonempty text.
- Activations are balanced, refer to declared participants and never exceed
  eight levels for one participant. An unmatched close or an activation left
  open at the end prevents these geometry adjustments.
- Supported frames are `alt`, `opt`, `loop`, `par`, `critical` and `break`, with
  matching `end` statements and compatible `else`, `and` or `option` branches.
  Frame nesting is limited to 12 levels. Existing support for authored condition
  rows remains unchanged.

The height binder limits the original manuscript to 16,384 characters and its
expanded, nonempty analysis lines to 512. The message binder additionally
limits the drawing to 128 messages. Individual geometry passes retain their
own stricter bounds; for example, message-column redistribution still limits
source length to 8,192 characters and control frames to 32.

Notes, actor symbols, participant creation or destruction, `autonumber`,
ambiguous multiple markers, semicolon-separated statements and authored breaks
inside participant or message text remain outside this bounded analysis.
Unknown SVG paths, marker geometry or transforms can also prevent an
adjustment. This is a limit of the optional geometry repairs, not a statement
that Mermaid cannot render those manuscripts. Supported native rendering and
its diagnostics remain available when a repair declines the source.

Automatic geometry repairs require an applicable paper layout, `paperFit`
other than `"fixed"`, and no explicit padding. A candidate must also pass the
existing page-fit, physical text-size and geometry checks. Failed measurements,
unsupported shapes or rejected candidates leave the preceding drawing
available. No new API option is required.

## Verification

The focused unit tests compare inline and explicit analysis, nested self-call
depths, mixed activation forms, hyphenated identifiers, comments, CRLF input and
unsupported or unbalanced controls:

```sh
bun test tests/native-sequence-activation.test.ts
```

The browser regression compares the exact final RC34 distribution with a newly
built distribution. Use a fresh output directory for each attempt and engine:

```sh
bun run build
python tests/inspect_sequence_inline_activation.py \
  --browser chromium \
  --previous-dist /path/to/rc34/dist \
  --dist dist \
  --output /path/to/new/inline-activation-chromium
python tests/inspect_sequence_inline_activation.py \
  --browser webkit \
  --previous-dist /path/to/rc34/dist \
  --dist dist \
  --output /path/to/new/inline-activation-webkit
```

That regression independently checks native provider events, final SVG message
identities, activation counts, control-frame membership, source preservation,
physical text and fixed-layout output. It reopens saved SVGs for typography
checks and includes the A5 strict-proof overflow that motivated the extension.
Its receipts describe the result of a particular execution; this guide does
not substitute for those receipts. Browser SVG checks do not establish browser
print-PDF, macOS WKWebView or physical-printer acceptance.

See [Sequence message spacing](sequence-message-columns.md) for the geometry
adjustments that this source support makes available.
