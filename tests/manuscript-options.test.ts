import { describe, expect, test } from "bun:test";
import type { DiagramRequest } from "../src/contract";
import { readManuscriptOptions, renderDiagram } from "../src/index";
import {
  applyDefaultFold,
  applyManuscriptOptions,
  parseManuscriptOptions,
} from "../src/manuscript-options";
import { mmToPt, paperPreset } from "../src/paper";
import { builtinThemes } from "../src/theme";

test("前置きと宣言直後のコメントを読み、行番号と原文の改行を維持する", () => {
  const source =
    "\uFEFF%% ordinary\r\n%% zugumi: theme=benigara\r\nflowchart RL\r\n  %% zugumi: fold=branches lanes=4 style=return\r\n%% zugumi: when=overflow paddingPt=7 rulePt=0.8 nodeFill=#AbC edgeFinish=round\r\nA --> B";
  const parsed = readManuscriptOptions(source);
  expect(parsed.ok).toBe(true);
  if (!parsed.ok) return;
  expect(parsed.value.source).toBe(
    "\uFEFF%% ordinary\r\n\r\nflowchart RL\r\n\r\n\r\nA --> B",
  );
  expect(parsed.value.options).toEqual({
    theme: "benigara",
    paperFold: "branches",
    paperFoldLanes: 4,
    paperFoldStyle: "return",
    paperFoldWhen: "overflow",
    appearance: {
      paddingPt: 7,
      rulePt: 0.8,
      nodeFill: "#AbC",
      edgeFinish: "round",
    },
  });
});

test("ラベル内の改行、後続コメント、Mermaidの設定ディレクティブを編集しない", () => {
  for (const source of [
    'flowchart TB\nA["例\n%% zugumi: fold=off\n次"] --> B',
    'flowchart TB; A["例\n%% zugumi: fold=off\n次"] --> B',
    "sequenceDiagram\nactor A\n%% zugumi: fold=off",
    '%%{init: {"theme": "base"}}%%\nflowchart LR\nA-->B',
  ])
    expect(readManuscriptOptions(source)).toEqual({
      ok: true,
      value: { source, options: {} },
    });
});

test("許可された値だけが読み込まれ、不正な指定の行とキーが診断される", async () => {
  for (const opt of [
    "lanes=1",
    "lanes=3.5",
    "lanes=9007199254740992",
    "theme=__proto__",
    "theme=shiokaze",
    "rulePt=0",
    "paddingPt=-1",
    "nodeFill=url(x)",
    "edgeFinish=test",
    "style=a b",
    "mode=view",
    "paper.widthPt=100",
    "paper=A4",
    "font=https://invalid",
    "embed=true",
    "__proto__=x",
    "fold=off fold=auto",
    "fold=off lanes=3",
    "",
  ]) {
    const source = `flowchart TD\n%% zugumi: ${opt}\nA-->B`;
    const r = await renderDiagram({ source });
    expect(r.ok).toBe(false);
    expect(r.source).toBe(source);
    expect(r.diagnostics[0]?.code).toBe("manuscript-option.invalid");
    expect(r.diagnostics[0]?.location).toBe("source.line[2]");
  }
});

test("APIは同じ設定だけを上書きし、本文寸法と権限は呼出し側が決める", () => {
  const source =
    "flowchart LR\n%% zugumi: lanes=4 style=return theme=benigara paddingPt=7 rulePt=0.8\nA-->B";
  const parsed = readManuscriptOptions(source);
  if (!parsed.ok) throw Error("parse");
  const paper = { widthPt: 180, heightPt: 200, plannedScale: 1 };
  const req = {
    source,
    paper,
    theme: builtinThemes.wakaba,
    paperFoldStyle: "snake" as const,
    appearance: { rulePt: 1.2 },
  };
  const merged = applyManuscriptOptions(req, parsed.value);
  expect(merged.theme).toBe(builtinThemes.wakaba);
  expect(merged.paper).toBe(paper);
  expect(merged.paperFold).toBe("branches");
  expect(merged.paperFoldStyle).toBe("snake");
  expect(merged.paperFoldLanes).toBe(4);
  expect(merged.appearance).toEqual({ rulePt: 1.2, paddingPt: 7 });
  expect(req.appearance).toEqual({ rulePt: 1.2 });
  expect(applyManuscriptOptions({ source }, parsed.value).theme).toBe(
    builtinThemes.benigara,
  );
});

test("紙面に合わせる指定と文字下限を個別に上書きでき、7〜12ptの範囲外を拒否", () => {
  const parsed = readManuscriptOptions(
    "flowchart LR\n%% zugumi: fit=auto minFontPt=8.25\nA-->B",
  );
  expect(parsed.ok).toBe(true);
  if (!parsed.ok) return;
  expect(parsed.value.options).toEqual({
    paperFit: "auto",
    minFontSizePt: 8.25,
  });
  expect(
    applyManuscriptOptions({ source: "", paperFit: "fixed" }, parsed.value),
  ).toMatchObject({ paperFit: "fixed", minFontSizePt: 8.25 });
  for (const value of [
    "fit=fit",
    "minFontPt=6.999",
    "minFontPt=12.01",
    "minFontPt=7e0",
    "minFontPt=NaN",
  ]) {
    expect(
      readManuscriptOptions(`%% zugumi: ${value}\nflowchart LR\nA-->B`).ok,
    ).toBe(false);
  }
});

test("Mermaid標準のfrontmatterと複数行initをそのまま保ち、宣言直後の原稿指定を読む", () => {
  const frontmatter =
    "---\r\ntitle: 印刷規則\r\nconfig:\r\n  theme: neutral\r\n---\r\n";
  const directive = '%%{init: {\n  "flowchart": {"curve": "linear"}\n}}%%\n';
  const source = `${frontmatter}${directive}flowchart LR\n%% zugumi: style=return\nA-->B`;
  const result = readManuscriptOptions(source);
  expect(result.ok).toBe(true);
  if (result.ok) {
    expect(result.value.options).toEqual({
      paperFold: "auto",
      paperFoldStyle: "return",
    });
    expect(result.value.source).toBe(
      source.replace("%% zugumi: style=return", ""),
    );
  }
  const invalid = "---\n%% zugumi: lanes=42\nflowchart LR\nA-->B";
  expect(readManuscriptOptions(invalid)).toEqual({
    ok: true,
    value: { source: invalid, options: {} },
  });
});

test("A4とA5の本文実寸および上下限ちょうどの条件を判定する", () => {
  const source =
    "flowchart LR\n%% zugumi: fold=linear style=return fit=fixed\n%% zugumi: [width<=118mm] lanes=4 fit=auto\n%% zugumi: [height<=80mm] fold=off\nA-->B";
  const a4 = readManuscriptOptions(source, paperPreset("A4")),
    a5 = readManuscriptOptions(source, paperPreset("A5"));
  if (!a4.ok || !a5.ok) throw Error("Expected valid rules");
  expect(a4.value.options).toEqual({
    paperFold: "linear",
    paperFoldStyle: "return",
    paperFit: "fixed",
  });
  expect(a5.value.options).toEqual({
    paperFold: "branches",
    paperFoldStyle: "return",
    paperFoldLanes: 4,
    paperFit: "auto",
  });
  const strip = readManuscriptOptions(source, {
    ...paperPreset("A5"),
    heightPt: mmToPt(80),
  });
  if (!strip.ok) throw Error("Expected valid rule");
  expect(strip.value.options).toEqual({ paperFold: "off", paperFit: "auto" });
  expect(a5.value.source).toBe("flowchart LR\n\n\n\nA-->B");
});
test("印刷されない紙面条件でも入力誤りの行を特定し、墨色・紙面寸法を条件で書き換えない", () => {
  for (const row of [
    "[width<118mm] lanes=4",
    "[width<=0mm] lanes=4",
    "[width<=118mm]",
    "[height<=76mm] theme=benigara",
    "[width<=100mm] lanes=1",
    "[width<=100mm] fold=off lanes=3",
  ]) {
    expect(
      readManuscriptOptions(
        "flowchart LR\n%% zugumi: " + row + "\nA-->B",
        paperPreset("A4"),
      ),
    ).toMatchObject({
      ok: false,
      diagnostics: [{ location: "source.line[2]" }],
    });
  }
});

describe("アプリの初期設定の折り返し", () => {
  const a4 = { widthPt: mmToPt(180), heightPt: mmToPt(267) };
  const a5 = { widthPt: mmToPt(118), heightPt: mmToPt(180) };
  const fold = (hints: string, request = {}, paper = a4) => {
    const source = `flowchart LR\n${hints}\nA --> B`;
    const read = parseManuscriptOptions(source, true, paper);
    if (!read.ok) throw new Error(JSON.stringify(read.diagnostics));
    const { paperFold, paperFoldLanes } = applyDefaultFold(
      applyManuscriptOptions(
        {
          source,
          mermaid: {} as DiagramRequest["mermaid"],
          defaultPaperFold: "auto",
          ...request,
        },
        read.value,
      ),
    );
    return [paperFold, paperFoldLanes];
  };
  test("指定のない原稿だけに使う", () => {
    expect(fold("")).toEqual(["auto", undefined]);
    expect(fold("%% zugumi: theme=aizuri")).toEqual(["auto", undefined]);
    expect(fold("", { defaultPaperFold: undefined })).toEqual([
      undefined,
      undefined,
    ]);
  });
  test("原稿の折り返しの指定と、固定配置を優先する", () => {
    expect(fold("%% zugumi: fold=off")).toEqual(["off", undefined]);
    expect(fold("%% zugumi: lanes=2")).toEqual(["branches", 2]);
    expect(fold("%% zugumi: fold=linear lanes=3")).toEqual(["linear", 3]);
    expect(fold("%% zugumi: fit=fixed")).toEqual([undefined, undefined]);
  });
  test("用紙の条件に当たるときだけ、条件つきの指定を優先する", () => {
    const off = "%% zugumi: [width<=125mm] fold=off",
      lanes = "%% zugumi: [width<=125mm] lanes=2";
    expect(fold(off)).toEqual(["auto", undefined]);
    expect(fold(off, {}, a5)).toEqual(["off", undefined]);
    expect(fold(lanes)).toEqual(["auto", undefined]);
    expect(fold(lanes, {}, a5)).toEqual(["branches", 2]);
  });
  test("描画の条件として渡した折り返しは、従来どおり最優先にする", () => {
    expect(fold("%% zugumi: lanes=2", { paperFold: "off" })[0]).toBe("off");
    expect(fold("", { paperFold: "linear" })[0]).toBe("linear");
  });
});
