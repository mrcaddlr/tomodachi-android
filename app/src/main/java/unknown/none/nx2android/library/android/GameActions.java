package unknown.none.nx2android.library.android;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import androidx.core.content.FileProvider;
import java.io.File;

/**
 * Install and launch through Android. Install hands the saved APK to the system package installer;
 * the user confirms there. Not compile-verified in this environment (no Android SDK).
 */
public final class GameActions {
    private GameActions() {}

    /** Returns false if no installer could be started. */
    public static boolean install(Context ctx, File savedApk) {
        try {
            if (Build.VERSION.SDK_INT >= 26 && !ctx.getPackageManager().canRequestPackageInstalls()) {
                Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + ctx.getPackageName()));
                settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(settings);
                return false;
            }
            Uri uri = FileProvider.getUriForFile(ctx, ctx.getPackageName() + ".files", savedApk);
            Intent i = new Intent(Intent.ACTION_INSTALL_PACKAGE)
                    .setData(uri)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(i);
            return true;
        } catch (RuntimeException e) {
            return false;
        }
    }

    /** Returns false when the game has no launch activity or cannot be opened. */
    public static boolean launch(Context ctx, String packageName) {
        PackageManager pm = ctx.getPackageManager();
        Intent i = pm.getLaunchIntentForPackage(packageName);
        if (i == null) return false;
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            ctx.startActivity(i);
            return true;
        } catch (RuntimeException e) {
            return false;
        }
    }
}
