package unknown.none.nx2android.library;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;

/**
 * Cover art behind a provider interface. Art is always optional: a missing provider, a failed
 * lookup, or a failed write leaves the game with its fallback and never affects saving or porting.
 */
public final class ArtworkManager {
    /** Source of cover art. Implementations must verify the match before returning bytes. */
    public interface ArtworkProvider {
        /** Return encoded image bytes for a confident match, or null when nothing reliable is found. */
        byte[] find(String title, String packageName) throws IOException;
    }

    public enum Source { CACHED, PROVIDER, FALLBACK }

    private final LibraryStore store;
    private final ArtworkProvider provider;

    public ArtworkManager(LibraryStore store, ArtworkProvider provider) {
        this.store = store;
        this.provider = provider;
    }

    /** Never throws. Returns where the artwork came from. */
    public Source ensure(String gameId, String title, String packageName) {
        try {
            if (store.artworkFile(gameId).isFile()) return Source.CACHED;
            if (provider == null) return Source.FALLBACK;
            byte[] bytes = provider.find(title, packageName);
            if (bytes == null || bytes.length == 0) return Source.FALLBACK;
            File tmp = new File(store.gameDir(gameId), "artwork.tmp");
            try (FileOutputStream out = new FileOutputStream(tmp)) { out.write(bytes); }
            if (!tmp.renameTo(store.artworkFile(gameId))) { tmp.delete(); return Source.FALLBACK; }
            return Source.PROVIDER;
        } catch (Exception e) {
            return Source.FALLBACK;
        }
    }

    /** The UI shows the extracted icon when this is true, otherwise the neutral placeholder. */
    public boolean hasCover(String gameId) {
        return store.artworkFile(gameId).isFile();
    }
}
