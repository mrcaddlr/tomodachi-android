"""Single-title policy for the Tomodachi Android build."""
from pathlib import Path

TITLE_ID = "010051F0207B2000"
GAME_NAME = "Tomodachi Life: Living the Dream"
GAME_BUILD = "v262144"
ANDROID_PACKAGE = "org.nx2a.tomodachilifelivingthedream"


def is_supported_title(info):
    """Accept only the intended title with the exact supported Android profile and update."""
    if not isinstance(info, dict):
        return False
    return (
        str(info.get("title_id") or "").strip().upper() == TITLE_ID
        and info.get("supported") is True
        and str(info.get("pack") or "").strip() == GAME_BUILD
    )


def mismatch_message(info=None):
    found = ""
    if isinstance(info, dict):
        found = str(info.get("title_id") or "").strip().upper()
    detected = found if found else "no title ID"
    build = str(info.get("pack") or "no recognized update") if isinstance(info, dict) else "no recognized update"
    return (
        f"This app is dedicated to {GAME_NAME} ({GAME_BUILD}). "
        f"Inspection detected {detected}, {build}; expected {TITLE_ID}, {GAME_BUILD}. "
        "Choose the folder containing the correct base game and update 1.0.4."
    )


def folder_signature(folder):
    """Record file paths and metadata so a changed selection must be inspected again."""
    root = Path(folder).resolve()
    rows = []
    for child in sorted(root.rglob("*"), key=lambda p: p.as_posix().casefold()):
        stat = child.stat()
        rows.append((child.relative_to(root).as_posix(), int(stat.st_size), int(stat.st_mtime_ns), int(stat.st_mode)))
    return tuple(rows)
