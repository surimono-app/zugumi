"""Keep the two inherited compact-header exceptions narrow and source bound."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from rc40_receipt_common import canonical_checksum
from sequence_keyword_geometry import signature
from sequence_tab_legacy_contract import NATIVE_HEADER_CASES, HEADER_FRAMES, validate_native_header_pair
from test_sequence_header_contract import measured as header_measurements
from verify_rc24 import sequence_semantics


SVG = "{http://www.w3.org/2000/svg}"
ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keyword_measurements(root):
    frame = next(e for e in root.iter() if e.get("data-et") == "control-structure")
    word = next(e for e in frame if e.get("class") == "labelText")
    tab = next(e for e in frame if e.get("class") == "labelBox")
    lineage = [["g", dict(frame.attrib)]]
    return dict(rootAttributes=dict(root.attrib), frames=[dict(
        id=frame.get("data-id"), keyword=signature(word), polygon=signature(tab),
        keywordAncestors=lineage, polygonAncestors=lineage,
        glyphBounds=[float(word.get("x")) - 25, float(word.get("y")) - 14, 50, 24],
        nativeToPt=.75, fontSizePx=16, textHalfStrokePx=0, tabHalfStrokePx=0)])


def drawing(source, frame_id, moved):
    root = ET.Element(SVG + "svg", dict(width="300pt", height="375pt", viewBox="0 0 400 500",
                                       fill="black", stroke="none", **{"font-size": "16px"}))
    aliases = re.findall(r"^participant (P\d) as ([^\r\n]+)$", source, re.M)
    columns = dict(zip((identity for identity, _ in aliases), (0, 50, 250, 320, 350, 380)))
    for identity, alias in aliases:
        x = columns[identity]
        group = ET.SubElement(root, SVG + "g", {"data-et": "participant", "data-type": "participant", "data-id": identity})
        ET.SubElement(group, SVG + "rect", {"class": "actor actor-top", "x": str(x - 10),
            "y": "0", "width": "20", "height": "30"})
        ET.SubElement(group, SVG + "text", {"class": "actor", "x": str(x), "y": "20"}).text = alias
        ET.SubElement(root, SVG + "line", {"class": "actor-line", "name": identity,
            "x1": str(x), "x2": str(x), "y1": "30", "y2": "480"})
    for identity in ("P1", "P2"):
        ET.SubElement(root, SVG + "rect", {"class": "activation0", "x": str(columns[identity] - 5),
            "y": "90", "width": "10", "height": "350"})
    events = re.findall(r"^(P\d)(--?>>)(P\d): ([^\r\n]+)$", source, re.M)
    times = (80, 200, 240, 260, 380, 400, 460) if len(events) == 7 else (80, 240, 260, 380, 400, 460)
    for index, ((sender, arrow, receiver, text), time) in enumerate(zip(events, times)):
        ET.SubElement(root, SVG + "text", {"class": "messageText", "x": "150", "y": str(time - 12)}).text = text
        attributes = {"data-et": "message", "data-id": "e" + str(index), "data-from": sender,
                      "data-to": receiver, "class": "messageLine1" if arrow == "-->>" else "messageLine0"}
        if sender == receiver:
            attributes["d"] = f"M {columns[sender]},{time} C 100,{time} 100,{time + 20} {columns[receiver]},{time + 20}"
            ET.SubElement(root, SVG + "path", attributes)
        else:
            attributes.update(x1=str(columns[sender]), x2=str(columns[receiver]), y1=str(time), y2=str(time))
            ET.SubElement(root, SVG + "line", attributes)
    frame = ET.SubElement(root, SVG + "g", {"data-et": "control-structure", "data-id": frame_id})
    for x1, y1, x2, y2 in ((10, 100, 300, 100), (300, 100, 300, 430), (10, 430, 300, 430),
                          (10, 100, 10, 430), (10, 300, 300, 300)):
        ET.SubElement(frame, SVG + "line", {"class": "loopLine", "x1": str(x1), "y1": str(y1),
            "x2": str(x2), "y2": str(y2)})
    ET.SubElement(frame, SVG + "polygon", {"class": "labelBox", "points":
        "10 100 90 100 90 129 81.6 136 10 136" if moved else "10 100 60 100 60 113 51.6 120 10 120"})
    ET.SubElement(frame, SVG + "text", {"class": "labelText", "x": "45" if moved else "35",
        "y": "121" if moved else "113"}).text = "critical"
    conditions = re.findall(r"^(?:critical|option) ([^\r\n]+)$", source, re.M)
    for condition_index, condition in enumerate(conditions):
        first, rest = condition.split(" ", 1)
        for line, text in enumerate(("[" + first, " " + rest + "]")):
            y = (125 + (35 if moved else 0) if condition_index == 0 else 325) + 24 * line
            ET.SubElement(frame, SVG + "text", {"class": "loopText" if condition_index == 0 else "sectionTitle",
                "x": "150", "y": str(y)}).text = text
    return root


def observation(root, moved):
    meaning = sequence_semantics(ET.tostring(root, encoding="unicode"), "unit fixture")
    row = dict(sourcePreserved=True, fits=True, diagnostics=[], widthPt=300, heightPt=375,
        dimensions=dict(widthPt=300, heightPt=375), minPaintPt=12, minTextPt=12,
        paperBounds=dict(widthPt=180 * 72 / 25.4, heightPt=267 * 72 / 25.4, plannedScale=1),
        canonicalSHA256=canonical_checksum(root), keywordGeometry=keyword_measurements(root),
        headerGeometry=header_measurements(root), fragmentTabInsetPt=3.75 if moved else -6.3,
        savedBoxAudit=dict(fragmentTabInsetPt=3.75 if moved else -6.3),
        native=dict(diagramType="sequenceDiagram", profile="compact", considered=2, layoutScale=1,
            smallestTextPt=12, trials=[
                dict(strategy="standard", selected=False, rendered=True, fitsAtPlannedScale=False,
                     widthPt=625, heightPt=375, fitSmallestTextPt=9),
                dict(strategy="compact", selected=True, rendered=True, fitsAtPlannedScale=True,
                     widthPt=300, heightPt=375, fitSmallestTextPt=12)]),
        actors=6, actorNames=[dict(id=i, name=text) for i, _, text in meaning["actors"]],
        actorRows=[dict(id=i, lines=[text]) for i, _, text in meaning["actors"]],
        fragmentRows=[e.text for e in root.iter() if e.get("class") in ("loopText", "sectionTitle")],
        semanticEvents=meaning["semanticEvents"], semanticFrames=meaning["semanticFrames"],
        frameMembers=[next(iter(meaning["frames"].values()))["members"]], blankRows=[],
        messages=meaning["messages"], activations=list(meaning["activations"]),
        fragments=[next(iter(meaning["frames"].values()))], captionContactCount=0,
        allCaptionContacts=[], messageInkContacts=[])
    row["text"] = "".join(e.text or "" for e in root.iter() if e.tag == SVG + "text")
    for field, predicate in (
        ("eventGeometry", lambda e: e.get("data-et") == "message" or e.get("class") in ("actor-line", "activation0")),
        ("participantBoxes", lambda e: e.get("class") == "actor actor-top"),
        ("activationBoxes", lambda e: e.get("class") == "activation0"),
        ("messageBoxes", lambda e: e.get("data-et") == "message"),
        ("lifelineBoxes", lambda e: e.get("class") == "actor-line"),
    ):
        row[field] = [[e.tag, dict(e.attrib)] for e in root.iter() if predicate(e)]
    row["textSizes"] = [dict(text=e.text, role=e.get("class"), sizePt=12) for e in root.iter() if e.tag == SVG + "text"]
    return row


def pair_for(key="seq-lane-self-control-A4-auto"):
    source_file = NATIVE_HEADER_CASES[key]
    source = (ROOT / source_file).read_text()
    roots = [drawing(source, HEADER_FRAMES[key], moved) for moved in (False, True)]
    pair = dict(source=source, sourceFile=source_file, sourceSHA256=sha256(source.encode()).hexdigest(),
        request=dict(mode="view", paper="A4", paperFit="auto", appearance=None, theme="sumikei", plannedScale=1),
        protected=False, target=False, before=observation(roots[0], False), after=observation(roots[1], True))
    return pair, roots


def refresh_snapshots(pair, roots):
    for phase, root in zip(("before", "after"), roots):
        pair[phase].update(canonicalSHA256=canonical_checksum(root), keywordGeometry=keyword_measurements(root),
                           headerGeometry=header_measurements(root))


class NativeHeaderLegacyContractTests(unittest.TestCase):
    def validate(self, pair=None, roots=None, key="seq-lane-self-control-A4-auto"):
        if pair is None:
            pair, roots = pair_for(key)
        return validate_native_header_pair(pair, key, *roots, require)

    def test_both_exact_sources_retain_compact_and_measure_the_complete_header_move(self):
        for key in NATIVE_HEADER_CASES:
            with self.subTest(key=key):
                self.assertEqual(self.validate(key=key), dict(strategy="compact",
                    movedHeaders={HEADER_FRAMES[key]: 35}, minimumInsetPt=3.75))

    def test_unknown_keys_and_changed_fixture_identity_cannot_enter_the_exception(self):
        for mutation in ("key", "source", "hash", "file", "substitution"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                key = "seq-lane-self-control-A4-auto"
                if mutation == "key": key = "seq-lane-self-control-A5-auto"
                elif mutation == "source": pair["source"] += "\n"
                elif mutation == "hash": pair["sourceSHA256"] = "0" * 64
                elif mutation == "file": pair["sourceFile"] = NATIVE_HEADER_CASES["seq-lane-middle-both-A4-auto"]
                else:
                    pair["source"] = pair["source"].replace("ReservationService", "DifferentService")
                    pair["sourceSHA256"] = sha256(pair["source"].encode()).hexdigest()
                with self.assertRaises(ValueError): self.validate(pair, roots, key)

    def test_a5_fixed_explicit_theme_scale_and_claimed_target_remain_excluded(self):
        changes = [("paper", "A5"), ("paperFit", "fixed"), ("appearance", {"paddingPt": 8}),
                   ("theme", "benigara"), ("plannedScale", .75), ("plannedScale", True),
                   ("mode", "proof"), ("minFontSizePt", 10), ("target", True), ("protected", True)]
        for field, value in changes:
            with self.subTest(field=field, value=value):
                pair, roots = pair_for()
                (pair if field in ("target", "protected") else pair["request"])[field] = value
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_original_candidate_trace_cannot_be_missing_renamed_or_fabricated(self):
        for phase in ("before", "after"):
            for mutation in ("missing", "extra", "order", "strategy", "selected", "rendered", "count", "boolean-count", "size", "profile"):
                with self.subTest(phase=phase, mutation=mutation):
                    pair, roots = pair_for()
                    native = pair[phase]["native"]
                    trials = native["trials"]
                    if mutation == "missing": trials.pop()
                    elif mutation == "extra": trials.append(deepcopy(trials[-1]))
                    elif mutation == "order": trials.reverse()
                    elif mutation == "strategy": trials[1]["strategy"] = "sequence-tab-padding"
                    elif mutation == "selected": trials[0]["selected"] = True
                    elif mutation == "rendered": trials[0]["rendered"] = False
                    elif mutation == "count": native["considered"] = 5
                    elif mutation == "boolean-count": native["considered"] = True
                    elif mutation == "profile": native["profile"] = "standard"
                    else: trials[1]["widthPt"] += 1
                    with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_saved_message_time_frame_border_and_paint_stay_exact_after_remeasurement(self):
        for mutation in ("message-time", "frame-border", "participant", "activation", "paint", "later-condition"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                root = roots[1]
                if mutation == "message-time":
                    next(e for e in root.iter() if e.get("data-et") == "message").set("y1", "81")
                elif mutation == "frame-border":
                    next(e for e in root.iter() if e.get("class") == "loopLine").set("x2", "301")
                elif mutation == "participant":
                    next(e for e in root.iter() if e.get("class") == "actor actor-top").set("width", "21")
                elif mutation == "activation":
                    next(e for e in root.iter() if e.get("class") == "activation0").set("height", "349")
                elif mutation == "paint":
                    next(e for e in root.iter() if e.get("class") == "loopText").set("fill", "red")
                else:
                    next(e for e in root.iter() if e.get("class") == "sectionTitle").set("y", "326")
                refresh_snapshots(pair, roots)
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_every_first_condition_row_must_share_one_positive_delta(self):
        for mutation in ("first-row-only", "second-row-only", "upward", "unchanged", "past-event"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                rows = [e for e in roots[1].iter() if e.get("class") == "loopText"]
                delta = {"first-row-only": 1, "second-row-only": 1, "upward": -40, "unchanged": -35, "past-event": 100}[mutation]
                chosen = rows[:1] if mutation == "first-row-only" else rows[1:] if mutation == "second-row-only" else rows
                for row in chosen: row.set("y", str(float(row.get("y")) + delta))
                refresh_snapshots(pair, roots)
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_stale_header_glyph_ink_and_owner_snapshots_are_rejected(self):
        for mutation in ("missing", "position", "ink", "paint", "owner", "index", "nonfinite"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                measurement = pair["after"]["headerGeometry"]
                record = measurement["members"][0]
                if mutation == "missing": del pair["after"]["headerGeometry"]
                elif mutation == "position": record["glyphBounds"][1] -= 35
                elif mutation == "ink": record["inkBounds"]["bottom"] += 1
                elif mutation == "paint": record["paint"] = "changed"
                elif mutation == "owner": record["owner"] = "i999"
                elif mutation == "index": record["index"] += 1
                else: record["glyphBounds"][1] = float("nan")
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_stale_or_forged_keyword_gutters_do_not_replace_saved_geometry(self):
        for mutation in ("missing", "reported", "reopened", "coordinate", "outline", "glyph", "font", "scale"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                after = pair["after"]
                if mutation == "missing": del after["keywordGeometry"]
                elif mutation == "reported": after["fragmentTabInsetPt"] += 1
                elif mutation == "reopened": after["savedBoxAudit"]["fragmentTabInsetPt"] += 1
                elif mutation == "coordinate":
                    next(e for e in roots[1].iter() if e.get("class") == "labelText").set("x", "46")
                    after["canonicalSHA256"] = canonical_checksum(roots[1])
                elif mutation == "outline":
                    next(e for e in roots[1].iter() if e.get("class") == "labelBox").set("points", "0 0 50 0 25 20")
                    after["canonicalSHA256"] = canonical_checksum(roots[1])
                else:
                    measurement = after["keywordGeometry"]["frames"][0]
                    if mutation == "glyph": measurement["glyphBounds"][1] += 1
                    elif mutation == "font": measurement["fontSizePx"] = 12
                    else: measurement["nativeToPt"] = .5
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_source_binding_rejects_matching_but_unrelated_before_and_after_scenes(self):
        for mutation in ("alias", "message", "condition", "frame", "activation"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                for root in roots:
                    if mutation == "alias": next(e for e in root.iter() if e.get("class") == "actor").text = "Other alias"
                    elif mutation == "message": next(e for e in root.iter() if e.get("class") == "messageText").text = "other"
                    elif mutation == "condition": next(e for e in root.iter() if e.get("class") == "loopText").text = "[OtherService"
                    elif mutation == "frame": next(e for e in root.iter() if e.get("data-et") == "control-structure").set("data-id", "i999")
                    else: next(e for e in root.iter() if e.get("class") == "activation0").set("x", "315")
                refresh_snapshots(pair, roots)
                with self.assertRaises(ValueError): self.validate(pair, roots)

    def test_physical_extent_type_contacts_and_missing_immutable_measurements_are_rejected(self):
        for mutation in ("width", "type", "budget", "fit", "diagnostic", "contact", "missing-events", "changed-paint", "canonical"):
            with self.subTest(mutation=mutation):
                pair, roots = pair_for()
                after = pair["after"]
                if mutation == "width": after["widthPt"] += 1
                elif mutation == "type": after["minPaintPt"] -= 1
                elif mutation == "budget": after["paperBounds"]["widthPt"] += 1
                elif mutation == "fit": after["fits"] = False
                elif mutation == "diagnostic": after["diagnostics"] = [dict(code="paper.overflow")]
                elif mutation == "contact": after["messageInkContacts"] = [["e0", "P0"]]
                elif mutation == "missing-events": del after["eventGeometry"]
                elif mutation == "changed-paint": after["textSizes"][0]["sizePt"] = 11
                else: after["canonicalSHA256"] = "0" * 64
                with self.assertRaises(ValueError): self.validate(pair, roots)


if __name__ == "__main__":
    unittest.main()
