"""What the AI costs (tokens and money per day) and how long jobs usually take, for "about 20 seconds"."""
import json
import os
import time
import zoomer
import freefall as ff


PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-fable-5-2": (8.0, 40.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}   # dollars per million tokens in, out


def load_usage():
    try:
        with open(ff.USAGE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"total": {}, "days": {}, "last": {}}


def _clip_image(img):
    """Put a picture on the Windows clipboard (as a bitmap)."""
    import io
    import win32clipboard as wc
    buf = io.BytesIO(); img.convert("RGB").save(buf, "BMP"); data = buf.getvalue()[14:]
    wc.OpenClipboard()
    try:
        wc.EmptyClipboard(); wc.SetClipboardData(wc.CF_DIB, data)
    finally:
        wc.CloseClipboard()


def add_usage(used):
    """Add what one request spent ({"in", "out", "model"}) to the running totals. The cost is an estimate from list prices."""
    if not used or not (used.get("in") or used.get("out")):
        return None
    price = PRICES.get(used.get("model", "")) or (PRICES["claude-opus-5-5"] if str(used.get("model", "")).startswith("claude") else None)
    if used.get("cost") is not None:
        cost = float(used["cost"])                       # the service said what it charged (OpenRouter does)
    elif price is None:
        cost = 0.0                                       # another provider's model: its price is not known here, so none is guessed
    else:
        cost = (used["in"] * price[0] + used.get("cached", 0) * price[0] * 0.1 + used["out"] * price[1]) / 1e6
    used = dict(used, **{"in": used["in"] + used.get("cached", 0)})
    log = load_usage(); day = time.strftime("%Y-%m-%d")
    for bucket in (log.setdefault("total", {}), log.setdefault("days", {}).setdefault(day, {})):
        bucket["in"] = bucket.get("in", 0) + used["in"]; bucket["out"] = bucket.get("out", 0) + used["out"]
        bucket["cost"] = round(bucket.get("cost", 0.0) + cost, 5); bucket["requests"] = bucket.get("requests", 0) + 1
    log["last"] = {"in": used["in"], "out": used["out"], "cost": round(cost, 5), "model": used.get("model", "")}
    log["days"] = dict(sorted(log["days"].items())[-60:])
    os.makedirs(os.path.dirname(ff.USAGE_FILE), exist_ok=True)
    with open(ff.USAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    try:
        if ff.load_settings().get("show_cost", True) and not ff.SETTINGS_FROZEN:
            n = used["in"] + used["out"]
            zoomer.tag(f"{n:,} tokens" + (f", about {money(cost)}" if cost else ""), ttl=7)     # a small tag under the bubble: what that used
    except Exception:
        pass
    return log["last"]


def money(cost):
    return f"{cost * 100:.1f} cents" if cost < 1 else f"${cost:.2f}"


def usual_seconds(lane):
    """About how long a job on this model has been taking here, or None before there is anything to go on."""
    try:
        with open(ff.TIMING_FILE, encoding="utf-8") as f:
            v = json.load(f).get(lane)
        return float(v["avg"]) if v and v.get("n", 0) >= 1 else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def note_seconds(lane, secs):
    """Remember how long that took, leaning towards the recent ones, so the next estimate is a fair one."""
    try:
        try:
            with open(ff.TIMING_FILE, encoding="utf-8") as f:
                all_ = json.load(f)
        except (OSError, ValueError):
            all_ = {}
        old = all_.get(lane) or {}
        avg = float(secs) if not old.get("n") else 0.65 * float(old["avg"]) + 0.35 * float(secs)
        all_[lane] = {"avg": round(avg, 1), "n": int(old.get("n", 0)) + 1}
        os.makedirs(os.path.dirname(ff.TIMING_FILE), exist_ok=True)
        with open(ff.TIMING_FILE, "w", encoding="utf-8") as f:
            json.dump(all_, f, indent=2)
    except (OSError, ValueError, TypeError):
        pass


def eta_words(usual, gone):
    """What to say about the wait: a countdown while there is one, the plain truth once it has run over."""
    if usual is None:
        return f"{int(gone)} s so far" if gone >= 4 else ""
    left = usual - gone
    if left > 3:
        return f"about {int(round(left))} s left"
    return "nearly done" if left > -6 else f"taking longer than usual, {int(gone)} s so far"
