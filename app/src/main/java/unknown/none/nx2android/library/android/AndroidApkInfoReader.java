package unknown.none.nx2android.library.android;

import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import java.io.File;
import unknown.none.nx2android.library.ApkInfo;
import unknown.none.nx2android.library.ApkInfoReader;

/** Reads APK metadata with PackageManager. Not compile-verified in this environment (no Android SDK). */
public final class AndroidApkInfoReader implements ApkInfoReader {
    private final PackageManager pm;

    public AndroidApkInfoReader(PackageManager pm) { this.pm = pm; }

    @Override
    public ApkInfo read(File apk) {
        try {
            PackageInfo pi = pm.getPackageArchiveInfo(apk.getAbsolutePath(), 0);
            if (pi == null || pi.applicationInfo == null) return null;
            ApplicationInfo ai = pi.applicationInfo;
            ai.sourceDir = apk.getAbsolutePath();
            ai.publicSourceDir = apk.getAbsolutePath();
            CharSequence label = pm.getApplicationLabel(ai);
            return new ApkInfo(label == null ? null : label.toString(), pi.packageName,
                    pi.versionName, String.valueOf(pi.versionCode));
        } catch (RuntimeException e) {
            return null;
        }
    }
}
