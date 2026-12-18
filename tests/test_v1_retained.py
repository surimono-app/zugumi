"""Preserve historical comparison roles while checking the actual v1 candidate."""
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import block_connector_receipts as block
import rc42_receipts as retained
from reproduce_rc34 import Stage
from test_block_connector_stage import ENGINE, MODULE, NAME, NEW, OLD, SOURCE, make_side


class RetainedIdentityTests(unittest.TestCase):
    def test_version_boundaries_and_legacy_controls(self):
        stage = Stage("catalogue-" + ENGINE, (), "catalogue.json", "current")
        identities = {"dist/zugumi.js": NEW, "baseline-rc39/zugumi.js": OLD,
                      **{"baseline-previous/" + k: v for k, v in retained.release.PREVIOUS_JS.items()}}
        baseline = {"role": "current-build", "version": "1.0.0", "coreSHA256": NEW}
        with self.assertRaises(ValueError):
            retained.validate_stage_receipt(stage, None, identities, baseline, "1.0.0", {})
        for version in (block.VERSION, "1.0.1"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                retained.validate_v1_retained(stage, None, identities, baseline, version, {})
        for wrong in ({**baseline, "version": block.VERSION}, {**baseline, "coreSHA256": OLD}):
            with self.assertRaises(ValueError):
                retained.validate_v1_retained(stage, None, identities, wrong, "1.0.0", {})
        with self.assertRaises(ValueError):
            retained.validate_v1_retained(stage, None, {**identities, "baseline-previous/index.js": NEW},
                                          baseline, "1.0.0", {})
        with patch.object(retained.inherited, "validate_stage_receipt") as reader:
            retained.validate_v1_retained(stage, None, identities, baseline, "1.0.0", {})
            args = reader.call_args.args
            self.assertEqual(args[2]["baseline-previous/zugumi.js"], OLD)
            self.assertEqual(args[3:5], (baseline, "1.0.0"))
            self.assertEqual(identities["baseline-previous/zugumi.js"], block.BASELINE_CORE)

    def test_block_producer_command(self):
        output = Path("output")
        rc42 = block.build_stage({"previous": output}, output, ENGINE)
        self.assertNotIn("--candidate-version", rc42.command)
        stable = block.build_stage({"previous": output}, output, ENGINE, candidate_version="1.0.0")
        self.assertEqual(stable.command, (*rc42.command, "--candidate-version", "1.0.0"))
        with self.assertRaises(ValueError):
            block.build_stage({"previous": output}, output, ENGINE, candidate_version="1.0.1")

    def test_real_block_reader_rechecks_nested_versions_and_cores(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            output = Path(folder).resolve()
            manuscript = output / "synthetic.mmd"
            manuscript.write_text(SOURCE)
            checksum = block.digest(manuscript)
            cases = {"queue-blocks": (manuscript.name, checksum, {"a": "A", "b": "B"}, [("a", "b")])}
            failures = {f"queue-blocks/{paper}": {"a-b": ["shaftAtLeast6CssPx"]} for paper in block.PAPERS}
            stage = block.build_stage({"previous": output}, output, ENGINE, candidate_version="1.0.0")
            rows = [dict(id="queue-blocks", paper=paper, sourcePath=manuscript.name, sourceSHA256=checksum,
                         **{side: make_side(output / NAME, "queue-blocks", paper, side)
                            for side in ("before", "after")}) for paper in block.PAPERS]
            control = dict(id="fixed", **{side: make_side(output / NAME, "fixed", "A5", side, control=True)
                                          for side in ("before", "after")})
            for row in [*rows, control]:
                row["after"]["version"] = "1.0.0"
            inventory = {p.relative_to(output / NAME).as_posix(): block.digest(p)
                         for p in (output / NAME).rglob("*") if p.is_file()}
            record = dict(cases=rows, controls=[control], browser={"engine": ENGINE}, version="1.0.0",
                          coreSHA256=NEW, moduleSHA256=MODULE, baselineVersion=block.BASELINE_VERSION,
                          baselineCoreSHA256=OLD, files=inventory)
            identities = {"dist/zugumi.js": NEW, "dist/index.js": MODULE, "baseline-previous/zugumi.js": OLD}
            baseline = dict(version=block.BASELINE_VERSION, coreSHA256=OLD)

            def reread(plan=stage):
                (output / stage.artifact).write_text(json.dumps(record))
                block.read_stage(plan, output, identities, baseline, "1.0.0", {})

            with patch.multiple(block, ROOT=output, CASES=cases, BASELINE_CORE=OLD,
                                BASELINE_FAILURES={engine: failures for engine in ("chromium", "webkit")}), \
                    patch.object(block, "conditions", return_value={"fixed": (SOURCE, {"paperFit": "fixed"})}):
                reread()
                for argv in (stage.command[:-2], (*stage.command[:-1], block.VERSION),
                             (*stage.command, "--candidate-version", "1.0.0")):
                    with self.subTest(argv=argv), self.assertRaisesRegex(ValueError, "candidate argument"):
                        reread(replace(stage, command=argv))
                for kind, slot, field, wrong in [
                        ("header", record, "version", block.VERSION),
                        ("case", rows[0]["after"], "version", block.VERSION),
                        ("case", rows[0]["after"], "coreSHA256", OLD),
                        ("control", control["after"], "version", block.VERSION),
                        ("control", control["after"], "coreSHA256", OLD),
                        ("case", rows[0]["before"], "version", "1.0.0"),
                        ("control", control["before"], "version", "1.0.0")]:
                    with self.subTest(kind=kind, field=field, wrong=wrong), patch.dict(slot, {field: wrong}):
                        with self.assertRaisesRegex(ValueError, "Incorrect " + field):
                            reread()


if __name__ == "__main__":
    unittest.main()
