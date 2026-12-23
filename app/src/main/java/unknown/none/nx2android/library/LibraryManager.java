package unknown.none.nx2android.library;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;

/**
 * The only entry point the UI and the port pipeline use. Validates, stores, and updates records.
 * Saved and installed are separate facts: "installed" comes from the package manager at query time,
 * never from a stored flag.
 */
public final class LibraryManager {
    /** Answers whether Android currently has the package installed. Implemented by the Android layer. */
    public interface InstallProbe {
        boolean isInstalled(String packageName);
    }

    public static final class AddResult {
        public final boolean added;
        public final String gameId;
        public final String message;
        AddResult(boolean added, String gameId, String message) {
            this.added = added; this.gameId = gameId; this.message = message;
        }
    }

    public static final class GameView {
        public final String gameId;
        public final String title;
        public final String packageName;
        public final String versionName;
        public final long sizeBytes;
        public final long apkSizeBytes;
        public final long dataSizeBytes;
        public final String dataPath; // NX2A_ORIGINAL_DUMP_FREE_UPDATE
        public final String sourcePath;
        public final String outputPath;
        public final String gameVersion;
        public final String titleId;
        public final boolean saved;      // APK present and intact
        public final boolean installed;  // Android reports the package installed right now
        public final boolean hasCover;
        GameView(String gameId, String title, String packageName, String versionName,
                 long sizeBytes, long apkSizeBytes, long dataSizeBytes, String dataPath, String sourcePath, String outputPath,
                 String gameVersion, String titleId, boolean saved, boolean installed, boolean hasCover) {
            this.gameId = gameId; this.title = title; this.packageName = packageName;
            this.versionName = versionName; this.sizeBytes = sizeBytes;
            this.apkSizeBytes = apkSizeBytes; this.dataSizeBytes = dataSizeBytes;
            this.dataPath = dataPath == null ? "" : dataPath;
            this.sourcePath = sourcePath == null ? "" : sourcePath;
            this.outputPath = outputPath == null ? "" : outputPath;
            this.gameVersion = gameVersion == null ? "" : gameVersion;
            this.titleId = titleId == null ? "" : titleId;
            this.saved = saved;
            this.installed = installed; this.hasCover = hasCover;
        }
    }

    private final LibraryStore store;
    private final ArtworkManager artwork;
    private final InstallProbe probe;

    public LibraryManager(LibraryStore store, ArtworkManager artwork, InstallProbe probe) {
        this.store = store;
        this.artwork = artwork;
        this.probe = probe;
    }

    /**
     * Port pipeline hook. Runs only after a port has produced its APK. The original output is
     * never touched, and a failure here never makes the port fail.
     */
    public AddResult addFromPortOutput(File apk, String gameId, String title, String packageName,
                                       String versionName, String versionCode) {
        return addFromPortOutput(apk, gameId, title, packageName, versionName, versionCode, null, 0);
    }

    public AddResult addFromPortOutput(File apk, String gameId, String title, String packageName,
                                       String versionName, String versionCode, File dataDir, long dataBytes) {
        return addFromPortOutput(apk, gameId, title, packageName, versionName, versionCode, dataDir, dataBytes, null);
    }

    public AddResult addFromPortOutput(File apk, String gameId, String title, String packageName,
                                       String versionName, String versionCode, File dataDir, long dataBytes, File sourceDir) {
        return addFromPortOutput(apk, gameId, title, packageName, versionName, versionCode,
                dataDir, dataBytes, sourceDir, "", "");
    }

    public AddResult addFromPortOutput(File apk, String gameId, String title, String packageName,
                                       String versionName, String versionCode, File dataDir, long dataBytes,
                                       File sourceDir, String gameVersion, String titleId) {
        if (!LibraryStore.isSafeId(gameId)) return new AddResult(false, gameId, "Invalid game id");
        if (store.gameDir(gameId).exists()) return new AddResult(false, gameId, "Already in your library");
        LibraryStore.StagedApk staged = null;
        try {
            staged = store.stage(apk);
            Map<String, String> meta = new HashMap<>();
            meta.put("title", title);
            meta.put("package", packageName);
            meta.put("versionName", versionName);
            meta.put("versionCode", versionCode);
            meta.put("apkSize", Long.toString(staged.size));
            meta.put("sourceApkPath", apk.getAbsolutePath());
            meta.put("sourceApkSize", Long.toString(apk.length()));
            meta.put("sourceApkModified", Long.toString(apk.lastModified()));
            long safeDataBytes = dataDir != null && dataDir.isDirectory() ? Math.max(0, dataBytes) : 0;
            meta.put("dataSize", Long.toString(safeDataBytes));
            meta.put("size", Long.toString(staged.size + safeDataBytes));
            if (safeDataBytes > 0) {
                meta.put("dataPath", dataDir.getAbsolutePath());
                File marker = new File(dataDir, "nx2a-data.json");
                meta.put("dataManifestModified", Long.toString(marker.isFile() ? marker.lastModified() : 0));
            }
            if (apk.getParentFile() != null) meta.put("outputPath", apk.getParentFile().getAbsolutePath());
            if (sourceDir != null && sourceDir.isDirectory()) meta.put("sourcePath", sourceDir.getAbsolutePath());
            if (gameVersion != null && !gameVersion.isEmpty()) meta.put("gameVersion", gameVersion);
            if (titleId != null && !titleId.isEmpty()) meta.put("titleId", titleId);
            store.commit(staged, gameId, meta);
        } catch (IOException | RuntimeException e) {
            return new AddResult(false, gameId, "Not added: " + e.getMessage() + ". Your port output was kept.");
        }
        // Artwork is best-effort and never changes the result above.
        if (artwork != null) artwork.ensure(gameId, title, packageName);
        return new AddResult(true, gameId, "Saved to your library");
    }

    public List<GameView> list() {
        List<GameView> out = new ArrayList<>();
        for (String id : store.listGameIds()) {
            try {
                Properties p = store.readMeta(id);
                String pkg = p.getProperty("package", "");
                boolean saved = store.isPresentAndSizeMatches(id);
                boolean installed = false;
                if (!pkg.isEmpty() && probe != null) {
                    try { installed = probe.isInstalled(pkg); } catch (RuntimeException ignored) { }
                }
                long apkBytes = parseLong(p.getProperty("apkSize", p.getProperty("size")));
                long dataBytes = parseLong(p.getProperty("dataSize"));
                long totalBytes = parseLong(p.getProperty("size"));
                if (totalBytes < apkBytes + dataBytes) totalBytes = apkBytes + dataBytes;
                out.add(new GameView(id, p.getProperty("title", id), pkg, p.getProperty("versionName", ""),
                        totalBytes, apkBytes, dataBytes, p.getProperty("dataPath", ""),
                        p.getProperty("sourcePath", ""), p.getProperty("outputPath", ""), p.getProperty("gameVersion", ""),
                        p.getProperty("titleId", ""), saved, installed, artwork != null && artwork.hasCover(id)));
            } catch (IOException e) {
                // Skip an unreadable record rather than failing the whole collection.
            }
        }
        return out;
    }

    /** Copy a verified APK out to dest. The copy is checked against the stored checksum. */
    public void exportApk(String gameId, File dest) throws IOException {
        if (!store.verify(gameId)) throw new IOException("Saved APK is missing or damaged; export refused");
        if (dest == null) throw new IOException("Export destination is missing");
        File parent = dest.getAbsoluteFile().getParentFile();
        if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) throw new IOException("Could not create export folder");
        if (dest.exists()) throw new IOException("An export with that name already exists");
        File tmp = new File(parent, dest.getName() + ".tmp-" + java.util.UUID.randomUUID());
        boolean moved = false;
        try {
            try (InputStream in = new FileInputStream(store.gameApk(gameId));
                 FileOutputStream out = new FileOutputStream(tmp)) {
                byte[] buf = new byte[1 << 16];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                out.getFD().sync();
            }
            String expected = store.readMeta(gameId).getProperty("sha256");
            if (!LibraryStore.sha256(tmp).equals(expected)) throw new IOException("Exported copy failed checksum");
            try {
                java.nio.file.Files.move(tmp.toPath(), dest.toPath(), java.nio.file.StandardCopyOption.ATOMIC_MOVE);
            } catch (java.nio.file.AtomicMoveNotSupportedException e) {
                java.nio.file.Files.move(tmp.toPath(), dest.toPath());
            }
            moved = true;
        } finally {
            if (!moved) tmp.delete();
        }
    }

    /** Cached SteamGridDB artwork, when available. */
    public File artworkFile(String gameId) { return store.artworkFile(gameId); }

    /** The saved APK file for a game, for handing to the installer. Null when it is not saved. */
    public File savedApk(String gameId) {
        try { return store.verify(gameId) ? store.gameApk(gameId) : null; }
        catch (IOException e) { return null; }
    }

    /** File path for non-sensitive display work such as reading an embedded app icon. */
    public File apkForDisplay(String gameId) {
        File f = store.gameApk(gameId);
        return f.isFile() ? f : null;
    }

    /** Removes only the library's own files. Never uninstalls the game. */
    public void remove(String gameId) {
        store.deleteGame(gameId);
    }

    /** Reports records whose APK is missing or fails verification. Does not delete anything. */
    public List<String> repairReport() {
        List<String> problems = new ArrayList<>();
        for (String id : store.listGameIds()) {
            try {
                if (!store.gameApk(id).isFile()) problems.add(id + ": APK file is missing");
                else if (!store.verify(id)) problems.add(id + ": APK fails checksum");
            } catch (IOException e) {
                problems.add(id + ": could not be read");
            }
        }
        return problems;
    }

    /** Refresh Switch title/version metadata after rediscovering an existing port. */
    public void updateGameMetadata(File apk, String gameVersion, String titleId) {
        if (apk == null || !apk.isFile()) return;
        try {
            String sha = LibraryStore.sha256(apk);
            for (String id : store.listGameIds()) {
                Properties p = store.readMeta(id);
                if (p == null || !sha.equals(p.getProperty("sha256"))) continue;
                Map<String, String> updates = new HashMap<>();
                if (gameVersion != null && !gameVersion.isEmpty()) updates.put("gameVersion", gameVersion);
                if (titleId != null && !titleId.isEmpty()) updates.put("titleId", titleId);
                if (!updates.isEmpty()) store.updateMeta(id, updates);
                return;
            }
        } catch (IOException | RuntimeException ignored) {
            // Metadata enrichment is optional and must never block discovery.
        }
    }

    /** Associate the original dump folder with an existing port for later update imports. */
    public void updateSourcePath(File apk, File sourceDir) {
        if (apk == null || !apk.isFile() || sourceDir == null || !sourceDir.isDirectory()) return;
        try {
            String sha = LibraryStore.sha256(apk);
            for (String id : store.listGameIds()) {
                Properties p = store.readMeta(id);
                if (p == null || !sha.equals(p.getProperty("sha256"))) continue;
                Map<String, String> updates = new HashMap<>();
                updates.put("sourcePath", sourceDir.getAbsolutePath());
                if (apk.getParentFile() != null) updates.put("outputPath", apk.getParentFile().getAbsolutePath());
                store.updateMeta(id, updates);
                return;
            }
        } catch (IOException | RuntimeException ignored) {
            // Source tracking is optional and must never block Library discovery.
        }
    }

    /** Refresh the associated data-pack footprint when an APK is rediscovered in the output folder. */
    public void updateDataPackInfo(File apk, File dataDir, long dataBytes) {
        if (apk == null || !apk.isFile() || dataDir == null || !dataDir.isDirectory()) return;
        try {
            String sha = LibraryStore.sha256(apk);
            for (String id : store.listGameIds()) {
                Properties p = store.readMeta(id);
                if (p == null || !sha.equals(p.getProperty("sha256"))) continue;
                long apkBytes = parseLong(p.getProperty("apkSize", p.getProperty("size")));
                long safeDataBytes = Math.max(0, dataBytes);
                Map<String, String> updates = new HashMap<>();
                updates.put("apkSize", Long.toString(apkBytes));
                updates.put("dataSize", Long.toString(safeDataBytes));
                updates.put("size", Long.toString(apkBytes + safeDataBytes));
                updates.put("dataPath", dataDir.getAbsolutePath());
                updates.put("sourceApkPath", apk.getAbsolutePath());
                updates.put("sourceApkSize", Long.toString(apk.length()));
                updates.put("sourceApkModified", Long.toString(apk.lastModified()));
                File marker = new File(dataDir, "nx2a-data.json");
                updates.put("dataManifestModified", Long.toString(marker.isFile() ? marker.lastModified() : 0));
                store.updateMeta(id, updates);
                return;
            }
        } catch (IOException | RuntimeException ignored) {
            // A stale/missing data pack must never break Library discovery.
        }
    }

    /** Skip expensive APK parsing, hashing and data-pack walks when a scan sees an unchanged output. */
    public boolean isKnownSourceSnapshot(File apk, File dataDir) {
        if (apk == null || !apk.isFile()) return false;
        String path = apk.getAbsolutePath();
        String size = Long.toString(apk.length());
        String modified = Long.toString(apk.lastModified());
        String dataPath = dataDir == null ? "" : dataDir.getAbsolutePath();
        File marker = dataDir == null ? null : new File(dataDir, "nx2a-data.json");
        String markerModified = Long.toString(marker != null && marker.isFile() ? marker.lastModified() : 0);
        for (String id : store.listGameIds()) {
            try {
                Properties p = store.readMeta(id);
                if (p == null) continue;
                if (path.equals(p.getProperty("sourceApkPath", ""))
                        && size.equals(p.getProperty("sourceApkSize", ""))
                        && modified.equals(p.getProperty("sourceApkModified", ""))
                        && dataPath.equals(p.getProperty("dataPath", ""))
                        && markerModified.equals(p.getProperty("dataManifestModified", ""))) return true;
            } catch (IOException ignored) { }
        }
        return false;
    }

    /** Rename only the Library display title. It does not alter the APK or package name. */
    public void renameGame(String gameId, String title) throws IOException {
        if (title == null || title.trim().isEmpty()) throw new IOException("Enter a game name.");
        String clean = title.trim();
        if (clean.length() > 80) clean = clean.substring(0, 80);
        Map<String, String> updates = new HashMap<>();
        updates.put("title", clean);
        store.updateMeta(gameId, updates);
    }

    /** True when a saved game already has this APK checksum, so the same APK is never added twice. */
    public boolean hasSha(String sha256) {
        for (String id : store.listGameIds()) {
            try {
                Properties p = store.readMeta(id);
                if (p != null && sha256.equals(p.getProperty("sha256")) && store.isPresentAndSizeMatches(id)) return true;
            } catch (IOException e) {
                // Unreadable record: treat as not matching.
            }
        }
        return false;
    }

    /** Call at app start, before any port can commit. */
    public void startup() {
        store.recoverOnStart();
    }

    private static long parseLong(String s) {
        try { return s == null ? 0 : Long.parseLong(s); } catch (NumberFormatException e) { return 0; }
    }
}
