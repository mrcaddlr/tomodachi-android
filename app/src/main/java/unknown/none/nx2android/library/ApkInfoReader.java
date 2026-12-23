package unknown.none.nx2android.library;

import java.io.File;

public interface ApkInfoReader {
    /** Returns metadata, or null when the file is not a readable APK. */
    ApkInfo read(File apk);
}
