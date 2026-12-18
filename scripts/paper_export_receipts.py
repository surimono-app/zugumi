"""Read a matched pair of print API and standalone SVG observations."""

from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SVG = "{http://www.w3.org/2000/svg}"
VERSION = "1.0.0"
PREVIOUS = "0.1.0-rc.42"
PREVIOUS_CORE = "1f4527004c554b4a824a8e6da765123522daea6ac8aa4c19688794d35da436fb"
OPTIONS = dict(engine="print", theme="sumikei", mode="proof", paperFit="auto", allowFontFallback=True)
PROVIDER = "comparison/vendor/mermaid-12.2.0.min.js"
PROVIDER_PIN = "a8a6a6f805b074a8261a2825c86f99c8054acb3b35f50bb7e24a4f9f2c3c3b9f"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def same(left, right):
    def canonical(data):
        return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return canonical(left) == canonical(right)


def family_stage(family, distributions, output, engine):
    from reproduce_rc34 import Stage
    name = family + "-" + engine
    script = ROOT / "tests" / ("inspect_" + family.replace("-", "_") + ".py")
    return Stage(name, (sys.executable, script, "--browser", engine,
                        "--previous-dist", distributions["previous"], "--dist", ROOT / "dist",
                        "--output", output / name), f"{name}/{name}.json", "previous")


def dimensions(svg, physical, viewbox):
    check(list(map(float, svg.get("viewBox", "").split())) == viewbox
          and len(viewbox) == 4 and all(type(n) in (int, float) and math.isfinite(n) for n in viewbox), "Unexpected viewBox")
    for key, length in zip(("width", "height"), viewbox[2:], strict=True):
        value = svg.get(key, "")
        pt = physical[key + "Pt"]
        check(value.endswith("pt") and type(pt) in (float, int) and math.isfinite(pt) and pt > 0
              and float(value[:-2]) == pt and length > 0 and math.isfinite(length), "Incorrect physical size")


def xml(raw):
    check(raw.startswith(b"<svg") and b"<!DOCTYPE" not in raw, "Unexpected SVG document")
    root = ET.fromstring(raw)
    check(root.tag == SVG + "svg", "Expected standalone SVG")
    return root


def read_row(folder, row, version, core, case, files):
    check((row["version"], row["coreSHA256"]) == (version, core), "Wrong executed version or core")
    check(row["clock"] == "2026-12-18T00:00:00.000Z" and row["offsetMinutes"] == 0, "Time differs")
    result = row["result"]
    width, height = {"A4": (210, 297), "A5": (148, 210)}[case["paper"]]
    expected = dict(widthPt=(width-30)*72/25.4, heightPt=(height-30)*72/25.4, plannedScale=case["scale"])
    check(result["source"] == row["providerSource"] == case["source"], "Manuscript changed")
    check(result["ok"] is True and result["engine"] == result["requestedEngine"] == "print"
          and result["paper"] == row["paper"] == expected and same(row["options"], case["options"]),
          "Print engine, instructions or paper changed")
    check("svg" not in result and "error" not in row, "Inconsistent separate export")
    if case["positive"]:
        check(result["fits"] is True and result["diagnostics"] == [], "Failed paper fit or new diagnostic")

    def artifact(name):
        path = folder / name
        check(not path.is_symlink() and path.is_file(), "Missing or indirect saved export")
        files.add(path)
        raw = path.read_bytes()
        check(row["files"][name] == digest(raw), "Saved output differs from receipt")
        return raw

    check(set(row["files"]) == {"provider.svg", "diagram.svg", "reopened.png"}, "Wrong export inventory")
    provider = artifact("provider.svg")
    xml(provider)
    raw = artifact("diagram.svg")
    root = xml(raw)
    dimensions(root, result["placement"]["after"], result["viewBox"])
    check(row["reopened"]["text"] == ["".join(node.itertext()) for node in root.iter(SVG + "text")],
          "Reopened text content does not match the standalone document")
    png = artifact("reopened.png")
    with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
        bounds = [result["placement"]["after"][axis+"Pt"]*96/72 for axis in ("width", "height")]
        check(all(abs(actual - expected) <= 1 for actual, expected in zip(image.size, bounds, strict=True)),
              "Wrong size when reopening")
        pixels = image.convert("RGB")
    check(any(lo < hi and lo < 175 for lo, hi in pixels.getextrema()), "Blank standalone image")
    return raw, root, pixels


def unchanged(before, after, version, core):
    check(same(dict(before, version=version, coreSHA256=core), after),
          "Guarded call changed its API response, saved SVG or pixels")


def read_family(family, cases, compare, stage, output, identities, baseline, version, lock):
    engine = stage.name.rsplit("-", 1)[-1]
    name = f"{family}-{engine}"
    current = identities["dist/zugumi.js"]
    check(version == VERSION and engine in ("chromium", "webkit") and stage.name == name
          and stage.baseline == "previous" and stage.artifact == f"{name}/{name}.json"
          and baseline == dict(role="previous-release", version=PREVIOUS, coreSHA256=PREVIOUS_CORE)
          and identities["baseline-previous/zugumi.js"] == PREVIOUS_CORE and current != PREVIOUS_CORE,
          "Invalid stage, candidate or accepted RC42 identity")
    receipt = output / stage.artifact
    data = json.loads(receipt.read_bytes())
    check(data["version"] == VERSION and data["coreSHA256"] == current
          and data["moduleSHA256"] == identities["dist/index.js"]
          and data["baselineVersion"] == PREVIOUS and data["baselineCoreSHA256"] == PREVIOUS_CORE
          and data["providerSHA256"] == identities[PROVIDER] == PROVIDER_PIN,
          "Mismatch in candidate, previous or provider")
    check(data["family"] == family and data["environment"]["engine"] == engine
          and data["passed"] is True and data["strictEnvironment"] is True
          and all(data.get(k) == [] for k in ("failures", "externalRequests", "pageErrors"))
          and all(data.get(k, False) is False for k in ("developmentOnly", "partial", "targetOnly")),
          "Incomplete paper comparison")
    requested = cases()
    check(set(data["cases"]) == set(requested), "Missing or extra case")
    files = {receipt}
    for key, case in requested.items():
        try:
            pair = data["cases"][key]
            check(set(pair) == {"before", "after"}, "Missing side")
            parsed = [read_row(receipt.parent / key / role, pair[role], value, core, case, files)
                      for role, value, core in (("before", PREVIOUS, PREVIOUS_CORE), ("after", VERSION, current))]
            before, after = pair["before"], pair["after"]
            check(before["files"]["provider.svg"] == after["files"]["provider.svg"], "Provider rendering changed")
            if case["positive"]:
                compare(case, before, after, *parsed)
            else:
                unchanged(before, after, version, current)
        except (ValueError, TypeError, KeyError, IndexError, OSError, ET.ParseError) as exc:
            raise ValueError(f"{name}/{key}: {exc}") from exc
    contents = list(receipt.parent.rglob("*"))
    check(not any(p.is_symlink() for p in contents)
          and {p for p in contents if p.is_file()} == files, "Unexpected files or indirect evidence")


def case(source, paper, positive=True, *, scale=1, **options):
    return dict(source=source, paper=paper, positive=positive, scale=scale, options={**OPTIONS, **options})


def manuscript(name, pin):
    raw = (ROOT / "fixtures" / name).read_bytes()
    check(digest(raw) == pin, "Changed reference manuscript: " + name)
    return raw.decode("utf-8")
