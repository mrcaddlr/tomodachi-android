"""Crash-recovery regression tests for in-place data-pack updates."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "app/src/main/assets/nx2a/payload/baseline/update_pack.py"
SPEC = importlib.util.spec_from_file_location("nx2a_update_pack", SOURCE)
UPDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE)


class UpdatePackRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="nx2a-update-recovery-")
        self.root = Path(self.temp.name)
        self.pack = self.root / "game-data"
        self.backup = self.root / "game-data.update.previous"
        self.stage = self.root / "game-data.update.partial"

    def tearDown(self):
        self.temp.cleanup()

    def make_pack(self, path):
        path.mkdir(parents=True)
        (path / "RomFS").mkdir()
        (path / "mods").mkdir()
        (path / "baseline").mkdir()
        (path / "mods" / "main").write_bytes(b"arm64 main")
        (path / "baseline" / "metadata.bin").write_bytes(b"metadata")
        (path / "baseline" / "nca_header.bin").write_bytes(b"\x00" * 0xC00)
        (path / "baseline" / "extents.json").write_text(
            json.dumps({
                "format": 2,
                "rawSize": 1,
                "nca": {"titleId": "010051F0207B2000"}
            }),
            encoding="utf-8",
        )
        (path / "nx2a-data.json").write_text(
            json.dumps({"title_id": "010051F0207B2000"}), encoding="utf-8"
        )
        return path

    def make_legacy_pack(self, path):
        path.mkdir(parents=True)
        (path / "RomFS").mkdir()
        (path / "mods").mkdir()
        (path / "mods" / "main").write_bytes(b"legacy main")
        (path / "nx2a-data.json").write_text(
            json.dumps({"title_id": "010051F0207B2000"}), encoding="utf-8"
        )
        return path

    def test_legacy_playable_pack_is_recognized_but_not_update_ready(self):
        self.make_legacy_pack(self.pack)
        self.assertTrue(UPDATE._has_basic_pack_manifest(self.pack))
        self.assertFalse(UPDATE._has_pack_manifest(self.pack))

    def test_recovery_preserves_legacy_pack_without_calling_it_corrupt(self):
        self.make_legacy_pack(self.pack)
        result = UPDATE.recover_interrupted_update(self.pack)
        self.assertIn("no complete update baseline", result)
        self.assertTrue((self.pack / "mods" / "main").is_file())
        self.assertTrue((self.pack / "nx2a-data.json").is_file())

    def test_update_explains_that_legacy_pack_needs_one_new_baseline(self):
        self.make_legacy_pack(self.pack)
        with self.assertRaisesRegex(ValueError, "no compatible update baseline"):
            UPDATE.main([
                "--data-pack", str(self.pack),
                "--update", str(self.root / "update.nsp"),
                "--keys", str(self.root / "prod.keys"),
            ])


    def test_manifest_alone_is_not_a_complete_pack(self):
        self.pack.mkdir()
        (self.pack / "nx2a-data.json").write_text(
            '{"title_id":"010051F0207B2000"}', encoding="utf-8"
        )
        self.assertFalse(UPDATE._has_pack_manifest(self.pack))

    def test_updated_romfs_overlay_preserves_nonconflicting_user_files(self):
        existing = self.root / "existing-romfs"
        updated = self.root / "updated-romfs"
        staged = self.root / "staged-romfs"
        (existing / "user-mods").mkdir(parents=True)
        updated.mkdir(parents=True)
        (existing / "user-mods" / "custom.bin").write_bytes(b"user mod")
        (existing / "shared.bin").write_bytes(b"old game file")
        (updated / "shared.bin").write_bytes(b"updated game file")
        (updated / "new-game-file.bin").write_bytes(b"new file")

        UPDATE.copy_tree_linked(existing, staged)
        UPDATE.copy_tree_linked(updated, staged)

        self.assertEqual((staged / "user-mods" / "custom.bin").read_bytes(), b"user mod")
        self.assertEqual((staged / "shared.bin").read_bytes(), b"updated game file")
        self.assertEqual((staged / "new-game-file.bin").read_bytes(), b"new file")


    def test_complete_pack_is_recognized(self):
        self.make_pack(self.pack)
        self.assertTrue(UPDATE._has_pack_manifest(self.pack))

    def test_symlinked_manifest_is_not_recognized(self):
        self.pack.mkdir()
        (self.pack / "RomFS").mkdir()
        (self.pack / "mods").mkdir()
        (self.pack / "baseline").mkdir()
        (self.pack / "mods" / "main").write_bytes(b"main")
        (self.pack / "baseline" / "metadata.bin").write_bytes(b"metadata")
        (self.pack / "baseline" / "nca_header.bin").write_bytes(b"\x00" * 0xC00)
        (self.pack / "baseline" / "extents.json").write_text(
            json.dumps({"format": 2, "rawSize": 1, "nca": {"titleId": "010051F0207B2000"}}),
            encoding="utf-8",
        )
        external = self.root / "outside.json"
        external.write_text('{"title_id":"010051F0207B2000"}', encoding="utf-8")
        (self.pack / "nx2a-data.json").symlink_to(external)
        self.assertFalse(UPDATE._has_pack_manifest(self.pack))

    def test_missing_primary_restores_previous_pack_and_discards_partial(self):
        self.make_pack(self.backup)
        self.stage.mkdir()
        (self.stage / "incomplete").write_text("partial")
        result = UPDATE.recover_interrupted_update(self.pack)
        self.assertIn("restored previous", result)
        self.assertTrue(UPDATE._has_pack_manifest(self.pack))
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.stage.exists())

    def test_invalid_primary_is_preserved_before_previous_pack_is_restored(self):
        self.pack.mkdir()
        (self.pack / "broken.txt").write_text("keep for inspection")
        self.make_pack(self.backup)
        UPDATE.recover_interrupted_update(self.pack)
        self.assertTrue(UPDATE._has_pack_manifest(self.pack))
        self.assertTrue((self.root / "game-data.update.incomplete" / "broken.txt").is_file())

    def test_valid_primary_allows_stale_backup_cleanup(self):
        self.make_pack(self.pack)
        self.make_pack(self.backup)
        self.stage.mkdir()
        UPDATE.recover_interrupted_update(self.pack)
        self.assertTrue(UPDATE._has_pack_manifest(self.pack))
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.stage.exists())

    def test_update_romfs_merge_preserves_user_files_and_replaces_official_files(self):
        current = self.pack / "RomFS"
        current.mkdir(parents=True)
        (current / "user-added.cfg").write_text("user setting", encoding="utf-8")
        (current / "official.dat").write_text("old game data", encoding="utf-8")
        (current / "file-becomes-directory").write_text("user file", encoding="utf-8")
        (current / "directory-becomes-file").mkdir()
        (current / "directory-becomes-file" / "user-file.txt").write_text("user file", encoding="utf-8")
        outside = self.root / "outside.txt"
        outside.write_text("outside remains unchanged", encoding="utf-8")
        (current / "symlink-collision").symlink_to(outside)
        updated = self.root / "updated-romfs"
        updated.mkdir()
        (updated / "official.dat").write_text("new game data", encoding="utf-8")
        (updated / "file-becomes-directory").mkdir()
        (updated / "file-becomes-directory" / "official-file.txt").write_text("official directory", encoding="utf-8")
        (updated / "directory-becomes-file").write_text("official file", encoding="utf-8")
        (updated / "symlink-collision").write_text("official replacement", encoding="utf-8")

        UPDATE.copy_tree_linked(updated, current, merge=True)

        self.assertEqual((current / "user-added.cfg").read_text(encoding="utf-8"), "user setting")
        self.assertEqual((current / "official.dat").read_text(encoding="utf-8"), "new game data")
        self.assertEqual((current / "file-becomes-directory" / "official-file.txt").read_text(encoding="utf-8"), "official directory")
        self.assertEqual((current / "directory-becomes-file").read_text(encoding="utf-8"), "official file")
        self.assertFalse((current / "symlink-collision").is_symlink())
        self.assertEqual((current / "symlink-collision").read_text(encoding="utf-8"), "official replacement")
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside remains unchanged")


    def test_saved_code_patch_path_must_stay_inside_the_data_pack(self):
        self.make_pack(self.pack)
        patch = self.pack / "patches" / "main.patch"
        patch.parent.mkdir()
        patch.write_bytes(b"patch")
        self.assertEqual(UPDATE.safe_pack_path(self.pack, "patches/main.patch"), patch.resolve())
        with self.assertRaises(ValueError):
            UPDATE.safe_pack_path(self.pack, "../outside.patch")
        with self.assertRaises(ValueError):
            UPDATE.safe_pack_path(self.pack, str((self.root / "outside.patch").resolve()))

    def test_saved_code_patch_symlink_cannot_escape_the_data_pack(self):
        self.make_pack(self.pack)
        outside = self.root / "outside.patch"
        outside.write_bytes(b"outside")
        patches = self.pack / "patches"
        patches.mkdir()
        (patches / "escape.patch").symlink_to(outside)
        with self.assertRaises(ValueError):
            UPDATE.safe_pack_path(self.pack, "patches/escape.patch")


    def test_unrecognized_primary_and_backup_are_preserved(self):
        self.pack.mkdir()
        self.backup.mkdir()
        self.stage.mkdir()
        with self.assertRaises(RuntimeError):
            UPDATE.recover_interrupted_update(self.pack)
        self.assertTrue(self.pack.exists())
        self.assertTrue(self.backup.exists())
        self.assertTrue(self.stage.exists())


if __name__ == "__main__":
    unittest.main()
