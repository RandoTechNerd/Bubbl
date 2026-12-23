"""Bubbl's settings file, read and changed safely. Two saves at the same moment, from two threads or from the bubble and the
voice program at once, used to be able to empty it: one had just opened the file for writing, the other read it as blank and
wrote only its own change back, and the keys and choices were gone. Here a save takes its turn, writes a new file beside the old
one, and puts it in place in one go, so a reader always finds a whole file."""
import contextlib, json, os, shutil, threading, time

_TURN = threading.RLock()


def _read(path, tries=6):
    """The settings, {} when there are none yet. A file that is there but can't be read raises, after a few tries."""
    for left in range(tries - 1, -1, -1):
        try:
            with open(path, encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise ValueError("not a settings file")
            return cfg
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):                              # another program has it open just now, or an older Bubbl is halfway through writing it
            if not left:
                raise
            time.sleep(0.03)


def load(path):
    try:
        return _read(path)
    except (OSError, ValueError):
        return {}


@contextlib.contextmanager
def _alone(path, wait=2.0):
    """One save at a time, across Bubbl's programs too. The system lets go of the lock by itself if a program dies. If it can't be
    had in time, the save goes ahead without it: the file is still put in place whole."""
    with _TURN:
        f = None
        try:
            f = open(path + ".lock", "a+b"); end = time.monotonic() + wait
            while True:
                try:
                    f.seek(0)
                    if os.name == "nt":
                        import msvcrt; msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl; fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > end:
                        break
                    time.sleep(0.01)
        except OSError:
            pass
        try:
            yield
        finally:
            if f:
                f.close()                                          # closing it lets go of the lock


def update(path, changes):
    """Change these settings and keep all the others."""
    path = os.path.realpath(path); os.makedirs(os.path.dirname(path), exist_ok=True)
    with _alone(path):
        try:
            cfg = _read(path)
        except ValueError:                                         # damaged for good: kept beside it, never just written over
            with contextlib.suppress(OSError):
                shutil.copyfile(path, path + ".damaged"); shutil.copymode(path, path + ".damaged")
            cfg = {}
        cfg.update(changes); text = json.dumps(cfg, indent=2); new = f"{path}.{os.getpid()}.tmp"
        try:
            with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                f.write(text); f.flush(); os.fsync(f.fileno())
            with contextlib.suppress(OSError):
                shutil.copymode(path, new)
            for left in range(40, -1, -1):
                try:
                    os.replace(new, path); return
                except PermissionError:                            # Windows: someone is reading it this instant
                    if left:
                        time.sleep(0.025)
            shutil.copyfile(new, path); os.remove(new)             # held open for a whole second: written in place, the old way
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(new)
            raise
