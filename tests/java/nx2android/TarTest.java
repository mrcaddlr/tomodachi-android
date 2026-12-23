package unknown.none.nx2android;
import java.io.*;
import java.nio.file.*;
public class TarTest {
    static int failures = 0;
    static void check(String name, boolean ok) {
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }
    static void extract(Path fixtures, String name, File root) throws IOException {
        try (InputStream in = new BufferedInputStream(new FileInputStream(fixtures.resolve(name + ".tar").toFile()))) {
            Tar.extract(in, root);
        }
    }
    public static void main(String[] args) throws Exception {
        Path fixtures = Paths.get(args[0]);
        Path base = Files.createTempDirectory("tartest-");
        File root1 = base.resolve("root1").toFile(); root1.mkdirs();
        extract(fixtures, "ordinary", root1);
        File tool = new File(root1, "bin/tool");
        check("ordinary nested file", tool.isFile() && new String(Files.readAllBytes(tool.toPath())).equals("hello"));
        check("ordinary executable bit", tool.canExecute());
        File root2 = base.resolve("root2").toFile(); root2.mkdirs();
        extract(fixtures, "dotdot", root2);
        check("dotdot cannot escape root", !base.resolve("escaped.txt").toFile().exists());
        File root3 = base.resolve("root3").toFile(); root3.mkdirs();
        extract(fixtures, "absolute", root3);
        check("absolute archive path is rebased", new File(root3, "abs/inside.txt").isFile());
        Path hostTarget = Paths.get("/tmp/nx2a-outside/owned.txt");
        Files.deleteIfExists(hostTarget);
        File root4 = base.resolve("root4").toFile(); root4.mkdirs();
        extract(fixtures, "symlink_escape", root4);
        check("symlink does not write to host path", !Files.exists(hostTarget));
        check("symlink target is rebased inside root", new File(root4, "tmp/nx2a-outside/owned.txt").isFile());
        File root5 = base.resolve("root5").toFile(); root5.mkdirs();
        Path hostRunFile = Paths.get("/run/app.conf");
        boolean hostRunExisted = Files.exists(hostRunFile);
        extract(fixtures, "rootfs_absolute_link", root5);
        check("rootfs absolute link keeps target file", new File(root5, "run/app.conf").isFile());
        check("host /run remains untouched", Files.exists(hostRunFile) == hostRunExisted);
        check("unrelated rootfs files remain", new File(root5, "usr/share/doc.txt").isFile());
        if (failures > 0) System.exit(1);
        System.out.println("all Tar tests passed");
    }
}
