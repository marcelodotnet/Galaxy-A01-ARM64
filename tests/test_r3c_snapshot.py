"""Validate the published r3c evidence and installer templates offline."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.check_repository import check_kernel_path
from scripts.flash_pair import load_config

ROOT = Path(__file__).resolve().parents[1]


class SnapshotTests(unittest.TestCase):
    def test_exact_boot_only_pairs(self):
        roles = {
            "deploy": ("B3", "A"),
            "rollback": ("B3", "A2"),
            "emergency": ("A2", "A"),
        }
        for name, pair in roles.items():
            path = ROOT / f"config/flash-pair-r3-{name}.example.json"
            template = json.loads(path.read_text())
            self.assertTrue(template["serial"].startswith("<"))
            self.assertTrue(template["expected_vbmeta"].startswith("<"))
            template["serial"] = "synthetic"
            template["expected_vbmeta"] = "0" * 64
            with TemporaryDirectory() as temp:
                filled = Path(temp) / "test.json"
                filled.write_text(json.dumps(template))
                config = load_config(filled)
            self.assertEqual((config["candidate"], config["rollback"]), pair)
            self.assertEqual(config["write_policy"], "boot-only")
            self.assertEqual(config["config_schema"], 3)
            for entry in config["pairs"].values():
                self.assertEqual(entry["order"], ["boot"])
                self.assertEqual(entry["super"]["sha256"], config["known_super_sha256"])
                self.assertTrue(entry["boot"]["path"].startswith("<"))

    def test_snapshot_evidence_and_patch_integrity(self):
        evidence = json.loads((ROOT / "docs/kernel/r3c-evidence.json").read_text())
        self.assertEqual(len(evidence["artifacts"]), evidence["historical_verified_entries"])
        self.assertEqual(evidence["historical_verified_entries"], 78)
        entries = {entry["name"]: entry["sha256"] for entry in evidence["artifacts"]}
        for digest in entries.values():
            self.assertRegex(digest, r"^[a-f0-9]{64}$")
        patches = sorted(path for series in ("candidate-r2", "candidate-r3", "candidate-r3c")
                         for path in (ROOT / "patches" / series).glob("*.patch"))
        self.assertEqual([p.name[:4] for p in patches], [f"{n:04}" for n in range(1, 9)])
        self.assertEqual(entries["scripts/flash_pair.py"],
                         "c6935e0512dd393f4973877579958d722d65596f1f71fcfedd32a845487e8f16")
        for name in (str(p.relative_to(ROOT)) for p in patches):
            self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), entries[name])

    def test_frozen_config_and_licenses(self):
        config = set((ROOT / "profiles/a01q/r3c.config").read_text().splitlines())
        for key in ("MODULE_SIG_FORCE", "MODVERSIONS", "CGROUP_DEVICE", "CGROUP_PIDS"):
            self.assertIn(f"CONFIG_{key}=y", config)
        self.assertIn("# CONFIG_MODULE_FORCE_LOAD is not set", config)
        self.assertIn('CONFIG_MODULE_SIG_KEY=""', config)
        self.assertIn('CONFIG_SYSTEM_TRUSTED_KEYS=""', config)
        self.assertIn("Version 2", (ROOT / "kernel/COPYING").read_text())
        self.assertIn("Version 2", (ROOT / "kernel/KernelSU/kernel/LICENSE").read_text())
        self.assertIn("Version 3", (ROOT / "kernel/KernelSU/LICENSE").read_text())

    def test_unredistributed_inputs_are_absent(self):
        kernel = ROOT / "kernel"
        inputs = json.loads((ROOT / "profiles/a01q/local-inputs.json").read_text())
        self.assertEqual(sum(item["required_for_r3c"] for item in inputs), 15)
        for entry in inputs:
            path = kernel / entry["path"]
            self.assertTrue(path.resolve().is_relative_to(kernel))
            self.assertRegex(entry["sha256"], r"^[a-f0-9]{64}$")
            self.assertFalse(path.exists())
            self.assertFalse(path.is_symlink())

    def test_approved_asset_requires_pinned_content(self):
        name = "Documentation/logo.gif"
        path = ROOT / "kernel" / name
        relative = path.relative_to(ROOT)
        kernel = ROOT / "kernel"
        digest = sha256(path.read_bytes()).hexdigest()
        self.assertTrue(check_kernel_path(path, relative, kernel, {name: digest}, set()))
        self.assertFalse(check_kernel_path(path, relative, kernel, {name: "0" * 64}, set()))
        self.assertFalse(check_kernel_path(path, relative, kernel, {}, {name}))
