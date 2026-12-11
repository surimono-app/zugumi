"""Additional comparisons cannot replace accepted or historical regressions."""

from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc40 as release
import rc40_receipts as receipts
import verify_frozen_acceptance as verifier


class CheckpointBaselineTests(unittest.TestCase):
    def identities(self):
        return {"baseline-" + role + "/" + name: value
                for role, checkpoint in release.ADDITIONAL_BASELINES.items()
                for name, value in checkpoint["javascriptSHA256"].items()}

    def test_pre_a5_checkpoint_keeps_the_exact_prior_source_and_shipping_files(self):
        self.assertEqual(set(release.ADDITIONAL_BASELINES), {"rc40-checkpoint", "rc40-pre-a5"})
        self.assertEqual(release.PRE_A5_COMMIT, "65378d1f1452d66067fae2e9f27baa8ddf956345")
        self.assertEqual(release.PRE_A5_JS, {
            "zugumi.js": "ac86aa56086a4296dded17341ec91f03630041d7e48fa6d4c16cabe7cd9d82c3",
            "index.js": "b31cea570bdf1de6d3f3b61f3ed1f0333cf33d05dd00690e58a09af5873c0cce",
            "beautiful-1.1.3.js": "42ff4e37f4a09d67fd8181585949fa0f72b0b5545b79f931d202d09a9a44e3c8",
            "surimono-bridge.js": "0f1aacf67d21b3821459218f4455e28f0e7fa9b640ffc9ba8f1d5e2e9008d1d5",
        })

    def test_exact_shipping_set_is_required_in_independent_acceptance(self):
        identities = self.identities()
        self.assertEqual(verifier.additional_baseline_inputs(identities, release), set(identities))
        for name in identities:
            with self.subTest(missing=name), self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
                verifier.additional_baseline_inputs({key: value for key, value in identities.items() if key != name}, release)
            with self.subTest(changed=name), self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
                verifier.additional_baseline_inputs(identities | {name: "0" * 64}, release)
        for role in release.ADDITIONAL_BASELINES:
            with self.subTest(extra=role), self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
                verifier.additional_baseline_inputs(identities | {"baseline-" + role + "/untracked.js": "0" * 64}, release)

    def test_core_alone_cannot_authorize_a_different_module_or_bridge(self):
        identities = self.identities()
        for role in release.ADDITIONAL_BASELINES:
            for name in ("index.js", "surimono-bridge.js", "beautiful-1.1.3.js"):
                with self.subTest(role=role, asset=name), self.assertRaises(ValueError):
                    verifier.additional_baseline_inputs(identities | {"baseline-" + role + "/" + name: "f" * 64}, release)

    def test_historical_release_without_additional_roles_keeps_its_existing_contract(self):
        historical = SimpleNamespace()
        self.assertEqual(verifier.additional_baseline_inputs({}, historical), set())
        self.assertEqual(verifier.additional_baseline_inputs(self.identities(), historical), set())
        # The final acceptance inventory rejects unallowed entries; this helper
        # must not invent additional accepted roles for historical releases.

    def test_new_comparisons_use_an_explicit_unaccepted_checkpoint(self):
        root = Path("/source")
        stages = verifier.expected_stages(root, Path("/evidence"), release)
        self.assertEqual(len(stages), 86)
        incremental = [stage for stage in stages if stage.baseline == release.CHECKPOINT_ROLE]
        self.assertEqual({stage.name.rsplit("-", 1)[0] for stage in incremental}, release.CHECKPOINT_FAMILIES)
        self.assertEqual(len(incremental), 4)
        self.assertEqual(release.stage_baseline(release.CHECKPOINT_ROLE, "c" * 64), {
            "role": "unaccepted-checkpoint", "version": release.VERSION,
            "sourceCommit": release.CHECKPOINT_COMMIT,
            "coreSHA256": release.CHECKPOINT_JS["zugumi.js"],
        })
        pre_a5 = [stage for stage in stages if stage.baseline == release.PRE_A5_ROLE]
        self.assertEqual({stage.name for stage in pre_a5}, {"er-compound-branch-chromium", "er-compound-branch-webkit"})
        self.assertEqual(release.stage_baseline(release.PRE_A5_ROLE, "c" * 64), {
            "role": "unaccepted-checkpoint", "version": release.VERSION,
            "sourceCommit": release.PRE_A5_COMMIT,
            "coreSHA256": release.PRE_A5_JS["zugumi.js"],
        })
        for stage in stages:
            if stage.name.startswith("catalogue-comparison-"):
                self.assertEqual(stage.baseline, "previous")
                self.assertIn(release.BASELINE_VERSION, stage.command)

    def test_compound_stage_runs_its_independent_saved_evidence_reader(self):
        stage = SimpleNamespace(name="er-compound-branch-chromium", baseline=release.PRE_A5_ROLE)
        output, identities, baseline, lock = Path("/evidence"), {}, {}, {}
        for version in (release.VERSION, "0.1.0-rc.41"):
            with self.subTest(version=version), \
                    patch.object(receipts, "validate_retained_receipt") as retained, \
                    patch.object(receipts, "validate_retained_er_stage") as legacy, \
                    patch.object(receipts, "validate_compound_branch_stage") as compound:
                receipts.validate_stage_receipt(stage, output, identities, baseline, version, lock)
            retained.assert_called_once_with(stage, output, identities, baseline, version, lock)
            legacy.assert_called_once_with(stage, output, identities)
            compound.assert_called_once_with(stage, output, identities, expected_version=version)

    def test_missing_or_modified_checkpoint_files_are_rejected_before_browser_work(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            distributions = {role: root / role for role in
                ("previous", *release.HISTORICAL_CORES, *release.ADDITIONAL_BASELINES)}
            for folder in distributions.values():
                folder.mkdir()
            for role, checkpoint in release.ADDITIONAL_BASELINES.items():
                for name in checkpoint["javascriptSHA256"]:
                    (distributions[role] / name).write_text(name)
            def digest(path):
                if path.parent.name in release.ADDITIONAL_BASELINES:
                    return release.ADDITIONAL_BASELINES[path.parent.name]["javascriptSHA256"][path.name]
                return {"previous": release.BASELINE_CORE, **release.HISTORICAL_CORES}[path.parent.name]
            with patch.object(release, "digest", side_effect=digest):
                paths, identities = {}, {}
                release.bind_baselines(distributions, (), root / "catalogue", paths, identities)
                self.assertLessEqual(set(self.identities()), set(identities))
                for role in release.ADDITIONAL_BASELINES:
                    unexpected = distributions[role] / "extra.js"
                    unexpected.write_text("extra")
                    with self.subTest(extra=role), self.assertRaisesRegex(ValueError, "exactly its four"):
                        release.bind_baselines(distributions, (), root / "catalogue", {}, {})
                    unexpected.unlink()
                    module = distributions[role] / "index.js"
                    module.unlink()
                    with self.subTest(missing=role), self.assertRaisesRegex(ValueError, "exactly its four"):
                        release.bind_baselines(distributions, (), root / "catalogue", {}, {})
                    module.write_text("index.js")


if __name__ == "__main__":
    unittest.main()
