"""Compact packaging helpers for nx2android's raw-RomFS update baseline.

The extractor writes baseline/metadata.bin and baseline/extents.json. This module
rewrites each file extent to reference the already-packed merged RomFS when the
base file is byte-identical, and stores only changed/removed base files separately.
"""
from __future__ import annotations

import filecmp
import json
import os
import shutil
from pathlib import Path, PurePosixPath

FORMAT_VERSION = 2


class BaselinePackError(ValueError):
    pass


def _relative(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise BaselinePackError("baseline extent has an empty or invalid path")
    normalized = value.replace("\\", "/").lstrip("/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise BaselinePackError(f"unsafe baseline path: {value!r}")
    return path.as_posix()


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.is_file() and b.is_file() and a.stat().st_size == b.stat().st_size and filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def pack_baseline(
    extracted_baseline: Path,
    baseline_romfs: Path,
    merged_romfs: Path,
    pack_root: Path,
) -> dict:
    """Build pack_root/baseline with metadata and only non-reusable base files.

    `extents.json` must contain `raw_size`, `metadata` (rawOffset/length/offset),
    and `files` (rawOffset/length/path). It is rewritten with a safe `source`
    path for each file extent. The caller includes returned byte/file totals in
    the data-pack manifest.
    """
    extracted_baseline = Path(extracted_baseline)
    baseline_romfs = Path(baseline_romfs)
    merged_romfs = Path(merged_romfs)
    pack_root = Path(pack_root)
    source_map = extracted_baseline / "extents.json"
    metadata_source = extracted_baseline / "metadata.bin"
    header_source = extracted_baseline / "nca_header.bin"
    if not source_map.is_file() or not metadata_source.is_file() or not header_source.is_file():
        raise BaselinePackError("extractor did not produce a complete raw-section baseline and NCA header")

    try:
        mapping = json.loads(source_map.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselinePackError(f"cannot read baseline extent map: {exc}") from exc
    if mapping.get("format") != FORMAT_VERSION:
        raise BaselinePackError(f"unsupported baseline format: {mapping.get('format')!r}")
    raw_size = mapping.get("rawSize")
    if not isinstance(raw_size, int) or isinstance(raw_size, bool) or raw_size <= 0:
        raise BaselinePackError("baseline map has an invalid rawSize")
    if not isinstance(mapping.get("metadata"), list) or not isinstance(mapping.get("files"), list):
        raise BaselinePackError("baseline map is missing metadata or file extents")
    nca = mapping.get("nca")
    if not isinstance(nca, dict):
        raise BaselinePackError("baseline map is missing synthetic-NCA reconstruction metadata")
    section_offset, section_index = nca.get("sectionOffset"), nca.get("sectionIndex")
    if not isinstance(section_offset, int) or isinstance(section_offset, bool) or section_offset < 0xC00:
        raise BaselinePackError("baseline map has an invalid NCA section offset")
    if not isinstance(section_index, int) or isinstance(section_index, bool) or not 0 <= section_index < 4:
        raise BaselinePackError("baseline map has an invalid NCA section index")
    title_id = nca.get("titleId")
    if not isinstance(title_id, str) or len(title_id) != 16 or any(c not in "0123456789abcdefABCDEF" for c in title_id):
        raise BaselinePackError("baseline map has an invalid title ID")
    if header_source.stat().st_size != 0xC00:
        raise BaselinePackError("encrypted NCA header must be exactly 0xC00 bytes")

    metadata_size = metadata_source.stat().st_size
    ranges = []
    metadata_sources = []
    for item in mapping["metadata"]:
        raw_offset, length, source_offset = item.get("rawOffset"), item.get("length"), item.get("offset")
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (raw_offset, length, source_offset)) or min(raw_offset, length, source_offset) < 0:
            raise BaselinePackError("baseline map contains an invalid metadata range")
        if raw_offset + length > raw_size or source_offset + length > metadata_size:
            raise BaselinePackError("baseline metadata range falls outside its source")
        if length:
            ranges.append((raw_offset, raw_offset + length, "metadata"))
            metadata_sources.append((source_offset, source_offset + length))
    metadata_sources.sort()
    metadata_cursor = 0
    for start, end in metadata_sources:
        if start != metadata_cursor:
            kind = "overlap" if start < metadata_cursor else "unmapped gap"
            raise BaselinePackError(f"baseline metadata file has an {kind} at offset 0x{start:x}")
        metadata_cursor = end
    if metadata_cursor != metadata_size:
        raise BaselinePackError(f"baseline metadata file ends at 0x{metadata_cursor:x}, expected 0x{metadata_size:x}")
    seen_paths = set()
    for item in mapping["files"]:
        rel = _relative(item.get("path"))
        if rel in seen_paths:
            raise BaselinePackError(f"duplicate baseline file path: {rel}")
        seen_paths.add(rel)
        raw_offset, length = item.get("rawOffset"), item.get("length")
        if not isinstance(raw_offset, int) or isinstance(raw_offset, bool) or not isinstance(length, int) or isinstance(length, bool) or raw_offset < 0 or length < 0 or raw_offset + length > raw_size:
            raise BaselinePackError(f"invalid extent for {rel!r}")
        if length:
            ranges.append((raw_offset, raw_offset + length, rel))
    ranges.sort()
    cursor = 0
    for start, end, label in ranges:
        if start != cursor:
            kind = "overlap" if start < cursor else "unmapped gap"
            raise BaselinePackError(f"baseline raw section has an {kind} before {label} at 0x{start:x}")
        cursor = end
    if cursor != raw_size:
        raise BaselinePackError(f"baseline raw section ends at 0x{cursor:x}, expected 0x{raw_size:x}")

    out = pack_root / "baseline"
    out.mkdir(parents=True, exist_ok=True)
    metadata_target = out / "metadata.bin"
    header_target = out / "nca_header.bin"
    _copy_file(metadata_source, metadata_target)
    _copy_file(header_source, header_target)
    logical_file_bytes = 0
    stored_file_bytes = 0
    reused_files = 0
    copied_files = 0

    for entry in mapping["files"]:
        rel = _relative(entry.get("path"))
        raw_offset, length = entry.get("rawOffset"), entry.get("length")
        if not isinstance(raw_offset, int) or isinstance(raw_offset, bool) or not isinstance(length, int) or isinstance(length, bool) or raw_offset < 0 or length < 0 or raw_offset + length > raw_size:
            raise BaselinePackError(f"invalid extent for {rel!r}")
        original = baseline_romfs.joinpath(*PurePosixPath(rel).parts)
        current = merged_romfs.joinpath(*PurePosixPath(rel).parts)
        if not original.is_file() or original.stat().st_size != length:
            raise BaselinePackError(f"base RomFS file is missing or has the wrong size: {rel}")
        logical_file_bytes += length
        if _same_file(original, current):
            entry["source"] = "RomFS/" + rel
            reused_files += 1
        else:
            target = out / "files" / Path(*PurePosixPath(rel).parts)
            _copy_file(original, target)
            entry["source"] = "baseline/files/" + rel
            stored_file_bytes += length
            copied_files += 1

    target_map = out / "extents.json"
    target_map.write_text(json.dumps(mapping, indent=2) + "\n", encoding="utf-8")
    metadata_bytes = metadata_target.stat().st_size
    return {
        "format": FORMAT_VERSION,
        "available": True,
        "rawSize": raw_size,
        "ncaHeaderBytes": header_target.stat().st_size,
        "sectionOffset": section_offset,
        "sectionIndex": section_index,
        "titleId": title_id.lower(),
        "metadataBytes": metadata_bytes,
        "logicalFileBytes": logical_file_bytes,
        "storedFileBytes": stored_file_bytes,
        "files": len(mapping["files"]),
        "reusedFiles": reused_files,
        "copiedFiles": copied_files,
        "path": "baseline",
        "bytes": metadata_bytes + header_target.stat().st_size + stored_file_bytes + target_map.stat().st_size,
    }


def reconstruct_baseline(pack_root: Path, destination: Path) -> Path:
    """Reconstruct the exact raw decrypted section as a sparse file.

    This is primarily a deterministic verifier and desktop fallback. The Android
    extractor should use the same mapping to build a virtual LibHac storage from
    the segments, avoiding a full-size temporary copy.
    """
    pack_root, destination = Path(pack_root), Path(destination)
    root = pack_root / "baseline"
    try:
        mapping = json.loads((root / "extents.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselinePackError(f"cannot read packed baseline map: {exc}") from exc
    if mapping.get("format") != FORMAT_VERSION:
        raise BaselinePackError(f"unsupported baseline format: {mapping.get('format')!r}")
    raw_size = mapping.get("rawSize")
    if not isinstance(raw_size, int) or isinstance(raw_size, bool) or raw_size <= 0:
        raise BaselinePackError("baseline map has an invalid rawSize")
    nca = mapping.get("nca")
    if not isinstance(nca, dict):
        raise BaselinePackError("packed baseline is missing NCA reconstruction metadata")
    section_offset, section_index = nca.get("sectionOffset"), nca.get("sectionIndex")
    if not isinstance(section_offset, int) or isinstance(section_offset, bool) or section_offset < 0xC00:
        raise BaselinePackError("packed baseline has an invalid NCA section offset")
    if not isinstance(section_index, int) or isinstance(section_index, bool) or not 0 <= section_index < 4:
        raise BaselinePackError("packed baseline has an invalid NCA section index")
    header_path = root / "nca_header.bin"
    if not header_path.is_file() or header_path.stat().st_size != 0xC00:
        raise BaselinePackError("packed encrypted NCA header is missing or invalid")
    metadata_path = root / "metadata.bin"
    metadata_size = metadata_path.stat().st_size
    parts = []
    for item in mapping.get("metadata", []):
        ro, length, off = item.get("rawOffset"), item.get("length"), item.get("offset")
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (ro, length, off)) or min(ro, length, off) < 0 or ro + length > raw_size or off + length > metadata_size:
            raise BaselinePackError("invalid packed metadata extent")
        if length:
            parts.append((ro, ro + length, metadata_path, off))
    for item in mapping.get("files", []):
        ro, length, source = item.get("rawOffset"), item.get("length"), item.get("source")
        if not isinstance(ro, int) or isinstance(ro, bool) or not isinstance(length, int) or isinstance(length, bool) or ro < 0 or length < 0 or ro + length > raw_size:
            raise BaselinePackError("invalid packed file extent")
        rel = _relative(source)
        source_path = pack_root.joinpath(*PurePosixPath(rel).parts)
        if not source_path.is_file() or source_path.stat().st_size != length:
            raise BaselinePackError(f"packed baseline source is missing or has the wrong size: {rel}")
        if length:
            parts.append((ro, ro + length, source_path, 0))
    parts.sort(key=lambda x: x[0])
    cursor = 0
    for start, end, source_path, source_offset in parts:
        if start != cursor:
            kind = "overlap" if start < cursor else "unmapped gap"
            raise BaselinePackError(f"packed raw section has an {kind} at 0x{start:x}")
        cursor = end
    if cursor != raw_size:
        raise BaselinePackError(f"packed raw section ends at 0x{cursor:x}, expected 0x{raw_size:x}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w+b") as out:
        out.truncate(raw_size)
        for start, end, source_path, source_offset in parts:
            with source_path.open("rb") as src:
                src.seek(source_offset)
                out.seek(start)
                remaining = end - start
                while remaining:
                    chunk = src.read(min(4 << 20, remaining))
                    if not chunk:
                        raise BaselinePackError(f"unexpected end of baseline source: {source_path}")
                    out.write(chunk)
                    remaining -= len(chunk)
    return destination


def reconstruct_base_nca(pack_root: Path, destination: Path) -> Path:
    """Assemble a sparse NCA-layout fixture from the saved header and raw Data section.

    This verifies byte placement only. It is not yet safe to pass to LibHac:
    OpenRawStorage() applies the original section encryption transform, while the
    compact map currently reconstructs the decrypted section. A production caller
    must preserve/recreate the NCA encryption semantics before opening this file.
    """
    pack_root, destination = Path(pack_root), Path(destination)
    root = pack_root / "baseline"
    try:
        mapping = json.loads((root / "extents.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselinePackError(f"cannot read packed baseline map: {exc}") from exc
    if mapping.get("format") != FORMAT_VERSION:
        raise BaselinePackError(f"unsupported packed baseline format: {mapping.get('format')!r}")
    nca = mapping.get("nca")
    if not isinstance(nca, dict):
        raise BaselinePackError("packed baseline is missing NCA reconstruction metadata")
    section_offset = nca.get("sectionOffset")
    if not isinstance(section_offset, int) or isinstance(section_offset, bool) or section_offset < 0xC00:
        raise BaselinePackError("packed baseline has an invalid NCA section offset")
    header = root / "nca_header.bin"
    if not header.is_file() or header.stat().st_size != 0xC00:
        raise BaselinePackError("packed encrypted NCA header is missing or invalid")
    raw = destination.with_name(destination.name + ".section")
    reconstruct_baseline(pack_root, raw)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("w+b") as out, header.open("rb") as src_header, raw.open("rb") as src_raw:
            out.truncate(section_offset + raw.stat().st_size)
            out.seek(0)
            shutil.copyfileobj(src_header, out, 64 * 1024)
            out.seek(section_offset)
            shutil.copyfileobj(src_raw, out, 4 << 20)
    finally:
        try:
            raw.unlink()
        except OSError:
            pass
    return destination
