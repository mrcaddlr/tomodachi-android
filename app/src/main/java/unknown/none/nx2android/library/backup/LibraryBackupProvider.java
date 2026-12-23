package unknown.none.nx2android.library.backup;

import java.io.IOException;
import java.util.List;

/** Provider-neutral backup interface. No provider is implemented yet; the feature is off. */
public interface LibraryBackupProvider {
    final class Entry {
        public final String gameId;
        public final long size;
        public final String sha256;
        public Entry(String gameId, long size, String sha256) {
            this.gameId = gameId; this.size = size; this.sha256 = sha256;
        }
    }

    List<Entry> listBackups() throws IOException;
    void backupGame(String gameId) throws IOException;
    void restoreGame(String gameId) throws IOException;
    boolean deleteBackup(String gameId) throws IOException;
}
