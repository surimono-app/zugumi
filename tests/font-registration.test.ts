import { expect, test } from "bun:test";
import { registerDiagramFont } from "../src/index";

function fixture() {
  const installed = new Set();
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  class Face {
    constructor(
      readonly family: string,
      readonly bytes: Uint8Array,
    ) {}
    async load() {
      await gate;
      if (this.bytes[0] === 0) throw new Error("invalid face");
      return this;
    }
  }
  const document = {
    defaultView: { FontFace: Face },
    fonts: installed,
  } as unknown as Document;
  return { document, installed, release };
}

test("登録は書体の読み込みを待ち、終了時に自分の登録だけを解除する", async () => {
  const { document, installed, release } = fixture();
  installed.add("another host face");
  const loading = registerDiagramFont(
    { family: "組版明朝", data: Uint8Array.of(1) },
    document,
  );
  expect(installed.size).toBe(1);
  release();
  const result = await loading;
  expect(result.family).toBe("組版明朝");
  expect(installed.size).toBe(2);
  result.dispose();
  result.dispose();
  expect([...installed]).toEqual(["another host face"]);
});

test("空ファイル・不正な書体名・壊れたバイナリーは組版用文書を変更しない", async () => {
  const { document, installed, release } = fixture();
  release();
  for (const item of [
    { family: "組版", data: new Uint8Array(0) },
    { family: "bad/name", data: Uint8Array.of(1) },
    { family: "組版", data: Uint8Array.of(0) },
  ])
    await expect(registerDiagramFont(item, document)).rejects.toThrow();
  expect(installed.size).toBe(0);
});
