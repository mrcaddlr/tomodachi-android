package unknown.none.nx2android.library;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;

/**
 * App-private APK library storage. No Android dependencies, so it is testable on the JVM.
 *
 * Layout under {@code root} (the app's files/library directory):
 *   staging/<uuid>/game.apk                     incomplete copies, never shown
 *   games/<gameId>/game.apk                     verified, committed APK
 *   games/<gameId>/metadata.properties          title, package, version, size, sha256
 *   games/<gameId>/artwork.img                  optional, cached cover
 *
 * Rules: the source APK (port output) is only read here, never moved or deleted.
 * A game only counts as saved once its APK is verified and atomically moved into games/.
 */
public final class LibraryStore {
    public static final class StagedApk {
        public final File dir;
        public final File apk;
        public final long size;
        public final String sha256;
        StagedApk(File dir, File apk, long size, String sha256) {
            this.dir = dir; this.apk = apk; this.size = size; this.sha256 = sha256;
        }
    }

    public static final class LibraryException extends IOException {
        public LibraryException(String message) { super(message); }
        public LibraryException(String message, Throwable cause) { super(message, cause); }
    }

    private final File root;

    public LibraryStore(File root) { this.root = root; }

    public File stagingDir() { return new File(root, "staging"); }
    public File gamesDir() { return new File(root, "games"); }
    public File gameDir(String gameId) { return new File(gamesDir(), gameId); }
    public File gameApk(String gameId) { return new File(gameDir(gameId), "game.apk"); }
    public File artworkFile(String gameId) { return new File(gameDir(gameId), "artwork.img"); }

    /** Copy a finished APK into a unique staging directory and verify it. The source is not modified. */
    public StagedApk stage(File source) throws IOException {
        if (source == null || !source.isFile()) throw new LibraryException("Source APK is missing");
        File dir = new File(stagingDir(), UUID.randomUUID().toString());
        if (!dir.mkdirs()) throw new LibraryException("Could not create staging folder");
        File apk = new File(dir, "game.apk");
        boolean ok = false;
        try {
            copy(source, apk);
            validateApk(apk);
            StagedApk s = new StagedApk(dir, apk, apk.length(), sha256(apk));
            ok = true;
            return s;
        } finally {
            if (!ok) deleteRecursively(dir);
        }
    }

    public void commit(StagedApk staged, String gameId) throws IOException {
        commit(staged, gameId, null);
    }

    /**
     * Re-verify the staged copy, then move it atomically into games/<gameId>/ with its metadata.
     * On any failure the staging copy and any half-made game folder are removed.
     */
    public void commit(StagedApk staged, String gameId, Map<String, String> meta) throws IOException {
        if (!isSafeId(gameId)) {
            if (staged != null) deleteRecursively(staged.dir);
            throw new LibraryException("Invalid game id");
        }
        if (staged == null || staged.apk == null || staged.dir == null) throw new LibraryException("Missing staged APK");
        boolean committed = false;
        boolean createdTarget = false;
        File target = gameDir(gameId);
        try {
            if (!staged.apk.isFile()) throw new LibraryException("Staged APK disappeared before commit");
            if (staged.apk.length() != staged.size) throw new LibraryException("Staged APK size changed; rejected");
            if (!sha256(staged.apk).equals(staged.sha256)) throw new LibraryException("Checksum mismatch; rejected");
            if (target.exists()) throw new LibraryException("Game already in library");
            if (!target.mkdirs()) throw new LibraryException("Could not create game folder");
            createdTarget = true;

            try {
                Files.move(staged.apk.toPath(), gameApk(gameId).toPath(), StandardCopyOption.ATOMIC_MOVE);
            } catch (AtomicMoveNotSupportedException e) {
                Files.move(staged.apk.toPath(), gameApk(gameId).toPath());
            }
            Properties p = new Properties();
            if (meta != null) for (Map.Entry<String, String> e : meta.entrySet()) {
                if (e.getValue() != null) p.setProperty(e.getKey(), e.getValue());
            }
            p.setProperty("apkSize", Long.toString(staged.size));
            p.setProperty("apkModified", Long.toString(gameApk(gameId).lastModified()));
            if (!p.containsKey("size")) p.setProperty("size", Long.toString(staged.size));
            p.setProperty("sha256", staged.sha256);
            File metadataTmp = new File(target, "metadata.properties.tmp");
            try (FileOutputStream out = new FileOutputStream(metadataTmp)) {
                p.store(out, "nx2android library record");
                out.getFD().sync();
            }
            File metadata = new File(target, "metadata.properties");
            try {
                Files.move(metadataTmp.toPath(), metadata.toPath(), StandardCopyOption.ATOMIC_MOVE);
            } catch (AtomicMoveNotSupportedException e) {
                Files.move(metadataTmp.toPath(), metadata.toPath());
            }
            committed = true;
        } finally {
            deleteRecursively(staged.dir);
            // Only remove a folder this call created; never touch an existing game.
            if (!committed && createdTarget) deleteRecursively(target);
        }
    }

    /** Atomically update metadata for an existing library entry. */
    public void updateMeta(String gameId, Map<String, String> updates) throws IOException {
        if (!isSafeId(gameId)) throw new LibraryException("Invalid game id");
        Properties p = readMeta(gameId);
        if (p == null) throw new LibraryException("Library entry is missing");
        if (updates != null) for (Map.Entry<String, String> e : updates.entrySet()) {
            if (e.getKey() != null && e.getValue() != null) p.setProperty(e.getKey(), e.getValue());
        }
        File target = new File(gameDir(gameId), "metadata.properties");
        File tmp = new File(gameDir(gameId), "metadata.properties.tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            p.store(out, "nx2android library record");
            out.getFD().sync();
        }
        try {
            Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (AtomicMoveNotSupportedException e) {
            Files.move(tmp.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING);
        } finally {
            if (tmp.exists()) tmp.delete();
        }
    }

    public Properties readMeta(String gameId) throws IOException {
        if (!isSafeId(gameId)) throw new LibraryException("Invalid game id");
        Properties p = new Properties();
        File meta = new File(gameDir(gameId), "metadata.properties");
        if (!meta.isFile()) return null;
        try (InputStream in = new FileInputStream(meta)) { p.load(in); }
        return p;
    }

    /** Fast listing check. Size and modification snapshot catch ordinary file changes;
     * full SHA-256 verification remains mandatory before install/export. */
    public boolean isPresentAndSizeMatches(String gameId) throws IOException {
        if (!isSafeId(gameId)) return false;
        Properties p = readMeta(gameId);
        File apk = gameApk(gameId);
        if (p == null || !apk.isFile()) return false;
        long expected = parseLong(p.getProperty("apkSize", "-1"));
        if (expected < 0 || apk.length() != expected) return false;
        long expectedModified = parseLong(p.getProperty("apkModified", "-1"));
        return expectedModified < 0 || apk.lastModified() == expectedModified;
    }

    private static long parseLong(String value) {
        try { return value == null ? -1 : Long.parseLong(value); }
        catch (NumberFormatException e) { return -1; }
    }

    /** True only when the committed APK still matches the checksum recorded at save time. */
    public boolean verify(String gameId) throws IOException {
        if (!isSafeId(gameId)) return false;
        Properties p = readMeta(gameId);
        if (p == null || !gameApk(gameId).isFile()) return false;
        return sha256(gameApk(gameId)).equals(p.getProperty("sha256"));
    }

    /** Game IDs that have a complete record (APK folder plus metadata). */
    public List<String> listGameIds() {
        List<String> ids = new ArrayList<>();
        File[] dirs = gamesDir().listFiles();
        if (dirs != null) for (File d : dirs) {
            if (d.isDirectory() && isSafeId(d.getName()) && new File(d, "metadata.properties").isFile()) ids.add(d.getName());
        }
        java.util.Collections.sort(ids);
        return ids;
    }

    public void deleteGame(String gameId) {
        if (isSafeId(gameId)) deleteRecursively(gameDir(gameId));
    }

    /** Clear leftovers from interrupted saves. Call once at launch, before any commit runs. */
    public void recoverOnStart() {
        File[] dirs = stagingDir().listFiles();
        if (dirs != null) for (File d : dirs) deleteRecursively(d);
        File[] games = gamesDir().listFiles();
        if (games != null) for (File g : games) {
            if (g.isDirectory() && !new File(g, "metadata.properties").isFile()) deleteRecursively(g);
        }
    }

    static void validateApk(File apk) throws IOException {
        try (ZipFile zip = new ZipFile(apk)) {
            ZipEntry manifest = zip.getEntry("AndroidManifest.xml");
            if (manifest == null) throw new LibraryException("Not an APK: AndroidManifest.xml missing");
        } catch (ZipException e) {
            throw new LibraryException("Not an APK: not a valid zip archive", e);
        }
    }

    public static boolean isSafeId(String id) {
        return id != null && id.matches("[A-Za-z0-9._-]{1,128}") && !id.equals(".") && !id.equals("..");
    }

    static void copy(File from, File to) throws IOException {
        try (InputStream in = new FileInputStream(from); FileOutputStream out = new FileOutputStream(to)) {
            byte[] buf = new byte[1 << 16];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            out.getFD().sync();
        }
    }

    public static String sha256(File f) throws IOException {
        try (InputStream in = new FileInputStream(f)) {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[1 << 16];
            int n;
            while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    static void deleteRecursively(File f) {
        if (f == null || !f.exists()) return;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteRecursively(k);
        f.delete();
    }
}
