"""Build the recipient-facing runtime from named distribution and notice files."""

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
from string import Template
import tempfile
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BUILT_JS = ("zugumi.js", "beautiful-1.1.3.js", "surimono-bridge.js")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def make_notices(version, files):
    upstream = read_json("licenses/mermaid-inventory.json")
    cores = read_json("licenses/elk-sources.json")
    java = read_json("licenses/elk-java/inventory.json")
    wrappers = read_json("licenses/elk-wrappers/inventory.json")

    def link(path, title=None, expected_sha=None):
        target = ROOT / "licenses" / path
        if not target.resolve().is_relative_to((ROOT / "licenses").resolve()):
            raise ValueError(f"Unexpected license path: {path}")
        key = "licenses/" + path
        if key not in files:
            files[key] = target.read_bytes()
        if expected_sha and sha(files[key]) != expected_sha:
            raise ValueError(f"Source does not match pinned hash: {key}")
        label = escape(title or target.name)
        return f'<a href="{quote(key, safe="/@.-_")}">{label}</a>'

    def items(rows):
        return "<ul>" + "".join(f"<li>{row}</li>" for row in rows) + "</ul>"

    source_sections = []
    for core in cores:
        source_sections.append(
            f"<h3>elkjs {escape(core['elkjs'])}</h3>"
            + items(
                [
                    link(
                        core["wrapperArchive"],
                        "elkjs source code",
                        core["archiveSha256"],
                    ),
                    link(
                        core["selectedCoreArchive"],
                        "Selected ELK source projects",
                        core["selectedCoreArchiveSha256"],
                    ),
                ]
            )
        )
    java_sources = [
        link(row["included"], f"{row['artifact']} {row['version']}", row["sha256"])
        for row in java
        if row.get("included")
    ]
    source_sections.append(
        "<h3>Corresponding EMF, Xtext and Xtend sources</h3>" + items(java_sources)
    )
    top = [
        "beautiful-mermaid-1.1.3-MIT.txt",
        "entities-7.0.1-BSD-2-Clause.txt",
        "mermaid-12.2.0-MIT.txt",
    ]
    packages = []
    for p in upstream["packages"]:
        label = escape(f"{p['name']} {p['version']}")
        links = ", ".join(link(n) for n in p["notices"])
        packages.append(
            f"<strong>{label}</strong> ({escape(p['license'])})<br>{links}"
        )
    nested = []
    for record in wrappers["components"]:
        links = ", ".join(
            link(n["path"], expected_sha=n["sha256"]) for n in record["notices"]
        )
        nested.append(
            f"<strong>{escape(record['name'])}</strong> ({escape(record['license'])})<br>{links}"
        )
    metadata = [
        "sources.json",
        "elk-sources.json",
        "elk-java/inventory.json",
        "elk-wrappers/inventory.json",
        "mermaid-inventory.json",
        "mermaid-packages/roughjs.patch",
        "mermaid-packages/fastdom.patch",
        "mermaid-packages/venn-fmin.patch",
    ]
    license_links = [
        link("elkjs-0.11.1-EPL-2.0.md", "Eclipse Public License 2.0"),
        link("elk-java/EPL-1.0.txt", "Eclipse Public License 1.0"),
        link("elk-java/Apache-2.0.txt", "Apache License 2.0"),
    ]
    page = Template(
        (ROOT / "distribution/notices.html").read_text(encoding="utf-8")
    ).substitute(
        version=escape(version),
        source_sections="".join(source_sections),
        license_links=" / ".join(license_links),
        top_notices=items([link(n) for n in top]),
        package_count=len(packages),
        packages=items(packages),
        nested=items(nested),
        metadata=items([link(n) for n in metadata]),
    )
    files["THIRD-PARTY-NOTICES.html"] = page.encode()
    files["THIRD-PARTY-NOTICES.md"] = (
        "# Third-party licenses and corresponding source\n\n"
        "Open [the offline notices](THIRD-PARTY-NOTICES.html) for the licenses, "
        "copyright notices and editable source matching the delivered engines. "
        "The complete EPL 2.0 terms for elkjs/ELK and EPL 1.0 terms for EMF, "
        "with corresponding source archives, are in `licenses/`. "
        "Zugumi's original code is under [MIT](LICENSE); retain its copyright "
        "and permission notice. Third-party components retain their own licenses.\n"
    ).encode()


def create_runtime(output, *, host_mermaid=None):
    files = {"LICENSE": (ROOT / "LICENSE").read_bytes()}
    version = read_json("package.json")["version"]
    inventory = read_json("licenses/mermaid-inventory.json")
    engine = (host_mermaid or ROOT / inventory["artifact"]).read_bytes()
    if sha(engine) != inventory["sha256"]:
        raise ValueError("Mermaid 12.2.0 differs from the audited artifact's SHA-256.")
    compiled = read_json("evidence/bundle-contents.json")["files"]
    for name in BUILT_JS:
        js = (ROOT / "dist" / name).read_bytes()
        if sha(js) != compiled[name]["sha256"]:
            raise ValueError(
                f"Build audit differs for {name}. Run tests/inspect_bundle.py."
            )
        files["dist/" + name] = js
    if host_mermaid is None:
        files["dist/mermaid-12.2.0.min.js"] = engine
    make_notices(version, files)
    files["README.md"] = Template(
        (ROOT / "distribution/runtime-readme.md").read_text(encoding="utf-8")
    ).substitute(
        version=version,
        mermaid_delivery=("provided by the host" if host_mermaid else "included in this archive"),
    ).encode()
    manifest = {
        "version": version,
        "mermaid": {
            "version": "12.2.0",
            "delivery": "provided-by-host" if host_mermaid else "bundled",
            "sha256": sha(engine),
        },
        "scripts": {p: sha(data) for p, data in files.items() if p.startswith("dist/")},
        "notices": "THIRD-PARTY-NOTICES.html",
        "license": {"originalCode": "MIT", "file": "LICENSE"},
    }
    files["runtime.json"] = (
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    files["SHA256SUMS.txt"] = "".join(
        f"{sha(files[name])}  {name}\n" for name in sorted(files)
    ).encode()
    output = Path(output)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        candidate = Path(staging) / "runtime.zip"
        with ZipFile(candidate, "w") as archive:
            for name, data in sorted(files.items()):
                info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(
                    info, data, compress_type=ZIP_DEFLATED, compresslevel=7
                )
        candidate.replace(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--host-mermaid",
        type=Path,
        help="Check and reuse this host Mermaid file. Without this option, include the pinned official JS.",
    )
    args = parser.parse_args()
    create_runtime(args.output, host_mermaid=args.host_mermaid)
    print(f"{args.output}  {sha(args.output.read_bytes())}")
