# Consume the SDK as a module or browser script

Zugumi can be loaded as a browser global or imported as an ES module. Both
entries expose the same API and keep third-party rendering engines separate.
Rendering requires a browser DOM; importing the module and using scalar helpers
such as `paperPreset` does not.

The public GitHub repository contains the buildable source and normal development
fixtures. Its Git history starts with the RC28 MIT source import. The public-history
download preserves that actual public history; it does not reconstruct the earlier
original development history. The continuation and verification downloads retain
the current accepted rendering evidence and identify their exact comparison inputs.
See the [public-source handoff guide](public-handoff.md) for their contents and
restoration checks. No package has been published to an npm registry as part of this
release; `private: true` prevents an accidental publish.

## Build an installable package

```sh
bun install --frozen-lockfile
bun run build
npm pack --ignore-scripts
```

This produces a `zugumi-<version>.tgz` archive. Install that file into your
application with your package manager, for example:

```sh
npm install /path/to/zugumi-0.1.0-rc.38.tgz
```

The package includes compiled JavaScript, TypeScript declarations, English
guides, the original-code license, and the notices and corresponding sources
for the optional bundled Beautiful engine. It excludes development fixtures,
test output, historical evidence, source files, and dependencies installed in
the repository. Use the continuation or verification download when you need the
accepted rendering records; the installable SDK does not contain that evidence.

`npm pack` without `--ignore-scripts` runs the `prepack` build and therefore needs
Bun on `PATH`. Building explicitly first makes it clear which output is being
packed. Neither command publishes to a registry.

## ES module entry

```js
import { renderDiagram, paperPreset, builtinThemes } from "zugumi";

const result = await renderDiagram({
  source: "flowchart LR\nA[Draft] --> B[Review] --> C[Print]",
  mermaid: hostMermaid,
  engine: "print",
  theme: {
    ...builtinThemes.aizuri,
    fonts: {
      node: ["Arial", "Liberation Sans", "Helvetica"],
      edge: ["Arial", "Liberation Sans", "Helvetica"],
      group: ["Arial", "Liberation Sans", "Helvetica"],
    },
  },
  paper: paperPreset("A5", 15, 1),
  allowFontFallback: true,
});
```

`hostMermaid` is the Mermaid 12.2.0 instance already loaded by your application.
Zugumi does not install or initialize a second copy at module import time. The
ES module does not assign `globalThis.Zugumi`; use its named exports directly.
The generated declarations support both TypeScript's `Bundler` and `NodeNext`
module resolution. There is no CommonJS `require` entry.

The optional Beautiful adapter can be loaded explicitly:

```js
import "zugumi/beautiful";
import { renderDiagram } from "zugumi";
```

That adapter registers `globalThis.ZugumiBeautiful` for the `beautiful` engine.
It is intentionally marked as a side effect so a bundler does not discard it.
It is unnecessary for `print` and `mermaid`. The adapter contains Beautiful
Mermaid, elkjs and entities; keep their terms and corresponding source when
redistributing it. [License guide](licensing.md)

## Classic scripts and offline web views

For a browser document or WKWebView that loads files directly, use the classic
scripts rather than relying on browser-specific `file:` module import rules:

```html
<script src="mermaid-12.2.0.min.js"></script>
<script src="zugumi.js"></script>
```

From a source checkout, copy the SDK files from `dist/` and the pinned
`comparison/vendor/mermaid-12.2.0.min.js` into the same delivery directory. The
standard recipient-facing runtime ZIP already includes both. This entry
exposes `globalThis.Zugumi`. Load `beautiful-1.1.3.js` only when selecting
the Beautiful engine. Choose one SDK entry per browser world to avoid creating
independent instances of the same rendering coordinator.

| Entry | Purpose |
| --- | --- |
| `zugumi` | Named ESM API with TypeScript declarations |
| `zugumi/browser` | Side-effect entry that creates `globalThis.Zugumi` |
| `zugumi/beautiful` | Optional Beautiful provider registration |
| `zugumi/surimono-bridge` | Optional host bridge registration |
| `zugumi/package.json` | Version and package metadata |

## Check the package as a recipient

```sh
bun run build
python3 tests/inspect_package.py --output /tmp/zugumi-package-check
```

The check creates a local tarball, installs its files into a temporary consumer
directory, imports the actual public entry in Node, checks input-error behavior,
and type-checks an API consumer with `NodeNext` and `Bundler`. It also checks that
license/source assets are present and that development evidence is absent. It
does not use installed repository dependencies to resolve the consumer API and
does not publish or fetch packages.

For the classic runtime, rebuild and inspect its dependency graph before making
the ZIP:

```sh
bun run build
python3 tests/inspect_bundle.py
python3 scripts/package_runtime.py /tmp/zugumi-runtime.zip
python3 -m unittest discover -s tests -p test_runtime_package.py
```

The runtime package binds each shipped script to the build audit, includes the
MIT license and an English offline notice page, and retains the matching
third-party sources. The package check does not replace browser rendering,
macOS WKWebView acceptance, or physical printing checks.
