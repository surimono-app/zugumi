"""Deterministic Mermaid manuscripts for the public print-engine routing sweep."""

import random
from dataclasses import dataclass

SEED = 6120367
DIRECTIONS = ("TB", "BT", "LR", "RL")
THEMES = ("sumikei", "shoseki", "chohyo", "aizuri", "wakaba", "benigara", "senmei")
SHAPES = (("[", "]"), ("(", ")"), ("([", "])"), ("((", "))"), ("{", "}"))
# Each entry preserves a workflow and its connection order. Repeated pairs are
# distinct routes with different labels. Group membership is declared up front.
MOTIFS = (
    (
        "returns",
        "原稿を受領,査読する,著者が改訂,掲載を決める",
        [(0, 1), (1, 2), (2, 3), (2, 1), (3, 0)],
        (),
    ),
    (
        "self-and-return",
        "受付,手動照合,再検査,合格,保管",
        [(0, 1), (1, 1), (1, 2), (2, 1), (2, 3), (3, 4)],
        (),
    ),
    ("parallel", "受注,支払確認,発送", [(0, 1), (0, 1), (1, 2), (1, 2)], ()),
    (
        "fork-and-join",
        "試料受付,塩分測定,水温測定,結果を照合,記録を送付",
        [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4)],
        (),
    ),
    (
        "disconnected",
        "機材受付,点検,貸出,撮影,公開,予備品",
        [(0, 1), (1, 2), (3, 4)],
        (),
    ),
    (
        "two-to-two",
        "定期便,臨時便,駅前,市役所,終点,車庫",
        [(0, 2), (0, 3), (1, 2), (1, 3), (2, 4), (3, 5)],
        (),
    ),
    (
        "nested-exit",
        "海辺を取材,写真を選ぶ,原稿に組む,校正,配布,地図を公開",
        [(0, 1), (1, 2), (0, 2), (2, 3), (3, 4), (1, 5)],
        (
            ("F", "編集部", None, (2,)),
            ("D", "取材", "F", (0, 1)),
            ("P", "出版", None, (3, 4)),
        ),
    ),
    (
        "cross-frames",
        "材料を受領,加工,目視検査,寸法検査,出荷",
        [(0, 1), (1, 2), (1, 3), (2, 4), (3, 4), (2, 1)],
        (("F", "製造", None, (0, 1)), ("P", "検査", None, (2, 3, 4))),
    ),
    (
        "bypass",
        "申込,要件確認,見積り,契約,受付を閉じる",
        [(0, 1), (1, 2), (2, 3), (0, 3), (1, 4), (3, 4)],
        (),
    ),
    (
        "local-direction",
        "録音,整音,納品,写真選定,色調整,配信",
        [(0, 1), (1, 2), (3, 4), (4, 5)],
        (("A", "音声", None, (0, 1, 2)), ("B", "写真", None, (3, 4, 5))),
    ),
)


@dataclass
class Case:
    key: str
    motif: str
    direction: str
    source: str
    theme: str
    paper: str
    labels: dict
    parents: dict
    edges: list
    heavy: dict


def cases():
    for mix in range(12):
        for k in range(len(MOTIFS)):
            for d in range(len(DIRECTIONS)):
                yield make_case(mix, k, d)


def make_case(mix, k, d):
    motif, text, pairs, groups = MOTIFS[k]
    direction = DIRECTIONS[d]
    rng = random.Random(SEED + 1000 * mix + 10 * k + d)
    names = text.split(",")
    labels = {f"N{i}": s for i, s in enumerate(names)}
    symbols = [
        SHAPES[(i + mix + k) % 5] if mix % 3 else SHAPES[0] for i in range(len(names))
    ]
    parents = {f"N{i}": g for g, _, _, members in groups for i in members}
    parents.update({g: parent for g, _, parent, _ in groups if parent})

    def node(i):
        left, right = symbols[i]
        return f'N{i}{left}"{names[i]}"{right}'

    lines = [f"flowchart {direction}"]

    def group_lines(group, depth):
        g, label, _, members = group
        indent = "  " * depth
        lines.append(f'{indent}subgraph {g}["{label}"]')
        if mix % 3 == 1:
            lines.append(f"{indent}  direction {DIRECTIONS[(d + depth) % 4]}")
        lines.extend(f"{indent}  {node(i)}" for i in members)
        for child in groups:
            if child[2] == g:
                group_lines(child, depth + 1)
        lines.append(f"{indent}end")

    for group in groups:
        if group[2] is None:
            group_lines(group, 1)
    lines.extend(f"  {node(i)}" for i in range(len(names)) if f"N{i}" not in parents)
    edges = []
    for i, (a, b) in enumerate(pairs):
        op, start, end = rng.choice(
            (
                ("-->", "none", "arrow_point"),
                ("-.->", "none", "arrow_point"),
                ("==>", "none", "arrow_point"),
                ("<-->", "arrow_point", "arrow_point"),
                ("o--o", "arrow_circle", "arrow_circle"),
                ("x--x", "arrow_cross", "arrow_cross"),
                ("---", "none", "none"),
                ("---->", "none", "arrow_point"),
            )
        )
        caption = ""
        if motif == "parallel" or (mix % 4 and rng.random() < 0.27):
            caption = (
                "承認",
                "条件付き",
                "再確認",
                "記録",
                "通常",
                "臨時",
            )[i % 6]
        lab = f"|{caption}|" if caption else ""
        lines.append(f"  N{a} {op}{lab} N{b}")
        edges.append([f"N{a}", f"N{b}", start, end, caption])
    heavy = {}
    if mix % 3:
        # Both ordinary custom borders and a saturated 16px marker case.
        indices = rng.sample(range(len(names)), 1 + mix % min(3, len(names)))
        for i in indices:
            width = (2.5, 5, 8, 12, 16)[(mix + i) % 5]
            heavy[f"N{i}"] = width
            lines.append(f"  style N{i} stroke:#9b352c,stroke-width:{width}px")
    return Case(
        f"{motif}-{direction}-{mix:02d}",
        motif,
        direction,
        "\n".join(lines),
        THEMES[(mix + k + d) % len(THEMES)],
        ("A4", "A5")[(mix + k) % 2],
        labels,
        parents,
        edges,
        heavy,
    )


def write_sources(folder):
    import hashlib
    import json

    manifest = []
    for case in cases():
        path = folder / case.motif / (case.key + ".mmd")
        path.parent.mkdir(parents=True, exist_ok=True)
        source = case.source.encode("utf-8")
        path.write_bytes(source)
        manifest.append(
            {
                "case": case.key,
                "path": path.relative_to(folder).as_posix(),
                "direction": case.direction,
                "paper": case.paper,
                "theme": case.theme,
                "sha256": hashlib.sha256(source).hexdigest(),
            }
        )
    (folder / "manifest.json").write_text(
        json.dumps({"seed": SEED, "documents": manifest}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return len(manifest)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="10種の業務フロー別に原稿を保存する場所"
    )
    args = parser.parse_args()
    print(f"{write_sources(args.output)} 件の Mermaid 文書を保存しました。")
