"""Data-pack integration for nx2android's optional update baseline.

Call attach_baseline() after the pack's RomFS has been populated and before
nx2a-data.json is written. The extractor contract is intentionally strict:
missing/incompatible baseline output fails the pack instead of advertising an
update capability that cannot work.
"""
from pathlib import Path

try:
    from .baseline_pack import BaselinePackError, pack_baseline
except ImportError:  # standalone test/tool execution
    from baseline_pack import BaselinePackError, pack_baseline


def attach_baseline(pack_root: Path, extracted_baseline: Path, base_romfs: Path,
                    merged_romfs: Path | None = None) -> dict:
    pack_root = Path(pack_root)
    merged_romfs = Path(merged_romfs) if merged_romfs is not None else pack_root / "RomFS"
    try:
        return pack_baseline(Path(extracted_baseline), Path(base_romfs),
                             merged_romfs, pack_root)
    except BaselinePackError as exc:
        raise RuntimeError(f"cannot create update-ready baseline: {exc}") from exc
