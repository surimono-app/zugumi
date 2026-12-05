"""An export can lose visual semantics even when the layout still has its data."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_printed_routes import printed_metrics
from generate_route_manuscripts import Case


class PrintedRouteTests(unittest.TestCase):
    case = Case(
        "proof",
        "sample",
        "TB",
        'flowchart TB\nN0["受付"]\nN1["校正"]\nN0 -.->|通常| N1',
        "sumikei",
        "A5",
        {"N0": "受付", "N1": "校正"},
        {},
        [["N0", "N1", "none", "arrow_point", "通常"]],
        {},
    )
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="75pt" height="75pt">
      <defs><marker id="tip"><path d="M0,0 L8,4 L0,8 Z"/></marker></defs>
      <g data-node="N0"><text><tspan>受付</tspan></text></g>
      <g data-node="N1"><text><tspan>校正</tspan></text></g>
      <g data-edge="e" data-start="N0" data-end="N1">
        <path d="M10 10 L10 80" stroke-width="1px" stroke-dasharray="3px, 3px" marker-end="url(#tip)"/>
      </g>
      <g data-edge-label="e"><text><tspan>通常</tspan></text></g>
      </svg>"""

    def audit(self, svg):
        return printed_metrics(
            self.case,
            {"svg": svg, "fits": True, "totalScale": 1, "bends": 0, "crossings": 0},
            1,
        )

    def test_reads_the_exported_markers_and_caption(self):
        data = self.audit(self.svg)
        self.assertEqual(data["markers"], {"arrow_point": 1})
        self.assertEqual(data["captions"], 1)

    def test_rejects_mutations_only_in_the_svg(self):
        for start, replacement, location in (
            ("通常", "臨時", "条件文"),
            ("3px, 3px", "none", "破線"),
            ("1px", "2px", "線幅"),
            ("M0,0 L8,4 L0,8 Z", "M1,1 L7,7 M1,7 L7,1", "端記号"),
            ('data-end="N1"', 'data-end="N0"', "接続端"),
        ):
            with (
                self.subTest(location=location),
                self.assertRaisesRegex(ValueError, location),
            ):
                self.audit(self.svg.replace(start, replacement))
