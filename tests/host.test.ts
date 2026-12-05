import { describe, expect, test } from "bun:test";
import metadata from "../package.json";
import { renderDiagram, surimonoPaper, version } from "../src/index";

describe("ホストからの呼び出し", () => {
  test("ホストの実測本文領域と 1.25 px/pt を独立に扱う", () => {
    expect(surimonoPaper(400, 625, 0.8)).toEqual({
      widthPt: 320,
      heightPt: 500,
      plannedScale: 0.8,
    });
    expect(() => surimonoPaper(0, 2, 1)).toThrow();
    expect(version).toBe(metadata.version);
  });
  test("無効なテーマ・紙面・方式をDOM描画の前に拒否する", async () => {
    for (const invalid of [
      { theme: { schemaVersion: 2, id: "bad", version: "1" } },
      { paper: { widthPt: 0, heightPt: 4, plannedScale: 1 } },
      { engine: "missing" },
      { mode: "guess" },
      { fallbacks: ["unknown"] },
      { availableFonts: "Noto Sans CJK JP" },
    ]) {
      const source = "flowchart TD\nA --> B";
      // The JavaScript host may not have TypeScript types.
      const result = await renderDiagram(
        Object.assign({ source }, invalid) as Parameters<
          typeof renderDiagram
        >[0],
      );
      expect(result.ok).toBe(false);
      expect(result.source).toBe(source);
      expect(result.diagnostics.length).toBeGreaterThan(0);
      expect(result).not.toHaveProperty("svg");
    }
  });
  test("高さの自動配分には真偽値を要求し、項目名を診断に含める", async () => {
    const source = "flowchart TD\nA --> B";
    const result = await renderDiagram({
      source,
      fillPaperHeight: "true" as unknown as boolean,
    });
    expect(result.ok).toBe(false);
    expect(result.diagnostics[0]).toMatchObject({
      path: "fillPaperHeight",
      code: "request.invalid",
    });
    expect(result.source).toBe(source);
  });
  test("手動の段数には二段以上の安全な整数を指定する", async () => {
    for (const value of [
      0,
      1,
      -2,
      2.5,
      Number.NaN,
      Infinity,
      Number.MAX_SAFE_INTEGER + 1,
    ]) {
      const result = await renderDiagram({
        source: "flowchart LR\nA-->B",
        paperFold: "branches",
        paperFoldLanes: value,
      });
      expect(result.ok).toBe(false);
      expect(result.diagnostics[0].path).toBe("paperFoldLanes");
    }
  });
  test.each([
    "paperFold",
    "paperFoldWhen",
    "paperFoldStyle",
    "paperFoldLanes",
  ] as const)("%s の不正な値を項目名付きで返す", async (path) => {
    const source = "flowchart LR\nA-->B";
    for (const value of [null, true, "unknown"]) {
      const result = await renderDiagram({
        source,
        [path]: value,
      } as Parameters<typeof renderDiagram>[0]);
      expect(result.ok).toBe(false);
      expect(result.diagnostics[0]).toMatchObject({
        path,
        code: "request.invalid",
      });
      expect(result.source).toBe(source);
    }
  });
  test("描画直前に中断済みの要求は原文を返す", async () => {
    const c = new AbortController();
    c.abort();
    const result = await renderDiagram({
      source: "flowchart TD\nA-->B",
      signal: c.signal,
    });
    expect(result.ok).toBe(false);
    expect(result.diagnostics.map((d) => d.code)).toContain("aborted");
  });
});
