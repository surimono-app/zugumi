import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { parseArgs } from "node:util";
import type { BunPlugin } from "bun";

const root = path.resolve(import.meta.dir, "..");
const { values } = parseArgs({
  args: process.argv.slice(2),
  options: {
    output: { type: "string" },
    metafile: { type: "boolean", default: false },
  },
});
const packageVersion = (await Bun.file(path.join(root, "package.json")).json())
  .version;
const defaultOutput = path.join(root, "dist");
const output = values.output ? path.resolve(values.output) : defaultOutput;
await mkdir(output, { recursive: true });

// A host that already ships Mermaid injects its own instance. Beautiful and
// its ELK dependency live in a separate file with their own source notices.
const externalBeautiful: BunPlugin = {
  name: "injected-beautiful",
  setup(build) {
    build.onResolve({ filter: /^beautiful-mermaid$/ }, () => ({
      path: "api",
      namespace: "zugumi-vendor",
    }));
    build.onLoad({ filter: /.*/, namespace: "zugumi-vendor" }, () => ({
      loader: "js",
      contents: `function provider() {
        if (!globalThis.ZugumiBeautiful) throw Error("Load beautiful-1.1.3.js before selecting the Beautiful engine.");
        return globalThis.ZugumiBeautiful;
      }
      export const parseMermaid = (...args) => provider().parseMermaid(...args);
      export const renderMermaidSVG = (...args) => provider().renderMermaidSVG(...args);
      export const renderMermaidSVGAsync = (...args) => provider().renderMermaidSVGAsync(...args);`,
    }));
  },
};
async function bundle(
  entry: string,
  filename: string,
  plugins: BunPlugin[] = [],
  kind: "classic" | "module" = "classic",
) {
  const built = await Bun.build({
    entrypoints: [path.join(root, entry)],
    target: "browser",
    // Classic entries assign explicit globals. The public module keeps named
    // exports and does not attach the SDK to the host's global object.
    format: "esm",
    minify: true,
    plugins,
    legalComments: "inline",
    metafile: values.metafile,
  });
  if (!built.success) throw new AggregateError(built.logs, "bundle failed");
  if (values.metafile) {
    await writeFile(
      path.join(output, `${filename}.meta.json`),
      JSON.stringify(built.metafile, null, 2),
    );
  }
  const banner = filename.startsWith("beautiful")
    ? "/* Beautiful Mermaid 1.1.3 (MIT), elkjs 0.11.1 (EPL-2.0), entities 7.0.1 (BSD-2-Clause). See licenses/ and THIRD-PARTY-NOTICES.md for source and notices. */"
    : `/* Zugumi ${packageVersion}. SPDX-License-Identifier: MIT. See LICENSE for the copyright and permission notice. Third-party engines loaded separately. */`;
  const code = await built.outputs[0].text();
  await writeFile(
    path.join(output, filename),
    `${banner}\n${kind === "classic" ? `(() => {\n${code}\n})();\n` : code}`,
  );
  console.log(filename, built.outputs[0].size, "bytes");
}
await bundle("src/browser.ts", "zugumi.js", [externalBeautiful]);
await bundle("src/index.ts", "index.js", [externalBeautiful], "module");
await bundle("scripts/beautiful-provider.ts", "beautiful-1.1.3.js");
await bundle("integration/surimono/bridge.js", "surimono-bridge.js");
if (output === defaultOutput) await import("./make-catalog.ts");
