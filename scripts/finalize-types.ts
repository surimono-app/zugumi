import { existsSync } from "node:fs";
import { readdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

// TypeScript preserves the source's bundler-style specifiers in declarations.
// Consumers using NodeNext need explicit .js names, including directory indexes.
// Resolve against the declaration output, never against the developer's source.
const root = path.resolve(import.meta.dir, "../dist/types");
const files = await readdir(root, { recursive: true });
for (const name of files.filter((name) => name.endsWith(".d.ts"))) {
  const filename = path.join(root, name);
  const original = await readFile(filename, "utf8");
  const rewritten = original.replace(
    /((?:from\s+|import\s*\()(["']))(\.{1,2}\/[^"']+)\2/g,
    (_, prefix: string, quote: string, specifier: string) => {
      const withoutExtension = specifier.replace(/\.(?:js|ts)$/, "");
      const base = path.resolve(path.dirname(filename), withoutExtension);
      if (!base.startsWith(`${root}${path.sep}`)) {
        throw new Error(
          `Declaration import leaves the package: ${name}: ${specifier}`,
        );
      }
      const resolved = existsSync(`${base}.d.ts`)
        ? `${withoutExtension}.js`
        : existsSync(path.join(base, "index.d.ts"))
          ? `${withoutExtension}/index.js`
          : undefined;
      if (!resolved) {
        throw new Error(`Unresolved declaration import: ${name}: ${specifier}`);
      }
      return `${prefix}${resolved}${quote}`;
    },
  );
  if (rewritten !== original) await writeFile(filename, rewritten);
}
