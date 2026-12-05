import { expect, test } from "bun:test";
import { abortable } from "../src/cancel";
import { renderDiagram } from "../src/index";

test("pre-aborted work observes a later provider rejection", async () => {
  // Run in a separate event loop: an unhandled rejection is a host-visible
  // failure, including when the caller already handled the abort result.
  const module = new URL("../src/cancel.ts", import.meta.url).pathname;
  const script = `
    import { abortable } from ${JSON.stringify(module)};
    let unhandled = 0;
    process.on("unhandledRejection", () => { unhandled += 1; });
    const controller = new AbortController();
    controller.abort();
    const work = Promise.reject(new Error("Provider cleanup failed"));
    let code;
    try { await abortable(work, controller.signal); }
    catch (error) { code = error.code; }
    await new Promise((done) => setTimeout(done, 10));
    console.log(JSON.stringify({ code, unhandled }));
    process.exitCode = unhandled ? 1 : 0;
  `;
  const child = Bun.spawn([process.execPath, "-e", script], {
    stdout: "pipe",
    stderr: "pipe",
  });
  const [status, output, errors] = await Promise.all([
    child.exited,
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
  ]);
  expect(errors).toBe("");
  expect(JSON.parse(output)).toEqual({ code: "aborted", unhandled: 0 });
  expect(status).toBe(0);
});

test("cancellation returns before provider cleanup while keeping its rejection handled", async () => {
  let reject!: (error: Error) => void;
  const events: string[] = [];
  const work = new Promise<void>((_, fail) => {
    reject = fail;
  }).finally(() => events.push("provider cleanup"));
  const controller = new AbortController();
  const pending = abortable(work, controller.signal);
  controller.abort();
  await expect(pending).rejects.toMatchObject({ code: "aborted" });
  expect(events).toEqual([]);
  reject(new Error("Late provider failure"));
  await work.catch(() => {});
  expect(events).toEqual(["provider cleanup"]);
});

test.each([null, true, "cancel", {}, { aborted: false }])(
  "malformed cancellation values receive a request diagnostic: %j",
  async (signal) => {
    const source = "flowchart LR\nA-->B";
    const result = await renderDiagram({
      source,
      signal: signal as unknown as AbortSignal,
    });
    expect(result).toMatchObject({
      ok: false,
      source,
      diagnostics: [{ code: "request.invalid", path: "signal" }],
    });
  },
);
