import { expect, test } from "bun:test";
import { abortable } from "../src/cancel";

test("deferred work starts only after cancellation registration succeeds", async () => {
  const calls: string[] = [];
  const signal = {
    aborted: false,
    addEventListener() {
      calls.push("listen");
    },
    removeEventListener() {
      calls.push("remove");
    },
  } as unknown as AbortSignal;
  const result = await abortable(async () => {
    calls.push("work");
    return "complete";
  }, signal);
  expect(result).toBe("complete");
  expect(calls).toEqual(["listen", "work", "remove"]);
});

test("a pre-aborted signal does not invoke deferred work", async () => {
  const controller = new AbortController();
  controller.abort();
  let calls = 0;
  await expect(
    abortable(async () => {
      calls += 1;
    }, controller.signal),
  ).rejects.toMatchObject({ code: "aborted" });
  expect(calls).toBe(0);
});

test("host listener failures cannot leak a background rejection", async () => {
  const module = new URL("../src/cancel.ts", import.meta.url).pathname;
  const script = `
    import { abortable } from ${JSON.stringify(module)};
    const unhandled = [];
    process.on("unhandledRejection", error => unhandled.push(String(error)));
    const registration = { aborted: false,
      addEventListener() { throw new Error("Registration failed"); },
      removeEventListener() {} };
    const cleanup = { aborted: false, addEventListener() {},
      removeEventListener() { throw new Error("Cleanup failed"); } };
    let registrationCode, providerError;
    try { await abortable(Promise.reject(new Error("Late provider failure")), registration); }
    catch (error) { registrationCode = error.code; }
    const result = await abortable(Promise.resolve("complete"), cleanup);
    try { await abortable(Promise.reject(new Error("Provider failed")), cleanup); }
    catch (error) { providerError = error.message; }
    await new Promise(done => setTimeout(done, 10));
    console.log(JSON.stringify({ registrationCode, result, providerError, unhandled }));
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
  expect(status).toBe(0);
  expect(errors).toBe("");
  expect(JSON.parse(output)).toEqual({
    registrationCode: "request.invalid",
    result: "complete",
    providerError: "Provider failed",
    unhandled: [],
  });
});

test("public renderers reject an unusable listener before any provider work", async () => {
  const module = new URL("../src/index.ts", import.meta.url).pathname;
  const script = `
    import { renderDiagram, renderStandardDiagram } from ${JSON.stringify(module)};
    const calls = [];
    let holders = 0;
    globalThis.document = {
      body: { append() { holders++; } },
      createElement() { return { style: {}, remove() { holders--; } }; },
    };
    const mermaid = {
      initialize() { calls.push("initialize"); },
      async parse() { calls.push("parse"); throw new Error("Provider boundary"); },
      async render() { calls.push("render"); throw new Error("Unexpected render"); },
    };
    const signal = { aborted: false,
      addEventListener() { throw new Error("Cannot register a host listener"); },
      removeEventListener() {} };
    const results = [];
    for (const render of [renderDiagram, renderStandardDiagram]) {
      results.push(await render({source: "sequenceDiagram\\nA->>B: Request", mermaid,
        availableFonts: ["Noto Sans CJK JP"], signal}));
    }
    await new Promise(done => setTimeout(done, 10));
    console.log(JSON.stringify({ results, calls, holders }));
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
  expect(status).toBe(0);
  expect(errors).toBe("");
  const result = JSON.parse(output);
  expect(result.calls).toEqual([]);
  expect(result.holders).toBe(0);
  for (const rendered of result.results)
    expect(rendered).toMatchObject({
      ok: false,
      diagnostics: [{ code: "request.invalid", path: "signal" }],
    });
});
