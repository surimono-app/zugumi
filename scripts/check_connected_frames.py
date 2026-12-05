"""Compare the two RC8 A5 overflows, their source edges and their actual printed ink."""

from argparse import ArgumentParser
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from browser_env import ROOT, browser_session, clean_consumer, render, write_json
from collect_paper_examples import stats, unchanged_meaning
from generate_route_manuscripts import cases
from make_reading_atlas import EmbeddedFaces


def marker_crossings(layout):
    # A full straight shaft must not print across another edge's endpoint.
    # Use final routed coordinates and marker insets, independently of packing.
    hits = []
    size = layout["markerSize"]
    for e in layout["edges"]:
        for key, (tip, inner) in (
            ("start", e["points"][:2]),
            ("end", tuple(reversed(e["points"][-2:]))),
        ):
            if e["arrow" + key.title()] == "none":
                continue
            dx, dy = inner["x"] - tip["x"], inner["y"] - tip["y"]
            axis = "x" if abs(dx) >= abs(dy) else "y"
            cross = "y" if axis == "x" else "x"
            sign = 1 if inner[axis] > tip[axis] else -1
            start = tip[axis] + sign * (e.get(key + "MarkerInset") or 0)
            lo, hi = sorted([start, start + sign * size])
            sides = (
                (axis, lo, hi),
                (cross, tip[cross] - size / 2, tip[cross] + size / 2),
            )
            for other in layout["edges"]:
                if other is e:
                    continue
                for a, b in zip(other["points"], other["points"][1:]):
                    if all(
                        max(a[k], b[k]) > low + 0.01 and min(a[k], b[k]) < high - 0.01
                        for k, low, high in sides
                    ):
                        hits.append([e["id"], key, other["id"]])
    return hits


def inspect(args):
    documents = [
        c for c in cases() if c.key in {"nested-exit-LR-05", "nested-exit-RL-11"}
    ]
    checks = (ROOT / "scripts/inspect_route_manuscript.js").read_text()
    result = {}
    fonts = EmbeddedFaces() if args.svg_dir else None
    with (
        browser_session(engine=args.browser) as (context, environment, requests),
        clean_consumer(context, dist=args.previous, with_beautiful=False) as old,
        clean_consumer(context, dist=args.dist, with_beautiful=False) as new,
    ):
        for document in documents:
            observed = {}
            meaning = None
            for name, page in [("before", old), ("after", new)]:
                spec = {
                    **asdict(document),
                    "paperFold": "auto",
                    "paperFoldStyle": "auto",
                }
                inspection = page.evaluate(checks, spec)
                assert inspection["ok"] and not inspection["issues"], inspection
                r = render(
                    page,
                    document.source,
                    theme=document.theme,
                    paper=document.paper,
                    mode="view",
                    allowOverflow=True,
                    paperFold="auto",
                )
                layout = r["layout"]
                semantic = unchanged_meaning(r["svg"])
                if name == "before":
                    meaning = semantic
                else:
                    assert meaning == semantic
                observed[name] = {
                    **stats(r),
                    "checkedTerminals": inspection["checkedTerminals"],
                    "foreignShaftAcrossMarkers": marker_crossings(layout),
                    "maxNodeLines": max(
                        len(n["label"]["lines"]) for n in layout["nodes"]
                    ),
                    "nodePt": min(n["label"]["font"]["size"] for n in layout["nodes"])
                    * 0.75,
                    "groupDirections": {
                        g["id"]: g["direction"] for g in layout["groups"]
                    },
                    "sourceStyles": r["sourceStyles"],
                }
                if args.svg_dir and fonts:
                    args.svg_dir.mkdir(exist_ok=True, parents=True)
                    (args.svg_dir / f"{document.key}-{name}.svg").write_text(
                        fonts.include(r["svg"])
                    )
            before, after = observed["before"], observed["after"]
            assert not before["fits"] and after["fits"], observed
            assert after["scale"] == 1 and after["nodePt"] == before["nodePt"], observed
            assert after["maxNodeLines"] <= 3, observed
            assert after["groupDirections"] == before["groupDirections"], observed
            assert after["sourceStyles"] == before["sourceStyles"], observed
            assert after["crossings"] <= before["crossings"], observed
            assert not after["foreignShaftAcrossMarkers"], observed
            assert after["fold"]["frameRanks"] and after["fold"]["lanes"] == 2, observed
            proof = render(
                new,
                document.source,
                theme=document.theme,
                paper=document.paper,
                mode="proof",
                paperFold="auto",
            )
            assert (
                proof["ok"] and proof["fits"] and proof["placement"]["totalScale"] == 1
            )
            result[document.key] = observed
        assert not requests
    return {
        "browser": args.browser,
        "version": environment[args.browser],
        "bundleSHA256": sha256((args.dist / "zugumi.js").read_bytes()).hexdigest(),
        "previousSHA256": sha256(
            (args.previous / "zugumi.js").read_bytes()
        ).hexdigest(),
        "examples": result,
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--browser", choices=["chromium", "webkit"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--svg-dir", type=Path)
    args = parser.parse_args()
    result = inspect(args)
    write_json(args.output, result)
    for key, rows in result["examples"].items():
        print(
            key,
            [
                (r["widthMm"], r["heightMm"], r["crossings"], r["maxNodeLines"])
                for r in rows.values()
            ],
        )
