"""An observe-only watch on every key, for the Ctrl taps (mag/ctrltap.py), as a listen-only Quartz event tap.

listen-only: macOS hands the tap a copy of each event and never waits for it, so no key is swallowed, changed or held
up. It needs the Input Monitoring permission (System Settings > Privacy & Security > Input Monitoring) for the app that
runs Bubbl; without it the tap cannot be made, and watch() says so through started(False).

Modifier keys arrive as "flags changed" events: whether it went down or up is read from its own left- or right-hand
bit. Events from a program (Bubbl's own included, which come from a private event source) are marked injected.
"""
import Quartz as Q

from platforms.mac import keys as K


def watch(on_key, on_tick, busy, started, handle):
    mask = (Q.CGEventMaskBit(Q.kCGEventKeyDown) | Q.CGEventMaskBit(Q.kCGEventKeyUp) | Q.CGEventMaskBit(Q.kCGEventFlagsChanged))
    hardware = Q.kCGEventSourceStateHIDSystemState
    state = {"tap": None}

    def callback(proxy, kind, event, refcon):
        if kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
            if state["tap"] is not None:
                Q.CGEventTapEnable(state["tap"], True)        # macOS switched it off: switch it back on
            return event
        try:
            code = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
            injected = Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceStateID) != hardware
            vk = K.MAC_TO_VK.get(code, 0x100 + code)
            if kind == Q.kCGEventFlagsChanged:
                bits = K.MODS.get(code)
                if bits:
                    flags = Q.CGEventGetFlags(event)
                    side = bits[1]
                    on_key(bool(flags & side) if side else bool(flags & bits[0]), vk, injected)
            elif kind == Q.kCGEventKeyDown:
                on_key(True, vk, injected)
            elif kind == Q.kCGEventKeyUp:
                on_key(False, vk, injected)
            on_tick()
        except Exception:
            pass
        return event

    tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionListenOnly, mask, callback, None)
    if tap is None:
        started(False)
        return
    state["tap"] = tap
    loop = Q.CFRunLoopGetCurrent()
    source = Q.CFMachPortCreateRunLoopSource(None, tap, 0)
    Q.CFRunLoopAddSource(loop, source, Q.kCFRunLoopDefaultMode)
    Q.CGEventTapEnable(tap, True)
    stopping = []
    handle["stop"] = lambda: (stopping.append(1), Q.CFRunLoopStop(loop))
    started(True)
    try:
        while not stopping:
            # a tap under way: look again every 10 ms (the mouse buttons, the count); else sleep until something comes
            Q.CFRunLoopRunInMode(Q.kCFRunLoopDefaultMode, 0.01 if busy() else 1.0, True)
            if busy():
                on_tick()
    finally:
        Q.CGEventTapEnable(tap, False)
        Q.CFRunLoopRemoveSource(loop, source, Q.kCFRunLoopDefaultMode)
        Q.CFMachPortInvalidate(tap)


def watch_wheel(on_turn, handle):
    """A listen-only tap on the scroll wheel (and trackpad scrolling): on_turn() each time it moves."""
    def callback(proxy, kind, event, refcon):
        if kind == Q.kCGEventScrollWheel:
            try: on_turn()
            except Exception: pass
        elif kind in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput) and state.get("tap") is not None:
            Q.CGEventTapEnable(state["tap"], True)
        return event
    state = {}
    tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap, Q.kCGEventTapOptionListenOnly,
                             Q.CGEventMaskBit(Q.kCGEventScrollWheel), callback, None)
    if tap is None:
        return
    state["tap"] = tap
    loop = Q.CFRunLoopGetCurrent(); source = Q.CFMachPortCreateRunLoopSource(None, tap, 0)
    Q.CFRunLoopAddSource(loop, source, Q.kCFRunLoopDefaultMode); Q.CGEventTapEnable(tap, True)
    stopping = []
    handle["stop"] = lambda: (stopping.append(1), Q.CFRunLoopStop(loop))
    try:
        while not stopping:
            Q.CFRunLoopRunInMode(Q.kCFRunLoopDefaultMode, 1.0, True)
    finally:
        Q.CGEventTapEnable(tap, False); Q.CFRunLoopRemoveSource(loop, source, Q.kCFRunLoopDefaultMode); Q.CFMachPortInvalidate(tap)
