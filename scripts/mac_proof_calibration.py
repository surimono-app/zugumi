"""Four small known PDFs pages for checking the native Quartz measurement path.

The fixtures use standard PDF operators and the built-in Helvetica font. The
numbers below are determined from the written transforms; no system fonts or
third-party PDF packages are needed to generate them.
"""

import hashlib
import math

EXPECTED = [
    # final text em, thinnest ordinary stroke, shown text ops, strokes, unresolved
    (8.0, 0.48, 1, 1, 0),
    (6.0, 0.40, 2, 2, 0),
    (0.0, 0.00, 0, 1, 0),
    (9.0, 0.60, 1, 1, 1),
]
FIELDS = (
    "minimumTextPt",
    "minimumStrokePt",
    "shownTextOperations",
    "paintedStrokes",
    "unmeasuredOperations",
)


def build_pdf():
    def stream(content, attributes=b""):
        return (
            b"<< "
            + attributes
            + b" /Length "
            + str(len(content)).encode()
            + b" >>\nstream\n"
            + content
            + b"\nendstream"
        )

    def page(content, resources):
        return (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << "
            + resources
            + b" >> /Contents "
            + str(content).encode()
            + b" 0 R >>"
        )

    font = b"/Font << /H 3 0 R >>"
    form = b"/Type /XObject /Subtype /Form /BBox [0 0 140 140]"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",  # 1
        b"<< /Type /Pages /Kids [4 0 R 6 0 R 11 0 R 13 0 R] /Count 4 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        page(5, font),
        stream(
            b"q .8 0 0 .8 10 10 cm .6 w 0 0 m 100 0 l S "
            b"BT /H 10 Tf 1 0 0 1 20 50 Tm (SCALE) Tj ET Q"
        ),  # 5
        page(7, font + b" /XObject << /Outer 8 0 R >>"),
        stream(
            b"q 2 0 0 2 5 5 cm /Outer Do Q .65 w 10 10 m 100 10 l S "
            b"BT /H 9 Tf 20 100 Td (RESTORED) Tj ET"
        ),  # 7
        stream(
            b"/Inner Do",
            form
            + b" /Matrix [1 0 0 .5 0 0] /Resources << /XObject << /Inner 9 0 R >> >>",
        ),
        stream(
            b"/Thin gs 5 10 m 95 10 l S BT /H 6 Tf 5 80 Td [(IN) 10 (NER)] TJ "
            b"/H 1 Tf () Tj 3 Tr (INVISIBLE) Tj ET",
            form + b" /Resources << " + font + b" /ExtGState << /Thin 10 0 R >> >>",
        ),
        b"<< /Type /ExtGState /LW .4 >>",  # 10
        page(12, font),
        stream(b"0 w 10 10 m 100 10 l S BT /H 1 Tf 3 Tr (INVISIBLE) Tj ET"),
        page(14, font + b" /XObject << /Raster 15 0 R >>"),
        stream(b".6 w 10 10 m 100 10 l S BT /H 9 Tf 20 80 Td (LABEL) Tj ET /Raster Do"),
        stream(
            b"\x00",
            b"/Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8",
        ),
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    start = len(data)
    data.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    )
    return bytes(data)


def validate(record):
    if (
        not isinstance(record, dict)
        or record.get("fixtureSHA256") != hashlib.sha256(build_pdf()).hexdigest()
    ):
        raise ValueError("PDF測定器の校正用原稿が違います。")
    rows = record.get("pages")
    if (
        not isinstance(rows, list)
        or len(rows) != len(EXPECTED)
        or not all(isinstance(r, dict) for r in rows)
    ):
        raise ValueError("PDF測定器の4校正条件が揃っていません。")
    for index, (row, expected) in enumerate(zip(rows, EXPECTED), start=1):
        for name, wanted in zip(FIELDS, expected):
            value = row.get(name)
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or abs(value - wanted) > 1e-5
            ):
                raise ValueError(
                    f"PDF測定器の校正に失敗しました（{index}ページ、{name} は {value}、期待 {wanted}）。"
                )
