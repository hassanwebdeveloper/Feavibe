import os
import string

from fastapi import APIRouter, HTTPException

from app.schemas import FsListing, FsEntry

router = APIRouter()


def _windows_drives() -> list[FsEntry]:
    entries = []
    for letter in string.ascii_uppercase:
        drive = f"{letter}:\\"
        if os.path.exists(drive):
            entries.append(FsEntry(name=drive, path=drive, is_git_repo=False))
    return entries


@router.get("/list", response_model=FsListing)
def list_directory(path: str | None = None):
    # No path -> list drives (Windows) or filesystem root (POSIX).
    if not path:
        if os.name == "nt":
            return FsListing(current="", parent=None, entries=_windows_drives())
        path = "/"

    abspath = os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(abspath):
        raise HTTPException(status_code=400, detail="Not a directory")

    entries: list[FsEntry] = []
    try:
        for name in sorted(os.listdir(abspath), key=str.lower):
            full = os.path.join(abspath, name)
            if not os.path.isdir(full):
                continue
            if name.startswith(".") and name != ".":
                # Hide dotfolders except surface git repos elsewhere.
                if name != ".git":
                    continue
            is_git = os.path.isdir(os.path.join(full, ".git"))
            entries.append(FsEntry(name=name, path=full, is_git_repo=is_git))
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

    parent = os.path.dirname(abspath)
    if parent == abspath:  # reached filesystem root
        parent = "" if os.name == "nt" else None

    return FsListing(current=abspath, parent=parent, entries=entries)
