package unknown.none.nx2android;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.widget.ProgressBar;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.Settings;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import rikka.shizuku.Shizuku;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;

public class MainActivity extends Activity {
    private NativeUi nativeUi;
    private View setupRoot;
    private TextView setupStage;
    private AlertDialog technicalLogDialog;
    private TextView technicalLogDialogText;
    private ScrollView technicalLogDialogScroll;
    private final Handler h = new Handler(Looper.getMainLooper());
    private String loadedToken = "";
    private String lastLogSnapshot = "";
    private static final int SHIZUKU_PERMISSION_REQUEST = 7314;
    private String pendingDataPath = "";
    private String pendingDataPackage = "";
    private boolean shizukuPermissionPending = false;
    private boolean dataCopyRunning = false;
    private boolean shizukuTestPending = false;
    private final Shizuku.OnBinderReceivedListener shizukuBinderListener =
            () -> h.post(this::resumePendingDataCopy);
    private final Shizuku.OnRequestPermissionResultListener shizukuPermissionListener =
            (requestCode, grantResult) -> {
                if (requestCode != SHIZUKU_PERMISSION_REQUEST) return;
                shizukuPermissionPending = false;
                boolean wasDiagnosticTest = shizukuTestPending;
                shizukuTestPending = false;
                if (grantResult == PackageManager.PERMISSION_GRANTED) {
                    if (wasDiagnosticTest) runShizukuAccessTest();
                    else resumePendingDataCopy();
                } else if (wasDiagnosticTest) {
                    Toast.makeText(MainActivity.this, "Shizuku permission was not granted. Your pending data pack was kept.", Toast.LENGTH_LONG).show();
                } else {
                    clearPendingDataCopy();
                    dataCopyStatus("Shizuku permission was not granted. The data pack remains in the output folder.", false);
                }
            };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        setupRoot = createStartupScreen();
        setContentView(setupRoot);
        nativeUi = new NativeUi(this);

        // Debug-only visual preview for emulator screenshots. It skips the ARM64
        // porter service and system prompts while exercising the real native UI.
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("ui_preview", false)) {
            setContentView(nativeUi.create());
            return;
        }

        Shizuku.addRequestPermissionResultListener(shizukuPermissionListener);
        Shizuku.addBinderReceivedListener(shizukuBinderListener);
        SharedPreferences transferPrefs = getSharedPreferences("nx2a", MODE_PRIVATE);
        pendingDataPath = transferPrefs.getString("pending_data_path", "");
        pendingDataPackage = transferPrefs.getString("pending_data_package", "");

        startForegroundService(new Intent(this, ProotService.class));
        if (Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.READ_EXTERNAL_STORAGE, Manifest.permission.WRITE_EXTERNAL_STORAGE}, 1);
        } else {
            askBattery();
        }
        h.post(tick);
    }


    /**
     * First-install onboarding. Once the Python environment marker exists, later
     * launches use a compact startup screen instead of replaying first-run setup.
     */
    private boolean setupMarkerIsCurrent(File marker) {
        if (!marker.isFile()) return false;
        try (BufferedReader markerReader = new BufferedReader(new InputStreamReader(new java.io.FileInputStream(marker), java.nio.charset.StandardCharsets.UTF_8))) {
            String installed = markerReader.readLine();
            StringBuilder payload = new StringBuilder();
            try (BufferedReader payloadReader = new BufferedReader(new InputStreamReader(getAssets().open("nx2a/payload/payload.json"), java.nio.charset.StandardCharsets.UTF_8))) {
                String line;
                while ((line = payloadReader.readLine()) != null) payload.append(line);
            }
            int current = new org.json.JSONObject(payload.toString()).optInt("setup", 1);
            return installed != null && installed.trim().equals(String.valueOf(current));
        } catch (Exception e) {
            return false;
        }
    }

    private View createStartupScreen() {
        File marker = new File(new File(new File(getFilesDir(), "ubuntu"), "root"), ".nx2a_setup");
        boolean firstRun = !setupMarkerIsCurrent(marker);
        float density = getResources().getDisplayMetrics().density;
        int p = (int) (density + 0.5f);
        boolean dark = (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                == android.content.res.Configuration.UI_MODE_NIGHT_YES;
        int bg = dark ? 0xFF162040 : 0xFFD6F0FF, ink = dark ? 0xFFF0F6FF : 0xFF2B3A67, muted = dark ? 0xFFA0B0D6 : 0xFF6E7DA3;
        int accent = dark ? 0xFF6EBEFF : 0xFF3FA9F5;
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(bg);

        ScrollView outer = new ScrollView(this);
        outer.setFillViewport(true);
        outer.setClipToPadding(false);
        outer.setVerticalScrollBarEnabled(false);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setGravity(Gravity.CENTER_HORIZONTAL);
        content.setPadding(22*p, 28*p, 22*p, 24*p);
        outer.addView(content, new ScrollView.LayoutParams(-1, -1));
        root.addView(outer, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout brandRow = new LinearLayout(this);
        brandRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView mark = new TextView(this);
        mark.setText("TL");
        mark.setTextColor(0xFFFFFFFF);
        mark.setTextSize(20);
        mark.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        mark.setGravity(Gravity.CENTER);
        GradientDrawable markBg = new GradientDrawable();
        markBg.setColor(accent);
        markBg.setCornerRadius(19*p);
        mark.setBackground(markBg);
        brandRow.addView(mark, new LinearLayout.LayoutParams(54*p, 54*p));
        TextView brand = new TextView(this);
        brand.setText("Tomodachi Android");
        brand.setTextColor(ink);
        brand.setTextSize(17);
        brand.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        LinearLayout.LayoutParams brandLp = new LinearLayout.LayoutParams(-2, -2);
        brandLp.leftMargin = 13*p;
        brandRow.addView(brand, brandLp);
        content.addView(brandRow);

        TextView title = new TextView(this);
        title.setText(firstRun ? "Let’s get your island\nready to build" : "Getting your island ready");
        title.setTextColor(ink);
        title.setTextSize(firstRun ? 30 : 28);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        title.setLetterSpacing(-0.035f);
        title.setGravity(Gravity.START);
        LinearLayout.LayoutParams titleLp = new LinearLayout.LayoutParams(-1, -2);
        titleLp.topMargin = 30*p;
        content.addView(title, titleLp);

        TextView subtitle = new TextView(this);
        subtitle.setText(firstRun
                ? "This is a one-time setup. We’ll prepare the tools the app needs, then you can choose your game and build it."
                : "Getting the build tools ready. Your saved game files will stay where they are.");
        subtitle.setTextColor(muted);
        subtitle.setTextSize(14);
        subtitle.setGravity(Gravity.START);
        subtitle.setLineSpacing(3*p, 1f);
        LinearLayout.LayoutParams subtitleLp = new LinearLayout.LayoutParams(-1, -2);
        subtitleLp.topMargin = 10*p;
        subtitleLp.bottomMargin = 25*p;
        content.addView(subtitle, subtitleLp);

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(18*p, 18*p, 18*p, 18*p);
        GradientDrawable panelBg = new GradientDrawable();
        panelBg.setColor(dark ? 0xFF24325C : 0xFFFFFFFF);
        panelBg.setCornerRadius(23*p);
        panel.setBackground(panelBg);
        panel.setElevation(0f);
        content.addView(panel, new LinearLayout.LayoutParams(-1, -2));

        TextView eyebrow = new TextView(this);
        eyebrow.setText(firstRun ? "ONE-TIME SETUP" : "TOMODACHI WORKSPACE");
        eyebrow.setTextColor(accent);
        eyebrow.setTextSize(10);
        eyebrow.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        eyebrow.setLetterSpacing(0.12f);
        panel.addView(eyebrow);

        TextView panelTitle = new TextView(this);
        panelTitle.setText(firstRun ? "Getting everything ready" : "Opening your island workshop");
        panelTitle.setTextColor(ink);
        panelTitle.setTextSize(18);
        panelTitle.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        LinearLayout.LayoutParams panelTitleLp = new LinearLayout.LayoutParams(-1, -2);
        panelTitleLp.topMargin = 8*p;
        panel.addView(panelTitle, panelTitleLp);

        setupStage = new TextView(this);
        setupStage.setText(firstRun ? "Starting setup…" : "Starting services…");
        setupStage.setTextColor(muted);
        setupStage.setTextSize(13);
        LinearLayout.LayoutParams stageLp = new LinearLayout.LayoutParams(-1, -2);
        stageLp.topMargin = 8*p;
        stageLp.bottomMargin = 16*p;
        panel.addView(setupStage, stageLp);

        ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        progress.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(accent));
        panel.addView(progress, new LinearLayout.LayoutParams(-1, 5*p));

        if (firstRun) {
            String[][] steps = {
                    {"01", "Prepare the build space"},
                    {"02", "Install the tools the app needs"},
                    {"03", "Prepare Android build support"},
                    {"04", "Set up the game builder"},
                    {"05", "Open your Tomodachi workshop"}
            };
            for (String[] step : steps) {
                LinearLayout row = new LinearLayout(this);
                row.setGravity(Gravity.CENTER_VERTICAL);
                TextView number = new TextView(this);
                number.setText(step[0]);
                number.setTextColor(accent);
                number.setTextSize(11);
                number.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
                number.setGravity(Gravity.CENTER);
                GradientDrawable numberBg = new GradientDrawable();
                numberBg.setColor(dark ? 0x332D8CFF : 0x1A007AFF);
                numberBg.setCornerRadius(9*p);
                number.setBackground(numberBg);
                row.addView(number, new LinearLayout.LayoutParams(32*p, 30*p));
                TextView label = new TextView(this);
                label.setText(step[1]);
                label.setTextColor(dark ? 0xFFD6E0F5 : 0xFF3D4D7A);
                label.setTextSize(12);
                LinearLayout.LayoutParams labelLp = new LinearLayout.LayoutParams(0, -2, 1f);
                labelLp.leftMargin = 11*p;
                row.addView(label, labelLp);
                LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(-1, -2);
                rowLp.topMargin = 13*p;
                panel.addView(row, rowLp);
            }
        }

        if (firstRun) {
            TextView toggle = new TextView(this);
            toggle.setText("View technical log");
            toggle.setTextColor(accent);
            toggle.setTextSize(13);
            toggle.setGravity(Gravity.CENTER);
            toggle.setPadding(8*p, 16*p, 8*p, 10*p);
            toggle.setOnClickListener(v -> showTechnicalLogDialog());
            content.addView(toggle);
        }

        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER);
        Button copy = new Button(this);
        copy.setText("Copy log");
        copy.setAllCaps(false);
        copy.setTextColor(accent);
        copy.setMinHeight(48*p);
        GradientDrawable copyBg = new GradientDrawable();
        copyBg.setColor(dark ? 0x332D8CFF : 0x1A007AFF);
        copyBg.setCornerRadius(12*p);
        copy.setBackground(copyBg);
        copy.setOnClickListener(v -> {
            ((ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE))
                    .setPrimaryClip(ClipData.newPlainText("Tomodachi Android log", ProotService.snapshot()));
            Toast.makeText(this, "Log copied", Toast.LENGTH_SHORT).show();
        });
        Button retry = new Button(this);
        retry.setText(firstRun ? "Retry setup" : "Retry startup");
        retry.setAllCaps(false);
        retry.setTextColor(0xFFFFFFFF);
        retry.setMinHeight(48*p);
        GradientDrawable retryBg = new GradientDrawable();
        retryBg.setColor(accent);
        retryBg.setCornerRadius(12*p);
        retry.setBackground(retryBg);
        retry.setOnClickListener(v -> {
            Intent i = new Intent(this, ProotService.class);
            stopService(i);
            startForegroundService(i);
        });
        if (firstRun) {
            actions.addView(copy, new LinearLayout.LayoutParams(0, -2, 1f));
        }
        LinearLayout.LayoutParams retryLp = new LinearLayout.LayoutParams(firstRun ? 0 : -1, -2, firstRun ? 1f : 0f);
        if (firstRun) retryLp.leftMargin = 8*p;
        actions.addView(retry, retryLp);
        LinearLayout.LayoutParams actionsLp = new LinearLayout.LayoutParams(-1, -2);
        actionsLp.topMargin = 18*p;
        content.addView(actions, actionsLp);

        setupRoot = root;
        return root;
    }

    /**
     * Opens diagnostics in a dedicated, tall dialog instead of a short nested
     * scroll area. This gives the log its own gesture surface so the onboarding
     * page cannot steal vertical swipes.
     */
    private void showTechnicalLogDialog() {
        if (isFinishing()) return;
        if (technicalLogDialog != null && technicalLogDialog.isShowing()) {
            technicalLogDialogText.setText(ProotService.snapshot());
            return;
        }

        float density = getResources().getDisplayMetrics().density;
        int p = (int) (density + 0.5f);
        boolean dark = (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                == android.content.res.Configuration.UI_MODE_NIGHT_YES;
        int ink = dark ? 0xFFF0F6FF : 0xFF2B3A67;
        int muted = dark ? 0xFFA0B0D6 : 0xFF6E7DA3;
        int accent = dark ? 0xFF6EBEFF : 0xFF3FA9F5;

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(18*p, 8*p, 18*p, 8*p);
        body.setLayoutParams(new ViewGroup.LayoutParams(-1,
                (int) (getResources().getDisplayMetrics().heightPixels * 0.68f)));

        TextView heading = new TextView(this);
        heading.setText("Technical setup log");
        heading.setTextColor(ink);
        heading.setTextSize(19);
        heading.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        body.addView(heading);

        TextView hint = new TextView(this);
        hint.setText("Live installer output. Scroll freely, or copy everything to share for troubleshooting.");
        hint.setTextColor(muted);
        hint.setTextSize(12);
        hint.setLineSpacing(2*p, 1f);
        LinearLayout.LayoutParams hintLp = new LinearLayout.LayoutParams(-1, -2);
        hintLp.topMargin = 5*p;
        hintLp.bottomMargin = 12*p;
        body.addView(hint, hintLp);

        technicalLogDialogScroll = new ScrollView(this);
        technicalLogDialogScroll.setFillViewport(false);
        technicalLogDialogScroll.setVerticalScrollBarEnabled(true);
        technicalLogDialogScroll.setSmoothScrollingEnabled(true);
        technicalLogDialogScroll.setBackgroundColor(dark ? 0xFF162040 : 0xFFF3F8FF);
        technicalLogDialogText = new TextView(this);
        technicalLogDialogText.setTextColor(dark ? 0xFFD6E0F5 : 0xFF3D4D7A);
        technicalLogDialogText.setTextSize(12);
        technicalLogDialogText.setTypeface(Typeface.MONOSPACE);
        technicalLogDialogText.setTextIsSelectable(true);
        technicalLogDialogText.setText(ProotService.snapshot());
        technicalLogDialogText.setPadding(12*p, 12*p, 12*p, 12*p);
        technicalLogDialogText.setLineSpacing(2*p, 1f);
        technicalLogDialogScroll.addView(technicalLogDialogText,
                new ScrollView.LayoutParams(-1, -2));
        LinearLayout.LayoutParams logLp = new LinearLayout.LayoutParams(-1, 0, 1f);
        body.addView(technicalLogDialogScroll, logLp);

        technicalLogDialog = new AlertDialog.Builder(this)
                .setView(body)
                .setNeutralButton("Copy log", (dialog, which) -> {
                    ((ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE))
                            .setPrimaryClip(ClipData.newPlainText("Tomodachi Android setup log", ProotService.snapshot()));
                    Toast.makeText(this, "Technical log copied", Toast.LENGTH_SHORT).show();
                })
                .setPositiveButton("Close", (dialog, which) -> { })
                .create();
        technicalLogDialog.setOnDismissListener(dialog -> {
            technicalLogDialog = null;
            technicalLogDialogText = null;
            technicalLogDialogScroll = null;
        });
        technicalLogDialog.setOnShowListener(dialog -> {
            int width = getResources().getDisplayMetrics().widthPixels - 32*p;
            int height = (int) (getResources().getDisplayMetrics().heightPixels * 0.76f);
            technicalLogDialog.getWindow().setLayout(width, height);
            technicalLogDialog.getButton(AlertDialog.BUTTON_NEUTRAL).setTextColor(accent);
            technicalLogDialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(accent);
            technicalLogDialogScroll.post(() -> technicalLogDialogScroll.fullScroll(View.FOCUS_DOWN));
        });
        technicalLogDialog.show();
    }

    private void updateTechnicalLogDialog(String snapshot) {
        if (technicalLogDialog == null || !technicalLogDialog.isShowing()
                || technicalLogDialogText == null || technicalLogDialogScroll == null) return;
        boolean wasAtBottom = technicalLogDialogScroll.getChildCount() == 0
                || technicalLogDialogScroll.getScrollY() + technicalLogDialogScroll.getHeight()
                >= technicalLogDialogScroll.getChildAt(0).getHeight() - 24;
        technicalLogDialogText.setText(snapshot);
        if (wasAtBottom) {
            technicalLogDialogScroll.post(() -> {
                if (technicalLogDialogScroll != null) technicalLogDialogScroll.fullScroll(View.FOCUS_DOWN);
            });
        }
    }

    /**
     * Keep raw installer output in the dedicated diagnostics dialog. The main
     * onboarding status should describe the task, not expose apt/pip internals.
     */
    private String friendlySetupStage(String snapshot) {
        String log = snapshot == null ? "" : snapshot.toLowerCase(java.util.Locale.ROOT);
        if (log.contains("a local porter service is already using port"))
            return "A previous local service is still active. Force-stop Tomodachi Android, then reopen it.";
        if (log.contains("error:") || ProotService.failed)
            return "Setup couldn't finish. Open the technical log for details.";
        if (log.contains("[setup] finished"))
            return "Build tools are installed. Starting the Tomodachi Android workspace…";
        if (log.contains("[setup] cleaning package indexes"))
            return "Finishing installation and checking the required components…";
        if (log.contains("[setup] creating python environment"))
            return "Setting up the Python environment…";
        if (log.contains("[setup] installing system packages"))
            return "Installing system build tools…";
        if (log.contains("[setup] refreshing package indexes"))
            return "Preparing the required downloads…";
        if (log.contains("installing the build tools"))
            return "Installing the build tools. This can take several minutes…";
        if (log.contains("first run: unpacking ubuntu"))
            return "Preparing the Linux workspace…";
        if (log.contains("starting the local porter service") || log.contains("starting Tomodachi Android"))
            return "Starting the Tomodachi Android workspace…";
        if (log.contains("preparing the porter") || log.contains("downloading the porter"))
            return "Preparing the game-porting components…";
        return "Preparing your workspace…";
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (ProotService.ready) {
                if (!loadedToken.equals(ProotService.token)) {
                    loadedToken = ProotService.token;
                    if (technicalLogDialog != null) technicalLogDialog.dismiss();
                    setContentView(nativeUi.create());
                }
            } else {
                if (!loadedToken.isEmpty()) { loadedToken = ""; setContentView(setupRoot); }
                String snapshot = ProotService.snapshot();
                if (!snapshot.equals(lastLogSnapshot)) {
                    lastLogSnapshot = snapshot;
                    updateTechnicalLogDialog(snapshot);
                    setupStage.setText(friendlySetupStage(snapshot));
                }
            }
            h.postDelayed(this, 800);
        }
    };

    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        askBattery();
    }

    /** Explains why first, then shows Android's own prompt. Asked again at most once if the user cancels. */
    private void askBattery() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        final SharedPreferences sp = getSharedPreferences("nx2a", MODE_PRIVATE);
        if (pm.isIgnoringBatteryOptimizations(getPackageName()) || sp.getInt("battery_declined", 0) >= 2) return;
        new AlertDialog.Builder(this)
                .setTitle("Allow background activity?")
                .setMessage("Tomodachi Android needs the battery setting \"Unrestricted\" (no limit) so that setup, downloads and porting keep running in the background while the screen is off or you use other apps. Without it Android can stop them halfway.\n\nTap OK to open Android's prompt for it.")
                .setPositiveButton("OK", (d, w) -> {
                    try {
                        startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + getPackageName())));
                    } catch (Exception e) {
                        startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
                    }
                })
                .setNegativeButton("Cancel", (d, w) -> sp.edit().putInt("battery_declined", sp.getInt("battery_declined", 0) + 1).apply())
                .show();
    }

    @Override protected void onDestroy() {
        h.removeCallbacksAndMessages(null);
        if (technicalLogDialog != null) technicalLogDialog.dismiss();
        if (nativeUi != null) nativeUi.destroy();
        Shizuku.removeRequestPermissionResultListener(shizukuPermissionListener);
        Shizuku.removeBinderReceivedListener(shizukuBinderListener);
        super.onDestroy();
    }

    @Override protected void onResume() {
        super.onResume();
        h.postDelayed(this::resumePendingDataCopy, 400);
    }

    @Override public void onBackPressed() {
        // Inside a sub-page, Back follows the Build → Advanced hierarchy. Back from Build backgrounds the app.
        if (nativeUi != null && nativeUi.handleBack()) return;
        moveTaskToBack(true);
    }

    private void doInstall(String path) {
        try {
            String p = path.startsWith("/sdcard/") ? Environment.getExternalStorageDirectory().getAbsolutePath() + path.substring(7) : path;
            File f = new File(p);
            if (!f.isFile()) { Toast.makeText(this, "APK not found: " + p, Toast.LENGTH_LONG).show(); return; }
            if (!getPackageManager().canRequestPackageInstalls()) {
                Toast.makeText(this, "Allow installs from Tomodachi Android, then tap Install APK again", Toast.LENGTH_LONG).show();
                startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())));
                return;
            }
            Uri u = FileProvider.getUriForFile(this, getPackageName() + ".files", f);
            Intent i = new Intent(Intent.ACTION_VIEW).setDataAndType(u, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "Install failed: " + e, Toast.LENGTH_LONG).show();
        }
    }

    /** Automatically copies the completed pack into this game's Android/data files directory. */
    private void requestDataPackCopy(String path, String packageName) {
        try {
            if (path == null || packageName == null ||
                    !packageName.matches("[A-Za-z0-9_]+(\\.[A-Za-z0-9_]+)+")) {
                dataCopyStatus("The porter did not return a valid data-pack path or package name.", false);
                return;
            }
            File source = new File(path).getCanonicalFile();
            File marker = new File(source, "nx2a-data.json");
            if (!source.isDirectory() || !marker.isFile()) {
                dataCopyStatus("The finished data pack could not be found: " + source, false);
                return;
            }
            org.json.JSONObject info = new org.json.JSONObject(
                    new String(java.nio.file.Files.readAllBytes(marker.toPath()), java.nio.charset.StandardCharsets.UTF_8));
            if (!packageName.equals(info.optString("package"))) {
                dataCopyStatus("The data pack package does not match the APK. Nothing was copied.", false);
                return;
            }
            pendingDataPath = source.getAbsolutePath();
            pendingDataPackage = packageName;
            savePendingDataCopy();
            if (!Shizuku.pingBinder()) {
                new AlertDialog.Builder(this)
                        .setTitle("Start Shizuku to install game data")
                        .setMessage("The APK and data pack are ready. Start Shizuku, then return here. Tomodachi Android will resume the transfer automatically. You will not need to rebuild the game.")
                        .setPositiveButton("Open Shizuku", (d, w) -> {
                            Intent launch = getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
                            if (launch != null) startActivity(launch);
                            else startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://shizuku.rikka.app/")));
                        })
                        .setNegativeButton("Later", null).show();
                dataCopyStatus("Waiting for Shizuku. The data pack is saved and will transfer when Shizuku is running.", false);
                return;
            }
            resumePendingDataCopy();
        } catch (Exception e) {
            dataCopyStatus("Could not prepare automatic data installation: " + e.getMessage(), false);
        }
    }

    private void savePendingDataCopy() {
        getSharedPreferences("nx2a", MODE_PRIVATE).edit()
                .putString("pending_data_path", pendingDataPath)
                .putString("pending_data_package", pendingDataPackage).apply();
    }

    private void clearPendingDataCopy() {
        pendingDataPath = ""; pendingDataPackage = "";
        getSharedPreferences("nx2a", MODE_PRIVATE).edit()
                .remove("pending_data_path").remove("pending_data_package").apply();
    }

    private void resumePendingDataCopy() {
        if (pendingDataPath.isEmpty() || pendingDataPackage.isEmpty() || dataCopyRunning) return;
        try {
            if (!Shizuku.pingBinder()) return;
            if (Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED) {
                if (!shizukuPermissionPending) {
                    shizukuPermissionPending = true;
                    Shizuku.requestPermission(SHIZUKU_PERMISSION_REQUEST);
                    dataCopyStatus("Approve Tomodachi Android in Shizuku. The data transfer will resume automatically.", false);
                }
                return;
            }
            dataCopyRunning = true;
            copyDataPackWithShizuku(pendingDataPath, pendingDataPackage);
        } catch (Exception e) {
            dataCopyStatus("Shizuku is not ready: " + e.getMessage(), false);
        }
    }

    private void copyDataPackWithShizuku(String source, String packageName) {
        dataCopyStatus("Preparing automatic data-pack transfer…", false);
        new Thread(() -> {
            int exit = -1;
            String error = "";
            try {
                String script = "set -eu\n" +
                        "src=" + shellQuote(source) + "\n" +
                        "dst=" + shellQuote("/sdcard/Android/data/" + packageName + "/files") + "\n" +
                        "[ -d \"$src\" ] || { echo 'Data-pack source disappeared'; exit 2; }\n" +
                        "[ -f \"$src/nx2a-data.json\" ] || { echo 'Data-pack manifest is missing'; exit 2; }\n" +
                        "mkdir -p \"$dst\"\n" +
                        "total=$(find \"$src\" -type f -exec stat -c %s {} + | awk '{s += $1} END {printf \"%.0f\", s}')\n" +
                        "done_bytes=0\n" +
                        "lst=\"/data/local/tmp/nx2a-copy-$$.list\"\n" +
                        "find \"$src\" -type f > \"$lst\"\n" +
                        "while IFS= read -r f; do\n" +
                        "  rel=${f#\"$src\"/}\n" +
                        "  [ \"$rel\" = 'nx2a-data.json' ] && continue\n" +
                        "  size=$(stat -c %s \"$f\")\n" +
                        "  mkdir -p \"$dst/$(dirname \"$rel\")\"\n" +
                        "  cat \"$f\" > \"$dst/$rel\"\n" +
                        "  done_bytes=$((done_bytes + size))\n" +
                        "  printf 'NX2A_PROGRESS:%s:%s\\n' \"$done_bytes\" \"$total\"\n" +
                        "done < \"$lst\"\n" +
                        "rm -f \"$lst\"\n" +
                        "size=$(stat -c %s \"$src/nx2a-data.json\")\n" +
                        "cat \"$src/nx2a-data.json\" > \"$dst/nx2a-data.json\"\n" +
                        "done_bytes=$((done_bytes + size))\n" +
                        "printf 'NX2A_PROGRESS:%s:%s\\n' \"$done_bytes\" \"$total\"\n" +
                        "test -s \"$dst/nx2a-data.json\"\n" +
                        "echo NX2A_COPY_OK\n";
                Process process = Shizuku.newProcess(new String[]{"sh", "-c", script + " 2>&1"}, null, null);
                if (process == null) throw new IOException("Shizuku did not start the shell process.");
                try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getInputStream()))) {
                    String line;
                    while ((line = reader.readLine()) != null) {
                        if (line.startsWith("NX2A_PROGRESS:")) {
                            String[] parts = line.substring(14).split(":", 2);
                            if (parts.length == 2) dataCopyProgress(Long.parseLong(parts[0]), Long.parseLong(parts[1]));
                        } else if (!line.equals("NX2A_COPY_OK")) error = line;
                    }
                }
                exit = process.waitFor();
                if (exit != 0 && error.isEmpty()) error = "Shell copy exited with code " + exit;
            } catch (Exception e) {
                error = e.getMessage() == null ? e.toString() : e.getMessage();
            }
            final boolean ok = exit == 0;
            final String message = ok
                    ? "Data pack installed in Android/data/" + packageName + "/files"
                    : "Automatic data transfer failed: " + error;
            runOnUiThread(() -> {
                dataCopyRunning = false;
                if (ok) {
                    clearPendingDataCopy();
                    dataCopyProgress(1, 1);
                    dataCopyStatus(message, true);
                } else dataCopyStatus(message, false);
            });
        }, "nx2a-shizuku-copy").start();
    }

    private static String shellQuote(String value) {
        return "'" + value.replace("'", "'\\''") + "'";
    }

    private void dataCopyProgress(long done, long total) {
        runOnUiThread(() -> {
            if (nativeUi != null) nativeUi.onDataTransfer("Transferring game data: " + (total > 0 ? Math.min(100, (int)(100L * done / total)) + "%" : "working…"), false);
        });
    }

    private void dataCopyStatus(String message, boolean success) {
        runOnUiThread(() -> {
            if (nativeUi != null) nativeUi.onDataTransfer(message, success);
            Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show();
        });
    }

    private String pickId = "";
    private boolean pickDir = false;

    /** Android's own file picker (it lists SD cards, USB drives and every storage app); the answer is turned into a path the porter can read. */
    private void startPick(String id, boolean dir) {
        pickId = id; pickDir = dir;
        Intent i = new Intent(dir ? Intent.ACTION_OPEN_DOCUMENT_TREE : Intent.ACTION_OPEN_DOCUMENT);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        if (!dir) { i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("*/*"); }
        try { startActivityForResult(i, 4711); }
        catch (Exception e) { Toast.makeText(this, "No file picker on this phone", Toast.LENGTH_LONG).show(); }
    }

    /** content://.../primary:Games/x or .../1234-ABCD:Games/x -> /sdcard/Games/x or /storage/1234-ABCD/Games/x; "" when the picker's choice has no real path (Downloads, cloud apps). */
    private String pathOf(Uri u) {
        try {
            String id = pickDir ? android.provider.DocumentsContract.getTreeDocumentId(u) : android.provider.DocumentsContract.getDocumentId(u);
            if (id == null) return "";
            if (id.startsWith("raw:")) return id.substring(4);
            int k = id.indexOf(':');
            if (k < 0) return "";
            String vol = id.substring(0, k), rest = id.substring(k + 1);
            String base = vol.equals("primary") ? Environment.getExternalStorageDirectory().getAbsolutePath() : "/storage/" + vol;
            return rest.isEmpty() ? base : base + "/" + rest;
        } catch (Exception e) { return ""; }
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != 4711 || res != RESULT_OK || data == null || data.getData() == null) return;
        try {
            int grantFlags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            if (grantFlags != 0) getContentResolver().takePersistableUriPermission(data.getData(), grantFlags);
        } catch (SecurityException ignored) { }
        String p = pathOf(data.getData());
        if (p.isEmpty()) { Toast.makeText(this, "That location has no file path. Pick it from Internal storage or the SD card.", Toast.LENGTH_LONG).show(); return; }
        if (nativeUi != null) nativeUi.onPicked(pickId, p);
    }



    public void pickNativePath(String id, boolean dir) { startPick(id, dir); }
    public void installNativeApk(String path) { doInstall(path); }
    public void installNativeData(String path, String packageName) { requestDataPackCopy(path, packageName); }
    public void runNativeShizukuTest() { runShizukuAccessTest(); }
    public void openShizuku() {
        Intent launch = getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
        if (launch != null) startActivity(launch);
        else startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://shizuku.rikka.app/")));
    }

    private void runShizukuAccessTest() {
        try {
            if (!Shizuku.pingBinder()) {
                new AlertDialog.Builder(this, android.R.style.Theme_Material_Light_Dialog_Alert).setTitle("Shizuku is not running")
                        .setMessage("Start the Shizuku service, return here, and run the test again.")
                        .setPositiveButton("Open Shizuku", (d, w) -> {
                            Intent launch = getPackageManager().getLaunchIntentForPackage("moe.shizuku.privileged.api");
                            if (launch != null) startActivity(launch);
                            else startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://shizuku.rikka.app/")));
                        }).setNegativeButton("Close", null).show();
                return;
            }
            if (Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED) {
                shizukuTestPending = true;
                Shizuku.requestPermission(SHIZUKU_PERMISSION_REQUEST);
                Toast.makeText(this, "Approve Tomodachi Android in Shizuku to continue the test.", Toast.LENGTH_LONG).show();
                return;
            }
            Toast.makeText(this, "Testing Shizuku process access…", Toast.LENGTH_SHORT).show();
            new Thread(() -> {
                String output;
                int exit = -1;
                try {
                    Process process = Shizuku.newProcess(new String[]{"sh", "-c", "id && echo NX2A_SHIZUKU_OK"}, null, null);
                    if (process == null) throw new IOException("Shizuku did not create a process.");
                    StringBuilder result = new StringBuilder();
                    try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getInputStream()))) {
                        String line;
                        while ((line = reader.readLine()) != null) result.append(line).append('\n');
                    }
                    try (BufferedReader reader = new BufferedReader(new InputStreamReader(process.getErrorStream()))) {
                        String line;
                        while ((line = reader.readLine()) != null) result.append(line).append('\n');
                    }
                    exit = process.waitFor();
                    output = result.toString().trim();
                } catch (Exception e) { output = e.getClass().getSimpleName() + ": " + e.getMessage(); }
                final int resultCode = exit;
                final String resultText = output;
                runOnUiThread(() -> new AlertDialog.Builder(MainActivity.this, android.R.style.Theme_Material_Light_Dialog_Alert)
                        .setTitle(resultCode == 0 && resultText.contains("NX2A_SHIZUKU_OK") ? "Shizuku is working" : "Shizuku test failed")
                        .setMessage("Exit code: " + resultCode + "\n" + resultText)
                        .setPositiveButton("Done", null).show());
            }, "nx2a-shizuku-diagnostic").start();
        } catch (Exception e) {
            new AlertDialog.Builder(this, android.R.style.Theme_Material_Light_Dialog_Alert).setTitle("Shizuku test failed")
                    .setMessage(e.toString()).setPositiveButton("OK", null).show();
        }
    }

}
