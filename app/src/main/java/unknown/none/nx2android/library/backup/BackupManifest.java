package unknown.none.nx2android.library.backup;

import java.util.ArrayList;
import java.util.List;

/**
 * Plain-text manifest written alongside backups. Lines: "gameId<TAB>size<TAB>sha256".
 * Restores are checked against it so incomplete downloads are rejected.
 */
public final class BackupManifest {
    public static String encode(List<LibraryBackupProvider.Entry> entries) {
        StringBuilder sb = new StringBuilder("nx2android-backup v1\n");
        for (LibraryBackupProvider.Entry e : entries) {
            sb.append(e.gameId).append('\t').append(e.size).append('\t').append(e.sha256).append('\n');
        }
        return sb.toString();
    }

    public static List<LibraryBackupProvider.Entry> decode(String text) {
        List<LibraryBackupProvider.Entry> out = new ArrayList<>();
        String[] lines = text.split("\n");
        if (lines.length == 0 || !lines[0].equals("nx2android-backup v1")) throw new IllegalArgumentException("Unknown manifest");
        for (int i = 1; i < lines.length; i++) {
            if (lines[i].isEmpty()) continue;
            String[] f = lines[i].split("\t");
            if (f.length != 3) throw new IllegalArgumentException("Bad manifest line " + i);
            out.add(new LibraryBackupProvider.Entry(f[0], Long.parseLong(f[1]), f[2]));
        }
        return out;
    }

    /** Restore check: a downloaded file must match the size and checksum the manifest recorded. */
    public static boolean matches(LibraryBackupProvider.Entry expected, long size, String sha256) {
        return expected.size == size && expected.sha256.equals(sha256);
    }
}
