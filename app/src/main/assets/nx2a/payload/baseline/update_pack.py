#!/usr/bin/env python3
"""Apply one Switch update NSP to an existing nx2android data pack, without the base dump.

This updates RomFS, rewrites the update's ExeFS modules with the same profile and
saved code-patch scripts, and re-baselines the merged raw Data section for the
next update. The existing pack is only swapped out after validation succeeds.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path


def hardlink_or_copy(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Never let copy2 follow a pre-existing symlink in the destination tree.
    if dst.is_symlink():
        dst.unlink()
    elif dst.is_dir():
        shutil.rmtree(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def copy_tree_linked(src: Path, dst: Path, merge: bool = False):
    """Hardlink a tree, optionally merging source files over an existing tree.

    Merge mode preserves destination-only files while letting official update files
    replace collisions. File/directory type conflicts are resolved in favour of the
    source tree, and destination symlinks are removed before writes.
    """
    dst.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src):
        rel = Path(root).relative_to(src)
        target_dir = dst / rel
        if target_dir.is_symlink() or (target_dir.exists() and not target_dir.is_dir()):
            remove(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in files:
            source_file = Path(root) / name
            target_file = target_dir / name
            if merge and (target_file.is_symlink() or target_file.is_dir()):
                remove(target_file)
            hardlink_or_copy(source_file, target_file)


def remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _has_pack_manifest(path: Path) -> bool:
    """Recognize a complete update-ready pack, not merely a surviving manifest file.

    Recovery may delete an old backup only when the primary pack has its manifest,
    RomFS, rewritten main executable, and complete raw-section baseline. Reject
    symlinks for required entries so redirected paths cannot validate a transaction.
    """
    try:
        path = Path(path)
        manifest_path = path / "nx2a-data.json"
        main_module = path / "mods" / "main"
        baseline = path / "baseline"
        baseline_map = baseline / "extents.json"
        metadata = baseline / "metadata.bin"
        header = baseline / "nca_header.bin"
        if not (
            path.is_dir() and not path.is_symlink()
            and manifest_path.is_file() and not manifest_path.is_symlink()
            and (path / "RomFS").is_dir() and not (path / "RomFS").is_symlink()
            and main_module.is_file() and not main_module.is_symlink()
            and baseline.is_dir() and not baseline.is_symlink()
            and baseline_map.is_file() and not baseline_map.is_symlink()
            and metadata.is_file() and not metadata.is_symlink()
            and header.is_file() and not header.is_symlink()
            and header.stat().st_size == 0xC00
        ):
            return False
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        mapping = json.loads(baseline_map.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(mapping, dict):
            return False
        title_id = str(manifest.get("title_id") or "").strip().upper()
        nca = mapping.get("nca")
        return (
            len(title_id) == 16
            and all(char in "0123456789ABCDEF" for char in title_id)
            and mapping.get("format") == 2
            and isinstance(mapping.get("rawSize"), int)
            and not isinstance(mapping.get("rawSize"), bool)
            and mapping["rawSize"] > 0
            and isinstance(nca, dict)
            and str(nca.get("titleId") or "").strip().upper() == title_id
        )
    except (OSError, ValueError, TypeError):
        return False


def _has_basic_pack_manifest(path: Path) -> bool:
    """Recognize an existing port without claiming it has update-recovery data."""
    try:
        path = Path(path)
        manifest_path = path / "nx2a-data.json"
        if not (
            path.is_dir() and not path.is_symlink()
            and manifest_path.is_file() and not manifest_path.is_symlink()
            and (path / "RomFS").is_dir() and not (path / "RomFS").is_symlink()
            and (path / "mods" / "main").is_file()
            and not (path / "mods" / "main").is_symlink()
        ):
            return False
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            return False
        title_id = str(manifest.get("title_id") or "").strip().upper()
        return len(title_id) == 16 and all(char in "0123456789ABCDEF" for char in title_id)
    except (OSError, ValueError, TypeError):
        return False


def recover_interrupted_update(pack: Path) -> str:
    """Recover or clean transaction leftovers without discarding the last good pack.

    A process/device crash can occur between the two directory renames. If the
    primary pack is absent or has lost its manifest, restore the previous copy.
    Never delete a backup until the primary pack is independently recognizable.
    """
    pack = Path(pack)
    stage = pack.with_name(pack.name + ".update.partial")
    backup = pack.with_name(pack.name + ".update.previous")
    primary_ok = _has_pack_manifest(pack)
    backup_ok = _has_pack_manifest(backup)

    if not primary_ok and backup_ok:
        failed = pack.with_name(pack.name + ".update.incomplete")
        suffix = 1
        while failed.exists():
            failed = pack.with_name(pack.name + f".update.incomplete.{suffix}")
            suffix += 1
        if pack.exists():
            os.replace(pack, failed)
        os.replace(backup, pack)
        remove(stage)
        return "restored previous data pack after an interrupted update"

    if primary_ok:
        had_leftovers = backup.exists() or stage.exists()
        if backup.exists():
            remove(backup)
        if stage.exists():
            remove(stage)
        return "cleaned interrupted update leftovers" if had_leftovers else "data pack is ready"

    # A legacy port can be a valid playable pack but lack the compact baseline
    # needed for update-only reconstruction. Keep it intact so main() can report
    # that limitation instead of mislabeling it as interrupted/corrupt data.
    if _has_basic_pack_manifest(pack) and not backup.exists() and not stage.exists():
        return "existing data pack has no complete update baseline"

    # Neither directory is a recognizable pack. Keep all data for manual recovery.
    if backup.exists() or stage.exists() or pack.exists():
        raise RuntimeError("data-pack update recovery found no valid manifest; existing files were preserved")
    return "data pack does not exist yet"


def safe_pack_path(root: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts):
        raise ValueError(f"unsafe code-patch path in data pack: {relative}")
    result = (root / rel).resolve()
    if root.resolve() not in result.parents:
        raise ValueError(f"code-patch path escapes data pack: {relative}")
    if not result.is_file():
        raise ValueError(f"saved code patch is missing: {relative}")
    return result


def count_pack(root: Path):
    excluded = {"env.txt", "settings.txt", "nx2a-data.json"}
    files = [p for p in root.rglob("*") if p.is_file() and p.relative_to(root).as_posix() not in excluded]
    return len(files), sum(p.stat().st_size for p in files)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Update an nx2android data pack from an update NSP, without the original game dump.")
    parser.add_argument("--data-pack", required=True, type=Path)
    parser.add_argument("--update", required=True, type=Path)
    parser.add_argument("--keys", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=max(1, min(8, os.cpu_count() or 4)))
    parser.add_argument("--progress", choices=("json", "lines", "off"), default="json")
    args = parser.parse_args(argv)

    pack = args.data_pack.expanduser().resolve()
    update = args.update.expanduser().resolve()
    keys = args.keys.expanduser().resolve()
    recover_interrupted_update(pack)
    if not pack.is_dir() or not _has_basic_pack_manifest(pack):
        raise ValueError(f"not an nx2android data pack: {pack}")
    if not _has_pack_manifest(pack):
        raise ValueError(
            "this data pack has no compatible update baseline. A fresh full port may create one; "
            "if its build log reports that baseline capture is unavailable for this game/layout, "
            "update-only reconstruction is not supported yet. The original game dump is never used as a fallback."
        )
    if not update.is_file() or update.suffix.lower() != ".nsp":
        raise ValueError(f"choose an update NSP file: {update}")
    if not keys.is_file():
        raise ValueError(f"prod.keys not found: {keys}")
    if args.jobs < 1 or args.jobs > 8:
        raise ValueError("parallel jobs must be between 1 and 8")

    repo = Path(os.environ.get("NX2A_REPO", Path.home() / "nx2android")).expanduser().resolve()
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))

    from porter import config, datapack, toolchain
    from porter.paths import NXNATIVE, PY
    from porter.upstream import BuildError, PROG, game, nacp, nsp

    if hasattr(PROG, "mode"):
        PROG.mode = args.progress
    manifest = json.loads((pack / "nx2a-data.json").read_text(encoding="utf-8"))
    title_id = str(manifest.get("title_id", "")).strip().upper()
    if len(title_id) != 16 or any(c not in "0123456789ABCDEF" for c in title_id):
        raise ValueError("data-pack manifest has an invalid title ID")
    if not (pack / "baseline" / "extents.json").is_file():
        raise ValueError("this data pack has no compatible update baseline. The original game dump is not used as a fallback.")

    code_patches = [safe_pack_path(pack, rel) for rel in manifest.get("code_patches", [])]
    cfg = config.load()
    dotnet = toolchain.find_dotnet(cfg)
    if not dotnet:
        raise BuildError(".NET SDK 10 is required to build nx_extract")
    os.environ["PATH"] = os.pathsep.join([str(Path(dotnet).parent), os.environ.get("PATH", "")])
    os.environ["DOTNET_ROOT"] = str(toolchain.dotnet_root(dotnet))

    parent = pack.parent
    work = Path(tempfile.mkdtemp(prefix=f".{pack.name}.update-work-", dir=parent))
    stage = pack.with_name(pack.name + ".update.partial")
    backup = pack.with_name(pack.name + ".update.previous")
    logs = work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, J=str(args.jobs), PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
               DOTNET_CLI_TELEMETRY_OPTOUT="1", DM_GAME=title_id.lower(), DM_ROOT=str(work), WORK=str(work / "tmp"))
    if code_patches:
        env["DM_PATCHES_EXTRA"] = os.pathsep.join(map(str, code_patches))

    swapped = False
    try:
        PROG.plan(4)
        PROG.stage("build nx_extract")
        extractor = nsp.build_nx_extract(NXNATIVE, work, logs, env)
        PROG.end("extractor ready")

        extracted = work / "updated"
        PROG.stage("apply update", step="reconstructing baseline and applying BKTR")
        nsp.run([extractor, keys, "--update-from-pack", update, pack, extracted], logs / "update_extract.log", env=env)
        for required in (extracted / "ExeFS" / "main", extracted / "RomFS", extracted / "update-baseline" / "extents.json"):
            if not required.exists():
                raise BuildError(f"update extractor did not produce required output: {required}")
        PROG.end("updated RomFS and next-update baseline verified")

        PROG.stage("rewrite updated modules")
        g = game.load(title_id)
        nsp.require_64bit(extracted / "ExeFS", f"{manifest.get('name', title_id)}")
        patched = work / "mods"
        rewrite_env = dict(env, DM_TARGET="android")
        nsp.rewrite(PY, NXNATIVE, extracted / "ExeFS", patched, rewrite_env, logs, g)
        if not (patched / "main").is_file():
            raise BuildError("rewriter did not produce mods/main")
        PROG.end("updated ExeFS modules rewritten")

        PROG.stage("publish updated data pack")
        remove(stage)
        remove(backup)
        copy_tree_linked(pack, stage)
        # Merge the updated game files over the existing RomFS instead of
        # replacing the whole directory. This keeps user-added files that do
        # not collide with files changed by the official update.
        copy_tree_linked(extracted / "RomFS", stage / "RomFS", merge=True)
        remove(stage / "mods")
        copy_tree_linked(patched, stage / "mods")
        baseline = stage / "baseline"
        remove(baseline)
        from porter.datapack_baseline import attach_baseline
        baseline_info = attach_baseline(stage, extracted / "update-baseline", extracted / "RomFS", stage / "RomFS")

        # Update the display metadata from the update's NACP, but preserve the
        # package, runtime settings, DLC, user RomFS mods, shader bundle and APK.
        control = extracted / "control.nacp"
        if control.is_file():
            display = nacp.version(control)
            name = nacp.name(control)
            if display: manifest["display"] = display
            if name: manifest["name"] = name
        manifest["update_baseline"] = baseline_info
        manifest["files"], manifest["bytes"] = count_pack(stage)
        parts = {part: key for part in datapack.SEEDABLE if (key := datapack.part_key(stage, part))}
        if parts: manifest["parts"] = parts
        else: manifest.pop("parts", None)
        manifest["made"] = time.strftime("%Y-%m-%d %H:%M:%S")
        # stage was hard-linked from the old pack. Break the manifest link before
        # writing so a failed update cannot mutate the original pack's metadata.
        (stage / "nx2a-data.json").unlink(missing_ok=True)
        (stage / "nx2a-data.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        # Atomic directory swap. If the second rename fails, restore the old pack.
        os.replace(pack, backup)
        try:
            os.replace(stage, pack)
            swapped = True
        except Exception:
            os.replace(backup, pack)
            raise
        remove(backup)
        PROG.end(f"{manifest['files']:,} files, {manifest['bytes'] / 2**30:.2f} GB")
        print(json.dumps({"ok": True, "data_pack": str(pack), "title_id": title_id,
                          "display": manifest.get("display", ""), "baseline": baseline_info}, ensure_ascii=False), flush=True)
        return 0
    except Exception:
        # The temporary workspace is removed in finally, so preserve a useful tail
        # in the Android job log before cleanup. Never print the contents of prod.keys.
        for log_path in sorted(logs.glob("*.log")):
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]
                if tail:
                    print(f"[update diagnostics] {log_path.name}", flush=True)
                    for line in tail:
                        print(line.replace(str(keys), "<prod.keys>"), flush=True)
            except OSError:
                pass
        if not swapped and stage.exists(): remove(stage)
        raise
    finally:
        remove(work)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), flush=True)
        raise SystemExit(1)
