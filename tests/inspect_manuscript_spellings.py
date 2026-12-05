"""Check layout equivalence and original-source retention for common editor representations of the corpus."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from inspect_workbench import ROOT
from browser_env import browser_session, clean_consumer, render, write_json
from corpus import EXTERNAL
from review_print_geometry import digest


def variants(source):
    lines = source.splitlines()
    alternate = re.sub(
        r"^(flowchart|graph)(\s+)(TB|TD|LR|RL|BT)\b",
        lambda m: (
            ("graph" if m[1] == "flowchart" else "flowchart")
            + m[2]
            + ({"TB": "TD", "TD": "TB"}.get(m[3], m[3]))
        ),
        source,
        count=1,
    )
    # Add comments outside statements so quotes, author styles and explicit labels are preserved.
    return {
        "original": source,
        "windows": source.replace("\n", "\r\n"),
        "bom-windows": "\ufeff" + source.replace("\n", "\r\n"),
        "classic-cr": source.replace("\n", "\r"),
        "comments": "%% 校正用の原稿\n" + source.rstrip("\n") + "\n%% 確認済み\n",
        "indent": "\n".join(
            re.sub(r"^(  )+", lambda m: "\t" * (len(m[0]) // 2), line) for line in lines
        )
        + "\n",
        **({"graph-alias": alternate} if alternate != source else {}),
    }


def signature(result):
    core = {
        "ok": result["ok"],
        "diagnostics": [v["code"] for v in result["diagnostics"]],
    }
    if result["ok"]:
        core.update({key: result[key] for key in ("layout", "placement", "viewBox")})
    else:
        assert "svg" not in result
    return sha256(
        json.dumps(core, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def run(browser, out):
    fixtures = ROOT / "fixtures/coverage"
    inputs = json.loads((fixtures / "manifest.json").read_text())["cases"]
    rows = []
    with (
        browser_session(engine=browser, strict=True) as (ctx, env, net),
        clean_consumer(ctx) as page,
    ):
        for doc in inputs:
            source = (fixtures / (doc["id"] + ".mmd")).read_text()
            reference = None
            for variant, text in variants(source).items():
                result = render(page, text, "print", EXTERNAL, "A5", mode="proof")
                assert result["source"] == text, (doc["id"], variant)
                current = signature(result)
                if reference is None:
                    reference = current
                assert current == reference, (
                    doc["id"],
                    variant,
                    [r["code"] for r in result["diagnostics"]],
                )
                rows.append(
                    {
                        "case": doc["id"],
                        "representation": variant,
                        "ok": result["ok"],
                        "layoutOrDiagnosticSHA256": current,
                    }
                )
        assert not net
        write_json(
            out,
            {
                "browser": env[browser],
                "coreSHA256": digest(ROOT / "dist/zugumi.js"),
                "manifestSHA256": digest(fixtures / "manifest.json"),
                "records": rows,
                "externalRequests": net,
            },
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", required=True, choices=("chromium", "webkit"))
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    run(a.browser, a.output)
