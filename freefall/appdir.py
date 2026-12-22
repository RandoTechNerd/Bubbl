"""Where Bubbl keeps its things: %APPDATA%\\Bubbl.

Bubbl was called FreeFall until 2026-12-17. The first time Bubbl starts, everything in %APPDATA%\\FreeFall (settings,
the saved key, sticky notes, clips, voices, backups) is copied across. The old folder is left as it was, so an older
FreeFall that is still installed keeps working with its own copy.
"""
import os
from platforms import P
import shutil
import time

ROOT = P.data_root()
DIR = os.path.join(ROOT, "Bubbl")
OLD = os.path.join(ROOT, "FreeFall")


def swap_in(tmp, dst):
    """Put a finished file in place of the old one, whole or not at all. Windows refuses for an instant while the other half
    of Bubbl, the search index or the virus scanner has the old one open, so it is tried again for about a second."""
    for wait in (0.02, 0.05, 0.1, 0.2, 0.3, 0.4, None):
        try:
            return os.replace(tmp, dst)
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)


def migrate():
    """Copy the FreeFall folder to Bubbl once. Safe to call from several processes at the same time."""
    if os.path.isdir(DIR) or not os.path.isdir(OLD):
        return False
    tmp = DIR + ".moving-%d" % os.getpid()
    try:
        shutil.copytree(OLD, tmp, ignore=shutil.ignore_patterns("*.tmp", "log.txt"))
        os.rename(tmp, DIR)                     # whole or not at all: another process may have finished first
        return True
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        return False


migrate()
