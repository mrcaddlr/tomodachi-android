#!/usr/bin/env python3
"""Install the original-dump-free update baseline into a synced nx2android checkout.

Called by apply_patches.py after the existing mobile patches. Every edit is guarded
by a unique anchor and marker; a changed upstream layout fails closed.
"""
from pathlib import Path
import shutil
import sys


def edit(path: Path, old: str, new: str, marker: str, label: str):
    if not path.is_file():
        raise RuntimeError(f"{label}: missing {path}")
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"{label}: already")
        return
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one source anchor, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"{label}: ok")


def extend_datapack_build_signature(path: Path):
    text = path.read_text(encoding="utf-8")
    if "code_patches=()" in text:
        print("data pack baseline parameters: already")
        return
    import re
    pattern = r"^(def build\(dst, \*,[^\n]*?)(\):)$"
    updated, count = re.subn(
        pattern,
        lambda m: m.group(1) + ", update_baseline=None, baseline_romfs=None, code_patches=()" + m.group(2),
        text,
        count=1,
        flags=re.M,
    )
    if count != 1:
        raise RuntimeError("data pack baseline parameters: could not identify unique build() signature")
    path.write_text(updated, encoding="utf-8")
    print("data pack baseline parameters: ok")


UPDATE_METHOD = r'''    // Apply a game update using only the data pack's compact raw-section baseline.
    static int UpdateFromPack(KeySet ks, string updateNsp, string packDir, string outDir) {
        string manifestPath = Path.Combine(packDir, "nx2a-data.json");
        if (!File.Exists(manifestPath)) throw new InvalidDataException("selected folder is not an nx2android data pack");
        using var manifest = System.Text.Json.JsonDocument.Parse(File.ReadAllText(manifestPath));
        string tidText = manifest.RootElement.GetProperty("title_id").GetString();
        ulong tid = Convert.ToUInt64(tidText, 16);
        if (!Directory.Exists(Path.Combine(packDir, "baseline")))
            throw new InvalidDataException("this data pack has no update-ready baseline; the original game extraction is not available as a fallback");

        var package = OpenNsp(ks, updateNsp);
        Nca updateProgram = Pick(package, NcaContentType.Program, tid)
            ?? throw new InvalidDataException($"update NSP has no Program NCA for {tid:x16}");
        Nca control = Pick(package, NcaContentType.Control, tid);
        Directory.CreateDirectory(outDir);

        // The update Program's Code section is a complete ExeFS in the current nx_extract contract.
        // Refuse a patch-only Code section rather than silently retaining stale modules.
        if (updateProgram.GetFsHeader(0).IsPatchSection())
            throw new NotSupportedException("update contains a patch-only ExeFS; code-section baseline support is required");
        Copy(updateProgram.OpenFileSystem(NcaSectionType.Code, IntegrityCheckLevel.ErrorOnInvalid),
             Path.Combine(outDir, "ExeFS"), null);

        using IStorage baseRaw = BaselineStorage.Open(packDir, tid, out _);
        NcaFsHeader updateFsHeader = updateProgram.GetFsHeader(1);
        using IStorage mergedRaw = BktrBaselinePatch.OpenRawStorageWithBaseline(updateProgram, 1, baseRaw);
        using IStorage verified = BktrBaselinePatch.CreateIvfcVerificationStorage(
            updateFsHeader, mergedRaw, IntegrityCheckLevel.ErrorOnInvalid);
        using var mergedRomFs = new RomFsFileSystem(verified);
        Copy(mergedRomFs, Path.Combine(outDir, "RomFS"), Path.Combine(packDir, "RomFS"));

        byte[] header = new byte[0xC00];
        updateProgram.BaseStorage.Read(0, header).ThrowIfFailure();
        BaselineCapture.WriteFromStorage(mergedRaw, updateFsHeader, mergedRomFs,
            updateProgram.Header.GetSectionStartOffset(1), 1, updateProgram.Header.TitleId,
            header, Path.Combine(outDir, "update-baseline"));

        if (control != null) {
            byte[] nacp = Nacp(control);
            File.WriteAllBytes(Path.Combine(outDir, "control.nacp"), nacp);
            var (icon, lang) = Icon(control);
            if (icon != null) File.WriteAllBytes(Path.Combine(outDir, "icon.jpg"), icon);
        }
        Console.WriteLine("updated RomFS and next-update baseline created");
        return 0;
    }

'''


def apply(repo: Path, payload: Path):
    repo = Path(repo).resolve()
    payload = Path(payload).resolve()
    source = payload / "baseline"

    # Validate every source anchor before copying or editing anything. A changed
    # upstream file must fail cleanly, never leave a half-installed patch set.
    program = repo / "nxnative/dm/tools/nx_extract/Program.cs"
    datapack = repo / "porter/datapack.py"
    pipeline = repo / "porter/pipeline.py"
    checks = (
        (program, '        KeySet ks = ExternalKeyReader.ReadKeyFile(a[0]);\n', "--update-from-pack", "extractor update command"),
        (program, '        else Copy(new RomFsFileSystem(romfs), Path.Combine(outDir, "RomFS"), cmpDir);\n', "base RomFS update baseline captured", "extractor baseline capture"),
        (program, "    // DLC NSP: one data NCA (content type PublicData / Data) + a meta NCA + the ticket; only the data NCA's RomFS is written", "static int UpdateFromPack(", "extractor update implementation"),
        (datapack, "def build(dst, *,", "code_patches=()", "data pack baseline parameters"),
        (datapack, "    rows = [f'# Written by nx2android\\'s porter for {profile.name} ({profile.id}); KEY=VALUE per line, read by the app at launch',", "code_patch_names = []", "data pack baseline and code patch attachment"),
        (datapack, "    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')\n", "man['update_baseline']", "data pack baseline manifest"),
        (pipeline, "        fresh = lambda v: (ex / v / 'ExeFS/main').exists() and (ex / v / 'RomFS' / g.get('romfs_marker')).exists()", "update-baseline' / 'extents.json'", "base extraction freshness"),
        (pipeline, "        man = datapack.build(dst,", "baseline_kwargs =", "pipeline baseline arguments"),
        (pipeline, "                             progress=lambda what: PROG.set(step=f'linking {what}'))", "**baseline_kwargs", "pipeline baseline build integration"),
    )
    for path, anchor, marker, label in checks:
        if not path.is_file():
            raise RuntimeError(f"{label}: missing {path}")
        current = path.read_text(encoding="utf-8")
        if marker in current:
            continue
        count = current.count(anchor)
        if count != 1:
            raise RuntimeError(f"preflight {label}: expected one source anchor, found {count}; no files were changed")

    for name, dest in (
        ("BaselineCapture.cs", repo / "nxnative/dm/tools/nx_extract/BaselineCapture.cs"),
        ("BaselineStorage.cs", repo / "nxnative/dm/tools/nx_extract/BaselineStorage.cs"),
        ("BktrBaselinePatch.cs", repo / "nxnative/dm/tools/nx_extract/BktrBaselinePatch.cs"),
        ("baseline_pack.py", repo / "porter/baseline_pack.py"),
        ("datapack_baseline.py", repo / "porter/datapack_baseline.py"),
        ("update_pack.py", repo / "porter/update_pack.py"),
    ):
        src = source / name
        if not src.is_file(): raise RuntimeError(f"baseline payload missing: {src}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.read_bytes() == src.read_bytes():
            print(f"baseline file {name}: already")
        else:
            shutil.copy2(src, dest)
            print(f"baseline file {name}: installed")

    program = repo / "nxnative/dm/tools/nx_extract/Program.cs"
    edit(program,
         '        KeySet ks = ExternalKeyReader.ReadKeyFile(a[0]);\n',
         '        KeySet ks = ExternalKeyReader.ReadKeyFile(a[0]);\n'
         '        if (a[1] == "--update-from-pack") {\n'
         '            if (a.Length < 5) { Console.Error.WriteLine("usage: nx_extract <prod.keys> --update-from-pack <update.nsp> <data pack dir> <output dir>"); return 2; }\n'
         '            return UpdateFromPack(ks, a[2], a[3], a[4]);\n'
         '        }\n',
         "--update-from-pack", "extractor update command")

    edit(program,
         '        else Copy(new RomFsFileSystem(romfs), Path.Combine(outDir, "RomFS"), cmpDir);\n',
         '        else Copy(new RomFsFileSystem(romfs), Path.Combine(outDir, "RomFS"), cmpDir);\n'
         '        if (updProg == null && !manifest) {\n'
         '            try { BaselineCapture.Write(baseProg, Path.Combine(outDir, "update-baseline")); Console.WriteLine("base RomFS update baseline captured"); }\n'
         '            catch (NotSupportedException e) { Console.WriteLine($"[RED] update baseline unavailable: {e.Message}"); }\n'
         '        }\n',
         "base RomFS update baseline captured", "extractor baseline capture")

    edit(program,
         '    // DLC NSP: one data NCA (content type PublicData / Data) + a meta NCA + the ticket; only the data NCA\'s RomFS is written',
         UPDATE_METHOD + '    // DLC NSP: one data NCA (content type PublicData / Data) + a meta NCA + the ticket; only the data NCA\'s RomFS is written',
         "static int UpdateFromPack(", "extractor update implementation")

    datapack = repo / "porter/datapack.py"
    extend_datapack_build_signature(datapack)
    edit(datapack,
         "    rows = [f'# Written by nx2android\\'s porter for {profile.name} ({profile.id}); KEY=VALUE per line, read by the app at launch',",
         "    if code_patches:\n"
         "        patch_dir = Path(tmp) / 'code-patches'\n"
         "        patch_dir.mkdir(parents=True, exist_ok=True)\n"
         "        code_patch_names = []\n"
         "        for i, source in enumerate(code_patches):\n"
         "            name = f'{i:02d}.py'\n"
         "            shutil.copy2(source, patch_dir / name)\n"
         "            code_patch_names.append(f'code-patches/{name}')\n"
         "            n += 1; b += Path(source).stat().st_size\n"
         "    else: code_patch_names = []\n"
         "    baseline_manifest = None\n"
         "    if update_baseline:\n"
         "        if not baseline_romfs:\n"
         "            raise ValueError('baseline_romfs is required with update_baseline')\n"
         "        from porter.datapack_baseline import attach_baseline\n"
         "        baseline_manifest = attach_baseline(Path(tmp), Path(update_baseline), Path(baseline_romfs), Path(tmp) / ROMFS)\n"
         "        n += 3 + baseline_manifest['copiedFiles']\n"
         "        b += baseline_manifest['bytes']\n"
         "    rows = [f'# Written by nx2android\\'s porter for {profile.name} ({profile.id}); KEY=VALUE per line, read by the app at launch',",
         "code_patch_names = []", "data pack baseline and code patch attachment")
    edit(datapack,
         "    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')\n",
         "    if baseline_manifest is not None: man['update_baseline'] = baseline_manifest\n"
         "    if code_patch_names: man['code_patches'] = code_patch_names\n"
         "    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')\n",
         "man['update_baseline']", "data pack baseline manifest")

    pipeline = repo / "porter/pipeline.py"
    edit(pipeline,
         "        fresh = lambda v: (ex / v / 'ExeFS/main').exists() and (ex / v / 'RomFS' / g.get('romfs_marker')).exists()",
         "        fresh = lambda v: (ex / v / 'ExeFS/main').exists() and (ex / v / 'RomFS' / g.get('romfs_marker')).exists() and (picks[v][1] is not None or (ex / v / 'update-baseline' / 'extents.json').is_file())",
         "update-baseline' / 'extents.json'", "base extraction freshness")
    edit(pipeline,
         "        man = datapack.build(dst,",
         "        code_patches = [Path(p) for p in self.env.get('DM_PATCHES_EXTRA', '').split(os.pathsep) if p and Path(p).is_file()]\n"
         "        baseline_dir = self.base / 'update-baseline'\n"
         "        baseline_kwargs = ({'update_baseline': baseline_dir, 'baseline_romfs': self.base / 'RomFS'}\n"
         "                           if (baseline_dir / 'extents.json').is_file() else {})\n"
         "        if not baseline_kwargs:\n"
         "            say('[RED] this data pack has no compatible base RomFS baseline; future original-dump-free updates are unavailable for this game/layout')\n"
         "        man = datapack.build(dst,",
         "baseline_kwargs =", "pipeline baseline arguments")
    edit(pipeline,
         "                             progress=lambda what: PROG.set(step=f'linking {what}'))",
         "                             progress=lambda what: PROG.set(step=f'linking {what}'), **baseline_kwargs, code_patches=code_patches)",
         "**baseline_kwargs", "pipeline baseline build integration")

    print("original-dump-free baseline source integration installed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_baseline.py <nx2android checkout>")
    apply(Path(sys.argv[1]), Path(__file__).resolve().parent)
