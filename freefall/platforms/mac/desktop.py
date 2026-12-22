"""The files on a Mac's desktop: moving one without ever replacing another.

renamex_np with RENAME_EXCL, which the system itself refuses when the name is taken (a plain rename replaces the
  other file without a word). A disk that cannot do that (some network ones) gets a look first, then a plain rename.
"""
import ctypes
import ctypes.util
import errno
import os

_RENAME_EXCL = 0x4
_libc = None


def _renamex(src, dst):
    """0 when it was moved, else the error number."""
    global _libc
    if _libc is None:
        _libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        _libc.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        _libc.renamex_np.restype = ctypes.c_int
    return 0 if _libc.renamex_np(os.fsencode(src), os.fsencode(dst), _RENAME_EXCL) == 0 else ctypes.get_errno()


def move(src, dst):
    try:
        err = _renamex(src, dst)
    except (AttributeError, OSError):
        err = errno.ENOTSUP
    if err in (errno.ENOTSUP, errno.EINVAL, errno.ENOSYS):
        if os.path.lexists(dst):
            err = errno.EEXIST
        else:
            os.rename(src, dst)
            return
    if err:
        raise OSError(err, os.strerror(err), src, None, dst)      # EEXIST arrives as FileExistsError, EPERM as PermissionError
