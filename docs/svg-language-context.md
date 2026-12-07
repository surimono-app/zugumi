# Standalone SVG keeps its measured language

A diagram can use the same font file and text yet acquire different glyph
widths when saved outside its HTML host. Font shaping can select localized
forms using the inherited language. Before RC37, the normalizer measured SVG
inside an HTML document but did not carry that document's language into the
standalone SVG. A Benigara ER table rendered under `lang="ja"` reproduced this
problem in both pinned browsers.

## What changes

When the input SVG has neither `lang` nor a namespaced `xml:lang`, the normalizer
walks its actual DOM ancestry, including the measurement shadow root's host.
It copies the nearest explicit language to the SVG root before measuring text
or freezing styles. The saved SVG can then reproduce the language used for
the measured result without relying on its future embedding page.

An explicit SVG language is retained. Empty values mean that the language is
unknown and are also retained. Namespaced `xml:lang` takes precedence while
reading an ancestor, and nested author declarations are untouched. A literal
HTML attribute named `xml:lang` without an XML namespace is not treated as a
language declaration. If no ancestor declares a language, no language is
invented from the browser locale or from the manuscript's characters.

This follows the language rules in the [SVG document structure specification](https://www.w3.org/TR/SVG2/struct.html#LangSpaceAttrs)
and the [HTML language determination algorithm](https://html.spec.whatwg.org/multipage/dom.html#the-lang-and-xml:lang-attributes).
The change does not add a host API option or translate source text. Hosts that
need a particular language should declare it on their rendering document.
HTTP and meta-based fallback languages without a DOM declaration are outside
this explicit inheritance repair.

## Verification

`tests/inspect_svg_language_context.py` renders the same Benigara ER manuscript
with the exact RC36 distribution and the current distribution on A4 and A5.
It measures the inline output, writes the returned SVG bytes to a file, opens
that file as an independent SVG document, and measures every text element
again. The current output must retain `lang="ja"` and the measured positions,
widths and heights. The old file is saved unchanged as the defect control.

Twelve additional browser controls cover inherited language, a nearer body
declaration, an explicitly unknown language, root declarations, XML precedence,
nested overrides, nonnamespaced HTML `xml:lang`, and an unspecified language.
The tests use the pinned Japanese font faces and block external requests.

Historical layout comparisons run in an explicitly Japanese HTML consumer.
Their canonical comparison may therefore treat a missing root language as
that known inherited language. It preserves explicit empty values, other
languages, `xml:lang`, and every nested declaration. Passing
`inherited_language=None` retains the earlier strict attribute comparison.
This only affects comparison signatures; saved baseline files remain intact.
