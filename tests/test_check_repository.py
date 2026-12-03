import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.check_repository import check_files, check_version, valid_commit_header


class CommitHeaderTests(unittest.TestCase):
    def test_accepts_scope_breaking_marker_and_unicode(self):
        for header in ("docs: revise guide", "feat(kernel)!: change configuração", "fix: repair boot"):
            with self.subTest(header=header):
                self.assertTrue(valid_commit_header(header))

    def test_rejects_unconventional_empty_and_multiline_headers(self):
        for header in ("Initial commit", "docs: ", "docs(): change guide", "fix: one\ntwo"):
            with self.subTest(header=header):
                self.assertFalse(valid_commit_header(header))


class VersionTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.write("VERSION", "0.0.1\n")
        self.write("CHANGELOG.md", "## [Unreleased]\n\n### Planned version: 0.0.1\n")

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def test_accepts_planned_version_without_tag(self):
        self.assertEqual(check_version(self.root), [])

    def test_accepts_dated_snapshot_without_tag(self):
        self.write("VERSION", "0.3.0-r3c\n")
        self.write("CHANGELOG.md", "## [0.3.0-r3c] - 2026-12-03\n")
        self.assertEqual(check_version(self.root), [])
        self.write("VERSION", "0.3.0-rc.01\n")
        self.assertTrue(check_version(self.root))

    def test_rejects_tag_without_dated_entry(self):
        self.assertTrue(check_version(self.root, "v0.0.1"))

    def test_rejects_tag_that_does_not_match_version(self):
        self.write("CHANGELOG.md", "## [0.0.1] - 2026-11-27\n")
        self.assertTrue(check_version(self.root, "v0.0.2"))

    def test_accepts_matching_tag_and_dated_entry(self):
        self.write("CHANGELOG.md", "## [0.0.1] - 2026-11-27\n")
        self.assertEqual(check_version(self.root, "v0.0.1"), [])

    def test_rejects_invalid_date_and_leading_zero(self):
        self.write("CHANGELOG.md", "## [0.0.1] - 2026-02-31\n")
        self.assertTrue(check_version(self.root))
        self.write("VERSION", "0.00.1\n")
        self.assertTrue(check_version(self.root))

    def test_rejects_planned_entry_outside_unreleased(self):
        self.write("CHANGELOG.md", "## [Unreleased]\n\n## Other\n\n### Planned version: 0.0.1\n")
        self.assertTrue(check_version(self.root))

    def test_rejects_planned_and_released_entries_for_same_version(self):
        self.write(
            "CHANGELOG.md",
            "## [Unreleased]\n\n### Planned version: 0.0.1\n\n## [0.0.1] - 2026-11-27\n",
        )
        self.assertTrue(check_version(self.root))


class PublicFileTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()

    @patch("scripts.check_repository.git_paths")
    def test_accepts_utf8_text(self, git_paths):
        (self.root / "README.md").write_text("Documentação\n", encoding="utf-8")
        git_paths.side_effect = [[], [Path("README.md")]]
        self.assertEqual(check_files(self.root), [])

    @patch("scripts.check_repository.git_paths")
    def test_rejects_ignored_tracked_paths_even_if_text(self, git_paths):
        (self.root / "synthetic.img").write_text("synthetic", encoding="utf-8")
        git_paths.return_value = [Path("synthetic.img")]
        self.assertIn("1 tracked path(s) match repository ignore rules.", check_files(self.root))

    @patch("scripts.check_repository.git_paths")
    def test_rejects_binary_content_even_if_path_is_not_ignored(self, git_paths):
        (self.root / "synthetic.md").write_bytes(b"data\0")
        git_paths.side_effect = [[], [Path("synthetic.md")]]
        self.assertIn("1 path(s) are missing, unreadable, or not regular UTF-8 text.", check_files(self.root))
