"""Execute the RC40 implementation focus; never authorize complete acceptance.

Use the maintained release commands and independent receipt readers unchanged.
The catalogue and remaining release stages are deliberately outside this first
exchange. A temporary runtime ZIP binds the current audited shipping bytes.
"""

import argparse
from pathlib import Path
import sys


FAMILIES = (
    "er-comment-density", "er-comment-branch", "sequence-same-row-headings",
    "sequence-nested-keyword-tabs", "er-authored-width-limits",
    "sequence-scaled-clearance", "er-horizontal-clearance",
    "sequence-keyword-tab-clearance", "sequence-self-label-variants",
    "er-identifier-clearance", "er-unbroken-padding",
    "er-rank-width", "er-four-table-fit", "er-plain-branch-width", "er-branch-fit",
    "sequence-critical-activation-clearance",
    "er-compound-branch",
    "er-staggered-branch",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "assets", "reference", "checkpoint", "pre-a5", "runtime", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--stage", action="append", help="Retry only named focus stages in a new directory")
    args = parser.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    if source == output or source in output.parents:
        raise ValueError("Focused results must remain outside source")
    sys.path.insert(0, str(source / "scripts"))
    import reproduce_rc40 as release
    from frozen_acceptance import run_frozen_acceptance
    from reproduce_rc28 import acceptance_inputs, digest

    if release.ROOT != source:
        raise ValueError("The selected release module belongs to another source checkout")
    if digest(Path(__file__)) != digest(source / "scripts/run_rc40_focus.py"):
        raise ValueError("The focus runner differs from the maintained source; use scripts/run_rc40_focus.py")
    distributions = {"previous": args.reference.resolve(), release.CHECKPOINT_ROLE: args.checkpoint.resolve(),
                     release.PRE_A5_ROLE: args.pre_a5.resolve(), **{
        role: args.assets.resolve() / "baselines" / role / "dist"
        for role in release.HISTORICAL_CORES
    }}
    catalogue = source / release.CATALOGUE_PATH
    runtime = args.runtime.resolve()
    required = list(release.stages(distributions, output, release.ENGINES, runtime, catalogue))
    focused = [stage for stage in required if stage.name.rsplit("-", 1)[0] in FAMILIES]
    names = {stage.name for stage in focused}
    if len(required) != 86 or len(focused) != 36 or len(names) != 36:
        raise ValueError("The inherited release or selected focused plan changed")
    if args.stage and not set(args.stage) <= names:
        raise ValueError("A requested stage is not in this implementation focus")
    selected = [stage for stage in focused if not args.stage or stage.name in args.stage]

    def prepare():
        paths, identities = acceptance_inputs(runtime, release.VERSION)
        release.bind_baselines(distributions, release.ENGINES, catalogue, paths, identities)
        paths["focusRunner"] = Path(__file__).resolve()
        identities["focusRunner"] = digest(paths["focusRunner"])
        return paths, identities

    def validate(stage, directory, identities, baseline):
        import json
        release.validate_stage_receipt(stage, directory, identities, baseline, release.VERSION,
                                       json.loads((source / "scripts/browser-lock.json").read_text()))

    return run_frozen_acceptance(
        root=source, version=release.VERSION, previous_version=release.BASELINE_VERSION,
        previous_core=release.BASELINE_CORE, runner_path=Path(__file__).resolve(),
        output=output, required=required, selected=selected, full_requested=False,
        prepare_inputs=prepare, source_paths=release.source_input_paths,
        baseline_for=release.stage_baseline, validate_receipt=validate,
        scope="First-exchange focused evidence only. Thirty-six related stages preserve their own baselines; full 86-stage acceptance, catalogue, proof PDFs, main integration and shared Site publication remain pending exchange 2.",
    )


if __name__ == "__main__":
    raise SystemExit(main())
