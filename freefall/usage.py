"""What the AI costs (tokens and money per day) and how long jobs usually take, for "about 20 seconds"."""
import json
import os
import time
import aimodels
import zoomer
import freefall as ff


PRICES = {m: v[2:4] for m, v in aimodels.KNOWN.items()}   # dollars per million tokens in, out (the list itself is in aimodels.py)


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
    """Add what one request spent ({"in", "out", "model"}) to the running totals. The cost is an estimate from list prices, and None
    when the price is not known: no guess is made, and the totals count such requests by themselves."""
    if not used or not (used.get("in") or used.get("out")):
        return None
    if used.get("unpriced"):
        cost = None
    elif used.get("cost") is not None:
        cost = float(used["cost"])                       # added up as each answer came, or what the service said it charged (OpenRouter does)
    else:
        cost = aimodels.cost(used.get("model", ""), used["in"], 0, used.get("cached", 0), used["out"])
    used = dict(used, **{"in": used["in"] + used.get("cached", 0)})
    log = load_usage(); day = time.strftime("%Y-%m-%d")
    for bucket in (log.setdefault("total", {}), log.setdefault("days", {}).setdefault(day, {})):
        bucket["in"] = bucket.get("in", 0) + used["in"]; bucket["out"] = bucket.get("out", 0) + used["out"]
        bucket["cost"] = round(bucket.get("cost", 0.0) + (cost or 0.0), 5); bucket["requests"] = bucket.get("requests", 0) + 1
        if cost is None: bucket["unpriced"] = bucket.get("unpriced", 0) + 1
    log["last"] = {"in": used["in"], "out": used["out"], "cost": None if cost is None else round(cost, 5), "model": used.get("model", "")}
    log["days"] = dict(sorted(log["days"].items())[-60:])
    os.makedirs(os.path.dirname(ff.USAGE_FILE), exist_ok=True)
    with open(ff.USAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)
    try:
        if ff.load_settings().get("show_cost", True) and not ff.SETTINGS_FROZEN:
            n = used["in"] + used["out"]
            price = f", about {money(cost)}" if cost else ", price not known yet" if cost is None and str(used.get("model", "")).startswith("claude") else ""
            zoomer.tag(f"{n:,} tokens" + price, ttl=7)     # a small tag under the bubble: what that used
        if aimodels.notice() and not ff.SETTINGS_FROZEN:
            zoomer.tag(aimodels.notice(), ttl=12)          # another model answered than the one chosen: that matters more than the count
    except Exception:
        pass
    return log["last"]


def money(cost):
    if cost is None:
        return "a price I don't know"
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
