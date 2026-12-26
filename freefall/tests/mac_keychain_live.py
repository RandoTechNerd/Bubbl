"""Saved keys on a Mac (platforms/mac/secrets.py), live: a made-up key goes into the login Keychain and comes back, the
settings file would hold only a reference, and the item is deleted again. Skipped on anything but a Mac.
Run: python tests/mac_keychain_live.py"""
import os, sys
if sys.platform != "darwin":
    print("skipped: not a Mac"); sys.exit(0)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from platforms.mac import MacPlatform, secrets
mac, fails = MacPlatform(), []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if extra else "")); ok or fails.append(name)
fake = "sk-ant-made-up-for-the-test-0000"
ref = mac.protect_secret(fake)
try:
    check("a key goes in and comes back", mac.unprotect_secret(ref) == fake)
    check("what is kept in the settings is only a reference, never the key", fake not in bytes.fromhex(ref).decode() and bytes.fromhex(ref).decode().startswith("kc:"))
    check("anything that is not a reference reads as nothing", mac.unprotect_secret("00ff") == "" and mac.unprotect_secret("") == "")
    check("nothing to keep: nothing kept", mac.protect_secret("") == "")
finally:
    asked = []
    secrets._known.clear(); secrets.S = type("Refusing", (), {"__getattr__": lambda s, n: (lambda q, _: (asked.append(1), (-128, None))[1]) if n == "SecItemCopyMatching" else getattr(__import__("Security"), n)})()
    check("a refused key reads as nothing, and macOS is asked once, not at every request", mac.unprotect_secret(ref) == "" and mac.unprotect_secret(ref) == "" and len(asked) == 1)
    secrets.S = __import__("Security"); secrets._known.clear()
    check("the test's item is deleted from the Keychain", secrets.forget(ref) and mac.unprotect_secret(ref) == "")
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
