"""Reconcile offline browser traces and saved SVGs with the frozen release inputs."""
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

from rc35_receipts import validate_stage_receipt as read_generic
from reproduce_rc34 import Stage

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"
PROVIDER = "comparison/vendor/mermaid-12.2.0.min.js"
PROBE = "tests/inspect_offline_recipient.py"
FAMILY = "offline-recipient"

CORE = "dist/zugumi.js"
BUNDLED_PROVIDER = "dist/mermaid-12.2.0.min.js"
HOST_PROVIDER = "host/mermaid.js"
MODES = {"bundled": "bundled", "host": "provided-by-host"}
PAPERS = {"A4": (210, 297), "A5": (148, 210)}
SOURCE = "flowchart LR\n A[Draft] --> B[Proof]"
LABELS = ("Draft", "Proof")
POINT_KEYS = ("widthPt", "heightPt")
SVG_NS = "{http://www.w3.org/2000/svg}"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def strict_json(raw):
    def pairs(rows):
        value = dict(rows)
        require(len(value) == len(rows), "Duplicate JSON key")
        return value

    def invalid(token):
        raise ValueError("Unexpected JSON constant: " + token)

    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid)


def safe_path(path, test, kind):
    path = path.absolute()
    require(".." not in path.parts and not any(p.is_symlink() for p in (path, *path.parents)),
            "Linked or noncanonical " + kind + ": " + str(path))
    require(test(path.stat().st_mode), "Expected " + kind + ": " + str(path))
    return path


def read(path):
    return safe_path(path, stat.S_ISREG, "regular file").read_bytes()


def expected_html(scripts):
    # The frozen recipient document contains only these known, literal script paths.
    return ("<!doctype html><html><head><meta charset=\"utf-8\">"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
            "script-src 'self' file:; style-src 'unsafe-inline'; img-src data:; connect-src 'none'\">"
            + "".join(f'<script src="{path}"></script>' for path in scripts)
            + "</head><body></body></html>").encode("utf-8")


def check_visit(trace, frame_url, entry, assets, origins):
    url = urlsplit(frame_url)
    decoded = unquote(url.path, errors="strict")
    path = PurePosixPath(decoded)
    require(url.scheme == "file" and not any((url.netloc, url.query, url.fragment))
            and path.is_absolute() and str(path) == decoded and ".." not in path.parts
            and path.parent.name.startswith("zugumi-recipient-") and path.name == entry
            and frame_url == "file://" + quote(decoded, safe="/"),
            "Noncanonical recipient frame URL")
    origin = frame_url.removesuffix(entry)
    require(origin not in origins, "Reused recipient context directory")
    origins.add(origin)
    require(Counter(row["path"] for row in trace) == Counter(assets.keys()),
            "Unexpected or repeated resource load")
    for row in trace:
        name = row["path"]
        expected_type = "document" if name == entry else "script"
        require(row["url"] == origin + name and row["frame"] == "main"
                and row["method"] == "GET" and row["resourceType"] == expected_type
                and row["sha256"] == assets[name], "Resource trace differs: " + name)


def finite(value):
    require(type(value) in (int, float) and math.isfinite(value), "Expected a finite number")
    return value


def close(a, b, tolerance=0.000001):
    return math.isclose(finite(a), finite(b), rel_tol=0, abs_tol=tolerance)


def diagnostics(items):
    require(isinstance(items, list), "Malformed diagnostics")
    for item in items:
        require(isinstance(item, dict) and all(isinstance(item.get(key), str) and item[key]
                    for key in ("code", "path", "message")), "Malformed diagnostic")
    return [(item["code"], item["path"]) for item in items]


def check_geometry(raw, row):
    # Reject DTDs and processing instructions before ElementTree consumes them.
    svg_text = raw.decode("utf-8")
    require(re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)", svg_text, re.IGNORECASE) is None,
            "Unexpected SVG declaration")
    root = ElementTree.fromstring(svg_text)
    require(root.tag == SVG_NS + "svg", "Invalid SVG root")
    require(not any(node.tag.rsplit("}", 1)[-1] in {"foreignObject", "script", "image", "iframe", "a"}
                    or any(key.lower().startswith("on") or
                           (key.rsplit("}",1)[-1] == "href" and not value.startswith("#"))
                           for key, value in node.attrib.items()) for node in root.iter()),
            "Unexpected active or linked SVG content")
    ids = {node.get("id") for node in root.iter() if node.get("id")}
    require("@import" not in svg_text.lower(), "Nonlocal SVG stylesheet")
    for node in root.iter():
        values = list(node.attrib.values())
        if node.tag == SVG_NS + "style" and node.text:
            values.append(node.text)
        for value in values:
            for reference in re.findall(r"url\(([^)]*)\)", value, re.I):
                fragment = reference.strip().strip("'\"")
                require(fragment.startswith("#") and fragment[1:] in ids, "Unresolved SVG reference")
    markers = {f'url(#{m.get("id")})' for m in root.iter(SVG_NS + "marker") if m.get("id")}
    arrows = [path for path in root.iter(SVG_NS + "path") if path.get("d") and path.get("marker-end") in markers]
    require(len(arrows) == 1, "Rendered diagram must retain its arrow and arrowhead")
    labels = ["".join(node.itertext()).strip() for node in root.iter(SVG_NS + "text")]
    require(all(labels.count(label) == 1 for label in LABELS), "SVG labels are missing or repeated")
    points = []
    for key in ("width", "height"):
        value = root.get(key, "")
        require(value.endswith("pt"), "SVG physical unit differs: " + key)
        points.append(finite(float(value[:-2])))
    view_box = [finite(float(part)) for part in root.get("viewBox", "").split()]
    require(len(view_box) == 4 and min(view_box[2:]) > 0, "Invalid SVG viewBox")

    paper = row["paperArea"]
    require(close(paper["plannedScale"], 1), "Unexpected planned scale")
    for key, pt, mm in zip(POINT_KEYS, points, PAPERS[row["paper"]], strict=True):
        limit = (mm - 30) * 72 / 25.4
        require(close(paper[key], limit) and 0 < pt <= limit + 0.01
                and close(pt, row["placement"][key]),
                "SVG placement or paper body differs: " + key)
    reopened = row["reopened"]
    require(len(reopened["viewBox"]) == 4 and all(close(x,y,0.001) for x,y in zip(view_box, reopened["viewBox"])),
            "Reopened SVG viewBox differs")
    require(all(close(pt * 96 / 72, reopened[key], 0.1)
                for pt, key in zip(points, ("width", "height"), strict=True)),
            "Reopened SVG dimensions differ")
    reopened_labels = reopened["labels"]
    require(isinstance(reopened_labels, list) and all(isinstance(item, str) for item in reopened_labels)
            and [item.strip() for item in reopened_labels] == labels, "Reopened SVG labels differ")


def load_html(evidence, name, scripts):
    html = read(evidence / (name + ".html"))
    require(html == expected_html(scripts), "Recipient HTML differs: " + name)
    return html


def build_stage(distributions, output, engine, runtime, host_runtime):
    require(engine in ("chromium", "webkit"), "Unsupported recipient engine")
    name = FAMILY + "-" + engine
    return Stage(name, (sys.executable, ROOT/PROBE, "--browser", engine, "--runtime", runtime,
                        "--host-runtime", host_runtime, "--provider", ROOT/PROVIDER, "--output", output/name),
                 f"{name}/{name}.json", "current")


def read_stage(stage, output, identities, baseline, version, lock):
    family, engine = stage.name.rsplit("-", 1)
    require(family == FAMILY and engine in ("chromium", "webkit") and version == VERSION
            and stage.artifact == f"{stage.name}/{stage.name}.json" and stage.baseline == "current"
            and baseline == dict(role="current-build", version=VERSION, coreSHA256=identities[CORE]),
            "Incorrect current recipient stage")
    evidence = safe_path(output / stage.name, stat.S_ISDIR, "recipient evidence")
    report = strict_json(read(output / stage.artifact))
    read_generic(stage, output, identities, baseline, version, lock)
    require(report["version"] == VERSION and report["moduleSHA256"] == identities["dist/index.js"]
            and report["probeSHA256"] == identities[PROBE] and report["strictEnvironment"] is True
            and all(report[key] == [] for key in ("failures", "pageErrors", "externalRequests"))
            and all(report.get(key, False) is False for key in ("partial","targetOnly","developmentOnly")),
            "Incomplete recipient status or build identity")
    verify_observations(report, evidence, identities, engine)
    expected = ({stage.name + ".json", "bundled.html", "host.html", "missing-provider.html"}
                | {f"{role}-{paper}.svg" for role in MODES for paper in PAPERS})
    require({p.name for p in evidence.iterdir()} == expected, "Unregistered recipient output")


def verify_observations(report, evidence, identities, engine):
    require(report["preflightControls"] == ["missing-bundled-provider", "missing-host-provider", "wrong-host-provider"],
            "Recipient degradation controls differ")
    options = report["contextOptions"]
    require(set(options) == {"offline","service_workers"} and options["offline"] is (engine == "chromium")
            and options["service_workers"] == "block", "Recipient context differs")
    archive_hashes = {"bundled":identities["runtimeArchive"], "host":identities["hostRuntimeArchive"]}
    require(archive_hashes["bundled"] != archive_hashes["host"]
            and identities["hostMermaid"] == identities[PROVIDER], "Recipient input role mismatch")
    assets = {}
    for role, provider_path in (("bundled", BUNDLED_PROVIDER), ("host", HOST_PROVIDER)):
        assets[role] = {provider_path:identities[PROVIDER], CORE:identities[CORE],
                        "index.html":digest(load_html(evidence, role, [provider_path, CORE]))}

    received = report["rows"]
    require(isinstance(received, list) and Counter((r["role"], r["paper"]) for r in received)
            == Counter((role, paper) for role in MODES for paper in PAPERS),
            "Missing, repeated or unexpected role and paper")
    origins = set()
    for row in received:
        role = row["role"]
        expected_provider = BUNDLED_PROVIDER if role == "bundled" else HOST_PROVIDER
        require(row["archiveSha256"] == archive_hashes[role] and row["provider"] == expected_provider,
                "Render archive or provider provenance differs")
        require(row["version"] == VERSION and row["ok"] is True and row["source"] == SOURCE and row["engine"] == "mermaid"
                and isinstance(row["providerRenderSources"], list)
                and row["providerRenderSources"] and all(source == SOURCE for source in row["providerRenderSources"]),
                "Delivered provider render was not observed")
        require(diagnostics(row["diagnostics"]) == [("theme-unapplied", "sizes.paddingPt")],
                "Render diagnostics exceed the approved set")
        check_visit(row["trace"], row["frameUrl"], "index.html", assets[role], origins)

        name = f'{role}-{row["paper"]}.svg'
        require(row["saved"] == name, "Unexpected saved SVG name")
        raw = read(evidence / name)
        require(digest(raw) == row["sha256"] == row["returnedSha256"], "Saved SVG differs")
        check_geometry(raw, row)
        check_visit(row["reopenTrace"], row["reopenFrameUrl"], name, {name: digest(raw)}, origins)

    negative = report["missingProvider"]
    request = negative["requestedInput"]
    area = request["area"]
    require(request["paper"] == "A5" and request["engine"] == "mermaid" and request["mode"] == "view"
            and close(area["plannedScale"], 1) and all(close(area[key], (mm - 30) * 72 / 25.4)
                for key, mm in zip(POINT_KEYS, PAPERS["A5"], strict=True)), "Missing-provider request differs")
    require(negative["ok"] is False and negative["version"] == report["version"]
            and negative["source"] == SOURCE and negative["hasSvg"] is False
            and negative["providerRenderSources"] == []
            and diagnostics(negative["diagnostics"]) == [("engine-unavailable", "mermaid")],
            "Missing-provider control differs")
    check_visit(negative["trace"], negative["frameUrl"], "index.html",
                {"index.html": digest(load_html(evidence, "missing-provider", [CORE])), CORE: identities[CORE]},
                origins)
