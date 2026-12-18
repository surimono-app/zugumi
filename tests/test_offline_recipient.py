"""Exercise recipient archive roles and final readback without launching a browser."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from offline_recipient_receipts import build_stage, read_stage
from inspect_offline_recipient import archive_inputs, select_assets

CORE = "dist/zugumi.js"
BUILTIN = "dist/mermaid-12.2.0.min.js"
EXTERNAL = "host/mermaid.js"
VERSION = "1.0.0"
PROBE = "a" * 64
PROVIDER = b"synthetic mermaid script"
CODE = b"synthetic core script"
SOURCE = "flowchart LR\n A[Draft] --> B[Proof]"
HEADER = (
    b'<!doctype html><html><head><meta charset="utf-8">'
    b'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'self\' '
    b"file:; style-src 'unsafe-inline'; img-src data:; connect-src 'none'\">"
)
FOOTER = b'</head><body></body></html>'
SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" width="72pt" height="18pt" viewBox="0 0 72 18">'
       b'<defs><marker id="head"><path d="M0 0L2 1L0 2Z"/></marker></defs>'
       b'<path d="M1 1L10 10" marker-end="url(#head)"/><text>Draft</text><text>Proof</text></svg>')


def pin(raw):
    return sha256(raw).hexdigest()


def encoded(obj):
    return (json.dumps(obj) + "\n").encode("utf-8")


def trace(number, entry, resources):
    origin = f"file:///tmp/zugumi-recipient-test-{number}/"
    return origin + entry, [
        {"path": name, "url": origin + name, "frame": "main", "method": "GET",
         "resourceType": "document" if name == entry else "script", "sha256": pin(raw)}
        for name, raw in resources.items()
    ]


class ReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).absolute().parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = build_stage({}, self.root, "webkit", self.root/"bundled.zip", self.root/"host.zip")
        self.evidence = self.root / self.stage.name
        self.evidence.mkdir()
        self.lock = {"webkit":"synthetic","playwrightPython":"synthetic","pillowPython":"synthetic","fonts":{}}
        self.identities = {"dist/zugumi.js":pin(CODE),"dist/index.js":"c"*64,
                           "tests/inspect_offline_recipient.py":PROBE,
                           "hostMermaid":pin(PROVIDER),"comparison/vendor/mermaid-12.2.0.min.js":pin(PROVIDER),
                           "runtimeArchive":"d"*64,"hostRuntimeArchive":"e"*64}
        self.baseline = dict(role="current-build", version=VERSION, coreSHA256=pin(CODE))
        self.receipt = dict(version=VERSION, coreSHA256=pin(CODE), moduleSHA256="c"*64,
                            probeSHA256=PROBE, strictEnvironment=True, passed=True,
                            browser=dict(engine="webkit", **self.lock), pageErrors=[], externalRequests=[], failures=[],
                            contextOptions={"offline":False, "service_workers":"block"}, rows=[],
                            preflightControls=["missing-bundled-provider","missing-host-provider","wrong-host-provider"])
        number = 0
        for role, provider_path in (("bundled", BUILTIN), ("host", EXTERNAL)):
            html = HEADER + f'<script src="{provider_path}"></script><script src="{CORE}"></script>'.encode() + FOOTER
            (self.evidence / (role + ".html")).write_bytes(html)
            for paper, mm in (("A4", (210, 297)), ("A5", (148, 210))):
                name = f"{role}-{paper}.svg"
                (self.evidence / name).write_bytes(SVG)
                frame, requests = trace(number, "index.html", {"index.html": html, provider_path: PROVIDER, CORE: CODE})
                reopen_frame, reopen_requests = trace(number + 1, name, {name: SVG})
                number += 2
                self.receipt["rows"].append({
                    "version":VERSION, "archiveSha256": self.identities["runtimeArchive" if role=="bundled" else "hostRuntimeArchive"], "provider": provider_path, "role": role,
                    "paper": paper, "source": SOURCE, "engine": "mermaid", "ok": True, "diagnostics": [dict(code="theme-unapplied",path="sizes.paddingPt",message="fixture")],
                    "providerRenderSources": [SOURCE], "saved": name, "sha256": pin(SVG), "returnedSha256": pin(SVG),
                    "placement": {"widthPt": 72, "heightPt": 18},
                    "paperArea": {"widthPt": (mm[0] - 30) * 72 / 25.4, "heightPt": (mm[1] - 30) * 72 / 25.4,
                                  "plannedScale": 1},
                    "trace": requests, "frameUrl": frame, "reopenTrace": reopen_requests, "reopenFrameUrl": reopen_frame,
                    "reopened": {"width": 96, "height": 24, "viewBox": [0,0,72,18], "labels": ["Draft", "Proof"]},
                })
        html = HEADER + f'<script src="{CORE}"></script>'.encode() + FOOTER
        (self.evidence / "missing-provider.html").write_bytes(html)
        frame, requests = trace(number, "index.html", {"index.html": html, CORE: CODE})
        self.receipt["missingProvider"] = {
            "diagnostics": [{"code": "engine-unavailable", "path": "mermaid", "message": "Synthetic control"}],
            "ok": False, "version": VERSION, "source": SOURCE, "providerRenderSources": [],
            "requestedInput": {"engine": "mermaid", "mode": "view", "paper": "A5",
                               "area": {"widthPt": 118*72/25.4, "heightPt": 180*72/25.4, "plannedScale": 1}},
            "hasSvg": False, "frameUrl": frame, "trace": requests,
        }

    def read(self):
        (self.root / self.stage.artifact).write_bytes(encoded(self.receipt))
        read_stage(self.stage, self.root, self.identities, self.baseline, VERSION, self.lock)

    def test_complete_receipt_without_mounted_archives(self):
        self.read()

    def test_complete_chromium_receipt(self):
        old = self.evidence
        self.stage = build_stage({}, self.root, "chromium", self.root/"bundled.zip", self.root/"host.zip")
        self.evidence = old.rename(self.root/self.stage.name)
        self.lock["chromium"] = self.lock.pop("webkit")
        self.receipt.update(browser=dict(engine="chromium", **self.lock), contextOptions={
            "offline":True, "service_workers":"block"})
        self.read()

    def test_stage_plan(self):
        self.assertEqual(self.stage.baseline, "current")
        self.assertEqual(list(self.stage.command[2::2]),
                         ["--browser", "--runtime", "--host-runtime", "--provider", "--output"])
        self.assertEqual(self.stage.artifact, "offline-recipient-webkit/offline-recipient-webkit.json")

    def test_evidence_mutations(self):
        rows = self.receipt["rows"]
        changes = [(rows[0], "archiveSha256", self.identities["hostRuntimeArchive"]),
                   (rows[0],"version","0.1.0-rc.42"),(rows[1],"providerRenderSources",[]),
                   (rows[1]["trace"][1],"frame","child"),(rows[0]["trace"][1],"sha256","a"*64),
                   (rows[1]["trace"][1],"url","https://example.invalid/p.js"),
                   (rows[2],"paper","A5"),(rows[3]["paperArea"],"widthPt",2),
                   (rows[1]["reopened"],"labels",["Draft"]),(rows[1]["reopened"],"viewBox",[0,0,2,2]),
                   (self.receipt,"preflightControls",[]),(rows[0],"diagnostics",[]),
                   (self.receipt["missingProvider"],"ok",True),(self.receipt,"externalRequests",["unexpected"]),
                   (self.receipt,"probeSHA256","9"*64),(self.receipt,"moduleSHA256","9"*64)]
        for obj, key, bad in changes:
            original = obj[key]
            with self.subTest(key=key):
                obj[key] = bad
                with self.assertRaises(ValueError):
                    self.read()
                obj[key] = original

    def test_missing_provider_request_is_separate_from_the_returned_error(self):
        row = self.receipt["missingProvider"]
        original = row["requestedInput"]
        for change in ({"engine": "print"}, {"mode": "proof"}, {"paper": "A4"},
                       {"area": dict(original["area"], widthPt=420)},
                       {"area": dict(original["area"], plannedScale=True)}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                row["requestedInput"] = dict(original, **change)
                self.read()
        row["requestedInput"] = original
        row["hasSvg"] = True
        with self.assertRaises(ValueError):
            self.read()

    def test_rehashed_altered_svg(self):
        row = self.receipt["rows"][0]
        altered = SVG.replace(b">Draft<", b">Draft changed<")
        (self.evidence/row["saved"]).write_bytes(altered)
        row["sha256"] = row["returnedSha256"] = row["reopenTrace"][0]["sha256"] = pin(altered)
        with self.assertRaises(ValueError):
            self.read()

    def test_archive_bytes_and_missing_provider_controls(self):
        for role, delivery, filename in (("bundled","bundled","zugumi-1.0.0-runtime.zip"),
                                         ("host","provided-by-host","zugumi-1.0.0-runtime-host.zip")):
            name = self.root / filename
            scripts = {CORE:CODE}
            if role == "bundled":
                scripts[BUILTIN] = PROVIDER
            with ZipFile(name,"w") as archive:
                archive.writestr("runtime.json", encoded(dict(version=VERSION,mermaid=dict(
                    version="12.2.0",delivery=delivery,sha256=pin(PROVIDER)),scripts={k:pin(v) for k,v in scripts.items()})))
                for key, raw in scripts.items():
                    archive.writestr(key,raw)
            sha, payload = archive_inputs(name,role,pin(PROVIDER))
            self.assertEqual(sha,pin(name.read_bytes()))
            self.assertEqual(payload,scripts)
            with self.assertRaises(ValueError):
                archive_inputs(name,"bundled" if role=="host" else "host",pin(PROVIDER))
        for role, payload, provider in (("bundled",{CORE:CODE},PROVIDER),("host",{CORE:CODE},None),
                                        ("host",{CORE:CODE},b"substituted")):
            with self.subTest(role=role, provider=provider), self.assertRaises(ValueError):
                select_assets(role, payload, provider, pin(PROVIDER))


if __name__ == "__main__":
    unittest.main()
