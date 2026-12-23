package unknown.none.nx2android.library;

/** Metadata read from an APK. Implemented by the Android layer; plain data so tests can use fakes. */
public final class ApkInfo {
    public final String title;
    public final String packageName;
    public final String versionName;
    public final String versionCode;
    public final String gameVersion;
    public final String titleId;

    public ApkInfo(String title, String packageName, String versionName, String versionCode) {
        this(title, packageName, versionName, versionCode, "", "");
    }

    public ApkInfo(String title, String packageName, String versionName, String versionCode,
                   String gameVersion, String titleId) {
        this.title = title; this.packageName = packageName;
        this.versionName = versionName; this.versionCode = versionCode;
        this.gameVersion = gameVersion == null ? "" : gameVersion;
        this.titleId = titleId == null ? "" : titleId;
    }
}
