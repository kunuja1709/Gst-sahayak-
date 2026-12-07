"""Lists the files in the officer-supplied folder (identification comes in Stage 2)."""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from gst_sahayak.core.exceptions import FolderError

SUPPORTED_EXTENSIONS = {".xlsx", ".xls", ".csv", ".pdf", ".json"}


@dataclass
class FolderInventory:
    folder: Path
    supported: list[Path] = field(default_factory=list)
    ignored: list[Path] = field(default_factory=list)

    @property
    def by_extension(self) -> Counter:
        return Counter(p.suffix.lower() for p in self.supported)


def clean_path_input(raw: str) -> Path:
    """Officers often paste paths with quotes (Windows 'Copy as path')."""
    return Path(raw.strip().strip('"').strip("'")).expanduser()


def inventory_folder(folder: Path, max_files: int = 500) -> FolderInventory:
    if not folder.exists():
        raise FolderError(f"Folder not found: {folder}")
    if not folder.is_dir():
        raise FolderError(f"Not a folder: {folder}")

    inv = FolderInventory(folder=folder.resolve())
    count = 0
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name.startswith(("~$", ".")):
            continue
        count += 1
        if count > max_files:
            raise FolderError(
                f"Folder has more than {max_files} files - please use a folder "
                "containing only this case's documents."
            )
        (inv.supported if path.suffix.lower() in SUPPORTED_EXTENSIONS else inv.ignored).append(path)

    if not inv.supported:
        raise FolderError("No supported documents (.xlsx, .xls, .csv, .pdf, .json) found in folder.")
    return inv
