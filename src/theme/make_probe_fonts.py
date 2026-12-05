"""Regenerate the two original two-glyph fonts used by the browser glyph check."""

import base64
import io
from pathlib import Path
import struct

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables._c_m_a_p import cmap_format_13


def make_probe_font(name, advance):
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder([".notdef", "box"])
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((80, 0))
    pen.lineTo((80, 500))
    pen.lineTo((0, 500))
    pen.closePath()
    builder.setupGlyf({".notdef": TTGlyphPen(None).glyph(), "box": pen.glyph()})
    builder.setupHorizontalMetrics({".notdef": (advance, 0), "box": (advance, 0)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupCharacterMap({65: "box"})
    builder.setupNameTable(
        {
            "familyName": f"Zugumi Probe {name}",
            "styleName": "Regular",
            "psName": f"ZugumiProbe{name}",
        }
    )
    builder.setupOS2(
        sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200
    )
    builder.setupPost()

    # cmap format 13 maps a whole range to one glyph. Exclude controls and
    # surrogates. Two ranges are sufficient for all other Unicode scalar values.
    mapping = cmap_format_13()
    mapping.platformID = 3
    mapping.platEncID = 10
    mapping.language = 0
    mapping.reserved = 0
    mapping.nGroups = 2
    mapping.length = 16 + 12 * mapping.nGroups
    mapping.data = struct.pack(">IIIIII", 0x20, 0xD7FF, 1, 0xE000, 0x10FFFF, 1)
    mapping.cmap = {65: "box"}
    builder.font["cmap"].tables = [mapping]
    builder.font["head"].created = 2082844800
    builder.font["head"].modified = 2082844800
    builder.font.recalcTimestamp = False

    data = io.BytesIO()
    builder.save(data)
    return base64.b64encode(data.getvalue()).decode("ascii")


if __name__ == "__main__":
    probes = [make_probe_font("Tight", 350), make_probe_font("Wide", 1700)]
    output = Path(__file__).with_name("probe-font-data.ts")
    output.write_text(
        "// Original two-glyph coverage probes. Regenerate with make_probe_fonts.py.\n"
        "export const probeFontData = [\n"
        + "".join(f'  "{data}",\n' for data in probes)
        + "] as const;\n"
    )
