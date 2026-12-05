"""Verify vendor bytes, license inventory, and offline recipient files against a published baseline."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from browser_env import ROOT, write_json
from review_print_geometry import (
    EVIDENCE,
    RC3_ZIP_SHA256,
    RC4_ZIP_SHA256,
    RC5_ZIP_SHA256,
    RC6_ZIP_SHA256,
    digest,
)

RC7_ZIP_SHA256 = "ba42382b506857a1153604e26df81a5e41457a2fa88799e91cddf4a91568e0f5"


RC8_ZIP_SHA256 = "b5cec7d06e0f8a15ce21cd92b120ec277524cdcedaf39fe1e5c4b3ef1294e671"


RC9_ZIP_SHA256 = "779a0c2421abe9a92c5162635f7329dbc6e5c5f8309af9c39ca3e7cc97058a80"


RC11_ZIP_SHA256 = "eb5949a536f21bf99ffe035dee9b1e0f8a1873fe205d54c2be306df038ec7b50"


def verify(previous, runtime, expected_sha=RC3_ZIP_SHA256):
    if digest(previous) != expected_sha:
        raise ValueError("基準版の配布ZIPとハッシュが一致しません。")
    files = [
        "bun.lock",
        "comparison/vendor/mermaid-12.2.0.min.js",
        "dist/beautiful-1.1.3.js",
        "scripts/browser-lock.json",
        "THIRD-PARTY-NOTICES.md",
    ]
    notice = "THIRD-PARTY-NOTICES.md"
    updated_notices = {}
    if expected_sha in (RC7_ZIP_SHA256, RC8_ZIP_SHA256):
        files.remove(notice)
    vendor = {}
    with ZipFile(previous) as z:
        if expected_sha == RC7_ZIP_SHA256:
            former = z.read("zugumi/" + notice)
            newer = (ROOT / notice).read_bytes()
            old_lines = former.decode().splitlines()
            # The new edition explains user-supplied fonts separately from shipped OFL faces.
            assert all(
                line in newer.decode().splitlines()
                for line in old_lines
                if not line.startswith("比較画面の `comparison/font-data.js`")
            )
            assert (
                "Noto Sans Mono CJK JP" in newer.decode()
                and "SIL Open Font License 1.1" in newer.decode()
            )
            updated_notices[notice] = {
                "previous": hashlib.sha256(former).hexdigest(),
                "current": digest(ROOT / notice),
            }
        if expected_sha == RC8_ZIP_SHA256:
            former = z.read("zugumi/" + notice)
            newer = (ROOT / notice).read_text()
            assert all(
                line in newer.splitlines()
                for line in former.decode().splitlines()
                if not line.startswith("| 比較ページ・印刷見本の書体")
            )
            assert (
                "Liberation Sans Regular 2.1.5" in newer
                and "licenses/pdf-liberation-OFL.txt" in newer
            )
            updated_notices[notice] = {
                "previous": hashlib.sha256(former).hexdigest(),
                "current": digest(ROOT / notice),
            }
        old = {name for name in z.namelist() if name.startswith("zugumi/licenses/")}
        current = {
            f"zugumi/{p.relative_to(ROOT).as_posix()}"
            for p in (ROOT / "licenses").rglob("*")
            if p.is_file()
        }
        assert current == old, current ^ old
        for name in files + sorted(key.removeprefix("zugumi/") for key in current):
            path = ROOT / name
            assert path.read_bytes() == z.read("zugumi/" + name), name
            vendor[name] = digest(path)
    audit = json.loads((ROOT / "evidence/bundle-contents.json").read_text())["files"]
    assert (
        not audit["zugumi.js"]["npmPackages"]
        and not audit["surimono-bridge.js"]["npmPackages"]
    )
    assert set(audit["beautiful-1.1.3.js"]["npmPackages"]) == {
        "beautiful-mermaid",
        "elkjs",
        "entities",
    }
    with ZipFile(runtime) as z:
        keys = set(z.namelist())
        assert z.testzip() is None
        assert {"THIRD-PARTY-NOTICES.html", "THIRD-PARTY-NOTICES.md"}.issubset(keys)
        assert not any(k.startswith(("src/", "tests/", "comparison/")) for k in keys)
        checked = json.loads(z.read("runtime.json"))
        assert checked["mermaid"]["delivery"] == "provided-by-host"
        assert set(checked["scripts"]) == {
            "dist/zugumi.js",
            "dist/beautiful-1.1.3.js",
            "dist/surimono-bridge.js",
        }
        for name, checksum in checked["scripts"].items():
            assert (
                hashlib.sha256(z.read(name)).hexdigest()
                == checksum
                == digest(ROOT / name)
            ), name

    return dict(
        previousArchiveSHA256=expected_sha,
        coreSHA256=digest(ROOT / "dist/zugumi.js"),
        runtimeSHA256=digest(runtime),
        recipientFiles=len(keys),
        runtimeManifest=checked,
        coreNpmPackages=audit["zugumi.js"]["npmPackages"],
        bridgeNpmPackages=audit["surimono-bridge.js"]["npmPackages"],
        updatedNotices=updated_notices,
        unchangedLicenseFiles=len(current),
        unchangedSHA256=vendor,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous", type=Path)
    cli.add_argument(
        "--baseline", choices=("rc3", "rc4", "rc5", "rc6", "rc7", "rc8", "rc9", "rc11"), default="rc3"
    )
    cli.add_argument("runtime", type=Path)
    cli.add_argument(
        "--report", type=Path, default=EVIDENCE / "distribution-inputs.json"
    )
    args = cli.parse_args()
    write_json(
        args.report,
        verify(
            args.previous,
            args.runtime,
            {
                "rc3": RC3_ZIP_SHA256,
                "rc4": RC4_ZIP_SHA256,
                "rc5": RC5_ZIP_SHA256,
                "rc6": RC6_ZIP_SHA256,
                "rc7": RC7_ZIP_SHA256,
                "rc8": RC8_ZIP_SHA256,
                "rc9": RC9_ZIP_SHA256,
                "rc11": RC11_ZIP_SHA256,
            }[args.baseline],
        ),
    )
