import assert from "node:assert/strict";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";

const [mode, version, role] = process.argv.slice(2);
const baseline = JSON.parse(
  readFileSync(new URL("./predecessor.json", import.meta.url), "utf8"),
);
const subpaths = ["browser", "beautiful", "surimono-bridge", "package.json"];
assert.equal(globalThis.Zugumi, undefined);

let sdk;
if (mode === "esm") {
  sdk = await import("zugumi");
  assert.equal(globalThis.Zugumi, undefined);
  for (const subpath of subpaths) {
    const file = fileURLToPath(import.meta.resolve(`zugumi/${subpath}`));
    assert.ok(statSync(file).isFile(), subpath);
  }
  const paper = sdk.resolvePaper(sdk.paperPreset("A5", 15, 1));
  assert.equal(paper.ok, true);
  assert.ok(Math.abs(sdk.ptToMm(paper.value.widthPt) - 118) < 0.00001);
  const result = await sdk.renderDiagram({
    source: "preserve me",
    engine: "invalid",
  });
  assert.equal(result.ok, false);
  assert.equal(result.source, "preserve me");
  assert.equal(result.diagnostics[0].code, "request.invalid");
} else {
  assert.equal(mode, "classic");
  await import("zugumi/browser");
  sdk = globalThis.Zugumi;
}
assert.equal(sdk.version, version);
assert.ok(role === "predecessor" || role === "candidate");
const names = Object.getOwnPropertyNames(sdk).sort();
if (role === "predecessor") {
  assert.deepEqual(names, Object.keys(baseline.valueKinds).sort());
}
for (const [name, kind] of Object.entries(baseline.valueKinds)) {
  assert.ok(Object.hasOwn(sdk, name), name);
  assert.notEqual(sdk[name], null, name);
  assert.equal(typeof sdk[name], kind, name);
}
console.log(
  JSON.stringify({
    version: sdk.version,
    exports: names,
    kinds: Object.fromEntries(names.map((name) => [name, typeof sdk[name]])),
    resolved: mode === "esm" ? subpaths : [],
  }),
);
