"""Bind two inherited compact layouts to their bounded keyword/header repair.

These A4 drawings already selected a fitting 12 pt compact candidate in RC33.
RC40 can enlarge its keyword and translate the complete first condition without
rendering a fragment candidate. This exception does not change the established
fragment/padding candidate contract for any other inherited condition.
"""

from hashlib import sha256
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from rc37_receipts import same_json
from rc38_receipts import finite
from rc40_receipt_common import canonical_checksum, saved_dimensions, sequence_invariants
from sequence_header_contract import validate_joint_header_pair
from sequence_keyword_geometry import validate_keyword_geometry
from verify_rc24 import compare_sequence_semantics


NATIVE_HEADER_CASES = {
    "seq-lane-self-control-A4-auto": "fixtures/sequence-lane-cases/seq-lane-self-control.mmd",
    "seq-lane-middle-both-A4-auto": "fixtures/sequence-lane-cases/seq-lane-middle-both.mmd",
}
HEADER_FRAMES = {
    "seq-lane-self-control-A4-auto": "i10",
    "seq-lane-middle-both-A4-auto": "i9",
}
REQUEST = dict(mode="view", paper="A4", paperFit="auto", appearance=None,
               theme="sumikei", plannedScale=1)
UNCHANGED_COLLECTIONS = (
    "eventGeometry", "actorNames", "actorRows", "fragmentRows", "frameMembers",
    "blankRows", "participantBoxes", "textSizes", "activationBoxes", "messageBoxes",
    "lifelineBoxes", "messages", "activations", "fragments", "semanticEvents", "semanticFrames",
)


def _source_meaning(source, actual, frame_id, require):
    """Bind the unchanged saved scene to this exact plain source fixture."""
    compact = lambda text: re.sub(r"\s+", "", text)
    aliases = dict(re.findall(r"^participant (P\d) as ([^\r\n]+)$", source, re.M))
    require(len(aliases) == 6 and len(actual["actors"]) == 6
            and {identity: (kind, text) for identity, kind, text in actual["actors"]}
            == {identity: ("participant", compact(text)) for identity, text in aliases.items()},
            "Native header saved participants differ from their source aliases")
    events = re.findall(r"^(P\d)(--?>>)(P\d): ([^\r\n]+)$", source, re.M)
    require(len(events) == len(actual["messages"]), "Native header saved source event count differs")
    for (sender, arrow, receiver, text), event in zip(events, actual["messages"]):
        require((event["source"], event["target"], event["text"], dict(event["paint"])["class"])
                == (sender, receiver, compact(text), "messageLine1" if arrow == "-->>" else "messageLine0"),
                "Native header saved message differs from its source event")
    conditions = re.findall(r"^(critical|option) ([^\r\n]+)$", source, re.M)
    require([kind for kind, _ in conditions] == ["critical", "option"]
            and set(actual["frames"]) == {frame_id}, "Native header source frame differs")
    frame = actual["frames"][frame_id]
    require(frame["tab"] == "critical" and set(frame["members"]) == {"P1", "P2"}
            and frame["captions"] == {
                "loopText": "[" + compact(conditions[0][1]) + "]",
                "sectionTitle": "[" + compact(conditions[1][1]) + "]",
            } and set(actual["activations"]) == {"P1:0", "P2:0"},
            "Native header saved conditions, membership or activations differ from their source")


def validate_native_header_pair(pair, key, before_root, after_root, require):
    """Return the actual retained strategy, moved headers and physical gutter.

The caller binds the SVG files to their hashes. This reader binds the remaining
receipt claims to those trees and to the maintained fixture. Reopened glyph
snapshots are required; a strategy name or a positive inset alone is insufficient.
    """
    require(key in NATIVE_HEADER_CASES and isinstance(pair, dict),
            "Native header exception has an unknown inherited condition")
    source_file = NATIVE_HEADER_CASES[key]
    source = (Path(__file__).resolve().parents[1] / source_file).read_text()
    require(pair.get("sourceFile") == source_file and pair.get("source") == source
            and pair.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
            "Native header exception differs from its exact source fixture")
    require(same_json(pair.get("request"), REQUEST)
            and pair.get("protected") is False and pair.get("target") is False,
            "Native header exception changed its bounded A4 automatic request")
    before, after = pair.get("before"), pair.get("after")
    require(isinstance(before, dict) and isinstance(after, dict), "Native header pair is incomplete")
    for row, root in ((before, before_root), (after, after_root)):
        require(row.get("sourcePreserved") is True and row.get("fits") is True
                and row.get("diagnostics") == [], "Native header drawing lost source or clean paper fit")
        saved_dimensions(root, row, require)
        require(row.get("canonicalSHA256") == canonical_checksum(root),
                "Native header canonical identity differs from its saved SVG")
        native = row.get("native")
        require(isinstance(native, dict) and native.get("diagramType") == "sequenceDiagram"
                and native.get("profile") == "compact" and type(native.get("considered")) is int
                and native["considered"] == 2 and finite(native.get("layoutScale"))
                and native["layoutScale"] == 1, "Native header no longer retains its compact candidate")
        trials = native.get("trials")
        require(isinstance(trials, list) and len(trials) == 2
                and all(isinstance(trial, dict) for trial in trials)
                and [trial.get("strategy") for trial in trials] == ["standard", "compact"]
                and trials[0].get("selected") is False and trials[1].get("selected") is True
                and all(trial.get("rendered") is True for trial in trials),
                "Native header changed the original standard/compact candidate trace")
        selected = trials[1]
        require(selected.get("fitsAtPlannedScale") is True
                and all(finite(selected.get(field)) and abs(selected[field] - row[field]) < .02
                        for field in ("widthPt", "heightPt")),
                "Native header selected trial differs from its final physical size")
        require(all(finite(row.get(field)) and row[field] > 0 for field in ("minPaintPt", "minTextPt"))
                and finite(selected.get("fitSmallestTextPt")) and finite(native.get("smallestTextPt"))
                and abs(selected["fitSmallestTextPt"] - row["minPaintPt"]) < .02
                and abs(native["smallestTextPt"] - row["minPaintPt"]) < .02,
                "Native header candidate text size differs from its final physical type")
        require(row.get("captionContactCount") == 0 and type(row.get("captionContactCount")) is int
                and row.get("allCaptionContacts") == [] and row.get("messageInkContacts") == [],
                "Native header retained a caption or message contact")
    for field in ("widthPt", "heightPt", "minPaintPt", "minTextPt"):
        require(finite(before.get(field)) and finite(after.get(field))
                and abs(before[field] - after[field]) < .001,
                "Native header changed paper dimensions or physical type: " + field)
    require(isinstance(before.get("text"), str) and before["text"] == after.get("text")
            and same_json(before.get("paperBounds"), after.get("paperBounds")),
            "Native header changed full text or its paper budget")
    bounds = after.get("paperBounds")
    require(isinstance(bounds, dict) and set(bounds) == {"widthPt", "heightPt", "plannedScale"}
            and all(finite(bounds.get(field)) for field in bounds)
            and abs(bounds["widthPt"] - 180 * 72 / 25.4) < .000001
            and abs(bounds["heightPt"] - 267 * 72 / 25.4) < .000001 and bounds["plannedScale"] == 1
            and after["widthPt"] <= bounds["widthPt"] + .01
            and after["heightPt"] <= bounds["heightPt"] + .01,
            "Native header drawing does not retain the exact A4 paper budget")
    sequence_invariants(before, after, require)
    for field in UNCHANGED_COLLECTIONS:
        require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)),
                "Native header changed retained source geometry or paint: " + field)
    actual = compare_sequence_semantics(ET.tostring(before_root, encoding="unicode"),
                                       ET.tostring(after_root, encoding="unicode"), key)
    _source_meaning(source, actual, HEADER_FRAMES[key], require)
    for field in ("semanticEvents", "semanticFrames"):
        require(same_json(actual[field], after[field]), "Native header summary differs from saved meaning: " + field)
    measured = {}
    for phase, row, root in (("before", before, before_root), ("after", after, after_root)):
        measured[phase] = validate_keyword_geometry(root, row.get("keywordGeometry"), require)
        gutter = row.get("fragmentTabInsetPt")
        reopened = row.get("savedBoxAudit")
        require(finite(gutter) and isinstance(reopened, dict)
                and finite(reopened.get("fragmentTabInsetPt"))
                and abs(gutter - reopened["fragmentTabInsetPt"]) < .01
                and abs(gutter - measured[phase]["minimumInsetPt"]) < .02
                and abs(row["minTextPt"] - measured[phase]["minimumFontPt"]) < .02,
                "Native header saved keyword glyphs differ from their physical gutter or type")
    require(measured["before"]["minimumInsetPt"] < 0
            and measured["after"]["minimumInsetPt"] >= measured["after"]["minimumFontPt"] * .2 - .02
            and measured["after"]["minimumInsetPt"] > measured["before"]["minimumInsetPt"] + .5,
            "Native header keyword did not clear its measured overhang")
    moved = validate_joint_header_pair(before_root, after_root, before.get("headerGeometry"),
                                      after.get("headerGeometry"), require)
    require(set(moved) == {HEADER_FRAMES[key]}, "Native header moved an unexpected source condition")
    return dict(strategy="compact", movedHeaders=moved, minimumInsetPt=measured["after"]["minimumInsetPt"])
