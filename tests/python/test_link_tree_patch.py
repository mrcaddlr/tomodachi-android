"""Optional regression checks for the parallel RomFS linker patch."""
import os
import unittest
if not (os.environ.get("NX2A_DATAPACK_PINNED") and os.environ.get("NX2A_DATAPACK_PATCHED")):
    raise unittest.SkipTest("set NX2A_DATAPACK_PINNED and NX2A_DATAPACK_PATCHED to run")
import ast, shutil, tempfile, time
from pathlib import Path

def load_fns(path, names):
    tree = ast.parse(Path(path).read_text())
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = {"os": os, "shutil": shutil, "Path": Path}
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), ns)
    return ns

orig = load_fns(os.environ["NX2A_DATAPACK_PINNED"], ["link_or_copy", "link_tree"])["link_tree"]
new_ns = load_fns(os.environ["NX2A_DATAPACK_PATCHED"], ["link_or_copy", "link_tree"])
new = new_ns["link_tree"]
base = Path(tempfile.mkdtemp())
src = base / "src"
for i in range(3000):
    d = src / f"d{i % 37}" / f"s{i % 11}"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"f{i}.bin").write_bytes(os.urandom(64 + i % 500))
def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
old, fast = base / "old", base / "fast"
n1,b1 = orig(src, old)
ticks=[]
n2,b2 = new(src, fast, lambda: ticks.append(1))
assert (n1,b1)==(n2,b2) and snapshot(old)==snapshot(fast)
assert len(ticks)==n2
real_link=os.link
def no_link(*a,**k): raise OSError("EXDEV simulated")
os.link=no_link
try:
    fallback=base/"fallback"
    nf,bf=new(src,fallback)
finally:
    os.link=real_link
assert (nf,bf)==(n1,b1) and snapshot(old)==snapshot(fallback)
slow_copy=shutil.copy2
def slow(s,d,*a,**k):
    time.sleep(.002)
    return slow_copy(s,d,*a,**k)
shutil.copy2=slow
os.link=no_link
try:
    t0=time.time();orig(src,base/"seq");sequential=time.time()-t0
    t0=time.time();new(src,base/"par");parallel=time.time()-t0
finally:
    shutil.copy2=slow_copy
    os.link=real_link
assert parallel < sequential
print(f"parallel linker regression passed: {sequential:.2f}s -> {parallel:.2f}s")
