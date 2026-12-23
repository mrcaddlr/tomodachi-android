package unknown.none.nx2android.library;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/**
 * Pulls finished APKs from the porter's output folder into the library.
 * Runs when the library opens and after a port completes. It never moves or deletes anything
 * in the output folder, and it skips APKs already in the library (matched by SHA-256).
 */
public final class PortIngest {
    public static final class Report {
        public int added;
        public int alreadyPresent;
        public int skipped;
    }

    private static final int MAX_DEPTH = 4;

    private final LibraryManager manager;
    private final ApkInfoReader reader;

    public PortIngest(LibraryManager manager, ApkInfoReader reader) {
        this.manager = manager;
        this.reader = reader;
    }

    public Report scan(File outputDir) {
        Report r = new Report();
        if (outputDir != null && outputDir.isDirectory()) walk(outputDir, 0, r);
        return r;
    }

    /** Ingest one known completed APK without scanning unrelated output files. */
    public Report ingest(File apk) {
        return ingest(apk, null, null, null);
    }

    /**
     * Ingest a completed port with metadata supplied by the porter as a fallback.
     * Some Android builds cannot read every generated APK's archive metadata even
     * though the APK itself is valid. The porter already knows the package name.
     */
    public Report ingest(File apk, String fallbackTitle, String fallbackPackage) {
        return ingest(apk, fallbackTitle, fallbackPackage, null);
    }

    /** Ingest a completed port. Original game dumps are not retained as Library dependencies. */
    public Report ingest(File apk, String fallbackTitle, String fallbackPackage, File ignoredSourceDir) {
        Report r = new Report();
        if (apk != null && apk.isFile() && apk.getName().toLowerCase(java.util.Locale.ROOT).endsWith(".apk"))
            ingestOne(apk, r, fallbackTitle, fallbackPackage);
        else r.skipped++;
        return r;
    }

    private void walk(File dir, int depth, Report r) {
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            if (f.isDirectory() && depth < MAX_DEPTH) walk(f, depth + 1, r);
            else if (f.isFile() && f.getName().toLowerCase(java.util.Locale.ROOT).endsWith(".apk")) ingestOne(f, r, null, null);
        }
    }

    private void ingestOne(File apk, Report r) {
        ingestOne(apk, r, null, null);
    }

    private void ingestOne(File apk, Report r, String fallbackTitle, String fallbackPackage) {
        try {
            File dataDir = dataPackDir(apk);
            // An unchanged output APK and data-pack manifest need no metadata read,
            // SHA-256 pass, or recursive data-size calculation.
            if (manager.isKnownSourceSnapshot(apk, dataDir)) {
                r.alreadyPresent++;
                return;
            }
            ApkInfo info = reader.read(apk);
            ApkInfo pack = readDataPackInfo(apk);
            String packageName = info == null ? "" : info.packageName;
            if (packageName == null || packageName.trim().isEmpty()) packageName = fallbackPackage;
            if (packageName == null || packageName.trim().isEmpty()) packageName = pack == null ? "" : pack.packageName;
            if (packageName == null || packageName.trim().isEmpty()) { r.skipped++; return; }
            String sha = LibraryStore.sha256(apk);
            // The data-pack manifest already records its byte count. Reading this
            // tiny JSON file avoids walking thousands of RomFS files just to show
            // the Library size during first-time discovery.
            long dataBytes = dataPackBytes(dataDir);
            if (dataBytes <= 0) dataBytes = directorySize(dataDir);
            if (manager.hasSha(sha)) {
                manager.updateDataPackInfo(apk, dataDir, dataBytes);
                manager.updateGameMetadata(apk, pack == null ? "" : pack.gameVersion,
                        pack == null ? "" : pack.titleId);
                r.alreadyPresent++;
                return;
            }
            String id = "g" + sha;
            String filename = apk.getName();
            String derivedTitle = filename.substring(0, filename.length() - 4);
            String title = info != null && info.title != null && !info.title.trim().isEmpty()
                    ? info.title : (fallbackTitle != null && !fallbackTitle.trim().isEmpty()
                    ? fallbackTitle : (pack != null && pack.title != null && !pack.title.trim().isEmpty() ? pack.title : derivedTitle));
            String versionName = info != null && info.versionName != null ? info.versionName
                    : (pack == null || pack.versionName == null ? "" : pack.versionName);
            LibraryManager.AddResult res = manager.addFromPortOutput(apk, id, title, packageName,
                    versionName, info == null || info.versionCode == null ? "" : info.versionCode,
                    dataDir, dataBytes, null,
                    pack == null ? "" : pack.gameVersion, pack == null ? "" : pack.titleId);
            if (res.added) r.added++; else r.skipped++;
        } catch (Exception e) {
            // Library ingestion is best-effort and must never fail a completed port.
            r.skipped++;
        }
    }

    /** Return the sibling data pack only when its completion marker is present. */
    private File dataPackDir(File apk) {
        if (apk == null || apk.getParentFile() == null) return null;
        String filename = apk.getName();
        if (filename.length() <= 4) return null;
        String stem = filename.substring(0, filename.length() - 4);
        File dir = new File(apk.getParentFile(), stem + "-data");
        return dir.isDirectory() && new File(dir, "nx2a-data.json").isFile() ? dir : null;
    }

    private long dataPackBytes(File dir) {
        if (dir == null) return 0;
        File marker = new File(dir, "nx2a-data.json");
        if (!marker.isFile()) return 0;
        try {
            String json = new String(Files.readAllBytes(marker.toPath()), StandardCharsets.UTF_8);
            String token = "\"bytes\"";
            int key = json.indexOf(token);
            if (key < 0) return 0;
            int colon = json.indexOf(':', key + token.length());
            if (colon < 0) return 0;
            int start = colon + 1;
            while (start < json.length() && Character.isWhitespace(json.charAt(start))) start++;
            int end = start;
            while (end < json.length() && Character.isDigit(json.charAt(end))) end++;
            return end == start ? 0 : Long.parseLong(json.substring(start, end));
        } catch (Exception ignored) {
            return 0;
        }
    }

    /** Count the actual data-pack footprint, excluding symlinks to avoid double counting or escapes. */
    private long directorySize(File dir) {
        if (dir == null || !dir.isDirectory()) return 0;
        File[] children = dir.listFiles();
        if (children == null) return 0;
        long total = 0;
        for (File child : children) {
            try {
                if (Files.isSymbolicLink(child.toPath())) continue;
                long bytes = child.isDirectory() ? directorySize(child) : (child.isFile() ? child.length() : 0);
                if (Long.MAX_VALUE - total < bytes) return Long.MAX_VALUE;
                total += bytes;
            } catch (RuntimeException ignored) { }
        }
        return total;
    }

    /**
     * The sibling data pack records the exact title and package used to build the APK.
     * It lets the Library recover ports made before the archive-metadata fallback existed.
     */
    private ApkInfo readDataPackInfo(File apk) {
        try {
            String filename = apk.getName();
            if (filename.length() <= 4) return null;
            String stem = filename.substring(0, filename.length() - 4);
            File dataDir = dataPackDir(apk);
            if (dataDir == null) return null;
            File marker = new File(dataDir, "nx2a-data.json");
            if (!marker.isFile()) return null;
            String json = new String(Files.readAllBytes(marker.toPath()), StandardCharsets.UTF_8);
            String title = jsonString(json, "name");
            String packageName = jsonString(json, "package");
            String version = jsonString(json, "display");
            String gameVersion = jsonString(json, "version");
            String titleId = jsonString(json, "title_id");
            if ((title == null || title.isEmpty()) && (packageName == null || packageName.isEmpty())) return null;
            return new ApkInfo(title, packageName, version, "", gameVersion, titleId);
        } catch (Exception ignored) {
            return null;
        }
    }

    private String jsonString(String json, String key) {
        String token = "\"" + key + "\"";
        int keyAt = json.indexOf(token);
        if (keyAt < 0) return null;
        int colon = json.indexOf(':', keyAt + token.length());
        if (colon < 0) return null;
        int quote = json.indexOf('"', colon + 1);
        if (quote < 0) return null;
        StringBuilder value = new StringBuilder();
        for (int i = quote + 1; i < json.length(); i++) {
            char c = json.charAt(i);
            if (c == '"') return value.toString();
            if (c != '\\') { value.append(c); continue; }
            if (++i >= json.length()) return null;
            char escaped = json.charAt(i);
            switch (escaped) {
                case '"': value.append('"'); break;
                case '\\': value.append('\\'); break;
                case '/': value.append('/'); break;
                case 'b': value.append('\b'); break;
                case 'f': value.append('\f'); break;
                case 'n': value.append('\n'); break;
                case 'r': value.append('\r'); break;
                case 't': value.append('\t'); break;
                case 'u':
                    if (i + 4 >= json.length()) return null;
                    try { value.append((char) Integer.parseInt(json.substring(i + 1, i + 5), 16)); }
                    catch (NumberFormatException e) { return null; }
                    i += 4;
                    break;
                default: return null;
            }
        }
        return null;
    }}
