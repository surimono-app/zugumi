import { writeFile } from "node:fs/promises";
import { releaseOverrides } from "./release-overrides";

const root = new URL("../", import.meta.url);
const list = [
  ["field-notes", "自然観察通信の編集工程", "fixtures/field-notes.mmd"],
  ["decision", "分岐と差し戻し", "fixtures/corpus/decision.mmd"],
  ["horizontal", "右から左へ", "fixtures/corpus/horizontal.mmd"],
  ["punctuation", "和文の約物と長い条件", "fixtures/corpus/punctuation.mmd"],
  ["explicit-style", "原文の色指定", "fixtures/corpus/explicit-style.mmd"],
  ["semicolon", "セミコロンの2辺", "fixtures/corpus/semicolon.mmd"],
  ["newline", "改行で分けた2辺", "fixtures/corpus/newline.mmd"],
  ["cycle", "循環を含む工程", "fixtures/corpus/cycle.mmd"],
  ["proof-loop", "再読と差し戻し", "fixtures/corpus/proof-loop.mmd"],
  [
    "framed-junction",
    "取材から編集部へ",
    "fixtures/folding/framed-junction.mmd",
  ],
  ["bypass-routing", "申込から契約まで", "fixtures/folding/bypass-routing.mmd"],
  [
    "fold-reverse",
    "右から始まる制作工程",
    "fixtures/folding/edition-reverse.mmd",
  ],
  [
    "fold-horizontal",
    "横に長い春号の制作",
    "fixtures/folding/edition-long-lr.mmd",
  ],
  [
    "fold-branch",
    "海辺と林で分かれる編集工程",
    "fixtures/folding/edition-branch-tb.mmd",
  ],
  ["long-chain", "1ページを超える長図", "fixtures/corpus/long-chain.mmd"],
];
const { cases: complex } = (await Bun.file(
  new URL("fixtures/complex/manifest.json", root),
).json()) as { cases: { id: string; title: string }[] };
for (const item of complex)
  list.push([item.id, item.title, `fixtures/complex/${item.id}.mmd`]);
for (const [axis, name] of [
  ["tb", "上から下"],
  ["lr", "左から右"],
  ["rl", "右から左"],
  ["bt", "下から上"],
]) {
  list.push([
    `proof-${axis}`,
    `校正刷りを回す（${name}）`,
    `fixtures/reading/proof-${axis}.mmd`,
  ]);
}
list.push(
  ["six-steps", "六工程の横組", "fixtures/reading/six-steps.mmd"],
  [
    "revision-loop",
    "差し戻しのある長い編集工程",
    "fixtures/reading/revision-loop.mmd",
  ],
);
list.push([
  "two-kanji",
  "二字の判定と七つの分岐",
  "fixtures/typesetting/two-kanji.mmd",
]);
list.push([
  "independent-desks",
  "音声と写真の独立した受付",
  "fixtures/reading/independent-desks.mmd",
]);
list.push([
  "by-paper-budget",
  "本文寸法で読み順を切り替える",
  "fixtures/page-fit/by-paper-budget.mmd",
]);
for (const [id, title] of [
  ["nested-delivery", "入れ子の部署で配布を進める"],
  ["webhook-release", "受付からWebhook通知まで"],
  ["vertical-handoff", "担当をまたぐ縦の引き継ぎ"],
])
  list.push([id, title, `fixtures/compound-runs/${id}.mmd`]);
const review = (await Bun.file(
  new URL("fixtures/proofreading/manifest.json", root),
).json()) as { cases: { id: string; title: string }[] };
for (const item of review.cases)
  list.push([item.id, item.title, `fixtures/proofreading/${item.id}.mmd`]);
list.push(
  [
    "fold-nested-RL",
    "入れ子の枠・右から左",
    "fixtures/page-fit/fold-nested-RL.mmd",
  ],
  [
    "long-framed-sections-RL-28",
    "グループ間の長い接続・右から左・28工程",
    "fixtures/page-fit/long-framed-sections-RL-28.mmd",
  ],
  [
    "long-parallel-review-LR-20",
    "並行する確認線・左から右・20工程",
    "fixtures/page-fit/long-parallel-review-LR-20.mmd",
  ],
  [
    "long-review-loops-TB-20",
    "差し戻しと保留・上から下・20工程",
    "fixtures/page-fit/long-review-loops-TB-20.mmd",
  ],
);
const diagramNames = {
  flowchart: "フローチャート",
  sequenceDiagram: "シーケンス図",
  classDiagram: "クラス図",
  "stateDiagram-v2": "状態図",
  erDiagram: "ER図",
  "architecture-beta": "配置構成図",
  C4Context: "C4コンテキスト図",
  C4Container: "C4コンテナ図",
  C4Component: "C4コンポーネント図",
  C4Dynamic: "C4動的モデル",
  C4Deployment: "C4デプロイメント図",
  gitGraph: "Gitグラフ",
  gantt: "ガントチャート",
  timeline: "タイムライン",
  pie: "円グラフ",
  journey: "ユーザージャーニー",
  mindmap: "マインドマップ",
  requirementDiagram: "要求図",
  quadrantChart: "四象限図",
  "block-beta": "ブロック図",
  "xychart-beta": "XYチャート",
  "sankey-beta": "サンキー図",
  "packet-beta": "パケット図",
  kanban: "カンバン",
  "radar-beta": "レーダーチャート",
  "treemap-beta": "ツリーマップ",
};
const manuscripts = await Promise.all(
  list.map(async ([id, name, path]) => ({
    id,
    name,
    source: await Bun.file(new URL(path, root)).text(),
  })),
);
const development = [];
for (const folder of [
  "system-design",
  "development-formats",
  "architecture-levels",
  "quality-cases",
  "paper-cases",
  "readability-cases",
  "chart-cases",
  "routing-readability-cases",
  "japanese-wrap-cases",
  "self-loop-cases",
  "native-refinement-cases",
  "state-refinement-cases",
  "er-refinement-cases",
  "sequence-refinement-cases",
  "c4-refinement-cases",
  "state-typography-cases",
  "sequence-typography-cases",
  "state-identifier-fit-cases",
  "sequence-caption-cases",
  "state-marker-clearance-cases",
  "er-paper-fit-cases",
  "sequence-clearance-cases",
  "er-visibility-cases",
  "er-spacing-cases",
  "sequence-identifier-cases",
  "sequence-lane-cases",
  "sequence-height-cases",
  "sequence-recovery-cases",
  "sequence-message-cases",
  "sequence-self-cases",
]) {
  const manifestFile = Bun.file(
    new URL(`fixtures/${folder}/manifest.json`, root),
  );
  if (folder === "chart-cases" && !(await manifestFile.exists())) continue;
  const manifest = (await manifestFile.json()) as {
    cases: {
      id: string;
      title: string;
      type: string;
      purpose?: string;
      caption?: string;
    }[];
  };
  for (const item of manifest.cases)
    development.push({
      id: `dev-${item.id}`,
      name: item.title,
      diagramType: item.type,
      purpose: item.purpose ?? item.caption,
      source: await Bun.file(
        new URL(`fixtures/${folder}/${item.id}.mmd`, root),
      ).text(),
    });
}
const { version } = await Bun.file(new URL("package.json", root)).json();
const release = /^\d+\.\d+\.\d+-rc\.(\d+)$/.exec(version);
if (release) {
  const metadata = Bun.file(
    new URL(`fixtures/release-overrides/rc${release[1]}.json`, root),
  );
  if (await metadata.exists()) {
    const changes = releaseOverrides(
      version,
      development.map((item) => item.id.slice(4)),
      await metadata.json(),
    );
    for (const item of development) {
      const caption = changes.get(item.id.slice(4))?.caption;
      if (caption !== undefined) item.purpose = caption;
    }
  }
}
const { cases } = (await Bun.file(
  new URL("fixtures/coverage/manifest.json", root),
).json()) as { cases: { id: string; title: string }[] };
const coverage = await Promise.all(
  cases.map(async ({ id, title }) => ({
    id: `case-${id}`,
    name: title,
    source: await Bun.file(new URL(`fixtures/coverage/${id}.mmd`, root)).text(),
  })),
);
const external = await Bun.file(
  new URL("fixtures/themes/shiokaze.json", root),
).json();
await writeFile(
  new URL("comparison/catalog.js", root),
  `globalThis.ZugumiCatalog = ${JSON.stringify({ manuscripts: [...manuscripts, ...development], coverage, external, diagramNames }, null, 2)};\n`,
);
