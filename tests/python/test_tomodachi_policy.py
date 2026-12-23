"""Tests for the single-title Tomodachi build policy."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBGUI = ROOT / "app/src/main/assets/nx2a/payload/webgui"
sys.path.insert(0, str(WEBGUI))

from tomodachi_policy import (  # noqa: E402
    ANDROID_PACKAGE,
    GAME_BUILD,
    GAME_NAME,
    TITLE_ID,
    folder_signature,
    is_supported_title,
    mismatch_message,
)


class TomodachiPolicyTests(unittest.TestCase):
    def test_accepts_only_exact_title_supported_profile_and_update(self):
        good = {"title_id": TITLE_ID.lower(), "supported": True, "pack": GAME_BUILD}
        self.assertTrue(is_supported_title(good))
        self.assertFalse(is_supported_title({**good, "title_id": "0100000000010000"}))
        self.assertFalse(is_supported_title({**good, "pack": "v0"}))
        self.assertFalse(is_supported_title({**good, "supported": False}))
        self.assertFalse(is_supported_title({"title_id": TITLE_ID}))
        self.assertFalse(is_supported_title(None))

    def test_mismatch_message_identifies_expected_and_detected_title_and_build(self):
        message = mismatch_message({"title_id": "0100000000010000", "pack": "v0"})
        self.assertIn(GAME_NAME, message)
        self.assertIn(TITLE_ID, message)
        self.assertIn(GAME_BUILD, message)
        self.assertIn("0100000000010000", message)

    def test_game_package_is_the_upstream_package(self):
        self.assertEqual(ANDROID_PACKAGE, "org.nx2a.tomodachilifelivingthedream")

    def test_folder_signature_changes_when_nested_dump_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "romfs"
            nested.mkdir()
            dump = nested / "base.nsp"
            dump.write_bytes(b"base")
            before = folder_signature(root)
            dump.write_bytes(b"base plus update")
            after = folder_signature(root)
            self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
