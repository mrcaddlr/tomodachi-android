"""Regression tests for the bundled payload."""
import importlib.util
import os
import shutil
import signal
import sys
import tempfile
import time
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

class JobLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
        self.root = Path(tempfile.mkdtemp(prefix="nx2a-job-"))
        self.original_repo = self.server.REPO
        self.server.REPO = self.root
        (self.root / "porter").mkdir()
        (self.root / "porter" / "cli.py").write_text("# test stub", encoding="utf-8")
        self.server.CANCEL.clear()
        self.server.JOB.update(
            p=None, lines=[], done=True, code=None, failure="", kind="",
            stage="", frac=None, seq=self.server.JOB.get("seq", 0),
            starting=False, started_at=0, keep=False, fps60=False,
        )

    def tearDown(self):
        process = self.server.JOB.get("p")
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        self.server.CANCEL.clear()
        self.server.REPO = self.original_repo
        shutil.rmtree(self.root, ignore_errors=True)

    def wait_for_job(self, timeout=8):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.server.JOB.get("done"):
                return
            time.sleep(0.05)
        self.fail("build worker did not finish before the test timeout")

    def test_worker_captures_output_and_returns_success(self):
        started = self.server.start_job(
            [sys.executable, "-c", "print('job output')"], kind="test"
        )
        self.assertTrue(started)
        self.wait_for_job()
        self.assertEqual(self.server.JOB["code"], 0)
        self.assertIn("job output", self.server.JOB["lines"])

    def test_cancelled_process_is_reaped_and_reported_as_failure(self):
        started = self.server.start_job(
            [sys.executable, "-c", "import time; print('started', flush=True); time.sleep(20)"],
            kind="test",
        )
        self.assertTrue(started)
        deadline = time.time() + 5
        process = None
        while time.time() < deadline:
            process = self.server.JOB.get("p")
            if process is not None:
                break
            time.sleep(0.02)
        self.assertIsNotNone(process, "porter process was not started")
        self.server.CANCEL.set()
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.wait_for_job()
        self.assertNotEqual(self.server.JOB["code"], 0)
        self.assertTrue(process.poll() is not None)


class StageFolderTests(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
        self.root = Path(tempfile.mkdtemp(prefix="nx2a-stage-"))
        self.source = self.root / "source"
        self.source.mkdir()
        self.original_games = self.server.GAMES
        self.original_path = self.server.Path
        self.server.GAMES = self.root / "games"

        source_dir = self.source

        class ExternalPath:
            def __init__(self, raw):
                self.raw = str(raw)
            def __str__(self):
                return self.raw
            @property
            def name(self):
                return "test-game"
            def resolve(self):
                return source_dir.resolve()
            def iterdir(self):
                return source_dir.iterdir()

        def mapped_path(raw):
            if str(raw) == "/sdcard/test-game":
                return ExternalPath(raw)
            return self.original_path(raw)

        self.server.Path = mapped_path

    def tearDown(self):
        self.server.Path = self.original_path
        self.server.GAMES = self.original_games
        shutil.rmtree(self.root, ignore_errors=True)

    def test_shared_storage_game_files_are_staged_as_refreshable_symlinks(self):
        dump = self.source / "game.nsp"
        dump.write_bytes(b"first version")
        (self.source / "readme.txt").write_text("not a game file", encoding="utf-8")

        staged = Path(self.server.stage_folder("/sdcard/test-game"))
        link = staged / "game.nsp"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), dump.resolve())
        self.assertFalse((staged / "readme.txt").exists())

        stale = staged / "removed.xci"
        stale.symlink_to(self.root / "missing.xci")
        dump.write_bytes(b"updated version")
        self.server.stage_folder("/sdcard/test-game")

        self.assertFalse(stale.is_symlink())
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.read_bytes(), b"updated version")

    def test_symlinked_internal_staging_folder_is_rejected(self):
        import hashlib
        source_id = hashlib.sha256(str(self.source.resolve()).encode("utf-8")).hexdigest()[:10]
        self.server.GAMES.mkdir(parents=True)
        outside = self.root / "outside"
        outside.mkdir()
        staged = self.server.GAMES / f"test-game-{source_id}"
        staged.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.server.stage_folder("/sdcard/test-game")


    def test_game_folder_requires_supported_game_files(self):
        empty = self.root / "empty"
        empty.mkdir()
        (empty / "notes.txt").write_text("not a game dump", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.server.check_game_folder(str(empty))
        (empty / "game.nsp").write_bytes(b"test")
        self.assertEqual(self.server.check_game_folder(str(empty)), str(empty))


class DeviceGraphicsInfoTests(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
        self.saved = {
            key: os.environ.get(key)
            for key in ("NX2A_DEVICE_GPU", "NX2A_DEVICE_SOC", "NX2A_DEVICE_MODEL",
                        "NX2A_ANDROID_API", "NX2A_DEVICE_ABI")
        }

    def tearDown(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_adreno_750_is_classified_as_adreno_7xx(self):
        os.environ.update(
            NX2A_DEVICE_GPU="Adreno (TM) 750",
            NX2A_DEVICE_SOC="Snapdragon 8 Gen 3",
            NX2A_DEVICE_MODEL="Test phone",
            NX2A_ANDROID_API="36",
            NX2A_DEVICE_ABI="arm64-v8a",
        )
        info = self.server.device_graphics_info()
        self.assertEqual(info["family"], "Adreno 7xx")
        self.assertTrue(info["turnip_supported"])
        self.assertEqual(info["soc"], "Snapdragon 8 Gen 3")
        self.assertEqual(info["abi"], "arm64-v8a")

    def test_adreno_8xx_is_not_misclassified_as_a_supported_turnip_family(self):
        os.environ["NX2A_DEVICE_GPU"] = "Adreno 830"
        info = self.server.device_graphics_info()
        self.assertEqual(info["family"], "Adreno 8xx")
        self.assertFalse(info["turnip_supported"])

    def test_mali_uses_the_vendor_driver_family(self):
        os.environ["NX2A_DEVICE_GPU"] = "Mali-G720"
        info = self.server.device_graphics_info()
        self.assertEqual(info["family"], "Mali")
        self.assertFalse(info["turnip_supported"])

    def test_known_game_override_requires_an_installed_driver(self):
        os.environ["NX2A_DEVICE_GPU"] = "Adreno 750"
        self.server.profile_vulkan_driver = lambda info: ""
        self.server.cfg = lambda: {"turnip": ""}
        result = self.server.auto_driver_for_game({"title_id": "010051F0207B2000"})
        self.assertEqual(result["driver"], "")
        self.assertIn("Install a compatible Turnip driver", result["reason"])

    def test_known_game_override_uses_only_an_existing_configured_driver(self):
        os.environ["NX2A_DEVICE_GPU"] = "Adreno 750"
        self.server.profile_vulkan_driver = lambda info: ""
        driver = self.root_driver()
        self.server.cfg = lambda: {"turnip": str(driver)}
        result = self.server.auto_driver_for_game({"title_id": "010051F0207B2000"})
        self.assertEqual(result["driver"], str(driver))

    def root_driver(self):
        fd, name = tempfile.mkstemp(prefix="nx2a-driver-")
        os.close(fd)
        self.addCleanup(lambda: Path(name).unlink(missing_ok=True))
        return Path(name)

    def test_known_game_override_does_not_force_turnip_on_adreno_8xx(self):
        os.environ["NX2A_DEVICE_GPU"] = "Adreno 830"
        self.server.profile_vulkan_driver = lambda info: ""
        driver = self.root_driver()
        self.server.cfg = lambda: {"turnip": str(driver)}
        result = self.server.auto_driver_for_game({"title_id": "010051F0207B2000"})
        self.assertEqual(result["driver"], "")
        self.assertIn("No verified game-specific override", result["reason"])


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

    def test_capture_adds_pass_and_timestamp_traces_and_preserves_other_settings(self):
        (self.pack / "env.txt").write_text(
            "# existing profile settings\nDM_VK_SR=1\nDM_VK_TRACE_PASS=4\nDM_NVN_TS_CALLER=1920x1080\n",
            encoding="utf-8",
        )
        result = self.configure(True)
        content = (self.pack / "env.txt").read_text(encoding="utf-8")
        self.assertTrue(result["ok"])
        self.assertEqual(content.count("DM_VK_TRACE_PASS="), 2)
        self.assertIn("DM_VK_TRACE_PASS=4\n", content)
        self.assertIn("DM_VK_TRACE_PASS=-2\n", content)
        self.assertEqual(content.count("DM_NVN_TS_CALLER="), 2)
        self.assertIn("DM_NVN_TS_CALLER=0x0\n", content)
        self.assertIn("DM_NVN_TS_CALLER=1920x1080\n", content)
        self.assertIn("DM_VK_SR=1\n", content)
        self.assertIn("# existing profile settings\n", content)

    def test_capture_is_idempotent(self):
        self.configure(True)
        result = self.configure(True)
        self.assertFalse(result["changed"])
        content = (self.pack / "env.txt").read_text()
        self.assertEqual(content.count("DM_VK_TRACE_PASS="), 1)
        self.assertEqual(content.count("DM_NVN_TS_CALLER="), 1)

    def test_disable_removes_only_renderer_capture(self):
        (self.pack / "env.txt").write_text(
            "DM_VK_SR=1\nDM_VK_TRACE_PASS=4\nDM_NVN_TS_CALLER=1280x720\n"
            "# Tomodachi Android renderer capture\nDM_VK_TRACE_PASS=-2\n"
            "# Tomodachi Android GPU timestamp capture\nDM_NVN_TS_CALLER=0x0\nDM_VK_DRIVER=auto\n",
            encoding="utf-8",
        )
        result = self.configure(False)
        content = (self.pack / "env.txt").read_text(encoding="utf-8")
        self.assertTrue(result["ok"])
        self.assertNotIn("DM_VK_TRACE_PASS=-2", content)
        self.assertNotIn("DM_NVN_TS_CALLER=0x0", content)
        self.assertIn("DM_VK_TRACE_PASS=4\n", content)
        self.assertIn("DM_NVN_TS_CALLER=1280x720\n", content)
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
