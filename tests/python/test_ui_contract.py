"""Regression tests for the single-screen Tomodachi island interface."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "app/src/main/java/unknown/none/nx2android/NativeUi.java"
GRADLE = ROOT / "app/build.gradle"
README = ROOT / "README.md"
MAIN_ACTIVITY = ROOT / "app/src/main/java/unknown/none/nx2android/MainActivity.java"
PROOT_SERVICE = ROOT / "app/src/main/java/unknown/none/nx2android/ProotService.java"
SCREENSHOTS = ROOT / ".github/workflows/ui-screenshots.yml"


class TomodachiUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui = UI.read_text(encoding="utf-8")
        cls.gradle = GRADLE.read_text(encoding="utf-8")
        cls.readme = README.read_text(encoding="utf-8")
        cls.main_activity = MAIN_ACTIVITY.read_text(encoding="utf-8")
        cls.proot_service = PROOT_SERVICE.read_text(encoding="utf-8")
        cls.screenshots = SCREENSHOTS.read_text(encoding="utf-8")

    def test_primary_build_screen_contains_the_island_hero_and_simple_flow(self):
        self.assertIn("IslandIllustration", self.ui)
        self.assertIn("Choose game folder", self.ui)
        self.assertIn("Check files and build", self.ui)
        self.assertIn("Your island starts here", self.ui)
        self.assertIn("configureBuildSpeedPicker()", self.ui)
        self.assertIn("selectedGameFolder = path == null ? \"\" : path.trim();", self.ui)
        self.assertIn("applyGameDriverProfile();", self.ui)
        self.assertIn("Everything is ready. Your island is waiting.", self.ui)
        self.assertIn('putString("default_jobs", String.valueOf(jobsCount))', self.ui)

    def test_build_progress_logs_and_outputs_share_the_build_screen(self):
        build_page = self.ui.split("private void buildPort()", 1)[1].split(
            "private final class IslandMenuSpinner", 1
        )[0]
        self.assertIn("buildActivity();", build_page)
        self.assertIn("Build log", self.ui)
        self.assertIn("Your finished game", self.ui)
        self.assertIn(
            "if (currentTaskCard != null) currentTaskCard.setVisibility(running ? View.VISIBLE : View.GONE);",
            self.ui,
        )

    def test_device_tab_dock_and_liquid_glass_are_not_part_of_the_app(self):
        self.assertNotIn("private void buildDevice(", self.ui)
        self.assertNotIn("deviceStatus", self.ui)
        self.assertNotIn("LiquidGlass", self.ui)
        self.assertNotIn("liquidglass", self.gradle.lower())
        self.assertNotIn("addNav(", self.ui)
        self.assertNotIn("updateNav", self.ui)
        self.assertNotIn("dock", self.ui.lower())

    def test_settings_are_not_a_second_advanced_tools_page(self):
        settings = self.ui.split("private void showSettings()", 1)[1].split(
            "private interface SettingChanged", 1
        )[0]
        self.assertNotIn('sectionGroup(body, "Environment")', settings)
        self.assertNotIn('rowText("Parallel jobs"', settings)
        self.assertIn('sectionGroup(body, "Services")', settings)
        self.assertIn('sectionGroup(body, "Appearance")', settings)

    def test_advanced_subpages_return_to_advanced_before_build(self):
        self.assertIn('else if ("advanced".equals(page)) showPage("port");', self.ui)
        self.assertIn('if ("drivers".equals(page) || "setup".equals(page))', self.ui)
        self.assertIn('showPage("advanced");', self.ui)

    def test_advanced_retains_optional_tools_and_setup_access(self):
        advanced = self.ui.split("private void buildAdvanced()", 1)[1].split(
            "private void buildDrivers()", 1
        )[0]
        self.assertIn("Save location", advanced)
        self.assertIn("Optional build settings", advanced)
        self.assertIn("Graphics and drivers", advanced)
        self.assertIn("Build environment", advanced)
        self.assertIn("Update an existing game", advanced)
        self.assertIn("Update game data", advanced)
        self.assertIn("startDataPackUpdate()", self.ui)

    def test_first_run_technical_log_has_a_dedicated_scrollable_viewer(self):
        self.assertIn('toggle.setText("View technical log")', self.main_activity)
        self.assertIn("showTechnicalLogDialog()", self.main_activity)
        self.assertIn("technicalLogDialogScroll.setVerticalScrollBarEnabled(true)", self.main_activity)
        self.assertIn("technicalLogDialogText.setTextIsSelectable(true)", self.main_activity)
        self.assertIn("updateTechnicalLogDialog(snapshot)", self.main_activity)
        self.assertIn("A previous local service is still active.", self.main_activity)
        self.assertIn('setNeutralButton("Copy log"', self.main_activity)
        self.assertNotIn("logLp = new LinearLayout.LayoutParams(-1, 150*p)", self.main_activity)

    def test_local_api_session_survives_service_restarts(self):
        self.assertIn('new File(getFilesDir(), "nx2a-server.token")', self.proot_service)
        self.assertIn("loadOrCreateServerToken()", self.proot_service)
        self.assertIn('saved.matches("[0-9a-f]{48}")', self.proot_service)
        self.assertIn("token = loadOrCreateServerToken();", self.proot_service)
        self.assertIn("isAuthenticatedApiReady()", self.proot_service)
        self.assertIn('connection.setRequestProperty("Cookie", "nx2a=" + token)', self.proot_service)
        self.assertIn("status.has(\"version\") && status.has(\"porter\")", self.proot_service)
        self.assertIn("A local porter service is already using port", self.proot_service)

    def test_local_api_plain_text_errors_do_not_leak_json_parser_exceptions(self):
        request = self.ui.split("private void request(", 1)[1].split(
            "private LinearLayout card()", 1
        )[0]
        self.assertIn('connection.setRequestProperty("Accept", "application/json")', request)
        self.assertIn("HTTP_FORBIDDEN", request)
        self.assertIn('"forbidden".equalsIgnoreCase(response)', request)
        self.assertIn("The local setup service rejected this app session.", request)
        self.assertIn("connection.disconnect()", request)
        self.assertNotIn("new JSONObject(data.length() == 0 ? \"{}\" : data.toString())", request)

    def test_screenshot_workflow_captures_light_and_dark_app_screens(self):
        self.assertIn("android-actions/setup-android", self.screenshots)
        self.assertIn("build-light", self.screenshots)
        self.assertIn("advanced-light", self.screenshots)
        self.assertIn("graphics-light", self.screenshots)
        self.assertIn("settings-light", self.screenshots)
        self.assertIn("environment-light", self.screenshots)
        self.assertIn("build-dark", self.screenshots)
        self.assertIn("advanced-dark", self.screenshots)
        self.assertIn("graphics-dark", self.screenshots)
        self.assertIn("settings-dark", self.screenshots)
        self.assertIn('APP_ABIS=x86_64', self.screenshots)
        self.assertIn("APP_ABIS').getOrElse('arm64-v8a')", self.gradle)
        self.assertIn('wait_text("Choose game folder"', self.screenshots)
        self.assertNotIn('tap_text("Choose game folder"', self.screenshots)
        self.assertNotIn("yes | sdkmanager", self.screenshots)
        self.assertIn('"--ez", "ui_preview", "true"', self.screenshots)
        self.assertIn("BuildConfig.DEBUG && getIntent().getBooleanExtra(\"ui_preview\", false)", self.main_activity)

    def test_documentation_matches_the_single_build_screen(self):
        self.assertIn("one main **Build** screen", self.readme)
        self.assertIn("There is no tab bar", self.readme)
        self.assertIn("floating dock", self.readme)
        self.assertIn("Liquid Glass dependency", self.readme)


    def test_tomodachi_theme_tokens_and_guidelines_are_present(self):
        self.assertIn("Color.rgb(214, 240, 255)", self.ui)
        self.assertIn("PINK = dark", self.ui)
        self.assertIn("tomoFont(", self.ui)
        self.assertIn("sans-serif-rounded", self.ui)
        self.assertNotIn("CORAL", self.ui)
        guidelines = ROOT / "docs/TOMODACHI_UI_GUIDELINES.md"
        self.assertTrue(guidelines.exists())
        text = guidelines.read_text(encoding="utf-8")
        for required in ("Design tokens", "Components", "Compile-safety", "Do not copy"):
            self.assertIn(required, text)


if __name__ == "__main__":
    unittest.main()
