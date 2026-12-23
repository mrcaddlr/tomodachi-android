"""Regression tests for the bundled payload."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "app/src/main/assets/nx2a/payload/webgui/server.py"

def load_server():
    os.environ.setdefault("NX2A_REPO", str(Path(tempfile.gettempdir()) / "nx2a-test-repo"))
    sys.path.insert(0, str(SERVER.parent.parent))
    spec = importlib.util.spec_from_file_location("nx2a_server", SERVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

class RemovePathsTests(unittest.TestCase):
    """/api/rm must never delete outside allowed storage through symlinks."""
    @classmethod
    def setUpClass(cls):
        cls.server = load_server()
        cls.base = Path(tempfile.mkdtemp(prefix="nx2a-rm-"))
        cls.victim = cls.base / "victim"
        cls.victim.mkdir()
        (cls.victim / "keep.txt").write_text("keep")
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)
    def test_symlinked_parent_cannot_reach_outside_allowed_areas(self):
        link = self.base / "link"
        link.symlink_to(self.victim)
        result = self.server.remove_paths([str(link / "keep.txt")])
        self.assertEqual(result[0][1], "not allowed")
        self.assertTrue((self.victim / "keep.txt").exists())
    def test_symlink_target_survives_a_removal_attempt(self):
        link = self.base / "plain-link"
        link.symlink_to(self.victim)
        self.server.remove_paths([str(link)])
        self.assertTrue((self.victim / "keep.txt").exists())
    def test_storage_roots_and_app_files_are_protected(self):
        for path in ("/", "/root", "/sdcard", "/storage", "/root/.config/nx2android"):
            with self.subTest(path=path):
                self.assertEqual(self.server.remove_paths([path])[0][1], "not allowed")
    def test_paths_outside_allowed_prefixes_are_refused(self):
        self.assertEqual(self.server.remove_paths(["/etc/passwd"])[0][1], "not allowed")
        self.assertEqual(self.server.remove_paths(["/tmp/../etc/passwd"])[0][1], "not allowed")

class WorkCleanupTests(unittest.TestCase):
    """Successful builds must retain final APKs and data packs during cleanup."""

    def setUp(self):
        self.server = load_server()
        self.root = Path(tempfile.mkdtemp(prefix="nx2a-clean-"))
        self.original_games = self.server.GAMES
        self.server.GAMES = self.root / "games"
        self.build = self.server.GAMES / "tomodachi" / "tomodachi_build"
        self.build.mkdir(parents=True)

    def tearDown(self):
        self.server.GAMES = self.original_games
        shutil.rmtree(self.root, ignore_errors=True)

    def test_cleanup_prunes_temporary_files_but_keeps_apk_and_data_pack(self):
        (self.build / "intermediate.bin").write_bytes(b"temporary")
        apk = self.build / "Tomodachi.apk"
        apk.write_bytes(b"finished apk")
        data = self.build / "Tomodachi-data"
        data.mkdir()
        (data / "nx2a-data.json").write_text('{"title_id":"010051F0207B2000"}', encoding="utf-8")
        (data / "RomFS").mkdir()
        (data / "RomFS" / "game.bin").write_bytes(b"finished data")

        freed = self.server.clean_work()

        self.assertGreater(freed, 0)
        self.assertTrue(apk.is_file())
        self.assertTrue((data / "nx2a-data.json").is_file())
        self.assertTrue((data / "RomFS" / "game.bin").is_file())
        self.assertFalse((self.build / "intermediate.bin").exists())

    def test_cleanup_keeps_outputs_nested_below_temporary_subdirectories(self):
        nested = self.build / "work" / "final"
        nested.mkdir(parents=True)
        apk = nested / "Tomodachi.apk"
        apk.write_bytes(b"finished apk")
        (self.build / "work" / "throwaway.bin").write_bytes(b"temporary")

        self.server.clean_work()

        self.assertTrue(apk.is_file())
        self.assertFalse((self.build / "work" / "throwaway.bin").exists())

    def test_work_inventory_separates_final_output_size_from_temporary_size(self):
        (self.build / "temporary.bin").write_bytes(b"12345")
        apk = self.build / "Tomodachi.apk"
        apk.write_bytes(b"123456789")

        inventory = self.server.work_inventory()

        self.assertEqual(inventory["outputs_bytes"], apk.stat().st_size)
        self.assertEqual(inventory["bytes"], 5)
        self.assertIn("Tomodachi.apk", inventory["outputs"])


class NormPathTests(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
    def test_emulated_storage_maps_to_sdcard(self):
        self.assertEqual(self.server.norm_path("/storage/emulated/0/Switch"), "/sdcard/Switch")
        self.assertEqual(self.server.norm_path("/storage/self/primary/x"), "/sdcard/x")
    def test_unrelated_paths_are_unchanged(self):
        self.assertEqual(self.server.norm_path("/storage/1234-ABCD/games"), "/storage/1234-ABCD/games")
        self.assertEqual(self.server.norm_path("/sdcardx/y"), "/sdcardx/y")

class RendererDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
        self.root = Path(tempfile.mkdtemp(prefix="nx2a-renderer-"))
        self.pack = self.root / "TomodachiLife-data"
        self.pack.mkdir()
        (self.pack / "nx2a-data.json").write_text(
            '{"package":"org.nx2a.tomodachilifelivingthedream"}', encoding="utf-8"
        )

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def configure(self, enabled):
        return self.server.configure_renderer_diagnostics(
            str(self.pack), enabled, allowed_roots=[self.root]
        )

    def test_capture_adds_only_one_pass_trace_and_preserves_other_settings(self):
        (self.pack / "env.txt").write_text(
            "# existing profile settings\nDM_VK_SR=1\nDM_VK_TRACE_PASS=4\n", encoding="utf-8"
        )
        result = self.configure(True)
        content = (self.pack / "env.txt").read_text(encoding="utf-8")
        self.assertTrue(result["ok"])
        self.assertEqual(content.count("DM_VK_TRACE_PASS="), 2)
        self.assertIn("DM_VK_TRACE_PASS=4\n", content)
        self.assertIn("DM_VK_TRACE_PASS=-2\n", content)
        self.assertIn("DM_VK_SR=1\n", content)
        self.assertIn("# existing profile settings\n", content)

    def test_capture_is_idempotent(self):
        self.configure(True)
        result = self.configure(True)
        self.assertFalse(result["changed"])
        self.assertEqual((self.pack / "env.txt").read_text().count("DM_VK_TRACE_PASS="), 1)

    def test_disable_removes_only_renderer_capture(self):
        (self.pack / "env.txt").write_text(
            "DM_VK_SR=1\nDM_VK_TRACE_PASS=4\n# Tomodachi Android renderer capture\nDM_VK_TRACE_PASS=-2\nDM_VK_DRIVER=auto\n", encoding="utf-8"
        )
        result = self.configure(False)
        content = (self.pack / "env.txt").read_text(encoding="utf-8")
        self.assertTrue(result["ok"])
        self.assertNotIn("DM_VK_TRACE_PASS=-2", content)
        self.assertIn("DM_VK_TRACE_PASS=4\n", content)
        self.assertIn("DM_VK_SR=1\n", content)
        self.assertIn("DM_VK_DRIVER=auto\n", content)

    def test_wrong_package_is_rejected_without_writing(self):
        (self.pack / "nx2a-data.json").write_text('{"package":"other.game"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.configure(True)
        self.assertFalse((self.pack / "env.txt").exists())

    def test_symlinked_manifest_and_env_file_are_rejected(self):
        manifest = self.pack / "nx2a-data.json"
        manifest.unlink()
        outside = self.root / "outside.json"
        outside.write_text('{"package":"org.nx2a.tomodachilifelivingthedream"}', encoding="utf-8")
        manifest.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.configure(True)
        manifest.unlink()
        manifest.write_text('{"package":"org.nx2a.tomodachilifelivingthedream"}', encoding="utf-8")
        env = self.pack / "env.txt"
        env.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.configure(True)

    def test_path_outside_shared_storage_root_is_rejected(self):
        with self.assertRaises(ValueError):
            self.server.configure_renderer_diagnostics(str(self.pack), True, allowed_roots=[self.root / 'outside-root'])

if __name__ == "__main__":
    unittest.main()
