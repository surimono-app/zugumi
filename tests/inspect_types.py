"""Compile a strict external TypeScript client from just the distributed declarations."""

from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLIENT = """import './types/browser';
import './types/surimono-bridge';
import type { SurimonoPlacement } from './types/surimono-bridge';
import type { Diagnostic, DiagramResult, MermaidInstance } from './types/index';

declare const mermaid: MermaidInstance;
declare const sourceElement: Element;
async function placeHostDiagram() {
  const mounted = await ZugumiSurimono.renderBlock(sourceElement, {
    widthPx: 400, heightPx: 600, request: { mermaid, mode: 'proof', paperFold: 'auto', paperFoldStyle: 'return', paperFoldLanes: 3, allowVerticalPagination: true }
  });
  if (mounted.ok) {
    const fold = mounted.result.layout?.fold;
    if (fold) {
      const axis: 'rows' | 'columns' = fold.axis;
      const style: 'snake' | 'return' = fold.style;
      console.log(axis, fold.lanes, fold.branchBlocks, fold.cycleBlocks, style);
    }
    const placement: SurimonoPlacement = ZugumiSurimono.finishPlacement(mounted);
    console.log(placement.strips, placement.additionalScale, placement.diagnostics);
  } else {
    // @ts-expect-error A rejected render cannot be accepted by the host.
    ZugumiSurimono.finishPlacement(mounted);
  }
}
void placeHostDiagram;
const rendering: Promise<DiagramResult> = Zugumi.renderDiagram({
  source: 'flowchart TD\\nA[原稿] --> B[印刷]', mermaid, mode: 'proof',
  theme: Zugumi.builtinThemes.aizuri,
  appearance: {rulePt: 0.8, paddingPt: 5, nodeFill: '#eef5fa', edgeFinish: 'round'},
  additionalFonts: ['Noto Sans CJK JP'],
  fillPaperHeight: true, paperFold: 'linear',
  checkGlyphs: (family, text) => Promise.resolve(Boolean(family && text)),
});
Zugumi.renderDiagram({
  source: "flowchart TD\\nA --> B",
  // @ts-expect-error The print layout flag must be a boolean.
  fillPaperHeight: 1,
});
rendering.then(result => {
  for (const item of result.diagnostics satisfies Diagnostic[]) console.log(item.path, item.engine);
  if (result.ok) {
    const fit = Zugumi.inspectPlacement(result.paper, result.placement.before, result.placement.samples, result.minimums);
    if (fit.ok) console.log(result.svg, fit.value.after);
  } else {
    console.log(result.source);
    // @ts-expect-error Failure results intentionally carry no SVG.
    console.log(result.svg);
  }
});
void Zugumi.browserGlyphCoverage(document).then(check => check('Noto Sans CJK JP', '原稿'));
// @ts-expect-error The paper folding policy must be one of its named values.
Zugumi.renderDiagram({source:'flowchart TD\\nA', paperFold: true});
// @ts-expect-error Unknown paper folding conditions are not accepted.
Zugumi.renderDiagram({source:'flowchart TD\\nA', paperFoldWhen: 'force'});
// @ts-expect-error Unknown lane-reading conventions are rejected.
Zugumi.renderDiagram({source:'flowchart TD\\nA', paperFoldStyle:'rotate'});
// @ts-expect-error The requested lane count is numeric.
Zugumi.renderDiagram({source:'flowchart TD\\nA', paperFoldLanes:'3'});
// @ts-expect-error A finish is one of the supported named values.
Zugumi.renderDiagram({source:'flowchart TD\\nA', appearance:{edgeFinish:'curve'}});
// @ts-expect-error Unknown engines are not valid inputs.
Zugumi.renderDiagram({source:'flowchart TD\\nA', engine:'unsupported'});
"""


def inspect(mermaid_package=None, output=None):
    declarations = ROOT / "dist/types"
    with tempfile.TemporaryDirectory(prefix="zugumi-ts-host-") as dirname:
        project = Path(dirname)
        shutil.copytree(declarations, project / "types")
        (project / "consumer.ts").write_text(CLIENT)
        (project / "tsconfig.json").write_text(
            json.dumps(
                {
                    "compilerOptions": {
                        "module": "ESNext",
                        "moduleResolution": "bundler",
                        "target": "ES2022",
                        "lib": ["ES2022", "DOM", "DOM.Iterable"],
                        "strict": True,
                        "noEmit": True,
                        "types": [],
                        "skipLibCheck": False,
                    },
                    "include": ["consumer.ts"],
                }
            )
        )
        compiler = ROOT / "node_modules/.bin/tsc"
        subprocess.run([compiler, "-p", "tsconfig.json"], cwd=project, check=True)
        version = subprocess.check_output([compiler, "--version"], text=True).strip()
        upstream = None
        if mermaid_package:
            pkg = mermaid_package.resolve()
            manifest = json.loads((pkg / "package.json").read_text())
            if manifest["name"] != "mermaid" or manifest["version"] != "12.2.0":
                raise ValueError("Expected official mermaid@12.2.0")
            (project / "node_modules").mkdir()
            (project / "node_modules/mermaid").symlink_to(pkg, target_is_directory=True)
            source = CLIENT.replace(
                "declare const mermaid: MermaidInstance;",
                "import mermaid from 'mermaid';\nconst typed: MermaidInstance = mermaid;",
            )
            (project / "consumer.ts").write_text(source)
            # Check assignment and usage of the upstream public interface.
            # Some optional declarations inside the upstream tree import
            # dependencies not included with a declarations-only extraction.
            subprocess.run(
                [compiler, "-p", "tsconfig.json", "--skipLibCheck"],
                cwd=project,
                check=True,
            )
            public = pkg / "dist/mermaid.d.ts"
            upstream = {
                "version": manifest["version"],
                "publicDeclarationSHA256": hashlib.sha256(
                    public.read_bytes()
                ).hexdigest(),
                "skipUpstreamInternalLibCheck": True,
                "strictHostAssignment": True,
            }
    matter = hashlib.sha256()
    files = sorted(declarations.rglob("*.d.ts"))
    for path in files:
        matter.update(
            path.relative_to(declarations).as_posix().encode()
            + b"\0"
            + path.read_bytes()
            + b"\0"
        )
    result = {
        "typescript": version,
        "strict": True,
        "skipLibCheck": False,
        "runtimeDependenciesInstalledInClient": 0,
        "declarationFileCount": len(files),
        "declarationTreeSHA256": matter.hexdigest(),
        "assertions": [
            "Global classic script contract",
            "Typed required and optional fields",
            "Discriminated result and invalid options",
            "Final paper measurements",
            "Named finishes, appearance values, additional fonts and glyph coverage",
            "Surimono mount and placement types including failure narrowing",
            "Automatic/manual paper folds, chosen lane axis, count, reading convention, branch and cycle metadata",
        ],
    }
    if upstream:
        result["officialMermaidConsumer"] = upstream
    output = output or ROOT / "evidence/types-consumer.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(
        f"{version}: strict consumer passed using only {len(files)} declaration files."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mermaid-package", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    inspect(args.mermaid_package, args.output)
