"""Declare required RC40 requests independently of producer output."""

ER_CONTROLS = {
    "positive", "uniform-comment-paint", "uniform-comment-opacity", "uniform-comment-decoration",
    "row-dependent-paint", "row-dependent-opacity", "row-dependent-decoration", "row-dependent-display",
    "row-dependent-decoration-color", "row-dependent-decoration-style", "row-dependent-decoration-thickness",
    "mismatched-record", "authored-comment", "unknown-transform",
    "unknown-route", "unknown-marker", "occupied-growth-strip",
    "unknown-filter", "unknown-clip", "unknown-mask", "unknown-text-shadow",
    "ancestor-filter", "root-clip", "root-mask",
    "late-measurement-rollback", "namespace-rollback", "nonfinite-cell-rollback", "write-rollback",
    "late-comment-rollback", "late-root-opacity-rollback", "late-marker-definition-rollback", "late-viewbox-rollback",
}
TAB_CONTROLS = {
    "available", "idempotent", "source-message", "source-alias", "source-kind", "source-condition",
    "frame-identity", "duplicate-frame", "swapped-frame-ids", "wrong-tab-owner", "nested-frame-position",
    "event-branch", "unknown-marker", "root-transform", "inner-keyword-transform", "unknown-tab-shape",
    "ordinary-text-size", "mixed-keyword-size", "measurement-failure", "late-measurement-failure",
    "write-failure", "late-caption-contact", "late-frame-border", "late-inner-style", "late-root-attribute",
}


def er_conditions():
    original = "fixtures/rc31-er-cases/unbroken-name-control.mmd"
    overrides = {
        "reduced-A5": {},
        "reduced-A4": {"paper": "A4"},
        "normal-A5": {"plannedScale": 1},
        "fixed-A5": {"fit": "fixed"},
        "padding-A5": {"appearance": {"paddingPt": 12}},
        "required-padding-A5": {"theme": {"schemaVersion": 1, "id": "density-padding-control", "version": "1",
                                           "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
        "body-floor-A5": {"minFontSizePt": 10},
        "authored-LR-A5": {"orientation": "preserve"},
        "authored-TB-A5": {"orientation": "preserve"},
        "renamed-A5": {},
        "authored-comment-A5": {},
    }
    paths = {
        "authored-LR-A5": "fixtures/rc36-er-cases/unbroken-lr.mmd",
        "authored-TB-A5": "fixtures/rc36-er-cases/unbroken-tb.mmd",
        "renamed-A5": "fixtures/rc40-er-cases/renamed-comment-density.mmd",
        "authored-comment-A5": "fixtures/rc40-er-cases/authored-comment-density-control.mmd",
    }
    base = dict(paper="A5", fit="auto", orientation="auto", plannedScale=.8)
    return {name: (paths.get(name, original), base | changes)
        for name, changes in overrides.items()}


def same_row_conditions():
    return {
        f"{theme}-{paper}-{scale}-" + ("padding" if appearance else fit):
        ("fixtures/rc37-sequence-self-cases/self-tight.mmd", dict(
            theme=theme, paper=paper, plannedScale=scale, paperFit=fit, appearance=appearance))
        for theme in ("sumikei", "benigara") for paper in ("A4", "A5") for scale in (.75, 1, 1.25)
        for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8}))
    }


def tab_conditions():
    positive = {
        "alt-six": "sequence-caption-cases/seq-caption-alt-six.mmd",
        **{name: "rc40-sequence-tab-cases/" + name + ".mmd" for name in (
            "critical-wide", "opt-six", "break-six", "par-six", "nested-short", "nested-repeated", "sibling", "nested-four")},
    }
    negative = {
        "nested-caption-control": "sequence-caption-cases/seq-caption-nested-six.mmd",
        "nested-triple-control": "rc40-sequence-tab-cases/nested-triple.mmd",
        "critical-narrow-control": "sequence-caption-cases/seq-caption-critical-six.mmd",
    }
    cases = {}
    for name, path in (positive | negative).items():
        for theme in ("sumikei", "benigara") if name in positive else ("sumikei",):
            for paper in ("A4", "A5"):
                settings = (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})) if (name in positive and theme == "sumikei") or name in {"nested-triple-control", "critical-narrow-control", "nested-caption-control"} else (("auto", None),)
                for fit, appearance in settings:
                    key = f"{name}-{theme}-{paper}-" + ("padding" if appearance else fit)
                    cases[key] = ("fixtures/" + path, dict(paper=paper, paperFit=fit, theme=theme, plannedScale=1, appearance=appearance))
    return cases


def width_conditions():
    return {
        f"{name}-{paper}-{fit}-{floor}": (path, dict(paper=paper, fit=fit, orientation="preserve", minFontSizePt=floor))
        for name, path in {
            "authored-branch": "fixtures/rc36-er-cases/unbroken-lr.mmd",
            "unbroken-chain": "fixtures/er-paper-fit-cases/er-fit-unbroken-lr.mmd",
        }.items()
        for paper in ("A4", "A5") for fit, floor in (("auto", 8), ("auto", 10), ("fixed", 8))
    }


def branch_conditions():
    original = "fixtures/rc36-er-cases/unbroken-lr.mmd"
    base = dict(fit="auto", orientation="preserve", minFontSizePt=8, plannedScale=1, paper="A5")
    overrides = {
        "lr-A5": {}, "lr-A4": {"paper": "A4"}, "lr-floor10-A5": {"minFontSizePt": 10},
        "lr-scale08-A5": {"plannedScale": .8}, "lr-fixed-A5": {"fit": "fixed"},
        "lr-padding-A5": {"appearance": {"paddingPt": 12}},
        "lr-required-padding-A5": {"theme": {"schemaVersion": 1, "id": "comment-branch-padding", "version": "1",
                                               "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
        "lr-auto-direction-A5": {"orientation": "auto"}, "lr-authored-comment-A5": {},
        "rl-control-A5": {}, "lr-renamed-A5": {}, "lr-markers-A5": {},
    }
    fixtures = {
        "lr-authored-comment-A5": "lr-comment-authored-control.mmd", "rl-control-A5": "rl-comment-control.mmd",
        "lr-renamed-A5": "lr-comment-renamed.mmd", "lr-markers-A5": "lr-comment-markers.mmd",
    }
    result = {name: ("fixtures/rc40-er-cases/" + fixtures[name] if name in fixtures else original, base | changes)
              for name, changes in overrides.items()}
    four_table = "fixtures/rc40-er-cases/lr-comment-three-leaves.mmd"
    result.update({name: (four_table, base | changes) for name, changes in {
        "lr-three-leaves-A5": {}, "lr-three-leaves-A4": {"paper": "A4"},
        "lr-three-leaves-floor10-A5": {"minFontSizePt": 10},
        "lr-three-leaves-floor10-A4": {"paper": "A4", "minFontSizePt": 10},
        "lr-three-leaves-scale08-A5": {"plannedScale": .8},
        "lr-three-leaves-fixed-A5": {"fit": "fixed"},
        "lr-three-leaves-padding-A5": {"appearance": {"paddingPt": 12}},
        "lr-three-leaves-required-padding-A5": {"theme": {"schemaVersion": 1, "id": "comment-branch-padding", "version": "1",
                                                         "sizes": {"paddingPt": 12}, "requiredProperties": ["sizes.paddingPt"]}},
        "lr-three-leaves-auto-direction-A5": {"orientation": "auto"},
    }.items()})
    for side in ('upper', 'lower'):
        result[f'lr-three-leaves-tall-{side}-A5'] = (f'fixtures/rc40-er-cases/lr-comment-three-leaves-tall-{side}.mmd', base.copy())
    for name, fixture in {
        'lr-mixed-rows': 'lr-comment-mixed-rows.mmd',
        'lr-three-leaves-mixed-comments': 'lr-comment-three-leaves-mixed-comments.mmd',
    }.items():
        for suffix, changes in {
            'A5': {}, 'A4': {'paper': 'A4'}, 'floor10-A5': {'minFontSizePt': 10},
            'fixed-A5': {'fit': 'fixed'}, 'padding-A5': {'appearance': {'paddingPt': 12}},
        }.items():
            result[name + '-' + suffix] = ('fixtures/rc40-er-cases/' + fixture, base | changes)
    return result


FEATURE_PRODUCERS = {
    "er-comment-density": "tests/inspect_er_comment_density.py",
    "sequence-same-row-headings": "tests/inspect_sequence_same_row_headings.py",
    "sequence-nested-keyword-tabs": "tests/inspect_sequence_nested_keyword_tabs.py",
    "er-authored-width-limits": "tests/inspect_er_authored_width_limits.py",
    "er-comment-branch": "tests/inspect_er_comment_branch.py",
}


def feature_conditions(family):
    return {
        "er-comment-density": er_conditions,
        "sequence-same-row-headings": same_row_conditions,
        "sequence-nested-keyword-tabs": tab_conditions,
        "er-authored-width-limits": width_conditions,
        "er-comment-branch": branch_conditions,
    }[family]()
