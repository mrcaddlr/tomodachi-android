package unknown.none.nx2android.library;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import unknown.none.nx2android.library.backup.*;

public class LibraryManagerTest {
    static int failures = 0;
    static void check(String name, boolean ok) {
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }
    static File apk(File dir, String name) throws IOException {
        File f = new File(dir, name);
        try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(f))) {
            z.putNextEntry(new ZipEntry("AndroidManifest.xml")); z.write(name.getBytes()); z.closeEntry();
            z.putNextEntry(new ZipEntry("classes.dex")); z.write(new byte[2048]); z.closeEntry();
        }
        return f;
    }
    public static void main(String[] args) throws Exception {
        File base = Files.createTempDirectory("libmgr-").toFile();
        File port = new File(base, "port-output"); port.mkdirs();
        Set<String> installedPkgs = new HashSet<>();
        LibraryStore store = new LibraryStore(new File(base, "library"));
        ArtworkManager.ArtworkProvider none = (t, p) -> null;
        ArtworkManager.ArtworkProvider good = (t, p) -> "webp-bytes".getBytes();
        ArtworkManager art = new ArtworkManager(store, none);
        LibraryManager lm = new LibraryManager(store, art, installedPkgs::contains);
        lm.startup();

        File a = apk(port, "zelda.apk"); long aLen = a.length();
        LibraryManager.AddResult r = lm.addFromPortOutput(a, "zelda", "Zelda", "com.nintendo.zelda", "1.0", "1");
        check("successful port is added", r.added);
        check("port output is kept after add", a.isFile() && a.length() == aLen);
        check("added game shows in list", lm.list().size() == 1);
        check("duplicate port is refused without damage", !lm.addFromPortOutput(a, "zelda", "Zelda", "com.nintendo.zelda", "1.0", "1").added && lm.list().size() == 1);

        File bad = new File(port, "broken.apk"); Files.write(bad.toPath(), "nope".getBytes());
        LibraryManager.AddResult rb = lm.addFromPortOutput(bad, "broken", "Broken", "x.y", "1", "1");
        check("invalid APK is not added", !rb.added && !store.gameDir("broken").exists());
        check("failed add keeps port output", bad.isFile());
        check("failed add message says output was kept", rb.message.contains("kept"));

        check("bad game id refused", !lm.addFromPortOutput(a, "../x", "T", "p", "1", "1").added);

        // Saved vs installed are separate
        LibraryManager.GameView v = lm.list().get(0);
        check("saved but not installed", v.saved && !v.installed);
        installedPkgs.add("com.nintendo.zelda");
        v = lm.list().get(0);
        check("installed state comes from the probe", v.installed);
        installedPkgs.clear();
        check("external uninstall reflected on next list", !lm.list().get(0).installed);

        // Artwork: fallback when provider returns nothing, provider cache when it returns bytes
        check("no cover falls back", !lm.list().get(0).hasCover);
        ArtworkManager art2 = new ArtworkManager(store, good);
        check("provider art is cached", art2.ensure("zelda", "Zelda", "com.nintendo.zelda") == ArtworkManager.Source.CACHED
                || store.artworkFile("zelda").isFile());
        check("cached cover reported", new LibraryManager(store, art2, installedPkgs::contains).list().get(0).hasCover);
        ArtworkManager throwing = new ArtworkManager(store, (t, p) -> { throw new IOException("offline"); });
        check("provider failure never throws", throwing.ensure("nothing", "N", "n") == ArtworkManager.Source.FALLBACK);

        // Export checks the copy
        File out = new File(base, "exported.apk");
        lm.exportApk("zelda", out);
        check("exported APK matches checksum", LibraryStore.sha256(out).equals(store.readMeta("zelda").getProperty("sha256")));
        try { lm.exportApk("zelda", out); check("export refuses to overwrite", false); }
        catch (IOException e) { check("export refuses to overwrite", true); }

        // Tampering: export refused, repair reports it
        RandomAccessFile raf = new RandomAccessFile(store.gameApk("zelda"), "rw"); raf.seek(30); raf.write(0x42); raf.close();
        try { lm.exportApk("zelda", new File(base, "bad-export.apk")); check("damaged APK export refused", false); }
        catch (IOException e) { check("damaged APK export refused", true); }
        check("repair reports damaged game", lm.repairReport().size() == 1);
        check("damaged APK is not marked saved", !lm.list().get(0).saved);

        // Remove only touches library files, not the port output
        File a2 = apk(port, "mario.apk");
        check("second game added", lm.addFromPortOutput(a2, "mario", "Mario", "com.nintendo.mario", "1", "1").added);
        lm.remove("mario");
        check("remove deletes library entry", !store.gameDir("mario").exists());
        check("remove leaves port output", a2.isFile());
        check("remove leaves other games", store.gameDir("zelda").exists());

        // Missing APK is reported by repair and shown as not saved
        store.gameApk("zelda").delete();
        check("missing APK reported", lm.repairReport().get(0).contains("missing"));
        check("missing APK shown as not saved", !lm.list().get(0).saved);

        // Interrupted save recovered at startup
        File half = new File(store.gamesDir(), "half"); half.mkdirs();
        lm.startup();
        check("startup removes half-made game", !half.exists());

        // Backup manifest round-trip and restore check
        List<LibraryBackupProvider.Entry> entries = Arrays.asList(
            new LibraryBackupProvider.Entry("zelda", 1234, "abc123"));
        String text = BackupManifest.encode(entries);
        List<LibraryBackupProvider.Entry> back = BackupManifest.decode(text);
        check("manifest round-trips", back.size() == 1 && back.get(0).gameId.equals("zelda") && back.get(0).size == 1234);
        check("restore rejects wrong checksum", !BackupManifest.matches(back.get(0), 1234, "wrong"));
        check("restore accepts matching file", BackupManifest.matches(back.get(0), 1234, "abc123"));
        try { BackupManifest.decode("garbage"); check("unknown manifest rejected", false); }
        catch (IllegalArgumentException e) { check("unknown manifest rejected", true); }

        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
