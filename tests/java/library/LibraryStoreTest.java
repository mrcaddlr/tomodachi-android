package unknown.none.nx2android.library;

import java.io.*;
import java.nio.file.*;
import java.util.zip.*;

public class LibraryStoreTest {
    static int failures = 0;
    static void check(String name, boolean ok) {
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }
    static File makeApk(File dir, String name, boolean withManifest) throws IOException {
        File f = new File(dir, name);
        try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(f))) {
            if (withManifest) { z.putNextEntry(new ZipEntry("AndroidManifest.xml")); z.write("manifest".getBytes()); z.closeEntry(); }
            z.putNextEntry(new ZipEntry("classes.dex")); z.write(new byte[4096]); z.closeEntry();
        }
        return f;
    }
    public static void main(String[] args) throws Exception {
        File base = Files.createTempDirectory("libtest-").toFile();
        File src = new File(base, "port-output"); src.mkdirs();
        File apk = makeApk(src, "game.apk", true);
        long srcLen = apk.length();
        LibraryStore store = new LibraryStore(new File(base, "library"));

        // 1. happy path: stage, commit, verify
        LibraryStore.StagedApk s = store.stage(apk);
        check("stage copies into staging", s.apk.isFile() && s.apk.length() == srcLen);
        check("source APK is untouched by stage", apk.isFile() && apk.length() == srcLen);
        store.commit(s, "game-one");
        check("commit moves APK into games/", new File(store.gamesDir(), "game-one/game.apk").isFile());
        check("commit removes staging dir", !s.dir.exists());
        check("committed game verifies", store.verify("game-one"));
        check("source still present after commit", apk.isFile());

        // 2. non-APK rejected, nothing left in staging
        File junk = new File(src, "junk.apk"); Files.write(junk.toPath(), "not a zip".getBytes());
        try { store.stage(junk); check("non-APK rejected", false); }
        catch (IOException e) { check("non-APK rejected", true); }
        check("rejected stage leaves no staging dir", store.stagingDir().listFiles() == null || store.stagingDir().listFiles().length == 0);

        // 3. zip without manifest rejected
        File noManifest = makeApk(src, "nomanifest.apk", false);
        try { store.stage(noManifest); check("APK without manifest rejected", false); }
        catch (IOException e) { check("APK without manifest rejected", true); }

        // 4. missing source
        try { store.stage(new File(src, "missing.apk")); check("missing source rejected", false); }
        catch (IOException e) { check("missing source rejected", true); }

        // 5. checksum mismatch during commit is rejected and not added
        LibraryStore.StagedApk s2 = store.stage(apk);
        RandomAccessFile raf = new RandomAccessFile(s2.apk, "rw"); raf.seek(10); raf.write(0x7f); raf.close();
        try { store.commit(s2, "game-two"); check("corrupted staged copy rejected", false); }
        catch (IOException e) { check("corrupted staged copy rejected", true); }
        check("rejected commit does not create game", !new File(store.gamesDir(), "game-two").exists());
        check("rejected commit cleans staging", !s2.dir.exists());

        // 6. duplicate id rejected, original kept
        LibraryStore.StagedApk s3 = store.stage(apk);
        try { store.commit(s3, "game-one"); check("duplicate id rejected", false); }
        catch (IOException e) { check("duplicate id rejected", true); }
        check("original game survives duplicate attempt", store.verify("game-one"));

        // 7. interrupted save: leftover staging and half-made game folder are recovered on start
        File leftover = new File(store.stagingDir(), "crashed"); leftover.mkdirs();
        Files.write(new File(leftover, "game.apk").toPath(), new byte[100]);
        File half = new File(store.gamesDir(), "half-game"); half.mkdirs();
        store.recoverOnStart();
        check("recovery removes crashed staging", !leftover.exists());
        check("recovery removes half-made game folder", !half.exists());
        check("recovery keeps completed game", store.verify("game-one"));

        // 8. tampering with the committed APK is detected
        RandomAccessFile raf2 = new RandomAccessFile(new File(store.gamesDir(), "game-one/game.apk"), "rw");
        raf2.seek(20); raf2.write(0x55); raf2.close();
        check("tampered committed APK fails verify", !store.verify("game-one"));

        // 9. unsafe ids rejected
        try { store.commit(store.stage(apk), "../escape"); check("path traversal id rejected", false); }
        catch (IOException e) { check("path traversal id rejected", true); }
        check("invalid ID commit cleans staging", store.stagingDir().listFiles() == null || store.stagingDir().listFiles().length == 0);

        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
