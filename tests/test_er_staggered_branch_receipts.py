"""Reject optimistic staggered-layout receipts and stale saved-SVG geometry."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from er_plain_branch_receipts import GEOMETRY_ATTRIBUTES
from er_staggered_branch_cases import conditions
from er_staggered_branch_controls import NAMES
from er_staggered_branch_receipts import (CONTROL_NAMES, DYNAMIC_TARGETS, FAULT_CONTROLS, TARGETS,
    _control_source, _matrix, _points, _rectangle,
    staggered_branch_conditions, validate_staggered_geometry, validate_staggered_paint,
    validate_staggered_protected, validate_saved_staggered_geometry, validate_staggered_branch_controls)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def paint_fixture():
    markers, parts = [], []
    for index, leaf in enumerate(("AUDIT_EVENT", "DOCUMENT"), 1):
        edge = f"id_entity-OPERATOR-0_entity-{leaf}-{index}_{index - 1}"
        for side in ("start", "end"):
            markers.append(dict(edgeId=edge, side=side, parts=[{}]))
            parts.append(dict(edge=edge, side=side, part=0, samples=100, visible=80,
                occludedByNode={"OPERATOR" if side == "start" else leaf: 20}, occludedByOtherShape=0,
                visibleTextContacts={}, visibleOtherRouteContacts={}, visibleOtherMarkerContacts={}, outsideViewBox=0))
    paint = dict(samplingStep=.5, parts=parts, visibleTextContacts=0, visibleOtherRouteContacts=0,
                 visibleOtherMarkerContacts=0, outsideViewBox=0)
    return dict(visibility=dict(markers=markers), paintAudit=paint, reopenedPaintAudit=deepcopy(paint))


def drawing_pair(font=9):
    def record(name, key="PK"):
        return dict(cells=[dict(kind=kind, text=value, lines=[value], fontPt=font if value else None)
            for kind, value in zip(("attribute-type", "attribute-name", "attribute-keys", "attribute-comment"),
                                  ("string", name, key, ""))])
    boxes = dict(OPERATOR=dict(x=0, y=100, width=300, height=100),
                 AUDIT_EVENT=dict(x=220, y=0, width=100, height=80),
                 DOCUMENT=dict(x=220, y=240, width=100, height=80))
    tables = [dict(name=name, layout="stacked", box=box, rows=[record(name.lower() + "Identifier")])
              for name, box in boxes.items()]
    tables[0]["rows"].append(record("UNINTERRUPTEDORGANIZATIONIDENTIFIERWITHOUTBREAKS", "FK"))
    padding = dict(complete=True, minimumClearancePt={key: 2.2 for key in ("left", "right", "top", "bottom")},
                   minimumTitleClearancePt={key: 2.2 for key in ("left", "right", "top", "bottom")})
    branch = dict(crossings=[], horizontalTangents=True)
    after = paint_fixture()
    after.update(fits=True, diagnostics=[], staggeredBranchCount=3, tables=tables,
        dimensions=dict(widthPt=273.75, heightPt=255), actualSmallestTextPt=font,
        native=dict(erRankPolicy="staggered", erStaggeredApplied=True, sourceDirection="LR", selectedDirection="LR"),
        padding=padding, reopenedPadding=deepcopy(padding),
        routes=dict(crossingPairs=[], nodeTraversals=[]), branchRoutes=branch, reopenedBranchRoutes=deepcopy(branch))
    after["visibility"].update(unknown=[], idsUnique=True, labelsMapped=True, captionConflicts=[],
                               markerInkTextContacts=0, opaqueOccludedInkSamples=0)
    return dict(fits=False, actualSmallestTextPt=font), after, dict(paper="A5", minFontSizePt=font)


def geometry_snapshot(root):
    elements = list(root.iter())
    index = {element: i for i, element in enumerate(elements)}
    parents = {child: index[parent] for parent in elements for child in parent}
    return [dict(tag=element.tag.rsplit("}", 1)[-1], parent=parents.get(element, -1),
                 attributes={key: value for key, value in element.attrib.items() if key in GEOMETRY_ATTRIBUTES})
            for element in elements]


def saved_fixture():
    namespace = "http://www.w3.org/2000/svg"
    root = ET.Element("{" + namespace + "}svg", {"viewBox": "-10 -10 365 340"})
    audit = dict(traversals=[], tableContacts=[], nodes=[], paths=[], endpointOwners=[],
                 viewBox=dict(x=-10, y=-10, width=365, height=340))
    coordinates = dict(OPERATOR=(0, 100, 300, 200), AUDIT_EVENT=(220, 0, 320, 80), DOCUMENT=(220, 240, 320, 320))
    for index, (name, (left, top, right, bottom)) in enumerate(coordinates.items()):
        node = ET.SubElement(root, "g", {"class": "node", "id": f"entity-{name}-{index}"})
        outer = ET.SubElement(node, "g", {"class": "outer-path"})
        for stroke in ("none", "rgb(48, 52, 55)"):
            ET.SubElement(outer, "path", {"d": f"M{left},{top} H{right} V{bottom} H{left} Z",
                "stroke": stroke, "stroke-width": "1.25"})
        title = ET.SubElement(node, "g", {"class": "label name"})
        ET.SubElement(title, "text").text = name
        audit["nodes"].append(dict(id=node.get("id"), name=name, left=left, top=top, right=right, bottom=bottom, stroke=1.25))
    for index, (leaf, raw) in enumerate((
        ("AUDIT_EVENT", "M300,125 L345,125 L345,90 L170,90 L170,40 L220,40"),
        ("DOCUMENT", "M300,175 L345,175 L345,220 L170,220 L170,280 L220,280")), 1):
        identity = f"id_entity-OPERATOR-0_entity-{leaf}-{index}_{index - 1}"
        path = ET.SubElement(root, "path", {"class": "relationshipLine", "data-id": identity,
            "d": raw, "stroke": "rgb(48, 52, 55)", "stroke-width": "1.25"})
        points = _points(path, {path: root}, require)
        audit["paths"].append(dict(id=identity, points=points, stroke=1.25))
        nearest = []
        for point, owner in ((points[0], "OPERATOR"), (points[-1], leaf)):
            import math
            distances = sorted((math.hypot(max(a-point["x"], 0, point["x"]-c), max(b-point["y"], 0, point["y"]-d)), name)
                for name, (a,b,c,d) in coordinates.items())
            nearest.append(dict(owner=owner, distance=distances[0][0], secondDistance=distances[1][0]))
        audit["endpointOwners"].append(dict(id=identity, owners=nearest))
    row = dict(staggeredGeometry=audit, reopenedStaggeredGeometry=deepcopy(audit),
               geometry=geometry_snapshot(root), reopenedGeometry=geometry_snapshot(root), captions=[], visibility=dict(markers=[]))
    pair = dict(source=(ROOT/"fixtures/rc32-er-cases/branch-unbroken-control.mmd").read_text(), request={})
    return root, row, pair


def controls_fixture():
    source = (ROOT/"fixtures/rc32-er-cases/branch-unbroken-control.mmd").read_text()
    cases, controls, bindings, files = {}, {}, {}, {}
    for floor, name in ((8, "long-word-A5-auto-8"), (9, "long-word-fixed"), (10, "long-word-A5-auto-10")):
        cases[name] = dict(source=source, candidateControl=dict(svgFile=f"input-{floor}.svg", svgSHA256=str(floor)[0]*64))
    for name in CONTROL_NAMES:
        positive = name.startswith("positive-")
        floor = int(name.rsplit("-", 1)[1]) if positive else 9
        key = "long-word-fixed" if floor == 9 else f"long-word-A5-auto-{floor}"
        original = ET.fromstring('<svg xmlns="http://www.w3.org/2000/svg"/>')
        if name == "namespace-rollback":
            original.set("{urn:zugumi:retained}state", "original")
        after = deepcopy(original)
        if positive:
            for _ in range(3):
                ET.SubElement(after, "g", {"data-zg-er-staggered-branch": "true"})
        files[name + "-before.svg"], files[name + "-after.svg"] = original, after
        files[name + "-delivered.svg"] = deepcopy(after)
        controls[name] = dict(accepted=positive, unchanged=not positive, attributesRestored=not positive,
            secondAccepted=False, secondUnchanged=True, trips=int(name in FAULT_CONTROLS),
            routeWrites=2 if positive or name in FAULT_CONTROLS else 0,
            errors=["Injected exception"] if name in {"late-route-throw", "late-measurement-throw", "namespace-rollback"} else [],
            scale=1, beforeSVGFile=name + "-before.svg", beforeSVGSHA256="a"*64,
            afterSVGFile=name + "-after.svg", afterSVGSHA256=("b" if positive else "a")*64,
            deliveredSVGFile=name + "-delivered.svg", deliveredSVGSHA256="c"*64)
        changed = _control_source(source, name)
        input_row = cases[key]["candidateControl"]
        bindings[name] = dict(source=changed, sourceSHA256=sha256(changed.encode()).hexdigest(),
            inputSVGFile=input_row["svgFile"], inputSVGSHA256=input_row["svgSHA256"], probeFile="probe.js", probeSHA256="d"*64)
    def read(filename, checksum, *, svg=True):
        return files[filename] if svg else b"compiled probe"
    return dict(cases=cases, directControls=controls, directControlInputs=bindings), read, files


class StaggeredReceiptTests(unittest.TestCase):
    def test_reader_independently_declares_the_complete_public_matrix(self):
        produced = {row["id"]: (row["sourceFile"], {key: value for key, value in row.items()
            if key not in ("id", "sourceFile", "improve")}) for row in conditions()}
        self.assertEqual(staggered_branch_conditions(), produced)
        self.assertEqual(len(produced), 18)
        self.assertEqual(TARGETS, {row["id"] for row in conditions() if row["improve"]})
        self.assertEqual(DYNAMIC_TARGETS, {name for name in produced if name.startswith("long-word-scale-")})
        self.assertEqual(CONTROL_NAMES, set(NAMES))
        self.assertEqual(len(CONTROL_NAMES), 38)

    def test_accepts_measured_eight_nine_and_ten_point_targets(self):
        for font in (8, 9, 10):
            validate_staggered_geometry(*drawing_pair(font), require)

    def test_rejects_false_fit_floor_policy_and_partial_layout(self):
        changes = [lambda row: row.update(fits=False), lambda row: row.update(staggeredBranchCount=2),
            lambda row: row["native"].update(erStaggeredApplied=False), lambda row: row["native"].update(selectedDirection="TB"),
            lambda row: row.update(actualSmallestTextPt=20), lambda row: row["dimensions"].update(widthPt=335),
            lambda row: row["dimensions"].update(heightPt=511), lambda row: row["dimensions"].update(widthPt=float("nan")),
            lambda row: row["tables"][0].update(layout="columns"), lambda row: row.update(diagnostics=[dict(code="paper.overflow")])]
        for change in changes:
            before, after, request = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_staggered_geometry(before, after, request, require)

    def test_must_reproduce_a_problem_in_the_historical_target(self):
        before, after, request = drawing_pair()
        before.update(fits=True)
        with self.assertRaises(ValueError):
            validate_staggered_geometry(before, after, request, require)

    def test_rejects_changed_center_order_leaf_order_or_overlapping_bands(self):
        for index, update in ((0, dict(x=200)), (1, dict(y=130)), (2, dict(y=150)), (0, dict(width=float("inf")))):
            before, after, request = drawing_pair()
            after["tables"][index]["box"].update(update)
            with self.assertRaises(ValueError):
                validate_staggered_geometry(before, after, request, require)

    def test_rejects_identifier_rewrapping_and_missing_gutters(self):
        changes = [lambda row: row["tables"][0]["rows"][1]["cells"][1].update(lines=["UNINTERRUPTED", "OTHER"]),
            lambda row: row["padding"]["minimumClearancePt"].update(left=1.5),
            lambda row: row["padding"]["minimumTitleClearancePt"].pop("top"),
            lambda row: row["reopenedPadding"]["minimumClearancePt"].update(left=2.1)]
        for change in changes:
            before, after, request = drawing_pair()
            change(after)
            with self.assertRaises(ValueError):
                validate_staggered_geometry(before, after, request, require)

    def test_rejects_unseen_painted_markers_and_false_contact_summaries(self):
        changes = [lambda row: row["paintAudit"]["parts"].pop(),
            lambda row: row["paintAudit"]["parts"][0].update(samples=0),
            lambda row: row["paintAudit"]["parts"][0].update(visible=0),
            lambda row: row["paintAudit"]["parts"][0].update(occludedByNode={"DOCUMENT": 20}),
            lambda row: row["paintAudit"]["parts"][0].update(visibleTextContacts={"id": 1}),
            lambda row: row["paintAudit"]["parts"][0].update(outsideViewBox=1),
            lambda row: row["paintAudit"]["parts"][0].update(visible=79),
            lambda row: row["paintAudit"].update(samplingStep=10)]
        for change in changes:
            row = paint_fixture()
            change(row)
            row["reopenedPaintAudit"] = deepcopy(row["paintAudit"])
            with self.assertRaises(ValueError):
                validate_staggered_paint(row, require)

    def test_reopening_is_mandatory_for_painted_marker_claims(self):
        row = paint_fixture()
        validate_staggered_paint(row, require)
        row["reopenedPaintAudit"]["parts"][0]["visible"] = 79
        with self.assertRaises(ValueError):
            validate_staggered_paint(row, require)

    def test_saved_rectangles_routes_and_scale_bind_to_independent_measurements(self):
        root, row, pair = saved_fixture()
        validate_saved_staggered_geometry(root, row, pair, require)
        for changed in ("path", "transform", "owner", "viewBox"):
            root, row, pair = saved_fixture()
            if changed == "path":
                root[-1].set("d", root[-1].get("d").replace("L170,280", "L180,280"))
            elif changed == "transform":
                root[0].set("transform", "translate(20,0)")
            elif changed == "owner":
                row["staggeredGeometry"]["endpointOwners"][0]["owners"][1]["owner"] = "DOCUMENT"
                row["reopenedStaggeredGeometry"] = deepcopy(row["staggeredGeometry"])
            else:
                root.set("viewBox", "0 0 340 320")
            row["geometry"] = geometry_snapshot(root)
            row["reopenedGeometry"] = deepcopy(row["geometry"])
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                validate_saved_staggered_geometry(root, row, pair, require)

    def test_rejects_route_commands_and_shape_changes_even_with_new_measurements(self):
        for raw in ("M0,0 H10 V10 H1 Z", "M0,0 H10 V-1 H0 Z", "M0,0 Q10,10 20,20"):
            element = ET.fromstring('<path d="' + raw + '"/>')
            with self.assertRaises(ValueError):
                _rectangle(element, {}, require)
        element = ET.fromstring('<path d="M0,0 L1,0 L1,1 L0,1 L0,2 L1,2"/>')
        self.assertEqual(len(_points(element, {}, require)), 6)
        for raw in ("m0,0 L1,0 L1,1 L0,1 L0,2 L1,2", "M0,0 L1,0 L1,1 L0,1 L0,2 L1,2 Z"):
            element.set("d", raw)
            with self.assertRaises(ValueError):
                _points(element, {}, require)

    def test_uniform_scale_uses_svg_transform_order(self):
        root = ET.fromstring('<svg><g transform="translate(3,4) scale(2)"><path transform="translate(5,6)"/></g></svg>')
        parents = {child: parent for parent in root.iter() for child in parent}
        self.assertEqual(_matrix(root[0][0], parents, require), (2, 13, 16))
        root[0].set("transform", "scale(2,3)")
        with self.assertRaises(ValueError):
            _matrix(root[0][0], parents, require)

    def test_protected_controls_allow_only_explicit_policy_metadata(self):
        control = {field: [] for field in ("tables", "captions", "textFloors", "identifierBounds", "text", "edges")}
        control.update(routes={}, dimensions={}, fits=False, diagnostics=[], visibility={}, actualSmallestTextPt=9,
                       native=dict(selectedDirection="LR", considered=1), staggeredBranchCount=0)
        after = deepcopy(control)
        after["native"].update(erRankPolicy="staggered", erStaggeredApplied=False)
        validate_staggered_protected(control, after, require)
        for change in (lambda row: row.update(fits=True), lambda row: row["native"].update(considered=2),
                       lambda row: row.update(staggeredBranchCount=3), lambda row: row["native"].update(erStaggeredApplied=0)):
            invalid = deepcopy(after)
            change(invalid)
            with self.assertRaises(ValueError):
                validate_staggered_protected(control, invalid, require)

    def test_control_inventory_binds_mutations_input_svgs_and_compiled_adapter(self):
        data, read, files = controls_fixture()
        with patch("er_staggered_branch_receipts.validate_staggered_direct_positive") as positive:
            validate_staggered_branch_controls(data, require, read)
            self.assertEqual(positive.call_count, 3)
        mutations = [
            lambda data: data["directControls"].pop("node-opacity"),
            lambda data: data["directControlInputs"].pop("outer-display"),
            lambda data: data["directControlInputs"]["source-key"].update(source=data["cases"]["long-word-fixed"]["source"]),
            lambda data: data["directControlInputs"]["positive-10"].update(inputSVGFile="input-8.svg"),
            lambda data: data["directControlInputs"]["source-type"].update(sourceSHA256="f"*64),
            lambda data: data["directControlInputs"]["unknown-child"].update(probeSHA256="f"*64),
        ]
        for change in mutations:
            invalid = deepcopy(data)
            change(invalid)
            with patch("er_staggered_branch_receipts.validate_staggered_direct_positive"), self.assertRaises(ValueError):
                validate_staggered_branch_controls(invalid, require, read)

    def test_control_claims_require_reached_faults_byte_rollback_and_idempotence(self):
        data, read, files = controls_fixture()
        mutations = [
            lambda data: data["directControls"]["late-node-geometry"].update(trips=0),
            lambda data: data["directControls"]["late-route-throw"].update(errors=[]),
            lambda data: data["directControls"]["late-caption"].update(accepted=True),
            lambda data: data["directControls"]["late-final-identity"].update(afterSVGSHA256="f"*64),
            lambda data: data["directControls"]["namespace-rollback"].update(attributesRestored=False),
            lambda data: data["directControls"]["positive-8"].update(secondUnchanged=False),
            lambda data: data["directControls"]["positive-9"].update(routeWrites=1),
            lambda data: data["directControls"]["body-tspan-stroke"].update(routeWrites=1),
            lambda data: data["directControls"]["outer-opacity"].update(trips=True),
            lambda data: data["directControls"]["positive-10"].update(afterSVGSHA256="a"*64),
        ]
        for change in mutations:
            invalid = deepcopy(data)
            change(invalid)
            with patch("er_staggered_branch_receipts.validate_staggered_direct_positive"), self.assertRaises(ValueError):
                validate_staggered_branch_controls(invalid, require, read)
        files["namespace-rollback-after.svg"].attrib.clear()
        with patch("er_staggered_branch_receipts.validate_staggered_direct_positive"), self.assertRaises(ValueError):
            validate_staggered_branch_controls(data, require, read)


if __name__ == "__main__":
    unittest.main()
