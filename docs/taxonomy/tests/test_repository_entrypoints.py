"""Smoke-test repository defaults without replacing data or saved reports."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import build_taxonomy_explorer as explorer
from src import build_validation_app as validation
from src import taxonomy_converter as converter
from src import test_normalizer as normalizer


ROOT = Path(__file__).resolve().parents[1]


class RepositoryEntrypointsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "taxonomy", self.root / "taxonomy")
        # A misleading sidecar must never override or duplicate a version.
        (self.root / "taxonomy" / "taxonomy_v999_change_map.csv").write_text(
            "Previous attribute,Revised attribute\nold,new\n"
        )

    def test_explorer_selects_taxonomy_not_sidecar(self):
        with patch.object(explorer, "PROJECT_ROOT", self.root), patch(
            "sys.argv", ["explorer"]
        ):
            explorer.main()
        html = (self.root / "reports" / "taxonomy_explorer.html").read_text()
        self.assertIn("taxonomy_v8.csv", html)
        self.assertIn("Privacy protection", html)
        self.assertNotIn("taxonomy_v999_change_map.csv", html)

    def test_validation_uses_moved_scenarios_and_excludes_sidecars(self):
        with patch.object(validation, "PROJECT_ROOT", self.root), patch(
            "sys.argv", ["validation"]
        ):
            validation.main()
        self.assertTrue((self.root / "reports" / "taxonomy_validation.html").exists())
        self.assertFalse((self.root / "reports" / "taxonomy_explorer_v999.html").exists())
        html = (self.root / "reports" / "taxonomy_explorer_v8.html").read_text()
        self.assertIn("Privacy protection", html)

    def test_converter_uses_legacy_source_in_taxonomy_directory(self):
        with patch.object(converter, "PROJECT_ROOT", self.root):
            result = converter.convert()
        self.assertTrue(result["dimensions"])
        self.assertTrue((self.root / "data" / "taxonomy.yaml").exists())

    def test_normalizer_reads_relocated_input_without_touching_saved_data(self):
        self.assertEqual(
            normalizer.INPUT_CSV, ROOT / "taxonomy" / "other sources" / "tests.csv"
        )
        output = self.root / "data"
        with patch.object(normalizer, "OUTPUT_DIR", output), patch.object(
            normalizer, "NORMALIZED_CSV", output / "normalized_tests.csv"
        ), patch.object(normalizer, "CONSTRUCTS_CSV", output / "canonical_constructs.csv"):
            normalizer.main()
        self.assertTrue((output / "normalized_tests.csv").exists())
        self.assertTrue((output / "canonical_constructs.csv").exists())


if __name__ == "__main__":
    unittest.main()
