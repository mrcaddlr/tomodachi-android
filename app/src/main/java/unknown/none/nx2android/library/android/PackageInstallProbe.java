package unknown.none.nx2android.library.android;

import android.content.pm.PackageManager;
import unknown.none.nx2android.library.LibraryManager;

/** Answers "installed" from Android right now. Nothing is cached. */
public final class PackageInstallProbe implements LibraryManager.InstallProbe {
    private final PackageManager pm;

    public PackageInstallProbe(PackageManager pm) { this.pm = pm; }

    @Override
    public boolean isInstalled(String packageName) {
        try {
            pm.getPackageInfo(packageName, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        } catch (RuntimeException e) {
            return false;
        }
    }
}
