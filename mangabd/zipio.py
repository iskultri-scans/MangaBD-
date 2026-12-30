"""Atomic ZIP publishing helpers (pure stdlib).

Write ZIP/.lipi bytes to a unique temp file in the destination
directory, verify CRCs with ``ZipFile.testzip()``, then ``os.replace``
into place — a failed/corrupt export never truncates a good file.
"""
import os
import tempfile
import zipfile
from pathlib import Path


def atomic_tmp_for(dest_path):
    """Unique temp file path in the same directory as ``dest_path``."""
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".zip", dir=str(Path(dest_path).parent))
    os.close(fd)
    return Path(tmp)


def verify_zip_crc(path):
    """True when every entry's CRC checks out (``testzip() is None``).

    Raises ``zipfile.BadZipFile`` for non-ZIP/garbage input.
    """
    with zipfile.ZipFile(str(path)) as zf:
        return zf.testzip() is None


def atomic_replace_zip(tmp_path, dest_path):
    """Validate ``tmp_path`` then atomically replace ``dest_path`` with it.

    On garbage input the temp file is removed and the exception
    propagates; on a CRC mismatch the temp file is removed and a
    ``ValueError`` is raised. Either way an existing destination file
    is left byte-identical. Returns the destination ``Path``.
    """
    tmp_path = Path(tmp_path)
    dest_path = Path(dest_path)
    try:
        with zipfile.ZipFile(str(tmp_path)) as zf:
            bad = zf.testzip()
    except Exception:
        try:
            tmp_path.unlink()
        except Exception:
            pass
        raise
    if bad is not None:
        try:
            tmp_path.unlink()
        except Exception:
            pass
        raise ValueError(f"ZIP CRC check failed at {bad}: {tmp_path.name}")
    os.replace(str(tmp_path), str(dest_path))
    return dest_path
