"""Additional comparisons cannot replace accepted or historical regressions."""

from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reproduce_rc40 as release
import verify_frozen_acceptance as verifier


class CheckpointBaselineTests(unittest.TestCase):
    def identities(self):
        prefix = "baseline-" + release.CHECKPOINT_ROLE + "/"
        return {prefix + name: value for name, value in release.CHECKPOINT_JS.items()}

    def test_exact_shipping_set_is_required_in_independent_acceptance(self):
        identities = self.identities()
        self.assertEqual(verifier.additional_baseline_inputs(identities, release), set(identities))
        for name in identities:
            with self.subTest(missing=name), self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
                verifier.additional_baseline_inputs({key: value for key, value in identities.items() if key != name}, release)
            with self.subTest(changed=name), self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
                verifier.additional_baseline_inputs(identities | {name: "0" * 64}, release)
        with self.assertRaisesRegex(ValueError, "Pinned additional baseline"):
            verifier.additional_baseline_inputs(identities | {"baseline-rc40-checkpoint/untracked.js": "0" * 64}, release)

    def test_core_alone_cannot_authorize_a_different_module_or_bridge(self):
        identities = self.identities()
        for name in ("index.js", "surimono-bridge.js", "beautiful-1.1.3.js"):
            with self.subTest(asset=name), self.assertRaises(ValueError):
                verifier.additional_baseline_inputs(identities | {"baseline-rc40-checkpoint/" + name: "f" * 64}, release)

    def test_historical_release_without_additional_roles_keeps_its_existing_contract(self):
        historical = SimpleNamespace()
        self.assertEqual(verifier.additional_baseline_inputs({}, historical), set())
        self.assertEqual(verifier.additional_baseline_inputs(self.identities(), historical), set())
        # The final acceptance inventory rejects unallowed entries; this helper
        # must not invent additional accepted roles for historical releases.

    def test_new_comparisons_use_an_explicit_unaccepted_checkpoint(self):
        root = Path("/source")
        stages = verifier.expected_stages(root, Path("/evidence"), release)
        self.assertEqual(len(stages), 82)
        incremental = [stage for stage in stages if stage.baseline == release.CHECKPOINT_ROLE]
        self.assertEqual({stage.name.rsplit("-", 1)[0] for stage in incremental}, release.CHECKPOINT_FAMILIES)
        self.assertEqual(len(incremental), 4)
        self.assertEqual(release.stage_baseline(release.CHECKPOINT_ROLE, "c" * 64), {
            "role": "unaccepted-checkpoint", "version": release.VERSION,
            "sourceCommit": release.CHECKPOINT_COMMIT,
            "coreSHA256": release.CHECKPOINT_JS["zugumi.js"],
        })
        for stage in stages:
            if stage.name.startswith("catalogue-comparison-"):
                self.assertEqual(stage.baseline, "previous")
                self.assertIn(release.BASELINE_VERSION, stage.command)

    def test_missing_or_modified_checkpoint_files_are_rejected_before_browser_work(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            distributions = {role: root / role for role in
                ("previous", *release.HISTORICAL_CORES, release.CHECKPOINT_ROLE)}
            for folder in distributions.values():
                folder.mkdir()
            for name in release.CHECKPOINT_JS:
                (distributions[release.CHECKPOINT_ROLE] / name).write_text(name)
            def digest(path):
                if path.parent == distributions[release.CHECKPOINT_ROLE]:
                    return release.CHECKPOINT_JS[path.name]
                return {"previous": release.BASELINE_CORE, **release.HISTORICAL_CORES}[path.parent.name]
            with patch.object(release, "digest", side_effect=digest):
                paths, identities = {}, {}
                release.bind_baselines(distributions, (), root / "catalogue", paths, identities)
                self.assertLessEqual(set(self.identities()), set(identities))
                unexpected = distributions[release.CHECKPOINT_ROLE] / "extra.js"
                unexpected.write_text("extra")
                with self.assertRaisesRegex(ValueError, "exactly its four"):
                    release.bind_baselines(distributions, (), root / "catalogue", {}, {})
                unexpected.unlink()
                (distributions[release.CHECKPOINT_ROLE] / "index.js").unlink()
                with self.assertRaisesRegex(ValueError, "exactly its four"):
                    release.bind_baselines(distributions, (), root / "catalogue", {}, {})


if __name__ == "__main__":
    unittest.main()
