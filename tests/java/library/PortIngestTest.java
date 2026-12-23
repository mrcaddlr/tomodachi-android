package unknown.none.nx2android.library;

import java.io.*;
import java.nio.file.*;
import java.util.zip.*;

public class PortIngestTest {
    static int failures = 0;
    static void check(String name, boolean ok) {
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }
    static File apk(File dir, String name, String content) throws IOException {
        dir.mkdirs();
        File f = new File(dir, name);
        try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(f))) {
            z.putNextEntry(new ZipEntry("AndroidManifest.xml")); z.write(content.getBytes()); z.closeEntry();
        }
        return f;
    }
    public static void main(String[] args) throws Exception {
        File base = Files.createTempDirectory("ingest-").toFile();
        File out = new File(base, "Ports");
        apk(new File(out, "Zelda_build"), "zelda.apk", "zelda-bytes");
        File zeldaData = new File(out, "Zelda_build/zelda-data");
        zeldaData.mkdirs();
        Files.write(new File(zeldaData, "nx2a-data.json").toPath(),
                "{\"name\":\"Zelda\",\"package\":\"com.nintendo.zelda\",\"version\":\"v65536\",\"display\":\"1.0.0\",\"title_id\":\"0100123456789000\"}".getBytes());
        Files.write(new File(zeldaData, "content.bin").toPath(), new byte[8192]);
        apk(new File(out, "nested/deeper"), "mario.apk", "mario-bytes");
        apk(out, "junkfile.apk", "no-package"); // reader will say unreadable
        File notApk = new File(out, "readme.txt"); Files.write(notApk.toPath(), "x".getBytes());
        long zeldaLen = new File(out, "Zelda_build/zelda.apk").length();

        LibraryStore store = new LibraryStore(new File(base, "library"));
        LibraryManager lm = new LibraryManager(store,
                new ArtworkManager(store, null), pkg -> false);
        ApkInfoReader reader = file -> {
            if (file.getName().equals("junkfile.apk")) return null;
            if (file.getName().equals("zelda.apk")) return new ApkInfo("Zelda", "com.nintendo.zelda", "1.0", "1");
            if (file.getName().equals("mario.apk")) return new ApkInfo(null, "com.nintendo.mario", "2.0", "5");
            return null;
        };
        PortIngest ingest = new PortIngest(lm, reader);

        PortIngest.Report r1 = ingest.scan(out);
        check("both readable APKs added", r1.added == 2);
        check("unreadable APK skipped, not added", r1.skipped == 1);
        check("non-APK files ignored", r1.alreadyPresent == 0);
        check("port output untouched", new File(out, "Zelda_build/zelda.apk").length() == zeldaLen);
        check("library has two games", lm.list().size() == 2);
        LibraryManager.GameView zelda = lm.list().stream().filter(g -> g.title.equals("Zelda")).findFirst().orElse(null);
        long expectedDataBytes = new File(zeldaData, "nx2a-data.json").length()
                + new File(zeldaData, "content.bin").length();
        check("Library total includes associated data pack", zelda != null
                && zelda.dataSizeBytes == expectedDataBytes
                && zelda.sizeBytes == zelda.apkSizeBytes + expectedDataBytes);
        check("Library records Switch title ID and game version", zelda != null
                && zelda.titleId.equals("0100123456789000") && zelda.gameVersion.equals("v65536"));
        check("missing title falls back to file name", lm.list().stream().anyMatch(g -> g.title.equals("mario")));
        File sourceFolder = new File(base, "original-game-source");
        sourceFolder.mkdirs();
        ingest.ingest(new File(out, "Zelda_build/zelda.apk"), "Zelda", "com.nintendo.zelda", sourceFolder);
        check("Library does not retain an original dump folder dependency",
                lm.list().stream().anyMatch(g -> g.title.equals("Zelda") && g.sourcePath.isEmpty()));

        PortIngest.Report r2 = ingest.scan(out);
        check("second scan adds nothing", r2.added == 0);
        check("second scan sees existing games by checksum", r2.alreadyPresent == 2);
        check("no duplicates after second scan", lm.list().size() == 2);

        // Unreadable store-level failure does not stop the scan
        File broken = new File(out, "broken.apk"); Files.write(broken.toPath(), "x".getBytes());
        PortIngest.Report r3 = ingest.scan(out);
        check("bad APK on disk does not crash scan", r3.skipped >= 1);

        check("scan of missing folder is harmless", ingest.scan(new File(base, "nope")).added == 0);
        // Use a fresh APK so the unchanged-source fast path does not bypass the reader.
        File readerFailureApk = apk(out, "reader-failure.apk", "reader-failure");
        PortIngest throwing = new PortIngest(lm, file -> { throw new IllegalStateException("reader failed"); });
        check("reader failure never escapes ingestion", throwing.ingest(readerFailureApk).skipped == 1);
        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
