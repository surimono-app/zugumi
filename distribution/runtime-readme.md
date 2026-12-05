# Zugumi $version browser runtime

This archive contains the offline browser scripts and the licenses and source
archives required for the included third-party engines. Mermaid 12.2.0 is
$mermaid_delivery; see `runtime.json` for its expected SHA-256.

## Load the runtime

1. Load Mermaid 12.2.0 in the same browser or WKWebView world as Zugumi. Use
   `dist/mermaid-12.2.0.min.js` when it is included, or the audited copy supplied
   by your host application.
2. Load `dist/zugumi.js`. It exposes `globalThis.Zugumi`.
3. Load `dist/beautiful-1.1.3.js` only when selecting the `beautiful` engine.
   The default `print` engine does not require that script.
4. Pass the final paper body dimensions and the Mermaid instance to
   `Zugumi.renderDiagram`. A successful result contains the standalone SVG;
   a failed result contains the original source and structured diagnostics.

```js
const result = await Zugumi.renderDiagram({
  source: "flowchart TD\nA[Draft] --> B[Review] --> C[Print]",
  mermaid: globalThis.mermaid,
  engine: "print",
  theme: {
    ...Zugumi.builtinThemes.aizuri,
    fonts: {
      node: ["Arial", "Liberation Sans", "Helvetica"],
      edge: ["Arial", "Liberation Sans", "Helvetica"],
      group: ["Arial", "Liberation Sans", "Helvetica"],
    },
  },
  paper: Zugumi.paperPreset("A5", 15, 1),
  mode: "proof",
  allowFontFallback: true,
});

if (result.ok) {
  const svg = new Blob([result.svg], { type: "image/svg+xml;charset=utf-8" });
  // Save or place the complete SVG at result.placement.after dimensions.
} else {
  console.error(result.diagnostics);
}
```

The example uses an installed Latin font from its explicit candidate list.
Use suitable Japanese fonts for Japanese manuscripts. The runtime uses fonts
supplied by the host. It does not download fonts or
silently discard unsupported diagram content. `proof` mode rejects output
that fails the selected paper/readability contract. No macOS WKWebView or
physical-printer acceptance is implied by this archive.

## Licenses and integrity

Zugumi's original code is licensed under [MIT](LICENSE). Include its copyright
and permission notices in copies or substantial portions of the software. Keep
the relevant third-party notices and corresponding source with any engines you distribute.
Open [the offline notices](THIRD-PARTY-NOTICES.html) for the complete inventory.
All files except the checksum manifest itself are listed in `SHA256SUMS.txt`.

The source, English API guide and issue tracker are available at
<https://github.com/surimono-app/zugumi>.
