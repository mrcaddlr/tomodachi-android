package unknown.none.nx2android.library.ui;

import android.app.AlertDialog;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.content.pm.PackageInfo;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import unknown.none.nx2android.library.LibraryManager;
import unknown.none.nx2android.library.LibrarySearch;
import unknown.none.nx2android.library.PortIngest;
import unknown.none.nx2android.library.android.GameActions;

/**
 * Library screen: saved and installed games, install/launch, export, remove.
 * Kept as a standalone optional component; it is not attached to the simplified Build/Advanced navigation.
 */
public final class LibraryPanel {
    /** The host supplies the output folder and a callback back to the build workflow. */
    public interface Host {
        File outputDir();
        void openPort();
        void updateGame(LibraryManager.GameView game); // NX2A_ORIGINAL_DUMP_FREE_UPDATE
    }

    private final int BG, SURFACE, TEXT, MUTED, BLUE, GREEN, RED;
    private final AtomicInteger refreshGeneration = new AtomicInteger();

    private final Context ctx;
    private final LibraryManager manager;
    private final PortIngest ingest;
    private final Host host;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LinearLayout root;
    private final TextView summary;
    private final EditText searchInput;
    private final LinearLayout list;
    private List<LibraryManager.GameView> allGames = new ArrayList<>();

    public LibraryPanel(Context ctx, LibraryManager manager, PortIngest ingest, Host host,
                        int bg, int surface, int textColor, int muted, int blue, int green, int red) {
        this.ctx = ctx;
        this.manager = manager;
        this.ingest = ingest;
        this.host = host;
        this.BG = bg;
        this.SURFACE = surface;
        this.TEXT = textColor;
        this.MUTED = muted;
        this.BLUE = blue;
        this.GREEN = green;
        this.RED = red;

        root = new LinearLayout(ctx);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setPadding(dp(16), dp(8), dp(16), dp(24));

        searchInput = new EditText(ctx);
        searchInput.setSingleLine(true);
        searchInput.setTextSize(17);
        searchInput.setTextColor(TEXT);
        searchInput.setHintTextColor(MUTED);
        searchInput.setHint("Search games or package names");
        searchInput.setContentDescription("Search your library by game title or package name");
        searchInput.setMinHeight(dp(44));
        searchInput.setPadding(dp(14), dp(10), dp(14), dp(10));
        android.graphics.drawable.GradientDrawable searchBg = new android.graphics.drawable.GradientDrawable();
        searchBg.setColor(SURFACE);
        searchBg.setCornerRadius(dp(10));
        searchBg.setStroke(dp(1), 0x22000000);
        searchInput.setBackground(searchBg);
        root.addView(searchInput, lp(0, 4, 0, 12));
        searchInput.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { renderFiltered(); }
            @Override public void afterTextChanged(android.text.Editable e) { }
        });

        summary = text("", 13, MUTED, false);
        summary.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        root.addView(summary, lp(0, 0, 0, 12));

        list = new LinearLayout(ctx);
        list.setOrientation(LinearLayout.VERTICAL);
        root.addView(list);
    }

    public View view() { return root; }

    /** Scans the configured output folder off the main thread, then rebuilds the list. */
    public void refresh() { refresh(host.outputDir()); }

    public void refresh(File outputDir) {
        refresh(outputDir, null);
    }

    /** Scan both the user's Build output folder and the porter's configured output folder. */
    public void refresh(File outputDir, File secondaryOutputDir) {
        final int generation = refreshGeneration.incrementAndGet();
        new Thread(() -> {
            ingest.scan(outputDir);
            if (secondaryOutputDir != null && !sameDirectory(outputDir, secondaryOutputDir))
                ingest.scan(secondaryOutputDir);
            List<LibraryManager.GameView> games = manager.list();
            main.post(() -> { if (generation == refreshGeneration.get()) render(games); });
        }, "library-refresh").start();
    }

    private boolean sameDirectory(File a, File b) {
        if (a == null || b == null) return a == b;
        try { return a.getCanonicalFile().equals(b.getCanonicalFile()); }
        catch (IOException ignored) { return a.getAbsolutePath().equals(b.getAbsolutePath()); }
    }

    private void render(List<LibraryManager.GameView> games) {
        allGames = new ArrayList<>(games);
        renderFiltered();
    }

    private void renderFiltered() {
        list.removeAllViews();
        if (allGames.isEmpty()) {
            list.addView(emptyState());
            summary.setText("No games yet");
            return;
        }

        String query = searchInput.getText() == null ? "" : searchInput.getText().toString();
        List<LibraryManager.GameView> visible = new ArrayList<>();
        long total = 0;
        for (LibraryManager.GameView g : allGames) {
            if (g.saved) total += g.sizeBytes;
            if (LibrarySearch.matches(g.title, g.packageName, query)) visible.add(g);
        }
        String count = allGames.size() + (allGames.size() == 1 ? " game" : " games");
        summary.setText(query.trim().isEmpty()
                ? count + " · " + formatSize(total) + " saved"
                : "Showing " + visible.size() + " of " + count);
        if (visible.isEmpty()) {
            list.addView(noSearchResults());
            return;
        }
        for (LibraryManager.GameView g : visible) list.addView(row(g));
    }

    private View noSearchResults() {
        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(8), dp(28), dp(8), dp(8));
        box.addView(text("No matching games", 17, TEXT, true));
        box.addView(text("Try another title or package name.", 15, MUTED, false));
        return box;
    }

    private View emptyState() {
        LinearLayout box = new LinearLayout(ctx);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setPadding(dp(8), dp(32), dp(8), dp(8));
        box.addView(text("Your library is empty", 17, TEXT, true));
        box.addView(text("Finished ports are saved here automatically.", 15, MUTED, false));
        Button port = button("Port a game", BLUE, Color.WHITE);
        port.setOnClickListener(v -> host.openPort());
        box.addView(port, lp(0, 16, 0, 0));
        return box;
    }

    private View row(LibraryManager.GameView g) {
        LinearLayout card = new LinearLayout(ctx);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        android.graphics.drawable.GradientDrawable surface = new android.graphics.drawable.GradientDrawable();
        surface.setColor(SURFACE);
        surface.setCornerRadius(dp(10));
        surface.setStroke(dp(1), 0x22000000);
        card.setBackground(surface);
        card.setClipToOutline(true);

        LinearLayout head = new LinearLayout(ctx);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        ImageView icon = new ImageView(ctx);
        icon.setScaleType(ImageView.ScaleType.CENTER_CROP);
        icon.setImageDrawable(loadIcon(g));
        icon.setContentDescription(g.title + " app icon");
        head.addView(icon, new LinearLayout.LayoutParams(dp(48), dp(48)));
        TextView name = text(g.title, 17, TEXT, true);
        LinearLayout.LayoutParams nameLp = new LinearLayout.LayoutParams(0, -2, 1);
        nameLp.leftMargin = dp(12);
        head.addView(name, nameLp);
        TextView status = chip(g.installed ? "Installed" : (g.saved ? "Saved" : "Missing"),
                g.installed ? GREEN : (g.saved ? BLUE : RED));
        status.setContentDescription("Game status: " + (g.installed ? "Installed" : (g.saved ? "Saved" : "Missing")));
        head.addView(status);
        card.addView(head);

        String detail = (g.versionName.isEmpty() ? "" : "Version " + g.versionName + " · ")
                + formatSize(g.sizeBytes) + " total";
        if (g.dataSizeBytes > 0) {
            detail += "  ·  APK " + formatSize(g.apkSizeBytes)
                    + " + data " + formatSize(g.dataSizeBytes);
        }
        card.addView(text(detail, 13, MUTED, false), lp(0, 2, 0, 10));

        LinearLayout actions = new LinearLayout(ctx);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        if (g.installed) actions.addView(action("Launch", BLUE, v -> launch(g)));
        else if (g.saved) actions.addView(action("Install", BLUE, v -> install(g)));
        actions.addView(action("Settings", MUTED, v -> showGameSettings(g)));
        if (g.saved) {
            actions.addView(action("Export", MUTED, v -> export(g)));
        } else card.addView(text("Saved APK is missing or damaged. The installed game can still be launched.", 13, RED, false));
        actions.addView(action("Remove", RED, v -> confirmRemove(g)));
        card.addView(actions);

        LinearLayout.LayoutParams lp = lp(0, 0, 0, 12);
        card.setLayoutParams(lp);
        return card;
    }

    private void install(LibraryManager.GameView g) {
        new Thread(() -> {
            File apk = manager.savedApk(g.gameId);
            main.post(() -> {
                if (apk == null) { toast("The saved APK is missing or damaged"); return; }
                if (!GameActions.install(ctx, apk)) toast("Allow installs from nx2android in Android settings, then try again.");
            });
        }, "library-install-check").start();
    }

    private void launch(LibraryManager.GameView g) {
        if (!GameActions.launch(ctx, g.packageName)) toast("This game has no launch screen to open");
    }

    private void export(LibraryManager.GameView g) {
        new Thread(() -> {
            File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
            if (!dir.isDirectory() && !dir.mkdirs()) {
                main.post(() -> toast("Could not access Downloads"));
                return;
            }
            String base = safeName(g.title);
            if (base.isEmpty()) base = "game";
            File dest = new File(dir, base + ".apk");
            int suffix = 2;
            while (dest.exists()) dest = new File(dir, base + " (" + suffix++ + ").apk");
            String msg;
            try {
                manager.exportApk(g.gameId, dest);
                msg = "Exported to Downloads";
            } catch (Exception e) {
                msg = "Export failed: " + e.getMessage();
            }
            String out = msg;
            main.post(() -> toast(out));
        }, "library-export").start();
    }

    private void showGameSettings(LibraryManager.GameView g) {
        LinearLayout content = new LinearLayout(ctx);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(20), dp(8), dp(20), dp(4));

        content.addView(text("Game update", 15, TEXT, true));
        content.addView(text("Apply an update NSP to this game's existing data pack. The original game dump is not needed when the data pack has an update-ready baseline.", 13, MUTED, false), lp(0, 5, 0, 8));
        File dataPack = g.dataPath.isEmpty() ? null : new File(g.dataPath);
        boolean updateReady = g.saved && dataPack != null
                && new File(dataPack, "baseline/extents.json").isFile();
        Button update = button(updateReady ? "Choose update NSP" : "Update unavailable", updateReady ? BLUE : SURFACE,
                updateReady ? Color.WHITE : MUTED);
        update.setEnabled(updateReady);
        content.addView(update, lp(0, 0, 0, 16));

        content.addView(text("FSR", 15, TEXT, true));
        content.addView(text("FidelityFX Super Resolution is not currently exposed by the nx2android game runtime. I checked the app and porter integration, and there is no FSR control or runtime hook to connect yet. I won't add a fake switch that has no effect.", 13, MUTED, false), lp(0, 5, 0, 0));

        if (!g.packageName.isEmpty())
            content.addView(text("Package: " + g.packageName, 12, MUTED, false), lp(0, 14, 0, 0));
        AlertDialog dialog = new AlertDialog.Builder(ctx)
                .setTitle(g.title + " settings")
                .setView(content)
                .setNegativeButton("Close", null)
                .create();
        update.setOnClickListener(v -> {
            dialog.dismiss();
            if (updateReady) host.updateGame(g);
        });
        dialog.show();
    }

    private void confirmRemove(LibraryManager.GameView g) {
        new AlertDialog.Builder(ctx)
                .setTitle("Remove " + g.title + "?")
                .setMessage("This removes the saved copy from your library. The installed game, if any, stays installed.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Remove", (d, w) -> new Thread(() -> {
                    manager.remove(g.gameId);
                    main.post(this::refresh);
                }, "library-remove").start())
                .show();
    }

    private Drawable loadIcon(LibraryManager.GameView game) {
        try {
            if (game.hasCover) {
                File cover = manager.artworkFile(game.gameId);
                android.graphics.Bitmap bitmap = android.graphics.BitmapFactory.decodeFile(cover.getAbsolutePath());
                if (bitmap != null) return new android.graphics.drawable.BitmapDrawable(ctx.getResources(), bitmap);
            }
            if (game.installed) return ctx.getPackageManager().getApplicationIcon(game.packageName);
            File apk = manager.apkForDisplay(game.gameId);
            if (apk != null) {
                PackageInfo info = ctx.getPackageManager().getPackageArchiveInfo(apk.getAbsolutePath(), 0);
                if (info != null && info.applicationInfo != null) {
                    ApplicationInfo app = info.applicationInfo;
                    app.sourceDir = apk.getAbsolutePath();
                    app.publicSourceDir = apk.getAbsolutePath();
                    return ctx.getPackageManager().getApplicationIcon(app);
                }
            }
        } catch (PackageManager.NameNotFoundException | RuntimeException ignored) { }
        return ctx.getDrawable(android.R.drawable.sym_def_app_icon);
    }

    private void toast(String s) {
        android.widget.Toast.makeText(ctx, s, android.widget.Toast.LENGTH_SHORT).show();
    }

    private TextView chip(String s, int color) {
        TextView t = text(s, 12, color, true);
        t.setPadding(dp(8), dp(4), dp(8), dp(4));
        t.setBackground(new android.graphics.drawable.GradientDrawable() {{
            setColor(Color.argb(22, Color.red(color), Color.green(color), Color.blue(color)));
            setCornerRadius(dp(8));
        }});
        return t;
    }

    private Button action(String label, int color, View.OnClickListener l) {
        Button b = button(label, Color.TRANSPARENT, color);
        b.setContentDescription(label);
        b.setOnClickListener(l);
        return b;
    }

    private Button button(String label, int bg, int fg) {
        Button b = new Button(ctx);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextColor(fg);
        b.setTextSize(17);
        b.setMinHeight(dp(44));
        b.setMinWidth(dp(44));
        b.setPadding(dp(10), dp(8), dp(10), dp(8));
        b.setAllCaps(false);
        b.setStateListAnimator(null);
        if (bg == Color.TRANSPARENT) b.setBackgroundColor(Color.TRANSPARENT);
        else {
            android.graphics.drawable.GradientDrawable shape = new android.graphics.drawable.GradientDrawable();
            shape.setColor(bg);
            shape.setCornerRadius(dp(10));
            b.setBackground(shape);
        }
        return b;
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(ctx);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setTypeface(bold ? Typeface.create("sans-serif-medium", Typeface.NORMAL) : Typeface.DEFAULT);
        return t;
    }

    private LinearLayout.LayoutParams lp(int l, int t, int r, int b) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.setMargins(dp(l), dp(t), dp(r), dp(b));
        return p;
    }

    private int dp(int v) { return Math.round(v * ctx.getResources().getDisplayMetrics().density); }

    static String formatSize(long bytes) {
        if (bytes < 1024) return bytes + " B";
        double kb = bytes / 1024.0;
        if (kb < 1024) return String.format("%.0f KB", kb);
        double mb = kb / 1024.0;
        if (mb < 1024) return String.format("%.0f MB", mb);
        return String.format("%.1f GB", mb / 1024.0);
    }

    static String safeName(String s) {
        return s == null ? "" : s.replaceAll("[^A-Za-z0-9 ._-]", "_").trim();
    }
}
