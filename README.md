# Zugumi

Zugumi turns a Mermaid manuscript into a standalone SVG for a measured page body. A browser or embedded web view supplies fonts and measures the drawing. Your application chooses the paper, places the SVG, and handles PDF export and printing.

[1.0.0 release notes](docs/releases/v1.md) · [Browser API](docs/api.md) · [Package guide](docs/package.md) · [Diagram support](docs/compatibility.md) · [Layout recipes](docs/layout-recipes.md)

## Open a diagram offline

If you have `zugumi-1.0.0-runtime.zip`, extract it into a local directory and save the following as `index.html` beside its `dist/` folder. Open the page in a browser. The classic scripts use local files and require no server or build tool.

```html
<!doctype html>
<meta charset="utf-8">
<title>Zugumi A5 diagram</title>
<script src="./dist/mermaid-12.2.0.min.js"></script>
<script src="./dist/zugumi.js"></script>
<p id="status" role="status"></p>
<img id="diagram" hidden alt="Draft, review, and print flowchart">
<script>
  (async () => {
    const status = document.getElementById("status");
    try {
      const latin = ["Arial", "Liberation Sans", "Helvetica"];
      const result = await Zugumi.renderDiagram({
        source: "flowchart LR\nA[Draft] --> B[Review] --> C[Print]",
        mermaid: globalThis.mermaid,
        engine: "print",
        mode: "proof",
        theme: {
          ...Zugumi.builtinThemes.aizuri,
          fonts: { node: latin, edge: latin, group: latin },
        },
        paper: Zugumi.paperPreset("A5", 15, 1),
        allowFontFallback: true,
      });
      const codes = new Set(result.diagnostics.map((item) => item.code));
      if (!result.ok || !result.fits) {
        status.textContent = ["No fitting proof.", ...codes].join(" ");
        return;
      }
      const image = document.getElementById("diagram");
      const url = URL.createObjectURL(new Blob([result.svg], { type: "image/svg+xml" }));
      image.onload = () => {
        URL.revokeObjectURL(url);
        image.hidden = false;
        const notes = ["Diagram fits the requested body."];
        if (codes.delete("font.substitution")) {
          notes.push("A fallback font was used. Check the labels before printing.");
        }
        status.textContent = [...notes, ...codes].join(" ");
      };
      image.onerror = () => {
        URL.revokeObjectURL(url);
        status.textContent = "The browser could not display the SVG.";
      };
      image.src = url;
    } catch (error) {
      status.textContent = String(error);
    }
  })();
</script>
```

If you have `zugumi-1.0.0-runtime-host.zip`, change the first script path to point to the host's exact Mermaid 12.2.0 file. Compare its SHA-256 with the archive's `runtime.json`. With either archive, keep the offline notices and corresponding source when redistributing. Use the [module and local tarball guide](docs/package.md) for an ES module or TypeScript consumer. The npm package remains private.

If the page reports an engine error or cannot find the renderer, check both script paths and load them in the same page or web-view world. A module consumer should follow the [local HTTP example](docs/package.md#render-save-and-print-from-the-installed-es-module).

The example needs one of the listed Latin fonts. Its status line groups repeated warnings. The full `result.diagnostics` array records each affected role. For a Japanese manuscript use suitable local fonts as described in the [font guide](docs/api.md#fonts). SVG output refers to fonts by name. Have the resolved fonts available in the application that opens or prints the file.

## Give the renderer the page body

The paper preset takes a portrait sheet, a margin in millimeters on each edge and a planned scale. At scale 1 with 15 mm margins:

| Sheet | Usable body |
| --- | --- |
| A4, 210 × 297 mm | 180 × 267 mm |
| A5, 148 × 210 mm | 118 × 180 mm |

For custom sizes, pass the usable `widthPt` and `heightPt`, in points, and `plannedScale`. On success, use the complete `svg`, check `fits`, and read `diagnostics` and `placement.after` before placing the drawing. If the result fails, retain the original source and show the diagnostic. Exporting a fitting result can still leave a local visual collision. Reopen the saved SVG at the intended size and check the final host output after scaling or pagination. [Paper and placement](docs/api.md#paper-and-physical-dimensions) · [Proof and viewing policies](docs/api.md#proof-and-viewing-policies)

## Build from local source

Use the 1.0.0 source checkout and Bun 1.3.14. Provision the locked dependencies or a populated Bun cache before an offline build.

```sh
bun install --frozen-lockfile
bun run check
bun run build
```

Open [examples/browser.html](examples/browser.html) after building to choose A4 or A5 and render, inspect or save a diagram. The [package guide](docs/package.md#check-the-package-as-a-recipient) explains how to create both runtime ZIP variants. The core supports the `print` and `mermaid` engines with Mermaid 12.2.0. Load the optional Beautiful Mermaid 1.1.3 script only for the `beautiful` flowchart engine.

## Evidence and licensing

See [the architecture](docs/architecture.md), [development checks](docs/development.md), the [1.0.0 acceptance procedure](docs/v1-acceptance.md) and [remaining limitations](docs/next-steps.md). The [RC42 evidence index](evidence/rc42/README.md) documents the earlier release and its own A4/A5 proof books. Each browser, native web view, PDF path and physical print needs its own checks.

Zugumi's original code is available under [MIT](LICENSE). Preserve the copyright and permission notices, and keep the notices and corresponding sources for any third-party engines and fonts you distribute. [Distribution guide](docs/licensing.md)
