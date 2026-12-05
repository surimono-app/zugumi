"""Differentially inspect longer manuscripts with mixed fork, return, cross-frame and shortcut traffic."""

import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from browser_env import ROOT, browser_session, clean_consumer, write_json
from generate_route_manuscripts import Case
from check_folded_papers import specimens
from collect_paper_examples import selections
from review_print_geometry import digest

LABELS = (
    "申込内容を確認",
    "資料を整理",
    "見積りを作成",
    "原稿を点検",
    "写真を選ぶ",
    "条件を照合",
    "編集部に送付",
    "校了を記録",
    "配布部数を確認",
    "台帳に登録",
)
THEMES = ("sumikei", "benigara", "aizuri", "wakaba")


def documents():
    for pattern in (
        "shortcuts",
        "review-loops",
        "split-sections",
        "parallel-review",
        "framed-sections",
    ):
        for d, direction in enumerate(("TB", "BT", "LR", "RL")):
            for k in range(3):
                n = 12 + 8 * k
                nodes = {
                    f"n{i}": f"{i + 1:02d} {LABELS[i % len(LABELS)]}" for i in range(n)
                }
                edges = []

                def add(a, b, stroke="-->", label=""):
                    edges.append((a, b, stroke, label))

                fork_positions = (
                    {3, n - 6}
                    if pattern in ("split-sections", "framed-sections")
                    else set()
                )
                for i in range(n - 1):
                    if i in fork_positions:
                        add(i, i + 1, "-->", "通常")
                        add(i, i + 2, "-.->", "再確認")
                    elif i - 1 in fork_positions:
                        add(i, i + 2)
                    else:
                        add(i, i + 1)
                if pattern == "shortcuts":
                    for i in range(0, n - 5, 5):
                        add(i, i + 5, "==>", "承認" if i % 2 == 0 else "")
                elif pattern == "review-loops":
                    for i in range(3, n - 1, 6):
                        add(i, i - 2, "-.->", "差し戻す")
                        add(i, i, "-->", "保留" if i % 2 else "")
                elif pattern == "parallel-review":
                    for i in range(1, n - 2, 5):
                        add(i, i + 1, "o--o", "照合")
                        add(i, i + 2, "x--x", "確認")
                elif pattern == "framed-sections":
                    add(1, n - 2, "-.->", "別便で送付")
                parents = {}
                lines = ["flowchart " + direction]

                def node(i, depth=1):
                    label = nodes[f"n{i}"]
                    shape = ("(", ")") if i % 6 == 0 else ("[", "]")
                    if i in fork_positions:
                        shape = ("{", "}")
                    l, r = shape
                    lines.append("  " * depth + f'n{i}{l}"{label}"{r}')

                if pattern == "framed-sections":
                    for g, (a, b) in enumerate([(0, n // 2), (n // 2, n)]):
                        gid = "G" + str(g)
                        lines.append(
                            f'  subgraph {gid}["'
                            + ("受付" if g == 0 else "編集部")
                            + '"]'
                        )
                        for i in range(a, b):
                            node(i, 2)
                            parents[f"n{i}"] = gid
                        lines.append("  end")
                else:
                    for i in range(n):
                        node(i)
                expected = []
                for a, b, stroke, label in edges:
                    marker = ("none", "arrow_point")
                    if stroke == "x--x":
                        marker = ("arrow_cross", "arrow_cross")
                    if stroke == "o--o":
                        marker = ("arrow_circle", "arrow_circle")
                    expected.append([f"n{a}", f"n{b}", *marker, label])
                    lines.append(
                        f"  n{a} {stroke}" + (f"|{label}|" if label else "") + f" n{b}"
                    )
                heavy = {}
                if k == 2:
                    for i in (1, n - 3):
                        lines.append(f"  style n{i} stroke:#753b2c,stroke-width:6px")
                        heavy[f"n{i}"] = 6
                yield Case(
                    f"{pattern}-{direction}-{n}",
                    pattern,
                    direction,
                    "\n".join(lines),
                    THEMES[(d + k) % 4],
                    "A5",
                    nodes,
                    parents,
                    expected,
                    heavy,
                )


def paper_sources():
    inputs = {f"long/{c.key}.mmd": c.source for c in documents()}
    inputs.update({f"fold/{key}.mmd": data[1] for key, data in specimens().items()})
    inputs.update(
        {f"examples/{key}.mmd": data[0] for key, data in selections().items()}
    )
    return inputs


def pack_docs(target):
    inputs = paper_sources()
    with ZipFile(target, "w") as archive:
        for path, source in sorted(inputs.items()):
            info = ZipInfo(path, (1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            archive.writestr(info, source, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        assert set(archive.namelist()) == set(inputs)
        assert all(
            archive.read(path).decode() == source for path, source in inputs.items()
        )
    return len(inputs)


def check(args):
    probe = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    totals = {name: Counter() for name in ("rc6", "rc7", "folded")}
    rows = []
    new_errors = []
    with (
        browser_session(engine=args.browser, strict=True) as (ctx, env, net),
        clean_consumer(ctx, dist=args.baseline_dist) as old,
        clean_consumer(ctx, dist=args.dist) as current,
    ):
        assert old.evaluate("Zugumi.version") == "0.1.0-rc.6"
        for c in documents():
            for paper in ("A4", "A5"):
                spec = {**asdict(c), "paper": paper}
                observed = {}
                for key, host in (("rc6", old), ("rc7", current), ("folded", current)):
                    result = host.evaluate(
                        probe,
                        spec
                        | (
                            {"paperFold": "branches", "paperFoldWhen": "elongated"}
                            if key == "folded"
                            else {}
                        ),
                    )
                    result.pop("elapsedMs", None)
                    issues = result.pop("issues", [])
                    observed[key] = {**result, "issues": issues}
                    t = totals[key]
                    t["rendered"] += bool(result["ok"])
                    t["fit"] += bool(result.get("fits"))
                    t["sourceDiagnostics"] += not result["ok"]
                    t["inkFindings"] += len(issues)
                    t["folded"] += bool(result.get("fold"))
                    if result["ok"]:
                        t["bends"] += result["bends"]
                        t["crossings"] += result["crossings"]
                original = observed["rc6"]
                for key in ("rc7", "folded"):
                    after = observed[key]
                    before_issues = {(i["kind"], i["id"]) for i in original["issues"]}
                    bad = [
                        i
                        for i in after["issues"]
                        if (i["kind"], i["id"]) not in before_issues
                    ]
                    if (
                        original["ok"]
                        and not after["ok"]
                        or original.get("fits")
                        and not after.get("fits")
                        or bad
                    ):
                        new_errors.append(
                            {
                                "case": c.key,
                                "paper": paper,
                                "option": key,
                                "newDiagnostics": after["diagnostics"],
                                "issues": bad,
                            }
                        )
                rows.append(
                    {
                        "case": c.key,
                        "paper": paper,
                        "nodes": len(c.labels),
                        "edges": len(c.edges),
                        "sourceSHA256": sha256(c.source.encode()).hexdigest(),
                        "results": observed,
                    }
                )
        assert not net
    report = {
        "coreSHA256": digest(args.dist / "zugumi.js"),
        "baselineSHA256": digest(args.baseline_dist / "zugumi.js"),
        "environment": env,
        "documents": len(list(documents())),
        "totals": totals,
        "newFindings": new_errors,
        "externalRequests": net,
        "rows": rows,
    }
    write_json(args.output, report)
    print(dict(totals), "new findings", len(new_errors))
    if new_errors:
        print(json.dumps(new_errors[:8], ensure_ascii=False, indent=2))
    return 1 if new_errors else 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    p.add_argument("--dist", type=Path, default=ROOT / "dist")
    p.add_argument("--baseline-dist", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--manuscripts", type=Path)
    a = p.parse_args()
    if a.manuscripts:
        pack_docs(a.manuscripts)
    raise SystemExit(check(a))
