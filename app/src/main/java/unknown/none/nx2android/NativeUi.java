package unknown.none.nx2android;

import android.app.Activity;
import android.app.Dialog;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.qmdeve.liquidglass.widget.LiquidGlassView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Fully native application surface. The Python porter remains a local service/API;
 * no web content is rendered in the user interface.
 */
final class NativeUi {
    private int BG, SURFACE, SURFACE_2, TEXT, MUTED, BLUE, CORAL, GREEN, RED, ORANGE;
    private String themeMode = "system", accentName = "blue";
    private boolean compactMode = false, reduceMotion = false, reduceTransparency = false, hapticsEnabled = true;
    private android.content.SharedPreferences preferences;
    private final MainActivity activity;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newFixedThreadPool(3);
    private FrameLayout root;
    private FrameLayout glassOverlay;
    private LinearLayout shellView;
    private ScrollView pageScroller;
    private final java.util.List<GlassBinding> glassBindings = new java.util.ArrayList<>();
    private LinearLayout pageHost;
    private LinearLayout nav;
    private FrameLayout navContainer;
    private LiquidGlassView navGlass;
    private View navIndicator;
    private boolean navIndicatorInitialized;
    private int pageTransition;
    private int navAnimationToken;
    private TextView pageTitle;
    private TextView pageSubtitle;
    private TextView workspaceInfo;
    private String page = "port";
    private TextView brandView;
    private Button settingsButton;
    private final Runnable doctorPoll = this::refreshDoctor;
    private EditText folder, appName, packageName, jobs, vulkan, output, keys, portOutput, defaultOutputPath, rendererDataFolder;
    private AppleMenuSpinner driverModeSpinner, installedDriverSpinner, catalogDriverSpinner;
    private TextView driverStatus, driverDeviceInfo, rendererDiagStatus;
    private JSONArray driverCatalogAssets = new JSONArray();
    private String driverProfileLoadedFor = "";
    private String selectedGameFolder = "";
    private boolean autoDriverInstallStarted = false;
    private CheckBox customIdentity;
    private CheckBox touch, fps60, install, replaceSigner, keepWork;
    private TextView buildStage, buildPercent, buildElapsed, buildFiles, buildLog, healthText, setupSummary, setupDetails, outputText, shizukuText, deviceStatus, deviceOutput;
    private ProgressBar setupProgress;
    private LinearLayout setupCheckList;
    private EditText pairHost, pairCode, connectHost;
    private ProgressBar buildProgress;
    private View currentTaskCard;
    private boolean polling;
    private boolean setupComplete;
    private Button setupEntry;
    private int since;
    private String lastBuildOutput = "";
    private String lastBuildPrettyOutput = "";
    private boolean showTechnicalBuildLog = false;
    private String apkPath = "", dataPath = "", dataPackage = "";
    private int lastCompletedLogSeq = -1;
    private boolean taskRunning = false;
    private boolean appearanceRefreshPending = false;
    private boolean currentJobProducedApk = false;
    private double activeStartedAt = 0;
    private final Runnable elapsedTicker = new Runnable() {
        @Override public void run() {
            if (root == null || !taskRunning || buildElapsed == null || activeStartedAt <= 0) return;
            buildElapsed.setText(elapsedLabel(activeStartedAt));
            main.postDelayed(this, 1000);
        }
    };

    NativeUi(MainActivity activity) {
        this.activity = activity;
        preferences = activity.getSharedPreferences("nx2a_ui_preferences", Activity.MODE_PRIVATE);
        themeMode = preferences.getString("theme", "system");
        accentName = preferences.getString("accent", "blue");
        compactMode = preferences.getBoolean("compact", false);
        reduceMotion = preferences.getBoolean("reduce_motion", false);
        reduceTransparency = preferences.getBoolean("reduce_transparency", false);
        hapticsEnabled = preferences.getBoolean("haptics", true);
        setupComplete = preferences.getBoolean("setup_complete", false);
        resolvePalette();
    }

    private void resolvePalette() {
        boolean dark = isDarkPalette();
        BG = dark ? Color.rgb(0, 0, 0) : Color.rgb(242, 242, 247);
        SURFACE = dark ? Color.rgb(29, 29, 31) : Color.WHITE;
        SURFACE_2 = dark ? Color.rgb(44, 44, 46) : Color.rgb(242, 242, 247);
        TEXT = dark ? Color.rgb(245, 245, 247) : Color.rgb(29, 29, 31);
        MUTED = dark ? Color.rgb(161, 161, 166) : Color.rgb(110, 110, 115);
        GREEN = dark ? Color.rgb(48, 209, 88) : Color.rgb(36, 138, 61);
        RED = dark ? Color.rgb(255, 105, 97) : Color.rgb(215, 0, 21);
        ORANGE = dark ? Color.rgb(255, 159, 10) : Color.rgb(200, 90, 0);
        BLUE = dark ? Color.rgb(10, 132, 255) : Color.rgb(0, 122, 255);
        CORAL = BLUE;
    }

    private boolean isDarkPalette() {
        return "dark".equals(themeMode) || ("system".equals(themeMode) &&
                (activity.getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES);
    }

    private void savePreference(String key, Object value) {
        android.content.SharedPreferences.Editor e = preferences.edit();
        if (value instanceof Boolean) e.putBoolean(key, (Boolean)value);
        else e.putString(key, String.valueOf(value));
        e.apply();
    }

    private void applyAppearance() {
        resolvePalette();
        if (root == null) return;
        root.setBackgroundColor(BG);
        if (brandView != null) brandView.setTextColor(TEXT);
        if (settingsButton != null) {
            settingsButton.setTextColor(BLUE);
            settingsButton.setBackgroundColor(Color.TRANSPARENT);
        }
        if (pageTitle != null) pageTitle.setTextColor(TEXT);
        if (pageSubtitle != null) pageSubtitle.setTextColor(MUTED);
        if (navContainer != null) navContainer.setBackground(dockBackground());
        configureNavGlass();
        Window w = activity.getWindow();
        w.setStatusBarColor(BG); w.setNavigationBarColor(BG);
        w.getDecorView().setSystemUiVisibility(isDarkPalette() ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        if (taskRunning) {
            // Rebuilding the active Builds page also restarts its polling requests.
            // Defer the visual refresh until the porter has finished.
            appearanceRefreshPending = true;
        } else {
            showPage(page);
            appearanceRefreshPending = false;
        }
        updateNav();
    }

    View create() {
        resolvePalette();
        root = new FrameLayout(activity);
        root.setBackgroundColor(BG);
        glassOverlay = new FrameLayout(activity);
        glassOverlay.setClickable(false);
        glassOverlay.setFocusable(false);
        glassOverlay.setClipChildren(false);
        glassOverlay.setClipToPadding(false);
        glassOverlay.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        // Glass surfaces are siblings of the sampled content, as required by the
        // refraction renderer. The shell is drawn above them, keeping labels crisp.
        root.addView(glassOverlay, new FrameLayout.LayoutParams(-1, -1));
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> updateGlassPositions());
        Window window = activity.getWindow();
        window.setStatusBarColor(BG); window.setNavigationBarColor(BG);
        if (Build.VERSION.SDK_INT >= 26) window.getDecorView().setSystemUiVisibility(isDarkPalette() ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        LinearLayout shell = new LinearLayout(activity);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setPadding(dp(16), dp(8), dp(16), dp(0));
        shellView = shell;
        root.addView(shell, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout top = new LinearLayout(activity);
        top.setGravity(Gravity.CENTER_VERTICAL);
        brandView = text("Tomodachi Life", 17, TEXT, true);
        brandView.setLetterSpacing(-.02f);
        top.addView(brandView, new LinearLayout.LayoutParams(0, -2, 1));
        settingsButton = new Button(activity);
        settingsButton.setText("Settings");
        settingsButton.setAllCaps(false);
        settingsButton.setTextSize(15);
        settingsButton.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        settingsButton.setTextColor(BLUE);
        settingsButton.setMinHeight(dp(44));
        settingsButton.setPadding(dp(10), dp(7), dp(4), dp(7));
        settingsButton.setBackgroundColor(Color.TRANSPARENT);
        settingsButton.setStateListAnimator(null);
        settingsButton.setContentDescription("Open app settings and porting defaults");
        settingsButton.setOnClickListener(v -> showSettings());
        top.addView(settingsButton);
        shell.addView(top);

        pageTitle = text("New port", 32, TEXT, true);
        pageTitle.setLetterSpacing(-.035f);
        LinearLayout.LayoutParams titleLp = new LinearLayout.LayoutParams(-1, -2);
        titleLp.topMargin = dp(18);
        shell.addView(pageTitle, titleLp);
        pageSubtitle = text("A dedicated Android build for Tomodachi Life.", 15, MUTED, false);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(-1, -2);
        subLp.topMargin = dp(4);
        shell.addView(pageSubtitle, subLp);

        ScrollView scroller = new ScrollView(activity);
        pageScroller = scroller;
        scroller.setOnScrollChangeListener((View v, int sx, int sy, int oldSx, int oldSy) -> updateGlassPositions());
        scroller.setFillViewport(false);
        scroller.setClipToPadding(false);
        scroller.setVerticalScrollBarEnabled(false);
        pageHost = new LinearLayout(activity);
        pageHost.setOrientation(LinearLayout.VERTICAL);
        pageHost.setPadding(0, dp(18), 0, dp(100));
        scroller.addView(pageHost);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(-1, 0, 1);
        scrollLp.topMargin = dp(2);
        shell.addView(scroller, scrollLp);

        navContainer = new FrameLayout(activity);
        navContainer.setBackground(dockBackground());
        navContainer.setClipChildren(false);
        navContainer.setClipToPadding(false);
        // Let the dock grow with Android's font scale so tab labels remain readable
        // instead of being clipped at large accessibility text sizes.
        float fontScale = activity.getResources().getConfiguration().fontScale;
        int dockHeightDp = Math.max(68, 44 + Math.round(24f * Math.max(1f, fontScale)));
        FrameLayout.LayoutParams navLp = new FrameLayout.LayoutParams(-1, dp(dockHeightDp), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        navLp.setMargins(dp(12), 0, dp(12), dp(8));
        root.addView(navContainer, navLp);

        // The library's real refraction renderer requires Android 13+.
        // Older supported Android versions retain the regular translucent dock.
        if (Build.VERSION.SDK_INT >= 33) {
            navGlass = new LiquidGlassView(activity);
            navGlass.bind(shell);
            configureNavGlass();
            navContainer.addView(navGlass, new FrameLayout.LayoutParams(-1, -1));
        }

        navIndicator = new View(activity);
        navIndicator.setBackground(round(tint(BLUE, 0x2E), 16, 0, 0));
        navIndicator.setElevation(0f);
        FrameLayout.LayoutParams indicatorLp = new FrameLayout.LayoutParams(0, dp(Math.max(44, dockHeightDp - 16)), Gravity.TOP | Gravity.START);
        indicatorLp.topMargin = dp(8);
        navContainer.addView(navIndicator, indicatorLp);

        nav = new LinearLayout(activity);
        nav.setGravity(Gravity.CENTER);
        nav.setPadding(dp(6), dp(6), dp(6), dp(6));
        nav.setClipChildren(false);
        nav.setClipToPadding(false);
        nav.setBackgroundColor(Color.TRANSPARENT);
        nav.setElevation(0f);
        navContainer.addView(nav, new FrameLayout.LayoutParams(-1, -1));
        addNav("port", "Home");
        addNav("activity", "Builds");
        addNav("drivers", "Graphics");
        addNav("device", "Devices");
        showPage(setupComplete ? "port" : "setup");
        startPolling();
        showStartupAnimation();
        return root;
    }

    private String greeting() {
        int hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY);
        return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
    }

    private static int tint(int color, int alpha) {
        return Color.argb(alpha, Color.red(color), Color.green(color), Color.blue(color));
    }

    private void showStartupAnimation() {
        if (root == null) return;
        FrameLayout splash = new FrameLayout(activity);
        splash.setBackgroundColor(BG);
        LinearLayout content = new LinearLayout(activity);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams contentLp = new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER);
        splash.addView(content, contentLp);

        TextView mark = text("tl", 42, Color.WHITE, true);
        mark.setGravity(Gravity.CENTER);
        mark.setBackground(round(BLUE, 24, 0, 0));
        LinearLayout.LayoutParams markLp = new LinearLayout.LayoutParams(dp(88), dp(88));
        content.addView(mark, markLp);

        TextView name = text("Tomodachi Life", 24, TEXT, true);
        name.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams nameLp = new LinearLayout.LayoutParams(-2, -2);
        nameLp.topMargin = dp(19);
        content.addView(name, nameLp);
        TextView caption = text("TOMODACHI LIFE · ANDROID PORT", 11, MUTED, true);
        caption.setLetterSpacing(.13f);
        caption.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams captionLp = new LinearLayout.LayoutParams(-2, -2);
        captionLp.topMargin = dp(7);
        content.addView(caption, captionLp);

        root.addView(splash, new FrameLayout.LayoutParams(-1, -1));
        if (reduceMotion) {
            root.removeView(splash);
            return;
        }
        splash.setAlpha(1f);
        content.setAlpha(0f);
        content.setScaleX(.94f);
        content.setScaleY(.94f);
        content.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(420)
                .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
        main.postDelayed(() -> splash.animate().alpha(0f).setDuration(260)
                .setInterpolator(new android.view.animation.AccelerateInterpolator())
                .withEndAction(() -> { if (splash.getParent() == root) root.removeView(splash); }).start(), 650);
    }

    private void addNav(String id, String label) {
        LinearLayout item = new LinearLayout(activity);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setGravity(Gravity.CENTER);
        item.setPadding(dp(2), dp(3), dp(2), dp(3));
        item.setBackground(round(Color.TRANSPARENT, 16, 0, 0));
        item.setClickable(true);
        item.setFocusable(true);
        item.setMinimumHeight(dp(44));
        item.setContentDescription(label);
        item.setStateListAnimator(null);

        NavIcon glyph = new NavIcon(id);
        TextView caption = text(label, 12, MUTED, true);
        caption.setGravity(Gravity.CENTER);
        caption.setMaxLines(2);
        caption.setIncludeFontPadding(true);
        item.addView(glyph, new LinearLayout.LayoutParams(-1, dp(26)));
        LinearLayout.LayoutParams labelLp = new LinearLayout.LayoutParams(-1, -2);
        labelLp.topMargin = dp(1);
        item.addView(caption, labelLp);
        item.setOnClickListener(v -> {
            if (hapticsEnabled) v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
            if (!page.equals(id)) showPage(id);
            else {
                glyph.animate().cancel();
                if (!reduceMotion) glyph.animate().scaleX(1.08f).scaleY(1.08f).setDuration(110)
                        .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f))
                        .withEndAction(() -> glyph.animate().scaleX(1f).scaleY(1f).setDuration(190)
                        .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f)).start()).start();
            }
        });
        nav.addView(item, new LinearLayout.LayoutParams(0, -1, 1));
        item.setTag(id);
    }

    /**
     * Original nx2android navigation artwork.
     *
     * These are purpose-drawn Android icons, not copied Apple SF Symbols.
     * Each uses the same 24dp grid, 1.8dp rounded stroke, and optical balance.
     */
    private final class NavIcon extends View {
        private final String kind;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private boolean selected;

        NavIcon(String kind) {
            super(activity);
            this.kind = kind;
            setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        @Override public void setSelected(boolean value) {
            super.setSelected(value);
            selected = value;
            invalidate();
        }

        private void line(Canvas c, float x1, float y1, float x2, float y2) {
            c.drawLine(x1, y1, x2, y2, paint);
        }

        private void path(Canvas c, float... points) {
            Path p = new Path();
            p.moveTo(points[0], points[1]);
            for (int i = 2; i < points.length; i += 2) p.lineTo(points[i], points[i + 1]);
            c.drawPath(p, paint);
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float density = activity.getResources().getDisplayMetrics().density;
            canvas.save();
            canvas.translate((getWidth() - 24f * density) / 2f,
                    (getHeight() - 24f * density) / 2f);
            canvas.scale(density, density);

            paint.setColor(selected ? BLUE : MUTED);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(1.8f);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);

            switch (kind) {
                case "port":
                    // A source tile feeding a clean forward transfer arrow.
                    canvas.drawRoundRect(3.5f, 5, 14.5f, 19, 2.8f, 2.8f, paint);
                    line(canvas, 7, 9, 11, 9);
                    line(canvas, 7, 12, 11, 12);
                    line(canvas, 11, 15, 20, 15);
                    line(canvas, 16.5f, 11.5f, 20, 15);
                    line(canvas, 16.5f, 18.5f, 20, 15);
                    break;

                case "activity":
                    // Build activity as a compact rising progress trace.
                    path(canvas, 3.5f, 18.5f, 3.5f, 14.5f, 8, 14.5f,
                            10.2f, 9.5f, 13.2f, 16, 16, 11.8f, 20.5f, 11.8f);
                    line(canvas, 3.5f, 20.5f, 20.5f, 20.5f);
                    break;

                case "drivers":
                    // Chip body and four aligned connector pairs.
                    canvas.drawRoundRect(6.5f, 6.5f, 17.5f, 17.5f, 2.5f, 2.5f, paint);
                    canvas.drawRoundRect(9.2f, 9.2f, 14.8f, 14.8f, 1.2f, 1.2f, paint);
                    for (int i = 0; i < 4; i++) {
                        float p = 8.5f + i * 2.3f;
                        line(canvas, p, 3.5f, p, 6.5f);
                        line(canvas, p, 17.5f, p, 20.5f);
                        line(canvas, 3.5f, p, 6.5f, p);
                        line(canvas, 17.5f, p, 20.5f, p);
                    }
                    break;

                case "device":
                    // A phone silhouette with a distinct home indicator.
                    canvas.drawRoundRect(6.5f, 2.8f, 17.5f, 21.2f, 2.5f, 2.5f, paint);
                    line(canvas, 10, 5.6f, 14, 5.6f);
                    line(canvas, 10, 18.4f, 14, 18.4f);
                    break;

                default:
                    // A restrained generic document mark for any future tab.
                    canvas.drawRoundRect(5, 3, 19, 21, 2.2f, 2.2f, paint);
                    line(canvas, 8.5f, 8, 15.5f, 8);
                    line(canvas, 8.5f, 12, 15.5f, 12);
                    line(canvas, 8.5f, 16, 13.5f, 16);
                    break;
            }
            canvas.restore();
        }
    }

    private void updateNav() {
        if (nav == null) return;
        final int indicatorToken = ++navAnimationToken;
        if (navIndicator != null) navIndicator.setBackground(round(tint(BLUE, 0x22), 16, 0, 0));
        for (int i = 0; i < nav.getChildCount(); i++) {
            LinearLayout item = (LinearLayout) nav.getChildAt(i);
            boolean selected = page.equals(item.getTag());
            NavIcon glyph = (NavIcon) item.getChildAt(0);
            TextView caption = (TextView) item.getChildAt(1);
            glyph.setSelected(selected);
            item.setSelected(selected);
            item.setContentDescription(caption.getText().toString() + (selected ? ", selected" : ""));
            caption.setTextColor(selected ? BLUE : MUTED);
            item.setBackgroundColor(Color.TRANSPARENT);
            glyph.animate().cancel();
            caption.animate().cancel();
            if (reduceMotion) {
                glyph.setScaleX(1f); glyph.setScaleY(1f); glyph.setTranslationY(0f);
                caption.setAlpha(1f);
            } else {
                glyph.animate().scaleX(selected ? 1.06f : 1f).scaleY(selected ? 1.06f : 1f)
                        .translationY(0).setDuration(260)
                        .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f)).start();
                caption.animate().alpha(selected ? 1f : .68f).setDuration(200)
                        .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f)).start();
            }
        }
        boolean hasVisibleSelection = false;
        for (int i = 0; i < nav.getChildCount(); i++) {
            View item = nav.getChildAt(i);
            if (item.getVisibility() == View.VISIBLE && page.equals(item.getTag())) { hasVisibleSelection = true; break; }
        }
        if (navIndicator != null) navIndicator.setVisibility(hasVisibleSelection ? View.VISIBLE : View.GONE);
        if (navIndicator != null && nav != null && hasVisibleSelection) {
            nav.post(() -> {
                if (indicatorToken != navAnimationToken || nav.getChildCount() == 0 || nav.getWidth() == 0) return;
                int index = -1;
                for (int i = 0; i < nav.getChildCount(); i++) {
                    View candidate = nav.getChildAt(i);
                    if (candidate.getVisibility() == View.VISIBLE && page.equals(candidate.getTag())) { index = i; break; }
                }
                if (index < 0) return;
                View selectedItem = nav.getChildAt(index);
                if (selectedItem == null || selectedItem.getWidth() == 0) return;
                float target = nav.getLeft() + selectedItem.getLeft() + dp(4);
                FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) navIndicator.getLayoutParams();
                int width = Math.max(0, selectedItem.getWidth() - dp(8));
                if (lp.width != width) { lp.width = width; navIndicator.setLayoutParams(lp); }
                navIndicator.animate().cancel();
                if (reduceMotion || !navIndicatorInitialized) {
                    navIndicator.setTranslationX(target);
                    navIndicatorInitialized = true;
                } else {
                    navIndicator.animate().translationX(target).setDuration(190)
                            .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f))
                            .start();
                }
            });
        }
    }

    private void showPage(String id) {
        if (folder != null) selectedGameFolder = folder.getText().toString().trim();
        page = id;
        final int transition = ++pageTransition;
        updateNav();
        pageHost.animate().cancel();
        pageHost.animate().alpha(0f).translationY(reduceMotion ? 0 : dp(4)).setDuration(reduceMotion ? 0 : 110).setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator()).withEndAction(() -> {
            if (root == null || transition != pageTransition) return;
            clearGlassSurfaces();
            pageHost.removeAllViews();
            if ("setup".equals(id)) buildSetup();
            else if ("port".equals(id)) buildPort();
            else if ("device".equals(id)) buildDevice();
            else if ("drivers".equals(id)) buildDrivers();
            else buildActivity();
            pageHost.setAlpha(0f);
            pageHost.setTranslationY(reduceMotion ? 0 : dp(4));
            pageHost.animate().alpha(1f).translationY(0).setDuration(reduceMotion ? 0 : 190)
                    .setInterpolator(new android.view.animation.PathInterpolator(.2f,.7f,.2f,1f)).start();
        }).start();
        if ("setup".equals(id)) {
            pageTitle.setText("Setup");
            pageSubtitle.setText("A quick health check of your build environment.");
        } else if ("port".equals(id)) {
            pageTitle.setText("Home");
            pageSubtitle.setText("Prepare your Tomodachi Life build.");
        } else if ("device".equals(id)) {
            pageTitle.setText("Devices");
            pageSubtitle.setText("Connect your phone and manage game data transfers.");
        } else if ("drivers".equals(id)) {
            pageTitle.setText("Graphics");
            pageSubtitle.setText("Inspect renderer behaviour and manage compatible Vulkan drivers.");
        } else {
            pageTitle.setText("Builds");
            pageSubtitle.setText("Track progress, inspect logs, and manage finished exports.");
            refreshActivity();
        }
    }

    private void buildSetup() {
        final boolean firstRun = !setupComplete;

        TextView eyebrow = text(firstRun ? "WELCOME TO TOMODACHI ANDROID" : "PORT SETTINGS", 11, BLUE, true);
        eyebrow.setLetterSpacing(.12f);
        pageHost.addView(eyebrow);

        TextView headline = text(firstRun ? "Let’s get things ready." : "Workspace settings", 29, TEXT, true);
        headline.setLetterSpacing(-.04f);
        addTop(pageHost, headline, 10);
        addTop(pageHost, text(firstRun
                ? "A few tools make it possible to prepare and build Tomodachi Life on Android. We’ll take care of the setup."
                : "Manage your build tools, saved file locations, and workspace health from one place.", 14, MUTED, false), 8);

        LinearLayout workspace = card();
        LinearLayout header = new LinearLayout(activity);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.addView(text("Your workspace", 20, TEXT, true), new LinearLayout.LayoutParams(0, -2, 1));
        TextView reload = text("Reload", 15, BLUE, true);
        reload.setGravity(Gravity.CENTER);
        reload.setPadding(dp(10), dp(8), dp(10), dp(8));
        reload.setMinHeight(dp(44));
        reload.setMinWidth(dp(44));
        reload.setFocusable(true);
        reload.setContentDescription("Reload workspace checks and saved paths");
        reload.setOnClickListener(v -> reloadWorkspace());
        header.addView(reload);
        workspace.addView(header);

        setupSummary = text("Checking your build environment…", 15, MUTED, false);
        setupSummary.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        addTop(workspace, setupSummary, 9);
        setupProgress = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        setupProgress.setMax(1000);
        setupProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(BLUE));
        setupProgress.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(SURFACE_2));
        setupProgress.setContentDescription("Build environment check progress");
        addTop(workspace, setupProgress, 12);
        setupDetails = text("Your environment checks will appear here.", 13, MUTED, false);
        setupDetails.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        setupDetails.setLineSpacing(dp(3), 1f);
        addTop(workspace, setupDetails, 10);
        setupCheckList = new LinearLayout(activity);
        setupCheckList.setOrientation(LinearLayout.VERTICAL);
        setupCheckList.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        addTop(workspace, setupCheckList, 8);
        Button check = pill("Check environment", false);
        addAction(workspace, check, "Refreshes all ten environment checks without reinstalling anything.", 10);
        check.setOnClickListener(v -> refreshDoctor(true));
        pageHost.addView(workspace);

        LinearLayout files = card();
        files.addView(text("File locations", 20, TEXT, true));
        addTop(files, text("Choose the actual prod.keys file. Once selected, Tomodachi Android saves its location automatically.", 13, MUTED, false), 7);
        keys = field("Path to prod.keys");
        keys.setSingleLine(true);
        addTop(files, keys, 11);
        Button browseKeys = pill("Choose prod.keys file", false);
        addAction(files, browseKeys, "Opens Android’s file picker. Select the file itself, not its parent folder.", 7);
        browseKeys.setOnClickListener(v -> activity.pickNativePath("keys", false));

        output = field("Default export folder");
        addTop(files, output, 12);
        Button browseOutput = pill("Choose export folder", false);
        addAction(files, browseOutput, "Choose where completed APKs should be stored.", 7);
        browseOutput.setOnClickListener(v -> activity.pickNativePath("setup_output", true));
        Button save = primary("Save file locations");
        addAction(files, save, "Saves both paths for future ports.", 10);
        save.setOnClickListener(v -> saveConfig());
        pageHost.addView(files);

        LinearLayout porter = card();
        porter.addView(text("Porter", 20, TEXT, true));
        addTop(porter, text("Keep the porter revision current. Updating it does not remove completed APKs.", 13, MUTED, false), 7);
        Button updatePorter = primary("Check for porter updates");
        addAction(porter, updatePorter, "Downloads and validates the latest compatible porter in the background.", 9);
        updatePorter.setOnClickListener(v -> {
            setBusy(updatePorter, true);
            post("/api/repair", new JSONObject(), r -> {
                setBusy(updatePorter, false);
                if (r.optBoolean("started")) {
                    toast("Porter update started. Follow it in Builds.");
                    showPage("activity");
                    refreshActivity();
                } else toast(r.optString("error", "Could not start porter update."));
            });
        });
        pageHost.addView(porter);


            LinearLayout tools = card();
            tools.addView(text("Repair tools", 20, TEXT, true));
            addTop(tools, text("Use these if a required component is missing or damaged.", 13, MUTED, false), 7);
            Button repair = pill("Repair Android build tools", false);
            addAction(tools, repair, "Checks and reinstalls the Android NDK and required utilities.", 8);
            repair.setOnClickListener(v -> post("/api/tools", new JSONObject(), r -> {
                if (r.optBoolean("started")) { toast("Build tools repair started."); showPage("activity"); }
                else toast(r.optString("error", "Another task is already running."));
            }));
            Button dotnet = pill("Repair .NET tools", false);
            addAction(tools, dotnet, "Restores the phone-ready .NET toolchain.", 8);
            dotnet.setOnClickListener(v -> post("/api/prebuilt", new JSONObject(), r -> {
                if (r.optBoolean("started")) { toast(".NET tools repair started."); showPage("activity"); }
                else toast(r.optString("error", "Could not start .NET tools repair."));
            }));
            pageHost.addView(tools);

            LinearLayout storage = card();
            storage.addView(text("Storage", 20, TEXT, true));
            addTop(storage, text("Remove temporary build files without touching finished APKs or exported game data.", 13, MUTED, false), 7);
            Button clean = destructive("Remove temporary files");
            addAction(storage, clean, "Only temporary working files are eligible for cleanup.", 8);
            clean.setOnClickListener(v -> new android.app.AlertDialog.Builder(activity)
                    .setTitle("Remove temporary files?")
                    .setMessage("This deletes temporary build files to free storage. Finished APKs and exported game data are kept.")
                    .setNegativeButton("Cancel", null)
                    .setPositiveButton("Remove files", (d, which) ->
                            post("/api/clean", new JSONObject(), result -> {
                                if (result.has("error")) toast(result.optString("error"));
                                else toast(result.optString("freed", "Cleanup finished"));
                            }))
                    .show());
            pageHost.addView(storage);


        loadConfig();
        refreshDoctor();
    }

    private View setupCheckRow(String name, String state, int color, String semanticState) {
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(44));
        row.setPadding(dp(4), dp(5), dp(4), dp(5));

        TextView marker = text("ready".equals(semanticState) ? "✓"
                : "required".equals(semanticState) ? "!" : "○", 17, color, true);
        marker.setGravity(Gravity.CENTER);
        marker.setContentDescription("Status: " + semanticState);
        row.addView(marker, new LinearLayout.LayoutParams(dp(28), -2));

        TextView label = text(name, 15, TEXT, false);
        label.setMaxLines(3);
        LinearLayout.LayoutParams labelLp = new LinearLayout.LayoutParams(0, -2, 1);
        labelLp.leftMargin = dp(8);
        row.addView(label, labelLp);

        TextView status = text(state, 13, color, true);
        status.setGravity(Gravity.CENTER_VERTICAL | Gravity.END);
        status.setMaxLines(2);
        row.addView(status, new LinearLayout.LayoutParams(-2, -2));
        row.setContentDescription(name + ". " + state);
        row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        return row;
    }

    private LinearLayout setupStep(String number, String title, String detail) {
        LinearLayout row = new LinearLayout(activity);
        row.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout marker = new LinearLayout(activity);
        marker.setGravity(Gravity.CENTER);
        TextView numberView = text(number, 12, BLUE, true);
        numberView.setGravity(Gravity.CENTER);
        marker.addView(numberView, new LinearLayout.LayoutParams(-1, -1));
        marker.setBackground(round(tint(BLUE, isDarkPalette() ? 0x35 : 0x18), 18, 0, 0));
        row.addView(marker, new LinearLayout.LayoutParams(dp(34), dp(34)));
        LinearLayout copy = new LinearLayout(activity);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPadding(dp(12), 0, 0, 0);
        copy.addView(text(title, 15, TEXT, true));
        TextView subtitle = text(detail, 12, MUTED, false);
        addTop(copy, subtitle, 4);
        row.addView(copy, new LinearLayout.LayoutParams(0, -2, 1));
        return row;
    }

    private void buildPort() {
        LinearLayout source = card();
        source.addView(text("Tomodachi Life game files", 17, TEXT, true));
        source.addView(text("Choose the folder directly containing your Tomodachi Life dump and update. This app checks the title ID before it starts a build.", 13, MUTED, false));
        folder = field("Game folder path");
        addTop(source, folder, 12);
        Button browse = pill("Browse folders", false);
        addAction(source, browse, "Pick the folder that contains your game files.", 8);
        browse.setOnClickListener(v -> activity.pickNativePath("folder", true));
        pageHost.addView(source);

        LinearLayout quickOptions = card();
        quickOptions.addView(text("Build preferences", 17, TEXT, true));
        touch = check("Touch controls");
        fps60 = check("Enable 60 FPS profile");
        install = check("Install APK when finished");
        quickOptions.addView(checkRow(touch, "Adds on-screen controls to the ported game. Leave off if you use a controller or the game has its own touch interface."));
        fps60.setChecked(false); // Tomodachi profile supplies its own frame-rate configuration.
        quickOptions.addView(checkRow(install, "Automatically installs the generated APK on this device after a successful port."));
        pageHost.addView(quickOptions);

        LinearLayout advanced = card();
        advanced.addView(text("Advanced options", 17, TEXT, true));
        TextView advancedToggle = text("Show advanced options  +", 15, BLUE, true);
        advancedToggle.setPadding(dp(4), dp(8), dp(4), dp(8));
        advancedToggle.setMinHeight(dp(44));
        advancedToggle.setFocusable(true);
        advancedToggle.setContentDescription("Show advanced porting options");
        LinearLayout advancedBody = new LinearLayout(activity);
        advancedBody.setOrientation(LinearLayout.VERTICAL);
        advancedBody.setVisibility(preferences.getBoolean("advanced_options_open", false) ? View.VISIBLE : View.GONE);
        addTop(advanced, advancedToggle, 3);
        advanced.addView(advancedBody);
        advancedToggle.setOnClickListener(v -> {
            boolean open = advancedBody.getVisibility() != View.VISIBLE;
            advancedBody.setVisibility(open ? View.VISIBLE : View.GONE);
            advancedToggle.setText(open ? "Hide advanced options  −" : "Show advanced options  +");
            preferences.edit().putBoolean("advanced_options_open", open).apply();
        });
        advancedToggle.setText(advancedBody.getVisibility() == View.VISIBLE ? "Hide advanced options  −" : "Show advanced options  +");
        LinearLayout buildOptions = new LinearLayout(activity);
        buildOptions.setOrientation(LinearLayout.VERTICAL);
        buildOptions.setPadding(dp(15), dp(14), dp(15), dp(14));
        buildOptions.setBackground(round(SURFACE_2, 15, isDarkPalette() ? 0xFF48484A : 0xFFE0E0E5, 1));
        buildOptions.addView(text("Build options", 16, TEXT, true));
        addTop(buildOptions, text("Parallel jobs controls how many compile tasks run at the same time. More jobs can shorten build time, but use more memory. If your phone runs low on RAM, use a lower value.", 13, MUTED, false), 6);
        jobs = field("Parallel jobs (1–8)");
        jobs.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        jobs.setText(preferences.getString("default_jobs", "3"));
        portOutput = field("Output folder override (optional)");
        portOutput.setText(preferences.getString("default_output", ""));
        addTop(buildOptions, jobs, 10);
        addTop(buildOptions, text("Output folder", 13, TEXT, true), 12);
        addTop(buildOptions, portOutput, 6);
        Button browsePortOutput = pill("Choose output folder", false);
        addAction(buildOptions, browsePortOutput, "Select a different destination for this port only.", 7);
        browsePortOutput.setOnClickListener(v -> activity.pickNativePath("port_output", true));
        advancedBody.addView(buildOptions);

        replaceSigner = check("Replace APK signer when needed");
        keepWork = check("Keep temporary build files");
        LinearLayout driverShortcut = card();
        driverShortcut.addView(text("Graphics drivers", 16, TEXT, true));
        addTop(driverShortcut, text("Driver management now lives in its own tab, with automatic compatibility detection and installation.", 13, MUTED, false), 5);
        Button openDrivers = pill("Open driver manager", true);
        addTop(driverShortcut, openDrivers, 9);
        openDrivers.setOnClickListener(v -> showPage("drivers"));
        advancedBody.addView(driverShortcut);
        advancedBody.addView(checkRow(replaceSigner, "Re-signs the output APK when its existing signing configuration prevents installation."));
        addTop(advancedBody, text("Build files", 15, TEXT, true), 9);
        advancedBody.addView(checkRow(keepWork, "Keeps intermediate files after the port finishes. Uses additional storage and can help with troubleshooting."));
        pageHost.addView(advanced);

        LinearLayout action = card();
        action.addView(text("Ready when you are", 17, TEXT, true));
        action.addView(text("The build runs in the background and keeps its output files after completion.", 13, MUTED, false));
        Button go = primary("Inspect and start port");
        addAction(action, go, "Checks the selected game folder first, then starts the build if it passes validation.", 14);
        go.setOnClickListener(v -> startPort());
        pageHost.addView(action);
        restoreDraft();
        selectedGameFolder = folder == null ? selectedGameFolder : folder.getText().toString().trim();
        applyGameDriverProfile();
    }

    /** A compact, native-feeling menu instead of Android's default spinner popup. */
    private final class AppleMenuSpinner extends Spinner {
        private String menuTitle = "Choose an option";

        AppleMenuSpinner(Activity context) { super(context); }

        void setMenuTitle(String title) { menuTitle = title; }

        @Override public boolean performClick() {
            if (getAdapter() == null || getAdapter().getCount() == 0) return true;
            Dialog dialog = new Dialog(activity);
            LinearLayout panel = new LinearLayout(activity);
            panel.setOrientation(LinearLayout.VERTICAL);
            panel.setPadding(dp(18), dp(16), dp(18), dp(14));
            panel.setBackground(round(SURFACE, 22, isDarkPalette() ? 0xFF48484A : 0xFFE1E1E6, 1));

            TextView heading = text(menuTitle, 20, TEXT, true);
            panel.addView(heading, new LinearLayout.LayoutParams(-1, -2));
            TextView hint = text("Select an option", 13, MUTED, false);
            LinearLayout.LayoutParams hintLp = new LinearLayout.LayoutParams(-1, -2);
            hintLp.topMargin = dp(4);
            panel.addView(hint, hintLp);

            View divider = new View(activity);
            divider.setBackgroundColor(isDarkPalette() ? 0xFF3A3A3C : 0xFFE5E5EA);
            LinearLayout.LayoutParams dividerLp = new LinearLayout.LayoutParams(-1, dp(1));
            dividerLp.topMargin = dp(13);
            dividerLp.bottomMargin = dp(8);
            panel.addView(divider, dividerLp);

            ScrollView choicesScroll = new ScrollView(activity);
            choicesScroll.setFillViewport(false);
            choicesScroll.setVerticalScrollBarEnabled(false);
            LinearLayout choices = new LinearLayout(activity);
            choices.setOrientation(LinearLayout.VERTICAL);
            int selected = getSelectedItemPosition();
            for (int i = 0; i < getAdapter().getCount(); i++) {
                final int index = i;
                boolean active = i == selected;
                LinearLayout row = new LinearLayout(activity);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setPadding(dp(12), dp(11), dp(12), dp(11));
                row.setMinimumHeight(dp(48));
                row.setBackground(round(active ? tint(BLUE, isDarkPalette() ? 0x35 : 0x18) : Color.TRANSPARENT, 12, 0, 0));

                TextView label = text(String.valueOf(getAdapter().getItem(i)), 15, TEXT, active);
                row.addView(label, new LinearLayout.LayoutParams(0, -2, 1f));
                TextView checkmark = text(active ? "✓" : "", 17, BLUE, true);
                checkmark.setGravity(Gravity.CENTER);
                row.addView(checkmark, new LinearLayout.LayoutParams(dp(24), -2));
                row.setClickable(true);
                row.setFocusable(true);
                row.setOnClickListener(v -> {
                    setSelection(index);
                    if (hapticsEnabled) v.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
                    dialog.dismiss();
                });
                LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(-1, -2);
                rowLp.bottomMargin = dp(3);
                choices.addView(row, rowLp);
            }
            choicesScroll.addView(choices);
            int maxHeight = Math.min(dp(360), activity.getResources().getDisplayMetrics().heightPixels - dp(180));
            panel.addView(choicesScroll, new LinearLayout.LayoutParams(-1, Math.max(dp(72), maxHeight)));
            dialog.setContentView(panel);
            dialog.show();
            Window window = dialog.getWindow();
            if (window != null) {
                window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
                window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
                WindowManager.LayoutParams attrs = window.getAttributes();
                attrs.dimAmount = .28f;
                window.setAttributes(attrs);
                int width = Math.min(dp(420), activity.getResources().getDisplayMetrics().widthPixels - dp(40));
                window.setLayout(width, -2);
                window.setGravity(Gravity.CENTER);
            }
            return true;
        }
    }

    /** Selected value control: quiet grouped surface, clear label, and a simple disclosure mark. */
    private ArrayAdapter<String> appleMenuAdapter(java.util.List<String> values) {
        return new ArrayAdapter<String>(activity, android.R.layout.simple_spinner_item, values) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                LinearLayout control = new LinearLayout(activity);
                control.setGravity(Gravity.CENTER_VERTICAL);
                control.setPadding(dp(14), dp(3), dp(14), dp(3));
                control.setMinimumHeight(dp(50));
                control.setBackground(round(SURFACE_2, 14, isDarkPalette() ? 0xFF48484A : 0xFFE1E1E6, 1));
                TextView value = text(getItem(position), 15, TEXT, false);
                control.addView(value, new LinearLayout.LayoutParams(0, -2, 1f));
                TextView disclosure = text("⌄", 20, MUTED, false);
                disclosure.setGravity(Gravity.CENTER);
                control.addView(disclosure, new LinearLayout.LayoutParams(dp(24), -2));
                return control;
            }
        };
    }

    private void configureRendererCapture(boolean enabled) {
        String path = rendererDataFolder == null ? "" : rendererDataFolder.getText().toString().trim();
        if (path.isEmpty()) {
            toast("Choose the Tomodachi data-pack folder first.");
            return;
        }
        preferences.edit().putString("renderer_data_folder", path).apply();
        if (!ProotService.ready) {
            toast("Open Setup and wait for the local service to become ready.");
            return;
        }
        try {
            JSONObject body = new JSONObject();
            body.put("data", path);
            body.put("enabled", enabled);
            if (rendererDiagStatus != null) rendererDiagStatus.setText("Updating the data pack…");
            post("/api/renderer/diagnostics", body, result -> {
                boolean ok = result.optBoolean("ok");
                String message = result.optString(ok ? "message" : "error", ok ? "Renderer settings updated." : "Could not update renderer settings.");
                if (rendererDiagStatus != null && "drivers".equals(page)) rendererDiagStatus.setText(message);
                if (!ok) toast(message);
                else toast(enabled ? "Render-pass capture prepared." : "Render-pass capture disabled.");
            });
        } catch (Exception error) {
            toast("Could not prepare renderer capture: " + error.getMessage());
        }
    }

    private void buildDrivers() {
        LinearLayout intro = card();
        TextView eyebrow = text("DEVICE GRAPHICS", 11, BLUE, true);
        eyebrow.setLetterSpacing(.12f);
        intro.addView(eyebrow);
        addTop(intro, text("Your graphics setup", 25, TEXT, true), 7);
        addTop(intro, text("Tomodachi Android checks your GPU, game profile, and available driver builds. It installs compatible app-local drivers without replacing Android's system driver.", 15, MUTED, false), 7);
        driverDeviceInfo = text("Detecting GPU and Vulkan support…", 13, MUTED, false);
        driverDeviceInfo.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        addTop(intro, driverDeviceInfo, 12);
        pageHost.addView(intro);

        LinearLayout diagnostics = card();
        diagnostics.addView(text("Renderer diagnostics", 20, TEXT, true));
        addTop(diagnostics, text("Capture one Vulkan submission's render-pass map. It records colour and depth attachment sizes, formats, and pass information in the game log. It does not change resolution or improve FPS.", 13, MUTED, false), 6);
        rendererDataFolder = field("Tomodachi data-pack folder");
        rendererDataFolder.setText(preferences.getString("renderer_data_folder", ""));
        addTop(diagnostics, rendererDataFolder, 9);
        Button browseRendererData = pill("Choose data-pack folder", false);
        addTop(diagnostics, browseRendererData, 7);
        browseRendererData.setOnClickListener(v -> activity.pickNativePath("renderer_data", true));
        Button prepareRendererCapture = primary("Prepare one-submission capture");
        addTop(diagnostics, prepareRendererCapture, 9);
        prepareRendererCapture.setOnClickListener(v -> configureRendererCapture(true));
        Button disableRendererCapture = pill("Disable capture", false);
        addTop(diagnostics, disableRendererCapture, 7);
        disableRendererCapture.setOnClickListener(v -> configureRendererCapture(false));
        rendererDiagStatus = text("Choose the generated data-pack folder. The capture setting is written to env.txt and takes effect the next time the game starts.", 12, MUTED, false);
        addTop(diagnostics, rendererDiagStatus, 8);
        pageHost.addView(diagnostics);

        LinearLayout automatic = card();
        automatic.addView(text("Automatic driver", 20, TEXT, true));
        addTop(automatic, text("Recommended. Tomodachi Android chooses the safest compatible driver for this game. It can install a verified Turnip build when your Adreno GPU supports it, then only activates it for profiles that need it.", 13, MUTED, false), 6);
        driverModeSpinner = new AppleMenuSpinner(activity);
        driverModeSpinner.setMenuTitle("Driver preference");
        driverModeSpinner.setAdapter(appleMenuAdapter(java.util.Arrays.asList(
                "Auto · recommended", "Android system Vulkan", "Mesa Turnip", "Custom library")));
        addTop(automatic, text("Driver preference", 13, TEXT, true), 10);
        addTop(automatic, driverModeSpinner, 6);
        pageHost.addView(automatic);

        LinearLayout installed = card();
        installed.addView(text("Installed drivers", 20, TEXT, true));
        addTop(installed, text("App-local libraries available to compatible game profiles.", 13, MUTED, false), 4);
        installedDriverSpinner = new AppleMenuSpinner(activity);
        installedDriverSpinner.setMenuTitle("Installed drivers");
        addTop(installed, installedDriverSpinner, 8);
        LinearLayout installedActions = new LinearLayout(activity);
        installedActions.setOrientation(LinearLayout.HORIZONTAL);
        Button refreshDrivers = pill("Refresh", false);
        Button setDriverDefault = pill("Set as default", false);
        installedActions.addView(refreshDrivers, new LinearLayout.LayoutParams(0, -2, 1));
        installedActions.addView(setDriverDefault, new LinearLayout.LayoutParams(0, -2, 1));
        addTop(installed, installedActions, 7);
        refreshDrivers.setOnClickListener(v -> { autoDriverInstallStarted = false; loadDriverManager(); });
        setDriverDefault.setOnClickListener(v -> saveTurnipDefault());
        pageHost.addView(installed);

        LinearLayout catalogue = card();
        catalogue.addView(text("Driver catalogue", 20, TEXT, true));
        addTop(catalogue, text("Multiple verified community Turnip builds from maintained driver repositories. Every download must match its published SHA-256 checksum before it is installed.", 13, MUTED, false), 6);
        catalogDriverSpinner = new AppleMenuSpinner(activity);
        catalogDriverSpinner.setMenuTitle("Available driver builds");
        addTop(catalogue, catalogDriverSpinner, 8);
        Button downloadDriver = primary("Install selected driver");
        addTop(catalogue, downloadDriver, 8);
        downloadDriver.setOnClickListener(v -> downloadSelectedDriver());
        pageHost.addView(catalogue);

        LinearLayout custom = card();
        custom.addView(text("Custom driver", 20, TEXT, true));
        addTop(custom, text("For advanced users. Select an arm64 Vulkan library supplied by a trusted source.", 13, MUTED, false), 5);
        vulkan = field("Path to an arm64 Vulkan .so or .zip");
        addTop(custom, vulkan, 8);
        Button browseVulkan = pill("Choose driver file", false);
        addTop(custom, browseVulkan, 7);
        browseVulkan.setOnClickListener(v -> activity.pickNativePath("vulkan", false));
        pageHost.addView(custom);

        LinearLayout status = card();
        status.addView(text("Compatibility and status", 16, TEXT, true));
        driverStatus = text("Checking driver catalogue…", 13, MUTED, false);
        driverStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        addTop(status, driverStatus, 7);
        pageHost.addView(status);
        applyGameDriverProfile();
        driverModeSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                String mode = position == 1 ? "system" : position == 2 ? "turnip" : position == 3 ? "custom" : "auto";
                activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE).edit()
                        .putString(driverProfileKey() + ":mode", mode).apply();
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        installedDriverSpinner.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> parent, View view, int position, long id) {
                Object tag = installedDriverSpinner.getTag();
                if (tag instanceof java.util.ArrayList) {
                    java.util.ArrayList<?> paths = (java.util.ArrayList<?>) tag;
                    if (position >= 0 && position < paths.size())
                        activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE).edit()
                                .putString(driverProfileKey() + ":path", String.valueOf(paths.get(position))).apply();
                }
            }
            @Override public void onNothingSelected(android.widget.AdapterView<?> parent) { }
        });
        loadDriverManager();
    }

    private void buildDevice() {
        LinearLayout pair = card();
        pair.addView(text("Pair this phone", 17, TEXT, true));
        pair.addView(text("Use Android Wireless debugging to pair Tomodachi Android with this same device. Once paired, the app can reconnect automatically.", 13, MUTED, false));
        pairHost = field("IP address and pairing port");
        pairCode = field("6-digit pairing code");
        addTop(pair, pairHost, 12);
        addTop(pair, pairCode, 8);
        Button pairButton = primary("Pair device");
        addAction(pair, pairButton, "Uses the pairing code shown in Android Wireless debugging.", 12);
        pairButton.setOnClickListener(v -> adbAction("pair"));
        pageHost.addView(pair);

        LinearLayout connect = card();
        connect.addView(text("Connection", 17, TEXT, true));
        connectHost = field("IP address and connection port");
        addTop(connect, connectHost, 10);
        Button connectButton = pill("Connect now", false);
        Button autoButton = pill("Reconnect automatically", false);
        Button forgetButton = destructive("Forget paired device");
        addAction(connect, connectButton, "Connects to the paired device using its connection port.", 9);
        addAction(connect, autoButton, "Reconnects to the saved device when Wireless debugging is available.", 8);
        addAction(connect, forgetButton, "Clears the saved pairing so automatic reconnection stops.", 8);
        connectButton.setOnClickListener(v -> adbAction("connect"));
        autoButton.setOnClickListener(v -> adbAction("auto"));
        forgetButton.setOnClickListener(v -> new android.app.AlertDialog.Builder(activity)
                .setTitle("Forget paired device?")
                .setMessage("This clears the saved wireless debugging pairing. You can pair the device again later.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Forget", (d, which) -> adbAction("forget"))
                .show());
        pageHost.addView(connect);

        LinearLayout status = card();
        status.addView(text("Device status", 17, TEXT, true));
        deviceStatus = text("Checking connection…", 15, MUTED, false);
        deviceStatus.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        addTop(status, deviceStatus, 8);
        Button refresh = pill("Refresh devices", false);
        addAction(status, refresh, "Checks the current ADB connection state.", 10);
        refresh.setOnClickListener(v -> refreshDevices());
        deviceOutput = text("", 12, MUTED, false);
        addTop(status, deviceOutput, 8);
        pageHost.addView(status);
        refreshDevices();
    }

    private void adbAction(String operation) {
        JSONObject body = new JSONObject();
        try {
            body.put("op", operation);
            if ("pair".equals(operation)) {
                body.put("host", pairHost.getText().toString().trim());
                body.put("code", pairCode.getText().toString().trim());
            } else if ("connect".equals(operation)) {
                body.put("host", connectHost.getText().toString().trim());
            }
        } catch (Exception ignored) { }
        post("/api/adb", body, result -> {
            String message = result.optString("out", result.optString("error", "Request finished"));
            toast(message);
            if (deviceOutput != null) deviceOutput.setText(message);
            refreshDevices();
        });
    }

    private void refreshDevices() {
        get("/api/devices", result -> {
            if (deviceStatus == null) return;
            boolean ready = result.optBoolean("ready");
            boolean paired = result.optBoolean("paired");
            deviceStatus.setText(ready ? "Connected and ready" : paired ? "Paired. Waiting for Wireless debugging to reconnect." : "Not connected. Pair once to enable wireless debugging.");
            deviceStatus.setTextColor(ready ? GREEN : paired ? ORANGE : MUTED);
            deviceStatus.setContentDescription(ready ? "Connection status: connected and ready"
                    : paired ? "Connection status: paired, waiting for wireless debugging to reconnect"
                    : "Connection status: not connected. Pair this phone to continue.");
            JSONArray devices = result.optJSONArray("devices");
            StringBuilder b = new StringBuilder();
            if (devices != null) for (int i=0;i<devices.length();i++) {
                JSONObject d = devices.optJSONObject(i);
                if (d != null) b.append(d.optString("serial")).append(" · ").append(d.optString("state")).append("\n");
            }
            if (result.has("error")) b.append(result.optString("error"));
            if (!result.optString("note").isEmpty()) b.append(result.optString("note"));
            deviceOutput.setText(b.toString());
        });
    }

    private void buildActivity() {
        LinearLayout progress = card();
        progress.addView(text("Current task", 17, TEXT, true));
        buildStage = text("No active task", 15, MUTED, false);
        buildStage.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        addTop(progress, buildStage, 8);
        buildElapsed = text("Elapsed: —", 12, MUTED, false);
        addTop(progress, buildElapsed, 4);
        buildFiles = text("Files processed: —", 12, MUTED, true);
        buildFiles.setVisibility(View.GONE);
        addTop(progress, buildFiles, 4);
        buildPercent = text("—", 13, BLUE, true);
        buildPercent.setContentDescription("Build completion percentage");
        addTop(progress, buildPercent, 4);
        buildProgress = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        buildProgress.setMax(1000);
        buildProgress.setProgressTintList(android.content.res.ColorStateList.valueOf(BLUE));
        buildProgress.setProgressBackgroundTintList(android.content.res.ColorStateList.valueOf(SURFACE_2));
        buildProgress.setContentDescription("Current build progress");
        addTop(progress, buildProgress, 8);
        Button cancel = destructive("Cancel task");
        addAction(progress, cancel, "Stops the active task. Completed output files are left untouched.", 12);
        cancel.setOnClickListener(v -> new android.app.AlertDialog.Builder(activity)
                .setTitle("Cancel the active task?")
                .setMessage("The current operation will stop. Any completed APK or exported game data will be kept.")
                .setNegativeButton("Keep working", null)
                .setPositiveButton("Cancel task", (d, which) ->
                        post("/api/cancel", new JSONObject(), result -> toast(result.optString("msg", "Cancellation requested"))))
                .show());
        currentTaskCard = progress;
        pageHost.addView(progress);

        LinearLayout logs = card();
        logs.addView(text("Build output", 17, TEXT, true));
        buildLog = text(lastBuildPrettyOutput.isEmpty() ? "Build steps will appear here when a task starts." : (showTechnicalBuildLog ? lastBuildOutput : lastBuildPrettyOutput), 13, MUTED, false);
        buildLog.setTextIsSelectable(true);
        buildLog.setTextSize(13);
        buildLog.setTypeface(Typeface.create(Typeface.MONOSPACE, Typeface.NORMAL));
        buildLog.setLineSpacing(dp(3), 1f);
        buildLog.setPadding(dp(12), dp(12), dp(12), dp(12));
        buildLog.setBackground(round(SURFACE_2, 10, 0, 0));
        addTop(logs, buildLog, 10);
        LinearLayout logActions = new LinearLayout(activity);
        logActions.setOrientation(LinearLayout.HORIZONTAL);
        Button technical = pill(showTechnicalBuildLog ? "Show clean log" : "Technical output", false);
        Button copy = pill("Copy log", false);
        logActions.addView(technical, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams copyLp = new LinearLayout.LayoutParams(0, -2, 1);
        copyLp.leftMargin = dp(8);
        logActions.addView(copy, copyLp);
        addTop(logs, logActions, 10);
        addTop(logs, text("Technical output shows the raw porter diagnostics. Copy log copies the full output so an error can be investigated.", 12, MUTED, false), 5);
        technical.setOnClickListener(v -> {
            showTechnicalBuildLog = !showTechnicalBuildLog;
            technical.setText(showTechnicalBuildLog ? "Show clean log" : "Technical output");
            if (buildLog != null) buildLog.setText(showTechnicalBuildLog ? lastBuildOutput : lastBuildPrettyOutput);
        });
        copy.setOnClickListener(v -> {
            android.content.ClipboardManager cm = (android.content.ClipboardManager) activity.getSystemService(Activity.CLIPBOARD_SERVICE);
            cm.setPrimaryClip(android.content.ClipData.newPlainText("Tomodachi Android log", lastBuildOutput));
            toast("Log copied");
        });
        pageHost.addView(logs);

        LinearLayout files = card();
        files.addView(text("Latest outputs", 17, TEXT, true));
        outputText = text("Loading…", 13, MUTED, false);
        addTop(files, outputText, 8);
        Button installButton = pill("Install latest APK", false);
        addAction(files, installButton, "Opens Android’s package installer for the latest completed APK.", 10);
        installButton.setOnClickListener(v -> {
            if (apkPath.isEmpty()) toast("No APK path available yet");
            else activity.installNativeApk(apkPath);
        });
        Button transfer = pill("Transfer game data with Shizuku", false);
        addAction(files, transfer, "Copies the finished game data into Android/data using Shizuku.", 8);
        transfer.setOnClickListener(v -> {
            if (dataPath.isEmpty()) toast("No data pack path available yet");
            else activity.installNativeData(dataPath, dataPackage);
        });
        pageHost.addView(files);
        refreshActivity();
    }

    private void refreshDoctor() { refreshDoctor(false); }

    private void refreshDoctor(boolean force) {
        get(force ? "/api/doctor?refresh=1" : "/api/doctor", r -> {
            if (root == null) return;
            if (r.optBoolean("pending")) {
                if (healthText != null) healthText.setText("Checking build environment…");
                if (setupSummary != null) setupSummary.setText("Checking installed components…");
                if (setupProgress != null) setupProgress.setIndeterminate(true);
                String stage = r.optString("stage", "");
                if (setupDetails != null) setupDetails.setText(stage.isEmpty()
                        ? "Preparing the build tools in the background. The environment check will start automatically afterward."
                        : stage);
                main.removeCallbacks(doctorPoll);
                main.postDelayed(doctorPoll, 1500);
                return;
            }
            JSONArray checks = r.optJSONArray("checks");
            if (checks == null) {
                if (setupProgress != null) setupProgress.setIndeterminate(false);
                String error = r.optString("error", "Setup check unavailable");
                if (healthText != null) healthText.setText(error);
                if (setupSummary != null) setupSummary.setText(error);
                if (setupDetails != null) setupDetails.setText("Retry the setup check in a moment.");
                return;
            }
            int good = 0, required = 0, missing = 0;
            if (setupCheckList != null) setupCheckList.removeAllViews();
            for (int i=0;i<checks.length();i++) {
                JSONObject c = checks.optJSONObject(i);
                if (c == null) continue;
                boolean ok = c.optBoolean("ok"), req = c.optBoolean("required");
                if (ok) good++;
                if (req) { required++; if (!ok) missing++; }
                if (setupCheckList != null) {
                    String checkName = c.optString("name", "Environment check");
                    String checkState = ok ? "Ready" : req ? "Needs attention" : "Optional";
                    setupCheckList.addView(setupCheckRow(checkName, checkState,
                            ok ? GREEN : req ? RED : MUTED, ok ? "ready" : req ? "required" : "optional"));
                }
            }
            int pct = checks.length() == 0 ? 0 : (int)(1000L * good / checks.length());
            boolean complete = checks.length() > 0 && missing == 0;
            boolean justCompleted = complete && !setupComplete;
            if (complete != setupComplete) {
                setupComplete = complete;
                savePreference("setup_complete", complete);
                updateNav();
            }
            String state = complete ? "Setup complete" : missing + " required component" + (missing == 1 ? " needs" : "s need") + " attention";
            String summary = good + " of " + checks.length() + " checks passing";
            if (healthText != null) healthText.setText(state + "\n" + summary);
            if (setupSummary != null) setupSummary.setText(state + "\n" + summary + (missing == 0 ? "\nYou can start porting. Setup stays available whenever you need it." : "\nInstall or repair the missing components below."));
            if (setupProgress != null) {
                setupProgress.setIndeterminate(false);
                setupProgress.setProgress(pct);
            }
            if (setupDetails != null) setupDetails.setText(missing == 0
                    ? "All required components are ready. Optional checks can be reviewed below."
                    : "Resolve the required items marked Needs attention. Optional items can be skipped.");
        });
    }

    private void loadOutputs() {
        get("/api/outputs", r -> {
            if (outputText == null) return;
            JSONArray items = r.optJSONArray("items");
            if (items == null || items.length() == 0) { outputText.setText("No completed APKs yet. Your exported games will appear here."); return; }
            StringBuilder b = new StringBuilder("Saved in ").append(r.optString("folder", "output folder")).append("\n\n");
            for (int i=0;i<Math.min(items.length(), 8);i++) {
                JSONObject x = items.optJSONObject(i);
                if (x == null) continue;
                b.append(x.optString("name")).append("\n").append(x.optString("apk"))
                        .append(" · ").append(String.format(java.util.Locale.US, "%.1f MB", x.optDouble("apk_bytes") / 1e6)).append("\n\n");
                if (i == 0) apkPath = x.optString("apk", "");
            }
            outputText.setText(b.toString());
        });
    }

    private void loadConfig() {
        get("/api/config", r -> {
            String keyPath = r.optString("keys", "");
            String outPath = r.optString("out", "");
            if (keys != null && !keys.hasFocus()) keys.setText(keyPath);
            if (output != null && !output.hasFocus()) output.setText(outPath);
            if (workspaceInfo != null) {
                String keyState = keyPath.isEmpty() ? "prod.keys: Not set" : "prod.keys: " + keyPath;
                String outState = outPath.isEmpty() ? "Export folder: Default location" : "Export folder: " + outPath;
                workspaceInfo.setText(keyState + "\n" + outState);
            }
        });
    }

    private void reloadWorkspace() {
        if (healthText != null) healthText.setText("Refreshing workspace…");
        if (setupSummary != null) setupSummary.setText("Reloading saved settings and checking tools…");
        loadConfig();
        refreshDoctor(true);
        loadOutputs();
        toast("Workspace refreshed");
    }

    private void saveConfig() {
        String keyPath = keys == null ? "" : keys.getText().toString().trim();
        if (!keyPath.isEmpty()) {
            java.io.File keyFile = new java.io.File(keyPath);
            if (!keyFile.isAbsolute()) {
                toast("That is only a filename, not a file location. Use Browse for prod.keys and select the actual file.");
                return;
            }
            if (!keyFile.isFile() || !keyFile.canRead()) {
                toast("Tomodachi Android cannot read a prod.keys file at " + keyPath + ". Browse to the file's actual location.");
                return;
            }
        }
        JSONObject a = new JSONObject(), b = new JSONObject();
        try {
            a.put("key", "keys"); a.put("value", keyPath);
            b.put("key", "out"); b.put("value", output == null ? "" : output.getText().toString().trim());
        } catch (Exception ignored) { }
        post("/api/config", a, x -> {
            if (!x.optBoolean("ok", false)) {
                toast(x.optString("msg", "Could not save the prod.keys location"));
                return;
            }
            post("/api/config", b, y -> {
                if (!y.optBoolean("ok", false)) toast(y.optString("msg", "Could not save output folder"));
                else toast("Configuration saved");
                refreshDoctor();
            });
        });
    }

    private int driverModeIndex(String mode) {
        if ("system".equals(mode)) return 1;
        if ("turnip".equals(mode)) return 2;
        if ("custom".equals(mode)) return 3;
        return 0;
    }

    private String selectedDriverMode() {
        if (driverModeSpinner == null) {
            return activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE)
                    .getString(driverProfileKey() + ":mode", "auto");
        }
        int position = driverModeSpinner.getSelectedItemPosition();
        return position == 1 ? "system" : position == 2 ? "turnip" : position == 3 ? "custom" : "auto";
    }

    private String driverProfileKey() {
        String game = folder == null ? selectedGameFolder : folder.getText().toString().trim();
        if (!game.isEmpty()) selectedGameFolder = game;
        return "game:" + game;
    }

    private void applyGameDriverProfile() {
        if (folder == null || driverModeSpinner == null) return;
        String game = folder == null ? selectedGameFolder : folder.getText().toString().trim();
        if (!game.isEmpty()) selectedGameFolder = game;
        if (game.equals(driverProfileLoadedFor)) return;
        android.content.SharedPreferences profiles = activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE);
        String key = "game:" + game;
        driverModeSpinner.setSelection(driverModeIndex(profiles.getString(key + ":mode", "auto")));
        if (vulkan != null) vulkan.setText(profiles.getString(key + ":path", ""));
        driverProfileLoadedFor = game;
    }

    private void loadDriverManager() {
        if (installedDriverSpinner == null || catalogDriverSpinner == null) return;
        if (driverStatus != null) {
            driverStatus.setText("Checking installed libraries and the online catalogue…");
            driverStatus.setTextColor(MUTED);
        }
        get("/api/drivers", installed -> {
            JSONArray rows = installed.optJSONArray("drivers");
            java.util.ArrayList<String> labels = new java.util.ArrayList<>();
            java.util.ArrayList<String> paths = new java.util.ArrayList<>();
            if (rows != null) for (int i = 0; i < rows.length(); i++) {
                JSONObject item = rows.optJSONObject(i);
                if (item == null) continue;
                String p = item.optString("path", "");
                paths.add(p);
                labels.add(item.optString("name", "Vulkan driver") + ("turnip".equals(item.optString("kind")) ? " · Turnip" : " · custom"));
            }
            if (labels.isEmpty()) { labels.add("No extra driver installed · using system/profile"); paths.add(""); }
            installedDriverSpinner.setAdapter(appleMenuAdapter(labels));
            installedDriverSpinner.setTag(paths);
            String preferred = activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE)
                    .getString(driverProfileKey() + ":path", "");
            int selected = paths.indexOf(preferred);
            if (selected < 0) selected = paths.indexOf(installed.optString("turnip_path", ""));
            if (selected >= 0) installedDriverSpinner.setSelection(selected);
            JSONObject device = installed.optJSONObject("device");
            if (device != null && driverDeviceInfo != null) {
                driverDeviceInfo.setText(device.optString("model", "Android device") + " · " +
                        device.optString("gpu", "GPU not detected") + " · " + device.optString("soc", "SoC not reported"));
                boolean supported = device.optBoolean("turnip_supported", false);
                boolean hasTurnip = !installed.optString("turnip_path", "").isEmpty();
                if (supported && !hasTurnip && !autoDriverInstallStarted) {
                    autoDriverInstallStarted = true;
                    if (driverStatus != null) {
                        driverStatus.setText("Installing the recommended compatible driver and verifying its checksum…");
                        driverStatus.setTextColor(ORANGE);
                    }
                    post("/api/drivers/auto-install", new JSONObject(), result -> {
                        if (driverStatus != null) {
                            driverStatus.setText(result.optString("message", result.optString("error", "Automatic driver setup finished.")));
                            driverStatus.setTextColor(result.optBoolean("ok") ? GREEN : RED);
                        }
                        if (result.optBoolean("ok")) loadDriverManager();
                    });
                }
            }
        });
        get("/api/drivers/catalog", catalog -> {
            driverCatalogAssets = catalog.optJSONArray("drivers");
            java.util.ArrayList<String> labels = new java.util.ArrayList<>();
            if (driverCatalogAssets != null) for (int i = 0; i < driverCatalogAssets.length(); i++) {
                JSONObject item = driverCatalogAssets.optJSONObject(i);
                if (item == null) continue;
                labels.add(item.optString("name", "Turnip driver") + " · " + item.optString("release", "community") + " · " +
                        String.format(java.util.Locale.ROOT, "%.1f MB", item.optLong("size", 0) / 1048576.0));
            }
            if (labels.isEmpty()) labels.add(catalog.optString("error", "No catalogue entries available"));
            catalogDriverSpinner.setAdapter(appleMenuAdapter(labels));
            if (driverStatus != null) {
                String support = catalog.optString("support", "External Turnip support is limited to supported Adreno GPUs.");
                JSONObject device = catalog.optJSONObject("device");
                boolean supportedGpu = device != null && device.optBoolean("turnip_supported", false);
                String compatibility = supportedGpu ? "This GPU is in the supported Adreno range."
                        : device == null || "unknown".equals(device.optString("family")) ? "GPU support could not be confirmed. Auto keeps the system/profile driver unless a game rule matches."
                        : "This GPU is outside this catalogue's Adreno 6xx/7xx support. Keep Android system Vulkan.";
                driverStatus.setText(catalog.optBoolean("ok")
                        ? "Ready. Catalogue " + catalog.optString("release", "") + " · " + catalog.optString("source", "community source") + " · " + support + " " + compatibility
                        : "Catalogue unavailable. " + catalog.optString("error", "Installed and system drivers remain usable."));
                driverStatus.setTextColor(catalog.optBoolean("ok") ? GREEN : ORANGE);
            }
        });
    }

    private void saveTurnipDefault() {
        if (installedDriverSpinner == null || installedDriverSpinner.getSelectedItemPosition() < 0) return;
        get("/api/drivers", installed -> {
            JSONArray rows = installed.optJSONArray("drivers");
            int selected = installedDriverSpinner.getSelectedItemPosition();
            if (rows == null || selected < 0 || selected >= rows.length()) {
                if (driverStatus != null) driverStatus.setText("No installed driver is selected.");
                return;
            }
            JSONObject item = rows.optJSONObject(selected);
            if (item == null || item.optString("path", "").isEmpty()) return;
            try {
                JSONObject body = new JSONObject(); body.put("path", item.optString("path"));
                post("/api/drivers", body, result -> {
                    if (driverStatus != null) driverStatus.setText(result.optBoolean("ok")
                            ? "Turnip default saved. Auto can now use it for matching profiles."
                            : result.optString("error", "Could not save driver default."));
                    if (result.optBoolean("ok")) loadDriverManager();
                });
            } catch (Exception e) { toast("Could not save driver default: " + e.getMessage()); }
        });
    }

    private void downloadSelectedDriver() {
        if (driverCatalogAssets == null || catalogDriverSpinner == null) {
            toast("Driver catalogue is not ready yet.");
            return;
        }
        int selected = catalogDriverSpinner.getSelectedItemPosition();
        JSONObject item = driverCatalogAssets.optJSONObject(selected);
        if (item == null) { toast("No downloadable driver is selected."); return; }
        try {
            JSONObject body = new JSONObject(); body.put("asset_id", item.getLong("id"));
            if (driverStatus != null) {
                driverStatus.setText("Downloading and verifying " + item.optString("name") + "…");
                driverStatus.setTextColor(ORANGE);
            }
            post("/api/drivers/download", body, result -> {
                if (result.optBoolean("ok")) {
                    if (driverStatus != null) {
                        driverStatus.setText("Ready. " + result.optString("message", "Driver installed and verified."));
                        driverStatus.setTextColor(GREEN);
                    }
                    if (driverModeSpinner != null) driverModeSpinner.setSelection(2);
                    loadDriverManager();
                } else if (driverStatus != null) {
                    driverStatus.setText("Couldn't install driver. " + result.optString("error", "Check your connection and try again."));
                    driverStatus.setTextColor(RED);
                }
            });
        } catch (Exception e) { toast("Could not start driver download: " + e.getMessage()); }
    }

    private void startPort() {
        applyGameDriverProfile();
        if (folder == null || folder.getText().toString().trim().isEmpty()) {
            toast("Choose your game folder first");
            return;
        }
        int jobCount = 0;
        String jobText = jobs == null ? "" : jobs.getText().toString().trim();
        if (!jobText.isEmpty()) {
            try { jobCount = Integer.parseInt(jobText); }
            catch (NumberFormatException e) { toast("Enter a valid parallel job count"); return; }
            if (jobCount < 1 || jobCount > 8) { toast("Parallel jobs must be between 1 and 8"); return; }
        }

        JSONObject options = new JSONObject();
        JSONObject inspect = new JSONObject();
        try {
            String gameFolder = folder.getText().toString().trim();
            options.put("folder", gameFolder);
            inspect.put("folder", gameFolder);
            if (customIdentity != null && customIdentity.isChecked()) {
                if (appName.getText().length() > 0) options.put("app_name", appName.getText().toString().trim());
                if (packageName.getText().length() > 0) options.put("package", packageName.getText().toString().trim());
            }
            if (jobCount > 0) options.put("jobs", jobCount);
            String mode = selectedDriverMode();
            android.content.SharedPreferences driverPrefs = activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE);
            String driverPath = vulkan == null ? driverPrefs.getString(driverProfileKey() + ":path", "") : vulkan.getText().toString().trim();
            String driver = mode.equals("system") ? "system" : mode.equals("auto") ? "auto" : "";
            if (mode.equals("turnip")) {
                int index = installedDriverSpinner == null ? -1 : installedDriverSpinner.getSelectedItemPosition();
                if (index >= 0) {
                    // The selected library path is mirrored in the installed-driver spinner's tag.
                    Object tag = installedDriverSpinner.getTag();
                    if (tag instanceof java.util.ArrayList) {
                        java.util.ArrayList<?> paths = (java.util.ArrayList<?>) tag;
                        if (index < paths.size()) driver = String.valueOf(paths.get(index));
                    }
                }
                if (driver.isEmpty()) driver = driverPrefs.getString(driverProfileKey() + ":path", "");
                if (driver.isEmpty()) { toast("Install a Turnip driver first, or choose Auto."); return; }
            } else if (mode.equals("custom")) {
                if (driverPath.isEmpty()) { toast("Choose a custom Vulkan .so or .zip first."); return; }
                driver = driverPath;
            }
            options.put("vulkan_driver", driver);
            activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE).edit()
                    .putString(driverProfileKey() + ":mode", mode)
                    .putString(driverProfileKey() + ":path", mode.equals("custom") ? driverPath : mode.equals("turnip") ? driver : "").apply();
            if (portOutput != null && portOutput.getText().length() > 0) options.put("out", portOutput.getText().toString().trim());
            options.put("touch", touch.isChecked());
            options.put("fps60", fps60.isChecked());
            options.put("install", install.isChecked());
            options.put("replace_signer", replaceSigner.isChecked());
            options.put("keep_work", keepWork.isChecked());
        } catch (Exception e) {
            toast("Could not prepare port settings: " + e.getMessage());
            return;
        }

        post("/api/inspect", inspect, checked -> {
            if (checked.has("error")) { toast(checked.optString("error")); return; }
            JSONObject driverAdvice = checked.optJSONObject("driver_advice");
            if (driverAdvice != null && "auto".equals(selectedDriverMode()) && driverStatus != null)
                driverStatus.setText(driverAdvice.optString("reason", "Automatic driver selection will use the game profile."));
            if (checked.optBoolean("derived") && preferences.getBoolean("confirm_mismatch", true)) {
                new android.app.AlertDialog.Builder(activity)
                        .setTitle("Version mismatch")
                        .setMessage("This game version does not exactly match the tested profile. Some version-specific fixes may be missing. Continue?")
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("Continue", (d, w) -> submitPort(options)).show();
                return;
            }
            submitPort(options);
        });
    }

    private void submitPort(JSONObject options) {
        post("/api/port", options, result -> {
            if (!result.optBoolean("started")) { toast(result.optString("error", "Another task is already running")); return; }
            taskRunning = true;
            since = 0; lastBuildOutput = ""; lastBuildPrettyOutput = ""; apkPath = ""; dataPackage = ""; currentJobProducedApk = false; showPage("activity"); toast("Port started");
        });
    }

    private void restoreDraft() {
        android.content.SharedPreferences p = activity.getSharedPreferences("native_port_draft", Activity.MODE_PRIVATE);
        if (folder != null) folder.setText(p.getString("folder", ""));
        if (appName != null) appName.setText(p.getString("app_name", ""));
        if (packageName != null) packageName.setText(p.getString("package", ""));
        if (customIdentity != null) {
            customIdentity.setChecked(p.getBoolean("custom_identity", false));
            appName.setVisibility(customIdentity.isChecked() ? View.VISIBLE : View.GONE);
            packageName.setVisibility(customIdentity.isChecked() ? View.VISIBLE : View.GONE);
            customIdentity.setOnCheckedChangeListener((button, checked) -> {
                p.edit().putBoolean("custom_identity", checked).apply();
                appName.setVisibility(checked ? View.VISIBLE : View.GONE);
                packageName.setVisibility(checked ? View.VISIBLE : View.GONE);
            });
        }
        if (portOutput != null) portOutput.setText(p.getString("port_output", preferences.getString("default_output", "")));
        if (jobs != null) jobs.setText(p.getString("jobs", preferences.getString("default_jobs", "3")));
        if (vulkan != null) vulkan.setText(p.getString("vulkan", ""));
        if (driverModeSpinner != null) {
            android.content.SharedPreferences dp = activity.getSharedPreferences("native_driver_profiles", Activity.MODE_PRIVATE);
            driverModeSpinner.setSelection(driverModeIndex(dp.getString(driverProfileKey() + ":mode", "auto")));
            if (vulkan != null) vulkan.setText(dp.getString(driverProfileKey() + ":path", p.getString("vulkan", "")));
        }
        if (touch != null) touch.setChecked(p.getBoolean("touch", false));
        if (fps60 != null) fps60.setChecked(p.getBoolean("fps60", false));
        if (install != null) install.setChecked(p.getBoolean("install", false));
        if (replaceSigner != null) replaceSigner.setChecked(p.getBoolean("replace_signer", false));
        if (keepWork != null) keepWork.setChecked(p.contains("keep_work") ? p.getBoolean("keep_work", false) : preferences.getBoolean("default_keep_work", false));
        if (folder != null) folder.addTextChangedListener(watcher("folder"));
        if (folder != null) folder.setOnFocusChangeListener((view, hasFocus) -> { if (!hasFocus) applyGameDriverProfile(); });
        if (appName != null) appName.addTextChangedListener(watcher("app_name"));
        if (packageName != null) packageName.addTextChangedListener(watcher("package"));
        if (portOutput != null) portOutput.addTextChangedListener(watcher("port_output"));
        if (jobs != null) jobs.addTextChangedListener(watcher("jobs"));
        if (vulkan != null) vulkan.addTextChangedListener(watcher("vulkan"));
        persistToggle(touch, "touch", false);
        persistToggle(fps60, "fps60", false);
        persistToggle(install, "install", false);
        persistToggle(replaceSigner, "replace_signer", false);
        persistToggle(keepWork, "keep_work", preferences.getBoolean("default_keep_work", false));
    }

    private void persistToggle(CheckBox box, String key, boolean fallback) {
        if (box == null) return;
        box.setOnCheckedChangeListener((button, checked) ->
                activity.getSharedPreferences("native_port_draft", Activity.MODE_PRIVATE)
                        .edit().putBoolean(key, checked).apply());
    }

    private android.text.TextWatcher watcher(String key) {
        return new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int st,int c,int a) {}
            public void onTextChanged(CharSequence s,int st,int before,int count) {
                activity.getSharedPreferences("native_port_draft", Activity.MODE_PRIVATE).edit().putString(key, s.toString()).apply();
            }
            public void afterTextChanged(android.text.Editable e) {}
        };
    }

    boolean handleBack() {
        // Keep first-run setup in front until the required environment is ready.
        if ("setup".equals(page) && !setupComplete) return true;
        // Top-level sections return to the primary Port screen. Back from Port
        // then follows Android's normal behavior and backgrounds the activity.
        if (!"port".equals(page)) { showPage("port"); return true; }
        return false;
    }

    void onPicked(String id, String path) {
        if ("folder".equals(id) && folder != null) folder.setText(path);
        else if ("keys".equals(id) && keys != null) { keys.setText(path); saveConfig(); }
        else if ("setup_output".equals(id) && output != null) { output.setText(path); saveConfig(); }
        else if ("port_output".equals(id) && portOutput != null) portOutput.setText(path);
        else if ("vulkan".equals(id) && vulkan != null) vulkan.setText(path);
        else if ("default_output".equals(id) && defaultOutputPath != null) defaultOutputPath.setText(path);
        else if ("renderer_data".equals(id) && rendererDataFolder != null) { rendererDataFolder.setText(path); preferences.edit().putString("renderer_data_folder", path).apply(); }
    }

    void onDataTransfer(String message, boolean success) {
        if (buildStage != null && "activity".equals(page)) buildStage.setText(message);
        if (success) dataPath = "";
    }

    private final Runnable poller = new Runnable() {
        @Override public void run() {
            if (root == null) return;
            if (ProotService.ready && "activity".equals(page)) refreshActivityState();
            main.postDelayed(this, 1100);
        }
    };

    private void startPolling() { main.removeCallbacks(poller); main.post(poller); }

    void destroy() {
        main.removeCallbacks(poller);
        main.removeCallbacks(doctorPoll);
        main.removeCallbacks(elapsedTicker);
        io.shutdownNow();
        root = null;
    }

    private void refreshActivity() {
        get("/api/job?since=" + since, r -> appendJob(r));
        get("/api/summary", r -> updateSummary(r));
        loadOutputs();
    }

    private void refreshActivityState() {
        if (!"activity".equals(page)) return;
        get("/api/summary", this::updateSummary);
        get("/api/job?since=" + since, this::appendJob);
    }

    private void appendJob(JSONObject r) {
        int next = r.optInt("next", since);
        if (next < since) {          // the server started a new job; read its output from the beginning
            since = 0;
            currentJobProducedApk = false;
            apkPath = "";
            lastBuildOutput = "";
            lastBuildPrettyOutput = "";
            if (buildLog != null) buildLog.setText("");
            return;
        }
        JSONArray lines = r.optJSONArray("lines");
        if (lines != null) for (int i=0;i<lines.length();i++) {
            String line = lines.optString(i);
            lastBuildOutput += line + "\n";
            try {
                JSONObject ev = new JSONObject(line);
                String type = ev.optString("ev");
                if ("stage".equals(type)) {
                    if (buildFiles != null) { buildFiles.setVisibility(View.GONE); buildFiles.setText("Files processed: —"); }
                    appendPrettyBuildLine("Stage " + ev.optInt("k") + "/" + ev.optInt("n") + " · " + ev.optString("name"));
                } else if ("progress".equals(type)) {
                    String unit = ev.optString("unit");
                    if (("modules".equals(unit) || "files".equals(unit)) && buildFiles != null) {
                        buildFiles.setText("Files processed: " + String.format(java.util.Locale.ROOT, "%,d / %,d", ev.optInt("done"), ev.optInt("total")));
                        buildFiles.setVisibility(View.VISIBLE);
                    }
                } else if ("stage_end".equals(type)) {
                    String summary = ev.optString("summary");
                    appendPrettyBuildLine((ev.optBoolean("ok") ? "✓ " : "✕ ") + ev.optString("name") + (summary.isEmpty() ? "" : " · " + summary));
                } else if ("say".equals(type)) {
                    String message = ev.optString("msg").replaceAll("\\[(RED|GREEN|YELLOW|CYAN|BOLD|DIM|RESET)\\]", "").trim();
                    if (!message.isEmpty()) appendPrettyBuildLine(message);
                } else if ("result".equals(type)) {
                    apkPath = ev.optString("apk", "");
                    currentJobProducedApk = !apkPath.isEmpty();
                    dataPath = ev.optString("data", "");
                    dataPackage = ev.optString("package", "");
                    appendPrettyBuildLine("APK created · " + apkPath);
                    appendPrettyBuildLine("Game data · " + dataPath);
                }
            } catch (Exception ignored) {
                String lower = line.toLowerCase(java.util.Locale.ROOT);
                if (lower.contains("error") || lower.contains("failed") || lower.contains("exception") || lower.contains("traceback") || lower.contains("could not start")) appendPrettyBuildLine("! " + line);
                else if (line.startsWith("Preparing ready-made") || line.startsWith("downloading the porter") ||
                        line.startsWith("porter archive downloaded") || line.startsWith("extracting") ||
                        line.startsWith("porter ") || line.startsWith("cannot ask GitHub") ||
                        line.startsWith("existing porter") || line.startsWith("keeping the working porter") ||
                        line.startsWith("our patches")) appendPrettyBuildLine(line);
            }
        }
        since = next;
        if (lastBuildOutput.length() > 60000) lastBuildOutput = lastBuildOutput.substring(lastBuildOutput.length() - 40000);
        if (lastBuildPrettyOutput.length() > 20000) lastBuildPrettyOutput = lastBuildPrettyOutput.substring(lastBuildPrettyOutput.length() - 14000);
        if (buildLog != null) buildLog.setText(showTechnicalBuildLog ? lastBuildOutput : lastBuildPrettyOutput);
        if (r.optBoolean("done")) {
            int seq = r.optInt("seq", -1);
            if (seq != lastCompletedLogSeq) {
                lastCompletedLogSeq = seq;
                int code = r.optInt("code", 0);
                currentJobProducedApk = false;
                appendPrettyBuildLine(code == 0 ? "Task completed successfully." : "Task failed with exit code " + code + ".");
                if (code != 0) {
                    get("/api/lastlog", detail -> {
                        String tail = detail.optString("tail", "").trim();
                        if (!tail.isEmpty()) {
                            String path = detail.optString("file", "porter build log");
                            lastBuildOutput += "\n\n--- detailed porter log: " + path + " ---\n" + tail + "\n";
                            appendPrettyBuildLine("Detailed porter diagnostics loaded from " + path + ":");
                            String[] diagnosticLines = tail.split("\n");
                            int first = Math.max(0, diagnosticLines.length - 60);
                            for (int i = first; i < diagnosticLines.length; i++) appendPrettyBuildLine(diagnosticLines[i]);
                            if (buildLog != null) buildLog.setText(showTechnicalBuildLog ? lastBuildOutput : lastBuildPrettyOutput);
                        }
                    });
                }
                if (buildLog != null) buildLog.setText(showTechnicalBuildLog ? lastBuildOutput : lastBuildPrettyOutput);
            }
        }
    }

    private void appendPrettyBuildLine(String line) {
        if (line == null || line.trim().isEmpty()) return;
        lastBuildPrettyOutput += line.trim() + "\n";
    }

    private String elapsedLabel(double startedAt) {
        if (startedAt <= 0) return "Elapsed: —";
        long seconds = Math.max(0, (System.currentTimeMillis() / 1000L) - (long) startedAt);
        long hours = seconds / 3600, minutes = (seconds % 3600) / 60, remain = seconds % 60;
        return hours > 0 ? String.format(java.util.Locale.ROOT, "Elapsed: %d:%02d:%02d", hours, minutes, remain)
                : String.format(java.util.Locale.ROOT, "Elapsed: %d:%02d", minutes, remain);
    }

    private void updateSummary(JSONObject r) {
        boolean running = r.optBoolean("running");
        taskRunning = running;
        double startedAt = r.optDouble("started_at", 0);
        if (running) {
            if (startedAt > 0 && startedAt != activeStartedAt) {
                activeStartedAt = startedAt;
                main.removeCallbacks(elapsedTicker);
                main.post(elapsedTicker);
            }
        } else {
            main.removeCallbacks(elapsedTicker);
            activeStartedAt = startedAt;
        }
        if (buildStage == null) return;
        String kind = r.optString("kind", "");
        // The active-task card is transient: completed/failed history stays in Build output, not here.\n        if (currentTaskCard != null) currentTaskCard.setVisibility(running ? View.VISIBLE : View.GONE);
        if (!running) {
            int code = r.optInt("code", 0);
            buildStage.setText(kind.isEmpty() ? "No recent task" : (code == 0
                    ? "Task completed" : "Build failed. Review the log below for the cause and next step."));
            buildStage.setTextColor(kind.isEmpty() ? MUTED : (code == 0 ? GREEN : RED));
            buildStage.setContentDescription(kind.isEmpty() ? "No recent task"
                    : code == 0 ? "Task completed successfully" : "Build failed. Review build output for diagnostics and next steps.");
            if (buildElapsed != null) buildElapsed.setText(elapsedLabel(startedAt));
            if (buildPercent != null) {
                buildPercent.setText(kind.isEmpty() ? "—" : (code == 0 ? "Complete" : "Failed"));
                buildPercent.setTextColor(kind.isEmpty() ? MUTED : (code == 0 ? GREEN : RED));
                buildPercent.setContentDescription(kind.isEmpty() ? "No build progress available"
                        : code == 0 ? "Build complete" : "Build failed");
            }
            if (buildProgress != null) buildProgress.setProgress(code == 0 ? 1000 : 0);
            if (appearanceRefreshPending) {
                appearanceRefreshPending = false;
                if (root != null) root.post(() -> { if (!taskRunning) showPage(page); });
            }
            return;
        }
        if (buildElapsed != null) buildElapsed.setText(elapsedLabel(startedAt));
        buildStage.setText(r.optString("stage", "Working…"));
        buildStage.setContentDescription("Current build stage: " + r.optString("stage", "Working"));
        buildStage.setTextColor(TEXT);
        if (buildPercent != null) {
            buildPercent.setTextColor(BLUE);
            if (r.isNull("frac")) {
                buildPercent.setText("Working…");
                buildPercent.setContentDescription("Build progress is being calculated");
            }
            else {
                int pct = (int)(r.optDouble("frac") * 100);
                buildPercent.setText(pct + "%");
                buildPercent.setContentDescription("Build " + pct + " percent complete");
                if (buildProgress != null) buildProgress.setProgress(pct * 10);
            }
        }
    }

    private void showSettings() {
        Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        // An iOS-style bottom sheet: rounded top corners, a grabber, and grouped rounded sections.
        LinearLayout panel = new LinearLayout(activity);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(16), dp(8), dp(16), dp(18));
        float sheetRadius = dp(13);
        GradientDrawable sheet = new GradientDrawable();
        sheet.setColor(BG);
        sheet.setCornerRadii(new float[]{sheetRadius, sheetRadius, sheetRadius, sheetRadius, 0, 0, 0, 0});
        panel.setBackground(sheet);

        View grabber = new View(activity);
        grabber.setBackground(round(isDarkPalette() ? 0xFF48484A : 0xFFC7C7CC, 3, 0, 0));
        LinearLayout.LayoutParams grabLp = new LinearLayout.LayoutParams(dp(36), dp(5));
        grabLp.gravity = Gravity.CENTER_HORIZONTAL;
        grabLp.bottomMargin = dp(8);
        panel.addView(grabber, grabLp);

        LinearLayout header = new LinearLayout(activity);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(4), 0, 0, dp(4));
        TextView title = text("Settings", 22, TEXT, true);
        title.setLetterSpacing(-.02f);
        header.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        TextView done = text("Done", 17, BLUE, true);
        done.setPadding(dp(10), dp(8), dp(4), dp(8));
        done.setMinHeight(dp(44));
        done.setMinimumWidth(dp(44));
        done.setFocusable(true);
        done.setOnClickListener(v -> dialog.dismiss());
        header.addView(done);
        panel.addView(header);

        View.OnTouchListener swipeDown = new View.OnTouchListener() {
            private float startY;
            @Override public boolean onTouch(View v, android.view.MotionEvent e) {
                switch (e.getActionMasked()) {
                    case android.view.MotionEvent.ACTION_DOWN: startY = e.getRawY(); return true;
                    case android.view.MotionEvent.ACTION_MOVE:
                        panel.setTranslationY(Math.max(0, e.getRawY() - startY)); return true;
                    case android.view.MotionEvent.ACTION_UP:
                    case android.view.MotionEvent.ACTION_CANCEL:
                        if (panel.getTranslationY() > dp(120)) dialog.dismiss();
                        else panel.animate().translationY(0).setDuration(200).start();
                        return true;
                }
                return false;
            }
        };
        grabber.setOnTouchListener(swipeDown);
        header.setOnTouchListener(swipeDown);

        ScrollView scroll = new ScrollView(activity);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setClipToPadding(false);
        LinearLayout body = new LinearLayout(activity);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(0, 0, 0, dp(8));
        scroll.addView(body);
        panel.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        LinearLayout g = sectionGroup(body, "Appearance");
        addItem(g, rowText("Theme", "System follows your device appearance. Light and Dark keep the app in the selected mode."));
        addChoiceRow(g, " ", new String[]{"System", "Light", "Dark"}, new String[]{"system", "light", "dark"}, themeMode, value -> {
            themeMode = value; savePreference("theme", value); applyAppearance();
            dialog.dismiss(); showSettings();
        });
        g = sectionGroup(body, "Interface");
        addSwitch(g, "Compact layout", "Reduces spacing so more content fits on screen. Applies to newly opened screens.", compactMode, value -> {
            compactMode = value; savePreference("compact", value);
            toast("Compact layout applies to newly opened screens.");
        });
        addSwitch(g, "Reduce motion", "Limits decorative interface movement and transitions.", reduceMotion, value -> {
            reduceMotion = value; savePreference("reduce_motion", value); updateNav();
        });
        addSwitch(g, "Reduce transparency", "Uses an opaque navigation dock instead of the glass effect.", reduceTransparency, value -> {
            reduceTransparency = value;
            savePreference("reduce_transparency", value);
            if (navContainer != null) navContainer.setBackground(dockBackground());
            configureNavGlass();
        });
        addSwitch(g, "Haptic feedback", "Uses short vibrations for supported interface interactions.", hapticsEnabled, value -> {
            hapticsEnabled = value; savePreference("haptics", value);
        });

        g = sectionGroup(body, "Environment");
        addItem(g, rowText("Build environment", "Review dependencies, update the porter, manage storage, and edit game paths."));
        Button environment = pill("Open environment setup", false);
        addItem(g, environment);
        addItem(g, text("Opens dependency checks, tool installation, porter updates, and storage maintenance.", 12, MUTED, false));
        environment.setOnClickListener(v -> { dialog.dismiss(); showPage("setup"); });

        g = sectionGroup(body, "Porting defaults");
        addItem(g, rowText("Parallel jobs", "How many compile tasks can run at once. Higher values may finish faster but use more RAM. Used for each new port."));
        EditText defaultJobs = field("Parallel jobs");
        defaultJobs.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        defaultJobs.setText(preferences.getString("default_jobs", "3"));
        addItem(g, defaultJobs);
        addItem(g, rowText("Default output folder", "Where completed APKs are saved by default. Leave empty to use the app's standard output location."));
        defaultOutputPath = field("Default output folder (optional)");
        defaultOutputPath.setText(preferences.getString("default_output", ""));
        addItem(g, defaultOutputPath);
        Button browseDefaultOutput = pill("Choose default output folder", false);
        addItem(g, browseDefaultOutput);
        addItem(g, text("Choose the folder used when a new port does not specify its own output location.", 12, MUTED, false));
        browseDefaultOutput.setOnClickListener(v -> activity.pickNativePath("default_output", true));
        addSwitch(g, "Keep build files after completion", "Preserves temporary source and intermediate files for troubleshooting. Uses more storage.", preferences.getBoolean("default_keep_work", false), value -> savePreference("default_keep_work", value));
        addSwitch(g, "Confirm version-mismatch builds", "Shows a warning before continuing when the selected profile does not match the detected game version.", preferences.getBoolean("confirm_mismatch", true), value -> savePreference("confirm_mismatch", value));
        Button saveDefaults = primary("Save porting defaults");
        addItem(g, saveDefaults);
        addItem(g, text("Applies the selected defaults to future ports. Existing exports are not changed.", 12, MUTED, false));
        saveDefaults.setOnClickListener(v -> {
            try {
                int count = Integer.parseInt(defaultJobs.getText().toString().trim());
                if (count < 1 || count > 8) { toast("Parallel jobs must be between 1 and 8"); return; }
                savePreference("default_jobs", String.valueOf(count));
            } catch (Exception e) { toast("Enter a valid parallel job count"); return; }
            savePreference("default_output", defaultOutputPath.getText().toString().trim());
            // Drafts on the Port tab would otherwise keep overriding these new defaults.
            activity.getSharedPreferences("native_port_draft", Activity.MODE_PRIVATE).edit()
                    .remove("jobs").remove("port_output").apply();
            toast("Porting defaults saved");
        });

        g = sectionGroup(body, "Services");
        shizukuText = text(shizukuStatus(), 15, TEXT, false);
        addItem(g, shizukuText);
        Button test = pill("Test Shizuku access", false);
        Button open = pill("Open Shizuku", false);
        addItem(g, test);
        addItem(g, text("Checks whether Shizuku can grant the access needed for Android/data transfers.", 12, MUTED, false));
        addItem(g, open);
        addItem(g, text("Opens the Shizuku app so you can start or manage its service.", 12, MUTED, false));
        test.setOnClickListener(v -> activity.runNativeShizukuTest());
        open.setOnClickListener(v -> activity.openShizuku());

        g = sectionGroup(body, "App");
        addItem(g, rowText("Tomodachi Android", "Native Android interface · Local porter service"));
        Button reset = destructive("Reset appearance settings");
        addItem(g, reset);
        addItem(g, text("Restores the theme, spacing, motion, transparency, and haptic preferences to their defaults.", 12, MUTED, false));
        reset.setOnClickListener(v -> {
            android.app.AlertDialog confirm = new android.app.AlertDialog.Builder(activity)
                    .setTitle("Reset appearance?")
                    .setMessage("Theme, accent and interface preferences return to defaults. Porting settings stay unchanged.")
                    .setNegativeButton("Cancel", null)
                    .setPositiveButton("Reset", (d, which) -> {
                        preferences.edit().remove("theme").remove("accent").remove("compact").remove("reduce_motion").remove("reduce_transparency").remove("haptics").apply();
                        themeMode = "system"; accentName = "blue"; compactMode = false; reduceMotion = false; reduceTransparency = false; hapticsEnabled = true;
                        applyAppearance(); toast("Appearance settings reset");
                        dialog.dismiss();
                    }).create();
            confirm.show();
            confirm.getButton(android.app.AlertDialog.BUTTON_POSITIVE)
                    .setTextColor(isDarkPalette() ? 0xFFFF453A : 0xFFFF3B30);
        });

        dialog.setContentView(panel);
        dialog.show();
        Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            window.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            WindowManager.LayoutParams params = window.getAttributes();
            int screenWidth = activity.getResources().getDisplayMetrics().widthPixels;
            params.width = Math.min(screenWidth, dp(520));
            params.height = (int) (activity.getResources().getDisplayMetrics().heightPixels * .9f);
            params.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
            params.dimAmount = .38f;
            window.setAttributes(params);
        }
    }

    private interface SettingChanged { void changed(String value); }
    private interface ToggleChanged { void changed(boolean value); }

    /** A grouped, rounded section (the iOS "inset grouped" style). Returns the card that holds its rows. */
    private LinearLayout sectionGroup(LinearLayout body, String header) {
        TextView label = text(header, 13, MUTED, true);
        label.setPadding(dp(4), 0, 0, 0);
        LinearLayout.LayoutParams labelLp = new LinearLayout.LayoutParams(-1, -2);
        labelLp.topMargin = dp(20); labelLp.bottomMargin = dp(8);
        body.addView(label, labelLp);
        LinearLayout group = new LinearLayout(activity);
        group.setOrientation(LinearLayout.VERTICAL);
        group.setBackground(round(SURFACE, 10, 0, 0));
        body.addView(group, new LinearLayout.LayoutParams(-1, -2));
        return group;
    }

    /** Adds a row to a grouped section, with a hairline separator above every row after the first. */
    private void addItem(LinearLayout group, View child) {
        if (group.getChildCount() > 0) {
            View separator = new View(activity);
            separator.setBackgroundColor(isDarkPalette() ? 0xFF38383A : 0xFFE5E5EA);
            LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(-1, Math.max(1, dp(.5f)));
            sLp.leftMargin = dp(16);
            group.addView(separator, sLp);
        }
        LinearLayout wrap = new LinearLayout(activity);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(16), dp(11), dp(16), dp(11));
        wrap.addView(child, new LinearLayout.LayoutParams(-1, -2));
        group.addView(wrap, new LinearLayout.LayoutParams(-1, -2));
    }

    private LinearLayout rowText(String title, String subtitle) {
        LinearLayout col = new LinearLayout(activity);
        col.setOrientation(LinearLayout.VERTICAL);
        col.addView(text(title, 16, TEXT, false), new LinearLayout.LayoutParams(-1, -2));
        TextView sub = text(subtitle, 13, MUTED, false);
        LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(-1, -2);
        subLp.topMargin = dp(3);
        col.addView(sub, subLp);
        return col;
    }

    private void addChoiceRow(LinearLayout group, String title, String[] labels, String[] values, String selected, SettingChanged callback) {
        LinearLayout col = new LinearLayout(activity);
        col.setOrientation(LinearLayout.VERTICAL);
        if (title != null && !title.trim().isEmpty()) {
            col.addView(text(title, 17, TEXT, false), new LinearLayout.LayoutParams(-1, -2));
        }
        // Segmented control: a tinted track with a raised selected segment.
        LinearLayout segments = new LinearLayout(activity);
        segments.setPadding(dp(2), dp(2), dp(2), dp(2));
        segments.setBackground(round(SURFACE_2, 9, 0, 0));
        TextView[] choices = new TextView[values.length];
        for (int i = 0; i < labels.length; i++) {
            final String value = values[i];
            TextView choice = text(labels[i], 15, TEXT, true);
            choice.setGravity(Gravity.CENTER);
            choice.setPadding(dp(4), dp(7), dp(4), dp(7));
            choice.setMinHeight(dp(44));
            choice.setClickable(true);
            choice.setFocusable(true);
            choice.setContentDescription(labels[i] + (value.equals(selected) ? ", selected" : ""));
            choices[i] = choice;
            choice.setOnClickListener(v -> callback.changed(value));
            segments.addView(choice, new LinearLayout.LayoutParams(0, -2, 1));
        }
        paintChoices(choices, values, selected);
        LinearLayout.LayoutParams segLp = new LinearLayout.LayoutParams(-1, -2);
        segLp.topMargin = dp(10);
        col.addView(segments, segLp);
        addItem(group, col);
    }

    private void paintChoices(TextView[] choices, String[] values, String active) {
        for (int i = 0; i < choices.length; i++) {
            boolean on = values[i].equals(active);
            choices[i].setTextColor(on ? TEXT : MUTED);
            choices[i].setSelected(on);
            choices[i].setContentDescription(choices[i].getText().toString() + (on ? ", selected" : ""));
            choices[i].setBackground(round(on ? SURFACE : Color.TRANSPARENT, 7, 0, 0));
            choices[i].setElevation(on && !isDarkPalette() ? dp(1) : 0f);
        }
    }

    /** Colour swatches instead of text labels: six names never fit a phone's width. */
    private void addAccentRow(LinearLayout group, String selected, SettingChanged callback) {
        LinearLayout col = new LinearLayout(activity);
        col.setOrientation(LinearLayout.VERTICAL);
        col.addView(text("Accent colour", 17, TEXT, false), new LinearLayout.LayoutParams(-1, -2));
        LinearLayout swatches = new LinearLayout(activity);
        swatches.setGravity(Gravity.CENTER_VERTICAL);
        String[] names = {"blue", "purple", "pink", "green", "orange", "teal"};
        int[] colors = {Color.rgb(0, 122, 255), Color.rgb(175, 82, 222), Color.rgb(255, 55, 95),
                Color.rgb(48, 209, 88), Color.rgb(255, 149, 0), Color.rgb(90, 200, 250)};
        for (int i = 0; i < names.length; i++) {
            final String name = names[i];
            FrameLayout slot = new FrameLayout(activity);
            View dot = new View(activity);
            GradientDrawable d = new GradientDrawable();
            d.setShape(GradientDrawable.OVAL);
            d.setColor(colors[i]);
            if (name.equals(selected)) d.setStroke(dp(2), isDarkPalette() ? 0xFFFFFFFF : 0xFF1C1C1E);
            dot.setBackground(d);
            slot.addView(dot, new FrameLayout.LayoutParams(dp(30), dp(30), Gravity.CENTER));
            slot.setOnClickListener(v -> callback.changed(name));
            swatches.addView(slot, new LinearLayout.LayoutParams(0, dp(48), 1));  // 48dp minimum touch target
        }
        LinearLayout.LayoutParams swLp = new LinearLayout.LayoutParams(-1, -2);
        swLp.topMargin = dp(8);
        col.addView(swatches, swLp);
        addItem(group, col);
    }

    private View checkRow(CheckBox check, String description) {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.VERTICAL);
        row.addView(check, new LinearLayout.LayoutParams(-1, -2));
        TextView detail = text(description, 12, MUTED, false);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.leftMargin = dp(30);
        lp.topMargin = dp(-2);
        lp.bottomMargin = dp(7);
        row.addView(detail, lp);
        return row;
    }

    private void addSwitch(LinearLayout group, String label, boolean checked, ToggleChanged callback) {
        addSwitch(group, label, null, checked, callback);
    }

    private void addSwitch(LinearLayout group, String label, String description, boolean checked, ToggleChanged callback) {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.VERTICAL);
        android.widget.Switch toggle = new android.widget.Switch(activity);
        toggle.setText(label);
        toggle.setTextColor(TEXT);
        toggle.setTextSize(16);
        toggle.setShowText(false);
        toggle.setChecked(checked);
        toggle.setThumbTintList(new android.content.res.ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}},
                new int[]{Color.WHITE, isDarkPalette() ? 0xFFB8B8BD : 0xFFFFFFFF}));
        toggle.setTrackTintList(new android.content.res.ColorStateList(
                new int[][]{new int[]{android.R.attr.state_checked}, new int[]{}},
                new int[]{Color.rgb(52, 199, 89), isDarkPalette() ? 0xFF39393D : 0xFFE9E9EA}));
        toggle.setOnCheckedChangeListener((button, value) -> callback.changed(value));
        row.addView(toggle, new LinearLayout.LayoutParams(-1, -2));
        if (description != null) {
            TextView detail = text(description, 13, MUTED, false);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.leftMargin = dp(2);
            lp.topMargin = dp(2);
            lp.bottomMargin = dp(4);
            row.addView(detail, lp);
        }
        addItem(group, row);
    }

    private String shizukuStatus() {
        try {
            if (!rikka.shizuku.Shizuku.pingBinder()) return "Shizuku is not connected. Start its service to enable automatic data transfer.";
            if (rikka.shizuku.Shizuku.checkSelfPermission() != android.content.pm.PackageManager.PERMISSION_GRANTED) return "Shizuku is running, but Tomodachi Android has not been authorized yet.";
            return "Shizuku is connected and Tomodachi Android is authorized.";
        } catch (Exception e) { return "Shizuku status unavailable: " + e.getMessage(); }
    }

    private void get(String path, java.util.function.Consumer<JSONObject> done) {
        request(path, null, done);
    }
    private void post(String path, JSONObject body, java.util.function.Consumer<JSONObject> done) {
        request(path, body, done);
    }
    private void request(String path, JSONObject body, java.util.function.Consumer<JSONObject> done) {
        io.execute(() -> {
            JSONObject result;
            try {
                HttpURLConnection c = (HttpURLConnection)new URL("http://127.0.0.1:" + ProotService.PORT + path).openConnection();
                c.setConnectTimeout(5000); c.setReadTimeout(path.equals("/api/repair") || path.equals("/api/drivers/download") ? 180000 : path.equals("/api/doctor") ? 60000 : 20000);
                c.setRequestProperty("Cookie", "nx2a=" + ProotService.token);
                if (body != null) {
                    c.setRequestMethod("POST"); c.setDoOutput(true);
                    c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                    byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                    c.setFixedLengthStreamingMode(bytes.length);
                    try (OutputStream out = c.getOutputStream()) { out.write(bytes); }
                }
                InputStream stream = c.getResponseCode() >= 400 ? c.getErrorStream() : c.getInputStream();
                StringBuilder data = new StringBuilder();
                if (stream != null) try (BufferedReader br = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                    String line; while ((line = br.readLine()) != null) data.append(line);
                }
                result = new JSONObject(data.length() == 0 ? "{}" : data.toString());
                c.disconnect();
            } catch (Exception e) {
                result = new JSONObject();
                try { result.put("error", e.getMessage() == null ? e.toString() : e.getMessage()); } catch (Exception ignored) { }
            }
            JSONObject finalResult = result;
            main.post(() -> { if (done != null) done.accept(finalResult); });
        });
    }

    private LinearLayout card() {
        LinearLayout v = new LinearLayout(activity);
        v.setOrientation(LinearLayout.VERTICAL);
        int inset = compactMode ? 12 : 16;
        v.setPadding(dp(inset), dp(compactMode ? 12 : 16), dp(inset), dp(compactMode ? 12 : 16));
        // Content cards use a quiet, opaque system surface. Liquid Glass belongs
        // only to the floating navigation dock, never to the content layer.
        v.setBackground(round(SURFACE, 10, 0, 0));
        v.setElevation(0f);
        v.setClipToOutline(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.bottomMargin = dp(16);
        v.setLayoutParams(lp);
        return v;
    }

    private static final class GlassBinding {
        final View anchor;
        final LiquidGlassView glass;
        GlassBinding(View anchor, LiquidGlassView glass) {
            this.anchor = anchor;
            this.glass = glass;
        }
    }

    /** Full refraction surface, hosted as a sibling of the sampled content. */
    private void configureCardGlass(LiquidGlassView glass) {
        glass.setCornerRadius(dp(18));
        glass.setRefractionHeight(dp(34));
        glass.setRefractionOffset(dp(76));
        glass.setDispersion(.24f);
        glass.setBlurRadius(.42f);
        glass.setTintColorRed(1f);
        glass.setTintColorGreen(1f);
        glass.setTintColorBlue(1f);
        glass.setTintAlpha(isDarkPalette() ? .045f : .035f);
        glass.setClickable(false);
        glass.setFocusable(false);
        glass.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    private void updateGlassPositions() {
        if (root == null || glassOverlay == null || glassBindings.isEmpty()) return;
        int[] rootLocation = new int[2];
        root.getLocationOnScreen(rootLocation);
        for (GlassBinding binding : glassBindings) {
            View anchor = binding.anchor;
            LiquidGlassView glass = binding.glass;
            if (anchor.getWidth() <= 0 || anchor.getHeight() <= 0 || !anchor.isShown()) {
                glass.setVisibility(View.INVISIBLE);
                continue;
            }
            int[] location = new int[2];
            anchor.getLocationOnScreen(location);
            FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) glass.getLayoutParams();
            if (lp.width != anchor.getWidth() || lp.height != anchor.getHeight()) {
                lp.width = anchor.getWidth();
                lp.height = anchor.getHeight();
                glass.setLayoutParams(lp);
            }
            glass.setX(location[0] - rootLocation[0]);
            glass.setY(location[1] - rootLocation[1]);
            glass.setVisibility(View.VISIBLE);
        }
    }

    private void clearGlassSurfaces() {
        if (glassOverlay == null) return;
        for (GlassBinding binding : glassBindings) glassOverlay.removeView(binding.glass);
        glassBindings.clear();
    }

    /**
     * Translucent upper wash and rim let the live sibling refraction show through,
     * while retaining enough contrast for text and controls.
     */
    private android.graphics.drawable.Drawable glassCardBackground() {
        return round(SURFACE, 18, isDarkPalette() ? 0xFF38383A : 0xFFE5E5EA, 1);
    }
    private TextView text(String value, int size, int color, boolean bold) {
        TextView v = new TextView(activity);
        v.setText(value); v.setTextSize(normalizedTextSize(size)); v.setTextColor(color);
        v.setTypeface(Typeface.create(bold ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
        v.setIncludeFontPadding(false);
        v.setLineSpacing(dp(2), 1f);
        return v;
    }
    private float normalizedTextSize(int size) {
        if (size <= 11) return 11f;
        if (size <= 12) return 12f;
        if (size <= 14) return 13f;
        if (size <= 15) return 15f;
        if (size <= 16) return 16f;
        if (size <= 18) return 17f;
        if (size <= 21) return 20f;
        if (size <= 24) return 22f;
        if (size <= 30) return 28f;
        return 34f;
    }

    private EditText field(String hint) {
        EditText e = new EditText(activity);
        e.setSingleLine(true); e.setTextColor(TEXT); e.setHintTextColor(MUTED);
        e.setHint(hint); e.setPadding(dp(14), dp(12), dp(14), dp(12));
        e.setTextSize(17);
        e.setMinHeight(dp(44));
        e.setBackground(round(SURFACE_2, 10, 0, 0));
        e.setSelectAllOnFocus(false);
        return e;
    }
    private CheckBox check(String label) {
        CheckBox c = new CheckBox(activity);
        c.setText(label); c.setTextColor(TEXT); c.setTextSize(15);
        c.setButtonTintList(android.content.res.ColorStateList.valueOf(BLUE));
        c.setPadding(0, dp(5), 0, dp(5));
        return c;
    }
    private void addButtonFeedback(Button button, int fill, int radius) {
        GradientDrawable content = round(fill, radius, 0, 0);
        GradientDrawable mask = round(Color.WHITE, radius, 0, 0);
        android.content.res.ColorStateList rippleColor = android.content.res.ColorStateList.valueOf(tint(Color.WHITE, 0x38));
        button.setBackground(new android.graphics.drawable.RippleDrawable(rippleColor, content, mask));
        button.setOnTouchListener((view, event) -> {
            if (reduceMotion || !view.isEnabled()) return false;
            if (event.getAction() == android.view.MotionEvent.ACTION_DOWN) {
                if (hapticsEnabled) view.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
                view.animate().cancel();
                view.animate().scaleX(.985f).scaleY(.985f).setDuration(90)
                        .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
            } else if (event.getAction() == android.view.MotionEvent.ACTION_UP || event.getAction() == android.view.MotionEvent.ACTION_CANCEL) {
                view.animate().cancel();
                view.animate().scaleX(1f).scaleY(1f).setDuration(140)
                        .setInterpolator(new android.view.animation.PathInterpolator(.2f, 0f, 0f, 1f)).start();
            }
            return false;
        });
    }
    private Button primary(String label) {
        Button b = new Button(activity);
        b.setText(label); b.setAllCaps(false); b.setTextSize(17); b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(Color.WHITE); b.setPadding(dp(16), dp(8), dp(16), dp(8));
        b.setMinHeight(dp(44)); b.setElevation(0f); b.setStateListAnimator(null);
        addButtonFeedback(b, CORAL, 10);
        return b;
    }
    private Button pill(String label, boolean primary) {
        Button b = new Button(activity);
        b.setText(label); b.setAllCaps(false); b.setTextSize(17); b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(primary ? Color.WHITE : BLUE); b.setPadding(dp(12), dp(8), dp(12), dp(8)); b.setMinHeight(dp(44));
        b.setElevation(0f); b.setStateListAnimator(null);
        addButtonFeedback(b, primary ? CORAL : tint(BLUE, 0x24), 10);
        return b;
    }
    private Button destructive(String label) {
        int red = isDarkPalette() ? 0xFFFF453A : 0xFFFF3B30;
        Button b = pill(label, false);
        b.setTextColor(red);
        addButtonFeedback(b, tint(red, 0x24), 10);
        return b;
    }
    private void setBusy(View view, boolean busy) {
        view.setEnabled(!busy);
        view.setAlpha(busy ? .4f : 1f);
    }
    private GradientDrawable round(int color, int radius, int stroke, int strokeDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color); d.setCornerRadius(dp(radius));
        if (stroke != 0) d.setStroke(dp(strokeDp), stroke);
        return d;
    }
    private void configureNavGlass() {
        if (navGlass == null || Build.VERSION.SDK_INT < 33) return;
        int color = BLUE;
        navGlass.setCornerRadius(dp(22));
        // Stronger lens profile: visible edge bending and chromatic separation,
        // with a low blur so the sampled content remains legible.
        navGlass.setRefractionHeight(dp(38));
        navGlass.setRefractionOffset(dp(82));
        navGlass.setDispersion(.28f);
        navGlass.setBlurRadius(.32f);
        navGlass.setTintColorRed(Color.red(color) / 255f);
        navGlass.setTintColorGreen(Color.green(color) / 255f);
        navGlass.setTintColorBlue(Color.blue(color) / 255f);
        navGlass.setTintAlpha(.035f);
        navGlass.setTouchEffectEnabled(true);
        navGlass.setVisibility(reduceTransparency ? View.GONE : View.VISIBLE);
        navGlass.setClickable(false);
        navGlass.setFocusable(false);
    }

    private android.graphics.drawable.Drawable dockBackground() {
        GradientDrawable d = new GradientDrawable();
        float r = dp(22);
        d.setCornerRadii(new float[]{r, r, r, r, r, r, r, r});
        if (Build.VERSION.SDK_INT >= 33 && !reduceTransparency) {
            // The live LiquidGlassView sits above this subtle material base.
            d.setColor(tint(BLUE, 0x0D));
            d.setStroke(dp(1), isDarkPalette() ? 0x55FFFFFF : 0xBFFFFFFF);
        } else {
            d.setColor(SURFACE);
            if (!isDarkPalette()) d.setStroke(dp(1), 0xFFE5E5EA);
        }
        return d;
    }
    private void addAction(LinearLayout parent, Button button, String explanation, int margin) {
        LinearLayout block = new LinearLayout(activity);
        block.setOrientation(LinearLayout.VERTICAL);
        block.addView(button, new LinearLayout.LayoutParams(-1, -2));
        TextView detail = text(explanation, 13, MUTED, false);
        detail.setPadding(dp(4), dp(5), dp(4), 0);
        block.addView(detail, new LinearLayout.LayoutParams(-1, -2));
        addTop(parent, block, margin);
    }

    private void addTop(LinearLayout parent, View child, int margin) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(margin); parent.addView(child, lp);
    }
    private int dp(float v) { return Math.round(v * activity.getResources().getDisplayMetrics().density); }
    private void toast(String s) { Toast.makeText(activity, s, Toast.LENGTH_LONG).show(); }
}
