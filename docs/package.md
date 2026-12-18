# Consume the SDK as a module or browser script

Zugumi can be loaded as a browser global or imported as an ES module. Both
entries expose the same API and keep third-party rendering engines separate.
Rendering requires a browser DOM; importing the module and using scalar helpers
such as `paperPreset` does not.

Use the 1.0.0 runtime ZIP for local browser or web-view scripts. Use an installed
local SDK tarball for the ES module and TypeScript declarations. The package
retains `private: true`. [Offline example](../README.md#open-a-diagram-offline) · [Release notes](releases/v1.md)

## Build an installable package

From the 1.0.0 source checkout, build with Bun 1.3.14. Installing the build
dependencies requires registry access or a populated Bun cache. The remaining
commands use local files.

```sh
bun install --frozen-lockfile
bun run build
npm pack --offline --ignore-scripts
```

Install the resulting tarball in a new, empty consumer directory. Copy the
pinned Mermaid provider from the same checkout. The SDK package expects the
host to supply this asset.

```sh
sdk_source="$PWD"
consumer=$(mktemp -d)
cd "$consumer"
npm install --offline --ignore-scripts --no-audit --fund=false "$sdk_source/zugumi-1.0.0.tgz"
cp "$sdk_source/comparison/vendor/mermaid-12.2.0.min.js" ./mermaid-12.2.0.min.js
```

The package includes compiled JavaScript, TypeScript declarations, English
guides, the original-code license, and the notices and corresponding sources
for the optional bundled Beautiful engine. It excludes development fixtures,
test output, historical evidence, source files, and dependencies installed in
the repository.

`npm pack` without `--ignore-scripts` runs the `prepack` build and therefore needs
Bun on `PATH`. Building explicitly first makes it clear which output is being
packed. Neither command publishes to a registry.

## ES module entry

Use the exported `renderDiagram` function with your own Mermaid instance.
The example below imports `zugumi` in a browser without a bundler.

### Render, save and print from the installed ES module

Save this page as `index.html` in the consumer directory. The import map
resolves the package name to its installed ESM entry. The local Mermaid script
provides the instance passed to the renderer.

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Paper diagram proof</title>
  <style>
    body { font: 1rem system-ui, sans-serif; }
    textarea, label, output { display: block; margin-bottom: .5rem; }
    output { white-space: pre-line; }
    img[src] { display: block; }
    img:not([src]) { display: none; }
    @media print {
      body { margin: 0; }
      #controls { display: none; }
    }
  </style>
  <style id="page-size">@page { size: A5 portrait; margin: 15mm; }</style>
  <script src="./mermaid-12.2.0.min.js"></script>
  <script type="importmap">
    { "imports": { "zugumi": "./node_modules/zugumi/dist/index.js" } }
  </script>
</head>
<body>
  <div id="controls">
    <label>Paper
      <select id="paper"><option>A4</option><option selected>A5</option></select>
    </label>
    <label for="source">Mermaid manuscript</label>
    <textarea id="source" rows="4" cols="42">flowchart LR
  A[Draft] --> B[Review]
  B --> C[Print]</textarea>
    <button id="render" type="button">Render proof</button>
    <a id="save" download="diagram.svg" hidden>Save SVG</a>
    <output id="status" aria-live="polite">Ready to render.</output>
  </div>
  <img id="preview" alt="Rendered diagram">

  <script type="module">
    import { builtinThemes, paperPreset, renderDiagram } from "zugumi";

    const byId = (id) => document.getElementById(id);
    const paper = byId("paper");
    const source = byId("source");
    const preview = byId("preview");
    const save = byId("save");
    const status = byId("status");
    const latin = ["Arial", "Liberation Sans", "Helvetica"];
    let generation = 0;
    let svgURL;

    function invalidate() {
      generation++;
      preview.removeAttribute("src");
      save.removeAttribute("href");
      save.hidden = true;
      if (svgURL) URL.revokeObjectURL(svgURL);
      svgURL = undefined;
      byId("page-size").textContent =
        `@page { size: ${paper.value} portrait; margin: 15mm; }`;
      status.textContent = "Ready to render.";
    }

    source.addEventListener("input", invalidate);
    paper.addEventListener("change", invalidate);
    byId("render").addEventListener("click", async () => {
      invalidate();
      const current = generation;
      status.textContent = "Rendering…";
      try {
        const result = await renderDiagram({
          source: source.value,
          mermaid: globalThis.mermaid,
          engine: "print",
          mode: "proof",
          theme: {
            ...builtinThemes.aizuri,
            fonts: { node: latin, edge: latin, group: latin },
          },
          paper: paperPreset(paper.value, 15, 1),
          allowFontFallback: true,
        });
        if (current !== generation) return;

        const accepted = result.ok && result.fits;
        const codes = result.diagnostics.map((diagnostic) => diagnostic.code);
        status.textContent = [
          accepted ? "Proof fits." : "No fitting proof.",
          ...codes,
        ].join("\n");
        if (!accepted) return;

        svgURL = URL.createObjectURL(new Blob([result.svg], {
          type: "image/svg+xml",
        }));
        preview.src = svgURL;
        save.href = svgURL;
        save.hidden = false;
      } catch (error) {
        if (current === generation) status.textContent = String(error);
      }
    });
  </script>
</body>
</html>
```

In that directory run `python3 -m http.server 8000 --bind 127.0.0.1`, open
[the local page](http://127.0.0.1:8000/), choose A4 or A5 and select **Render
proof**. **Save SVG** downloads the same SVG shown in the preview. To print
a fitting proof, choose the matching paper in the browser's print dialog,
set scale to 100% and turn off headers and footers. The page reserves 15 mm
on each edge and displays the SVG at its intrinsic physical size.

Use trusted local manuscripts with this example. The preview loads an image
from a Blob URL. Editing the manuscript or paper clears both the preview and
download, including when a previous render finishes later. The host can reject
additional diagnostic codes even when the proof fits. For example, reject
`paper-fold-unavailable` if an exact lane count is mandatory. Diagnostic
messages are primarily Japanese; the example displays every diagnostic code.

The example permits font fallback and requests installed Latin families for
its English text. The exported SVG references its fonts without embedding
them. Make the resolved fonts available wherever the SVG will be viewed or
printed. See [font handling](api.md#fonts).

The ESM entry exposes named exports. Its generated declarations support
TypeScript's `Bundler` and `NodeNext` module resolution. There is no CommonJS
`require` entry.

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

In the runtime ZIP, these paths are inside `dist/`. The bundled ZIP includes
the provider. With the host-provided ZIP, point the first script at the audited
host copy and verify its SHA-256 against `runtime.json`. From a local build, copy
the SDK files from `dist/` and the pinned
`comparison/vendor/mermaid-12.2.0.min.js` into your delivery directory. This entry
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

Run these checks from the source checkout.

```sh
bun run build
python3 tests/inspect_package.py --output /tmp/zugumi-package-check
```

The check creates a local tarball, extracts it into a temporary consumer
directory, imports the actual public entry in Node, checks input-error behavior,
and type-checks an API consumer with `NodeNext` and `Bundler`. It also checks that
license/source assets are present and that development evidence is absent. It
does not use installed repository dependencies to resolve the consumer API and
does not publish or fetch packages.

To build a classic runtime ZIP locally, rebuild the scripts and inspect their
dependency graph:

```sh
bun run build
python3 tests/inspect_bundle.py
python3 scripts/package_runtime.py /tmp/zugumi-1.0.0-runtime.zip
python3 scripts/package_runtime.py /tmp/zugumi-1.0.0-runtime-host.zip \
  --host-mermaid /path/to/your/mermaid-12.2.0.min.js
python3 -m unittest discover -s tests -p test_runtime_package.py
```

The first command includes the audited provider. The second checks the supplied
provider against the pinned bytes and leaves it with the host. Both ZIPs bind
each delivered script to the build audit and include `runtime.json`, checksums,
the MIT license, offline notices, and matching third-party sources. Run
`shasum -a 256 -c SHA256SUMS.txt` inside the extracted directory if available.
Use a trusted digest of the ZIP to identify the archive itself. The package check does not replace browser rendering,
macOS WKWebView acceptance, or physical printing checks.
