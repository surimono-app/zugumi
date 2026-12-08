"""Apply RC40's saved-drawing checks to the three retained ER comparisons.

Historical validators keep their baseline-specific improvement contracts.
The current release additionally binds every before/after observation to its
saved viewport, complete source records, relationship inventory and type.
"""

import json

from rc38_receipts import feature_conditions
from rc40_er_saved import validate_saved_er_phase
from rc40_receipt_common import bind_pairs, file_reader


FAMILIES = {
    "er-unbroken-padding",
    "er-identifier-clearance",
    "er-horizontal-clearance",
}


def validate_retained_er_stage(stage, output, identities):
    """Strengthen retained ER receipts after their original contract passes."""
    family, _engine = stage.name.rsplit("-", 1)
    if family not in FAMILIES:
        return

    def require(condition, message):
        if not condition:
            raise ValueError(stage.name + ": " + message)

    path = output / stage.artifact
    data = json.loads(path.read_text())
    require("dist/index.js" in identities and data.get("moduleSHA256") == identities["dist/index.js"],
            "Retained ER module differs from the frozen current renderer")
    require(data.get("developmentOnly") is not True and data.get("targetOnly") is not True,
            "A retained ER subset cannot authorize acceptance")
    # All three historical producers use this same independently declared
    # 24-condition matrix. Keep fixed and explicit appearances in the binding.
    cases, roots = bind_pairs(data, feature_conditions("er-identifier-clearance"), identities,
                              require, file_reader(path.parent, require))
    for name, pair in cases.items():
        for phase in ("before", "after"):
            # Older producers measure every table field and relationship label
            # but expose the newer role inventory only for the stacked branch.
            # Actual saved text sizes remain mandatory in either schema.
            validate_saved_er_phase(roots[name][phase], pair[phase], pair, require,
                                    require_text_floors=False)
