"""Exercise fixed predecessor clients against a temporary installed SDK."""

import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from sdk_inputs import CASES, MODES, explicit_types

FIXTURES = Path(__file__).with_name("consumer-surface")


def check_negative(result, fixture, marker, codes, message):
    # Match the affected consumer call/import as well as the compiler's explanation.
    line, = [i for i, text in enumerate(fixture.splitlines(), 1) if marker in text]
    errors = [text for text in (result.stdout + result.stderr).splitlines() if "error TS" in text]
    pattern = rf"^consumer\.mts\({line},\d+\): error TS(?:{codes}): .*{message}"
    if result.returncode == 0 or len(errors) != 1 or not re.search(pattern, errors[0]):
        raise AssertionError(f"Expected only {marker!r} diagnostic TS({codes}), got {result.returncode}: {result.stdout}{result.stderr}")


def declarations_for_control(case, original, baseline, types):
    # Each facade points to the real packed declarations. It changes one public
    # contract without depending on the formatting of the candidate's .d.ts.
    specifier = json.dumps(original)
    if case == "missing-type":
        remaining = [name for name in types if name != "AppliedAppearance"]
        return (
            "export { " + ", ".join(baseline["valueKinds"]) + " } from " + specifier + ";\n"
            "export type { " + ", ".join(remaining) + " } from " + specifier + ";\n"
        )
    forward = f"export * from {specifier};\n"
    if case == "requires-dispose-argument":
        return forward + (
            f"import type {{ registerDiagramFont as Original }} from {specifier};\n"
            "export declare function registerDiagramFont(...args: Parameters<typeof Original>): "
            "Promise<{family: string; dispose(reason: string): void}>;\n"
        )
    if case == "optional-field":
        return forward + (
            f"import type {{ DiagramRequest as Original }} from {specifier};\n"
            "export type DiagramRequest = Original & { optionalHostNote?: string };\n"
        )
    raise ValueError(case)


def check(consumer, installed, compiler, version, baseline, role):
    for name in ("consumer.mts", "runtime.mjs", "predecessor.json"):
        shutil.copyfile(FIXTURES / name, consumer / name)
    runtime = {}
    for mode in ("esm", "classic"):
        process = subprocess.run(
            ["node", "runtime.mjs", mode, version, role], cwd=consumer,
            stdout=subprocess.PIPE, text=True, check=True,
        )
        runtime[mode] = json.loads(process.stdout)

    fixture = (consumer / "consumer.mts").read_text()
    types = explicit_types(fixture)
    if len(baseline["valueKinds"]) != 19:
        raise ValueError("Incomplete RC41 inventory")
    manifest = installed / "package.json"
    original_manifest = manifest.read_bytes()
    package = json.loads(original_manifest)
    entry = package["exports"]["."]
    original = re.sub(r'\.d\.(m?ts|cts)$', lambda m: {"ts": ".js", "mts": ".mjs", "cts": ".cjs"}[m[1]], entry["types"])
    # A private subdirectory makes the wrapper path collision-free.
    with TemporaryDirectory(dir=installed) as scratch:
        wrapper = Path(scratch) / "control.d.mts"
        observations = []
        try:
            for case in CASES:
                if case != "packed":
                    wrapper.write_text(declarations_for_control(case, "../" + original.removeprefix("./"), baseline, types))
                    entry["types"] = "./" + wrapper.relative_to(installed).as_posix()
                    manifest.write_text(json.dumps(package))
                for resolution, module in (("NodeNext", "NodeNext"), ("Bundler", "ESNext")):
                    result = subprocess.run(
                        [str(compiler), "--noEmit", "--strict", "--pretty", "false", "--target", "ES2022",
                         "--module", module, "--moduleResolution", resolution, "--lib", "ES2022,DOM,DOM.Iterable",
                         "--types", "", "--noUncheckedSideEffectImports", "consumer.mts"],
                        cwd=consumer, capture_output=True, text=True,
                    )
                    if case == "missing-type":
                        check_negative(result, fixture, "AppliedAppearance,", "2305|2724", r"""[Hh]as no exported member(?: named)? ['"]AppliedAppearance['"]""")
                    elif case == "requires-dispose-argument":
                        check_negative(result, fixture, "registration.dispose()", "2554", r"Expected 1 arguments?, but got 0\.")
                    elif result.returncode:
                        raise AssertionError(f"{case}/{resolution}: {result.stdout}{result.stderr}")
                    observations.append({"case": case, "mode": resolution, "exitCode": result.returncode,
                                         "diagnostic": (result.stdout + result.stderr).strip()})
        finally:
            manifest.write_bytes(original_manifest)
    return runtime, {"explicitTypes": types, "cases": CASES, "modes": MODES, "observations": observations}
