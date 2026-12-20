"""Where a request's time goes: model calls, Jev, reading the screen, OCR, network, gliding the pointer, and fixed pauses.

install() wraps those calls once, process-wide. start() / stop() collect for the calling thread only, so another thread
(the listener, a watcher) never adds to a request's numbers. Nested calls count once, under the outermost: a sleep inside
a glide is glide time, a network call inside a model call is model time. Recorded with every request in dev mode
(requests.jsonl "stages", log.md "Time:" line). Costs nothing while nothing is collecting.
"""
import functools
import threading
import time

_local = threading.local()
_real_sleep = time.sleep
_done = False


def _wrap(owner, name, label):
    fn = getattr(owner, name, None)
    if fn is None or getattr(fn, "_timed", False):
        return
    @functools.wraps(fn)
    def timed(*a, **k):
        st = getattr(_local, "stages", None)
        if st is None or getattr(_local, "depth", 0):
            return fn(*a, **k)
        _local.depth = 1
        t0 = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            _local.depth = 0
            s = st.setdefault(label, [0.0, 0])
            s[0] += time.perf_counter() - t0; s[1] += 1
    timed._timed = True
    setattr(owner, name, timed)


def install():
    """Wrap the slow calls. Safe to call more than once, and if a module is missing, the rest still are timed."""
    global _done
    if _done:
        return
    _done = True
    _wrap(time, "sleep", "pauses")
    import importlib
    for mod, name, label in (("brain", "ask_openai", "model"), ("brain", "http", "network"), ("jev", "_request", "jev"),
                             ("screen", "read", "read screen"), ("ocr", "read_rect", "ocr"), ("hands", "glide_to", "glide")):
        try:
            _wrap(importlib.import_module(mod), name, label)
        except Exception:
            pass
    try:
        from anthropic.resources.messages import Messages
        _wrap(Messages, "create", "model")
        from anthropic.resources.beta.messages import Messages as BetaMessages
        _wrap(BetaMessages, "create", "model")
    except Exception:
        pass


def start():
    _local.stages = {}
    _local.depth = 0
    _local.t0 = time.perf_counter()


def stop():
    """{"work": seconds, "stages": {label: {"s": seconds, "n": calls}}, "other": seconds not in any stage}."""
    st = getattr(_local, "stages", None) or {}
    work = time.perf_counter() - getattr(_local, "t0", time.perf_counter())
    _local.stages = None
    stages = {k: {"s": round(v[0], 2), "n": v[1]} for k, v in sorted(st.items(), key=lambda kv: -kv[1][0])}
    return {"work": round(work, 2), "stages": stages, "other": round(max(0.0, work - sum(v[0] for v in st.values())), 2)}


def line(t):
    """'model 3.1 s (2), pauses 1.2 s (5), other 0.4 s'"""
    parts = [f"{k} {v['s']:.1f} s ({v['n']})" for k, v in t["stages"].items() if v["s"] >= 0.05]
    return ", ".join(parts + [f"other {t['other']:.1f} s"])
