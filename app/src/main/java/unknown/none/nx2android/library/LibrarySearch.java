package unknown.none.nx2android.library;

import java.text.Normalizer;
import java.util.Locale;

/** Small, platform-independent matcher used by the Library search field. */
public final class LibrarySearch {
    private LibrarySearch() { }

    /** Every query word must occur in either the game title or its package name. */
    public static boolean matches(String title, String packageName, String query) {
        String q = normalize(query);
        if (q.isEmpty()) return true;
        String haystack = normalize((title == null ? "" : title) + " "
                + (packageName == null ? "" : packageName));
        for (String word : q.split("\\s+")) {
            if (!word.isEmpty() && !haystack.contains(word)) return false;
        }
        return true;
    }

    private static String normalize(String value) {
        if (value == null) return "";
        String decomposed = Normalizer.normalize(value, Normalizer.Form.NFD)
                .replaceAll("\\p{M}+", "");
        return decomposed.toLowerCase(Locale.ROOT)
                .replaceAll("[^a-z0-9]+", " ")
                .trim()
                .replaceAll("\\s+", " ");
    }
}
