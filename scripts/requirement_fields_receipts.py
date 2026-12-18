"""Verify that only the leading spaces of source-matched fields are marked."""

import re

import paper_export_receipts as paper
from paper_export_receipts import SVG, case, check, same

FAMILY = "requirement-fields"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
SCALE = "data-zg-native-scale"
LITERAL = b' xml:space="preserve"'


def cases():
    recover = paper.manuscript("development-formats/recovery-requirements.mmd",
                               "117e8186910cbdb3025367631df2259f6911c0c1f800e7447cc132abc61ecf6c")
    audit = paper.manuscript("quality-cases/requirements-audit-trace.mmd",
                             "b7306f717350d0c5b8fc6c431042ad973c34e62835c93aa01b4f36e8183de7a1")
    return {
        **{f"{name}-{sheet}": dict(case(text, sheet), count=count)
           for name, text, count in (("recover", recover, 9), ("audit", audit, 17)) for sheet in ("A4", "A5")},
        "changed-text-A5": dict(case(recover.replace("Restore the audit", "Load the audit"), "A5"), count=9),
        "fixed-A5": case(recover, "A5", False, paperFit="fixed"),
        "appearance-A5": case(recover, "A5", False, appearance={}),
        "double-space-A5": case(recover.replace("Restore the", "Restore  the"), "A5", False),
        "style-A5": case(recover + "\nstyle Restore fill:#eeeeee\n", "A5", False),
        "scale-A5": case(recover, "A5", False, scale=1.125),
    }


def native_scale(root):
    values = {node.get(SCALE) for node in root.iter() if node.tag in (SVG+"text", SVG+"tspan")
              or "data-zg-rule" in node.attrib or SCALE in node.attrib}
    check(values in ({"1"}, {"0.9999999999999999"}), "Missing, mixed or non-unit native scale")


def headings(source):
    # This reader only describes the two fixed specimens, not the Mermaid grammar.
    names = {"id": "ID", "text": "Text", "risk": "Risk", "verifymethod": "Verification", "type": "Type"}
    rows = {}
    owner = None
    for line in map(str.strip, source.splitlines()):
        start = re.fullmatch(r"(requirement|element) (\w+) \{", line)
        if start:
            kind, owner = start.groups()
            check(owner not in rows, "Repeated manuscript heading")
            rows[owner] = [f"<<{kind.title()}>>", owner]
        elif line == "}":
            owner = None
        elif owner is not None:
            key, value = line.split(": ", 1)
            rows[owner].append(names[key] + ": " + (value.title() if key in ("risk", "verifymethod") else value))
    return rows


def marked_fields(root, source, count):
    native_scale(root)
    labels = {}
    missing = set()
    for node in root.iter(SVG+"g"):
        if "node" not in node.get("class", "").split():
            continue
        fields = [child for child in node.findall(SVG + "g") if child.get("class") == "label"]
        values = ["".join(child.itertext()) for child in fields]
        check(len(values) > 2 and values[1] not in labels, "Missing node or ambiguous heading")
        labels[values[1]] = values
        for field, text in zip(fields[2:], values[2:], strict=True):
            runs = [part for part in field.iter(SVG+"tspan") if part.get("class") == "text-inner-tspan"]
            tokens = text.split(" ")
            check(all(tokens) and [part.text for part in runs] == [tokens[0], *(" "+s for s in tokens[1:])],
                  "One word per saved run required")
            missing.update(runs[1:])
    check(labels == headings(source) and len(missing) == count, "Wrong source fields or word count")
    marked = {node for node in root.iter() if SPACE in node.attrib}
    check(marked == missing and all(part.get(SPACE) == "preserve" for part in marked),
          "Space preservation missing or applied to an unrelated run")


def compare(spec, before, after, old, new):
    raw, _, previous = old
    changed, root, current = new
    check(LITERAL not in raw and changed.count(LITERAL) == spec["count"] and changed.replace(LITERAL, b"") == raw,
          "Expected only xml:space on the receiving spans")
    marked_fields(root, spec["source"], spec["count"])
    check(same(before["result"], after["result"]) and same(before["reopened"], after["reopened"])
          and previous.size == current.size and previous.tobytes() == current.tobytes(),
          "Changed browser print response or reopened rendering")


def build_stage(distributions, output, engine):
    return paper.family_stage(FAMILY, distributions, output, engine)


def read_stage(stage, output, identities, baseline, version, lock):
    return paper.read_family(FAMILY, cases, compare, stage, output, identities, baseline, version, lock)
