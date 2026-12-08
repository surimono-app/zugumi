"""Bind keyword-tab acceptance to complete requests and saved SVG evidence."""

from hashlib import sha256

from rc37_receipts import same_json
from rc38_receipts import finite


KEYWORD_CONTROL_NAMES = {
    "available", "idempotent", "source-mismatch", "actor-alias", "frame-identity",
    "root-transform", "keyword-transform", "unknown-shape", "unknown-marker",
    "activation-owner", "non-loop", "multiple-frames", "measurement-failure",
    "late-measurement-failure", "write-failure", "late-event-contact",
    "late-caption-contact", "late-message-style", "late-root-attribute",
    "ordinary-text-size",
}
KEYWORD_TARGETS = {
    f"{name}-{theme}-scale-100-A4-auto"
    for name in ("self-tight", "self-authored-frame")
    for theme in ("sumikei", "benigara")
}


def keyword_conditions():
    cases = {}
    for name in ("self-tight", "self-authored-frame"):
        source = "fixtures/rc37-sequence-self-cases/" + name + ".mmd"
        for theme in ("sumikei", "benigara"):
            for paper in ("A4", "A5"):
                for fit, appearance in (("auto", None), ("fixed", None), ("auto", {"paddingPt": 8})):
                    key = f"{name}-{theme}-scale-100-{paper}-" + ("padding" if appearance else fit)
                    cases[key] = (source, dict(paper=paper, paperFit=fit, theme=theme,
                                              plannedScale=1, appearance=appearance))
    return cases


def validate_keyword_receipt(data, cases, expected, identities, require, saved_svg):
    controls = data.get("directControls")
    require(isinstance(controls, dict) and set(controls) == KEYWORD_CONTROL_NAMES,
            "Keyword transaction controls are missing or incomplete")
    for name, row in controls.items():
        require(isinstance(row, dict) and row.get("passed") is True and row.get("kind") == name,
                "Keyword transaction control failed")
        source = cases["self-tight-benigara-scale-100-A4-auto"]["source"]
        if name == "source-mismatch":
            source = source.replace("InventoryTransactionReady", "DifferentTransactionReady")
        elif name == "actor-alias":
            source = source.replace("受付窓口", "別の窓口")
        elif name == "non-loop":
            source = source.replace("loop OrderService", "opt OrderService")
        require(row.get("source") == source
                and row.get("sourceSHA256") == sha256(source.encode()).hexdigest(),
                "Keyword control source differs")
        require(row.get("applied") is (name == "available")
                and row.get("unchanged") is (name != "available"),
                "Keyword control did not reach its expected decision")
        require(all(type(row.get(field)) is int and row[field] >= 0 for field in ("trips", "writes")),
                "Keyword fault counters are missing")
        if name == "idempotent":
            require(row.get("firstApplied") is True, "Keyword idempotence setup did not apply")
        if "failure" in name or name.startswith("late-"):
            require(row["trips"] > 0, "Keyword fault was not reached")
        if name == "available" or name.startswith("late-") or name == "write-failure":
            require(row["writes"] > 0, "Keyword transaction did not reach a write")
        if name == "available":
            before, after = row.get("before"), row.get("after")
            require(isinstance(before, dict) and isinstance(after, dict)
                    and before.get("count") == after.get("count") == 1
                    and isinstance(before.get("signature"), str)
                    and before["signature"] == after.get("signature")
                    and finite(before.get("minimumInsetPx")) and before["minimumInsetPx"] < 0
                    and finite(after.get("minimumInsetPx")) and after["minimumInsetPx"] >= 3.18
                    and row.get("captionsClear") is True,
                    "Keyword direct repair did not establish clearance")
            require(isinstance(before.get("ink"), dict) and isinstance(after.get("ink"), dict)
                    and before["ink"].get("signature") == after["ink"].get("signature")
                    and isinstance(before["ink"].get("contacts"), list)
                    and isinstance(after["ink"].get("contacts"), list)
                    and set(after["ink"]["contacts"]) <= set(before["ink"]["contacts"]),
                    "Keyword direct repair changed event ink")
        for phase in ("before", "after"):
            saved_svg(row.get(phase + "SVGFile"), row.get(phase + "SVGSHA256"))
        require((row["beforeSVGSHA256"] == row["afterSVGSHA256"]) is row["unchanged"],
                "Keyword rollback differs from its saved drawings")

    improved = set()
    for name, pair in cases.items():
        source_file, request = expected[name]
        require(isinstance(pair, dict) and pair.get("sourceFile") == source_file
                and source_file in identities and isinstance(pair.get("source"), str)
                and sha256(pair["source"].encode()).hexdigest()
                == pair.get("sourceSHA256") == identities[source_file],
                "Keyword source differs from its frozen fixture")
        require(same_json(pair.get("request"), request), "Keyword request differs from its named condition")
        for phase in ("before", "after"):
            row = pair.get(phase)
            require(isinstance(row, dict) and row.get("sourcePreserved") is True
                    and type(row.get("fits")) is bool
                    and all(finite(row.get(field)) and row[field] > 0
                            for field in ("widthPt", "heightPt", "minPaintPt", "keywordSizePt")),
                    "Keyword rendering or physical type is incomplete")
            require(finite(row.get("fragmentTabInsetPt"))
                    and isinstance(row.get("savedBoxAudit"), dict)
                    and finite(row["savedBoxAudit"].get("fragmentTabInsetPt"))
                    and abs(row["savedBoxAudit"]["fragmentTabInsetPt"] - row["fragmentTabInsetPt"]) < .01,
                    "Saved keyword clearance differs from the live drawing")
            require(isinstance(row.get("savedAudit"), dict) and row["savedAudit"].get("complete") is True
                    and isinstance(row.get("native"), dict)
                    and same_json(row["savedAudit"], row["native"].get("readability")),
                    "Saved keyword readability is incomplete")
            require(all(isinstance(row.get(field), list)
                        for field in ("messageInkContacts", "allCaptionContacts", "tabEventContacts")),
                    "Keyword contact measurements are missing")
            calls = row.get("providerCalls")
            require(isinstance(calls, dict) and type(calls.get("parse")) is int and calls["parse"] == 1
                    and type(calls.get("render")) is int and 0 < calls["render"] <= 5
                    and calls["render"] == row["native"].get("considered"),
                    "Keyword provider budget is missing or exceeded")
            saved_svg(row.get("svgFile"), row.get("svgSHA256"))
        before, after = pair["before"], pair["after"]
        for field in ("semanticEvents", "semanticFrames", "frameMembers", "messages", "activations",
                      "actorRows", "fragmentRows", "blankRows"):
            require(isinstance(before.get(field), list) and same_json(before[field], after.get(field)),
                    "Keyword repair changed source meaning: " + field)
        require(type(before.get("actors")) is int and before["actors"] > 0
                and before["actors"] == after.get("actors"), "Keyword repair changed participants")
        require(not before["fits"] or after["fits"], "Keyword repair lost paper fit")
        require(after["minPaintPt"] >= before["minPaintPt"] - .01, "Keyword physical type became smaller")
        for field in ("messageInkContacts", "allCaptionContacts", "tabEventContacts"):
            # Caption records include measured geometry; identity selects the contact.
            def contact(value):
                if field == "allCaptionContacts":
                    return value["condition"], value["kind"], value["index"]
                return tuple(value)
            require({contact(value) for value in after[field]} <= {contact(value) for value in before[field]},
                    "Keyword repair introduced another contact")
        if request["paperFit"] == "fixed" or request["appearance"]:
            require(isinstance(before.get("canonicalSHA256"), str)
                    and before["canonicalSHA256"] == after.get("canonicalSHA256"),
                    "Explicit keyword presentation changed")
        if name in KEYWORD_TARGETS:
            require(before["fragmentTabInsetPt"] < 0
                    and after["fragmentTabInsetPt"] >= after["keywordSizePt"] * .2 - .02,
                    "Keyword clearance repair was not established")
            require("eventGeometry" in before and same_json(before["eventGeometry"], after.get("eventGeometry"))
                    and abs(after["widthPt"] - before["widthPt"]) < .01
                    and abs(after["heightPt"] - before["heightPt"]) < .01,
                    "Keyword repair changed event geometry or paper dimensions")
            require(after["providerCalls"]["render"] <= before["providerCalls"]["render"],
                    "Keyword repair added a native rerender")
            improved.add(name)
    require(KEYWORD_TARGETS <= improved, "An advertised keyword repair was not demonstrated")
