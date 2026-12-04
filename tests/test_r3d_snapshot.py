"""Check frozen r3d source evidence and public installer templates offline."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.flash_pair import load_config


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = json.loads((ROOT / "docs/kernel/r3d-evidence.json").read_text(encoding="utf-8"))


class R3dSnapshotTests(unittest.TestCase):
    def test_current_installer_and_frozen_kernel_inputs(self):
        checks = dict(EVIDENCE["source_patches_sha256"])
        self.assertEqual(sorted(Path(name).name[:4] for name in checks), ["0009", "0010"])
        checks["scripts/flash_pair.py"] = EVIDENCE["installer_sha256"]
        checks["profiles/a01q/r3d.config"] = EVIDENCE["public_config_sha256"]
        history = EVIDENCE["installer_history_sha256"]
        checks["scripts/r3d/flash_pair.py"] = history["baseline_r3c"]
        checks["scripts/r3d-varredura1/flash_pair.py"] = history["scan_1"]
        checks["scripts/r3d-varredura2/flash_pair.py"] = history["scan_2"]
        for name, expected in checks.items():
            with self.subTest(name=name):
                self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), expected)
        self.assertEqual(EVIDENCE["installer_history_sha256"]["scan_3_final"],
                         EVIDENCE["installer_sha256"])
        self.assertTrue(EVIDENCE["artifacts_local_only"]["boot.img"]["matches_second_build"])

        profile = (ROOT / "profiles/a01q/r3d.config").read_text(encoding="utf-8").splitlines()
        for option in ("MODULE_SIG_FORCE", "MODVERSIONS", "CGROUP_DEVICE", "CGROUP_PIDS"):
            self.assertIn(f"CONFIG_{option}=y", profile)
        self.assertIn("# CONFIG_MODULE_FORCE_LOAD is not set", profile)
        self.assertIn('CONFIG_SYSTEM_TRUSTED_KEYS=""', profile)
        self.assertIn('CONFIG_MODULE_SIG_KEY=""', profile)

    def test_public_templates_pin_boot_only_with_private_placeholders(self):
        roles = {"deploy": ("B3", "A"), "rollback": ("B3", "A2"), "emergency": ("A2", "A")}
        for name, pair in roles.items():
            with self.subTest(role=name):
                template = json.loads(
                    (ROOT / f"config/flash-pair-r3d-{name}.example.json").read_text(encoding="utf-8")
                )
                for field in ("serial", "expected_vbmeta", "state_dir", "adb"):
                    self.assertTrue(template[field].startswith("<"))
                template["serial"] = "synthetic"
                template["expected_vbmeta"] = "0" * 64
                with TemporaryDirectory() as directory:
                    path = Path(directory) / "test-config.json"
                    path.write_text(json.dumps(template), encoding="utf-8")
                    config = load_config(path)
                self.assertEqual((config["candidate"], config["rollback"]), pair)
                self.assertEqual(config["config_schema"], 3)
                self.assertEqual(config["write_policy"], "boot-only")
                self.assertEqual(config["known_super_sha256"], EVIDENCE["shared_super_sha256"])
                for name, entry in config["pairs"].items():
                    self.assertEqual(entry["order"], ["boot"])
                    self.assertEqual(entry["super"]["sha256"], EVIDENCE["shared_super_sha256"])
                    self.assertTrue(entry["boot"]["path"].startswith("<"))
                    self.assertTrue(entry["super"]["path"].startswith("<"))
                    if name == "B3":
                        self.assertIn("off-ds-full-r3d", entry["boot"]["path"])
                        self.assertEqual(entry["boot"]["sha256"],
                                         EVIDENCE["artifacts_local_only"]["boot.img"]["sha256"])
