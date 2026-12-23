package android.system;
public final class Os {
    public static void chmod(String path, int mode) throws ErrnoException {
        java.io.File f = new java.io.File(path);
        f.setExecutable((mode & 0100) != 0, false);
        f.setReadable(true, false);
        f.setWritable((mode & 0200) != 0, false);
    }
    public static class ErrnoException extends Exception {}
}
