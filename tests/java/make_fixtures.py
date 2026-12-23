"""Writes tar archives used by TarTest.java."""
import io, sys, tarfile
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
def add_file(tf, name, data=b"x", mode=0o644):
    info = tarfile.TarInfo(name); info.size = len(data); info.mode = mode
    tf.addfile(info, io.BytesIO(data))
def write(name, build):
    with tarfile.open(out / f"{name}.tar", "w", format=tarfile.USTAR_FORMAT) as tf:
        build(tf)
write("ordinary", lambda tf: (add_file(tf, "bin/tool", b"hello", 0o755), add_file(tf, "etc/conf", b"cfg")))
write("dotdot", lambda tf: add_file(tf, "../escaped.txt", b"pwned"))
write("absolute", lambda tf: add_file(tf, "/abs/inside.txt", b"ok"))
def symlink_escape(tf):
    link = tarfile.TarInfo("link"); link.type = tarfile.SYMTYPE; link.linkname = "/tmp/nx2a-outside"
    tf.addfile(link)
    add_file(tf, "link/owned.txt", b"through-the-link")
write("symlink_escape", symlink_escape)
def rootfs_absolute_link(tf):
    d = tarfile.TarInfo("var"); d.type = tarfile.DIRTYPE; d.mode = 0o755; tf.addfile(d)
    link = tarfile.TarInfo("var/run"); link.type = tarfile.SYMTYPE; link.linkname = "/run"
    tf.addfile(link)
    add_file(tf, "var/run/app.conf", b"conf")
    add_file(tf, "usr/share/doc.txt", b"doc")
write("rootfs_absolute_link", rootfs_absolute_link)
print("fixtures written to", out)
