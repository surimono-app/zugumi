"""Exercise every shipped manuscript on both page sizes and all admitted engines."""

import argparse
import collections
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from browser_env import (
    bundle_hashes,
    ROOT,
    FIELD,
    browser_session,
    clean_consumer,
    render,
    write_json,
)

# Manual oracle, independent of every renderer. Counts include parallel links.
# Text labels may break into tspans, but their character sequence must persist.
CASES = {
    "field-notes": (
        14,
        14,
        2,
        ["観察記録を募る", "特集の構成を決める", "比較できる過去記事がある場合"],
    ),
    "newline": (3, 2, 0, ["A", "B", "C"]),
    "semicolon": (3, 2, 0, ["A", "B", "C"]),
    "decision": (4, 3, 0, ["資料はそろった？", "再提出をお願いする"]),
    "horizontal": (3, 2, 0, ["受付", "点検", "完了", "保存"]),
    "punctuation": (
        3,
        2,
        0,
        [
            "「観察日誌」の補記は必要？",
            "前日までに作成した記録（図版を含む）と照合した場合",
            "整理票を作る午後に再点検",
        ],
    ),
    "explicit-style": (2, 1, 0, ["受理", "点検"]),
    "cycle": (3, 3, 0, ["差し戻す", "出稿"]),
    "proof-loop": (
        4,
        5,
        1,
        ["原稿を整える", "差し戻す", "最終確認", "再読", "校了", "出稿"],
    ),
    "long-chain": (26, 25, 0, ["春号の企画", "現地で採録", "台帳を閉じる"]),
}
THEMES = [
    "sumikei",
    "shoseki",
    "chohyo",
    "shiokaze",
    "aizuri",
    "wakaba",
    "benigara",
    "senmei",
]
EXTERNAL = json.loads((ROOT / "fixtures/themes/shiokaze.json").read_text())


def verify_svg(r, expected):
    doc = ET.fromstring(r["svg"])
    roles = collections.Counter(e.get("data-zg-role") for e in doc.iter())
    edges = sum(1 for e in doc.iter() if e.get("data-zg-rule") == "edge")
    observed = (roles["node"], edges, roles["group"])
    if observed != expected[:3]:
        raise AssertionError(f"nodes/edges/groups {observed} != {expected[:3]}")
    text = "".join("".join(doc.itertext()).split())
    for label in expected[3]:
        if label not in text:
            raise AssertionError(f"missing label {label!r}")
    targets = {e.get("id") for e in doc.iter() if e.get("id")}
    for e in doc.iter():
        for name, v in e.attrib.items():
            if (
                name in ("marker-start", "marker-end")
                and v.startswith("url(#")
                and v[5:-1] not in targets
            ):
                raise AssertionError(f"unresolved marker {v}")


def run(browser, strict, all_themes=True):
    initial_bundle = bundle_hashes()
    records = []
    with (
        browser_session(strict=strict, engine=browser) as (ctx, meta, network),
        clean_consumer(ctx) as page,
    ):
        for name, expected in CASES.items():
            source = (
                FIELD
                if name == "field-notes"
                else (ROOT / f"fixtures/corpus/{name}.mmd").read_text()
            )
            for engine in ["print", "mermaid", "beautiful"]:
                for theme in THEMES if all_themes else ["sumikei"]:
                    for size in ["A4", "A5"]:
                        entry = {
                            "source": name,
                            "engine": engine,
                            "theme": theme,
                            "size": size,
                        }
                        r = render(
                            page,
                            source,
                            engine,
                            EXTERNAL if theme == "shiokaze" else theme,
                            size,
                            mode="view",
                            allowOverflow=True,
                        )
                        entry["rendered"] = r["ok"]
                        codes = [d["code"] for d in r["diagnostics"]]
                        entry["diagnostics"] = codes
                        try:
                            if r["source"] != source:
                                raise AssertionError("changed source in result")
                            if engine == "beautiful" and name == "semicolon":
                                if r["ok"] or "beautiful-incompatible" not in codes:
                                    raise AssertionError("lost-statement case accepted")
                            else:
                                if not r["ok"]:
                                    raise AssertionError(str(r["diagnostics"]))
                                if r["engine"] != engine:
                                    raise AssertionError("unrequested substitution")
                                verify_svg(r, expected)
                                entry["fits"] = r["fits"]
                                # A thicker rule and a tight body exposed a case where
                                # viewing showed the SVG but proof mode rejected it.
                                if (name, engine, theme, size) == ("field-notes", "print", "senmei", "A5"):
                                    proof = render(page, source, engine, theme, size, mode="proof")
                                    if not proof["ok"] or not proof["fits"]:
                                        raise AssertionError(proof["diagnostics"])
                                    verify_svg(proof, expected)
                                    entry["proofFits"] = proof["fits"]
                                if (
                                    engine == "print"
                                    and name != "long-chain"
                                    and not r["fits"]
                                ):
                                    raise AssertionError("unexpected paper overflow")
                            entry["pass"] = True
                        except AssertionError as err:
                            entry.update({"pass": False, "error": str(err)})
                            print(
                                "FAIL",
                                name,
                                engine,
                                theme,
                                size,
                                str(err)[:190],
                                flush=True,
                            )
                        records.append(entry)
            print(name, flush=True)
        if network:
            raise RuntimeError(f"External requests {network}")
    if initial_bundle != bundle_hashes():
        raise RuntimeError("Renderer assets changed during the corpus test")
    return {
        "bundleSHA256": initial_bundle,
        "environment": meta,
        "networkRequests": network,
        "checks": len(records),
        "passed": sum(row["pass"] for row in records),
        "matrix": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=["webkit", "chromium"], default="chromium")
    parser.add_argument("--strict-environment", action="store_true")
    parser.add_argument("--only-ink", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = run(args.browser, args.strict_environment, not args.only_ink)
    write_json(args.report or ROOT / f"evidence/rc3/corpus-{args.browser}.json", result)
    print(f"{result['passed']}/{result['checks']}")
    raise SystemExit(0 if result["passed"] == result["checks"] else 1)
