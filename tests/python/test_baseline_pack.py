"""Regression tests for compact, reconstructable update baselines."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "app/src/main/assets/nx2a/payload/baseline"
sys.path.insert(0, str(BASELINE))
from baseline_pack import BaselinePackError, pack_baseline, reconstruct_baseline  # noqa: E402


class BaselinePackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="nx2a-baseline-")
        self.root = Path(self.temp.name)
        self.extracted = self.root / "extracted"
        self.original = self.root / "original-romfs"
        self.merged = self.root / "merged-romfs"
        self.pack = self.root / "pack"
        for path in (self.extracted, self.original, self.merged, self.pack):
            path.mkdir()
        (self.extracted / "metadata.bin").write_bytes(b"meta")
        (self.extracted / "nca_header.bin").write_bytes(b"\x00" * 0xC00)
        for path in (self.original, self.merged):
            (path / "same.bin").write_bytes(b"abc")
        (self.original / "changed.bin").write_bytes(b"old")
        (self.merged / "changed.bin").write_bytes(b"new")
        packed_romfs = self.pack / "RomFS"
        packed_romfs.mkdir()
        (packed_romfs / "same.bin").write_bytes(b"abc")
        (packed_romfs / "changed.bin").write_bytes(b"new")
        self.mapping = {
            "format": 2,
            "rawSize": 10,
            "nca": {
                "sectionOffset": 0xC00,
                "sectionIndex": 0,
                "titleId": "010051F0207B2000",
            },
            "metadata": [{"rawOffset": 0, "length": 4, "offset": 0}],
            "files": [
                {"rawOffset": 4, "length": 3, "path": "same.bin"},
                {"rawOffset": 7, "length": 3, "path": "changed.bin"},
            ],
        }
        self.write_mapping()

    def tearDown(self):
        self.temp.cleanup()

    def write_mapping(self):
        (self.extracted / "extents.json").write_text(
            json.dumps(self.mapping), encoding="utf-8"
        )

    def test_reuses_unchanged_romfs_and_stores_only_changed_base_file(self):
        result = pack_baseline(self.extracted, self.original, self.merged, self.pack)
        mapping = json.loads((self.pack / "baseline" / "extents.json").read_text())
        self.assertEqual(result["reusedFiles"], 1)
        self.assertEqual(result["copiedFiles"], 1)
        self.assertEqual(mapping["files"][0]["source"], "RomFS/same.bin")
        self.assertEqual(mapping["files"][1]["source"], "baseline/files/changed.bin")
        self.assertFalse((self.pack / "baseline" / "files" / "same.bin").exists())
        self.assertTrue((self.pack / "baseline" / "files" / "changed.bin").is_file())

    def test_reconstructed_raw_section_matches_original_bytes(self):
        pack_baseline(self.extracted, self.original, self.merged, self.pack)
        output = self.root / "reconstructed.bin"
        reconstruct_baseline(self.pack, output)
        self.assertEqual(output.read_bytes(), b"metaabcold")

    def test_rejects_path_traversal_before_copying_any_file(self):
        self.mapping["files"][0]["path"] = "../outside.bin"
        self.write_mapping()
        with self.assertRaises(BaselinePackError):
            pack_baseline(self.extracted, self.original, self.merged, self.pack)
        self.assertFalse((self.pack / "baseline" / "files").exists())

    def test_rejects_gaps_in_the_raw_section(self):
        self.mapping["files"][0]["rawOffset"] = 5
        self.write_mapping()
        with self.assertRaises(BaselinePackError):
            pack_baseline(self.extracted, self.original, self.merged, self.pack)

    def test_rejects_duplicate_file_paths(self):
        self.mapping["files"][1]["path"] = "same.bin"
        self.write_mapping()
        with self.assertRaises(BaselinePackError):
            pack_baseline(self.extracted, self.original, self.merged, self.pack)

    def test_rejects_wrong_sized_nca_header(self):
        (self.extracted / "nca_header.bin").write_bytes(b"short")
        with self.assertRaises(BaselinePackError):
            pack_baseline(self.extracted, self.original, self.merged, self.pack)


if __name__ == "__main__":
    unittest.main()
