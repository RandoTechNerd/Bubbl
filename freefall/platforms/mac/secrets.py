"""Secrets on macOS: kept in the login Keychain (a generic password, service "Bubbl"), readable only by this Mac account.

The settings file keeps only a hex reference, "kc:" and the item's account name, in the place where Windows keeps its
DPAPI blob, so the rest of Bubbl stores and reads both the same way. The key itself never touches the settings file.
"""
import threading
import uuid

import Foundation
import Security as S

SERVICE = "Bubbl"
PREFIX = "kc:"
# macOS asks the person before an app reads a key that another copy of Bubbl saved (one run from its source, or the version
# before this one). One question a run is enough: what was read, or that they said no, is remembered until Bubbl closes.
REFUSED = (-128, -25293)                             # they pressed Deny, or the password was wrong
_known, _lock = {}, threading.Lock()


def _query(account):
    return {S.kSecClass: S.kSecClassGenericPassword, S.kSecAttrService: SERVICE, S.kSecAttrAccount: account}


def protect(text):
    if not text:
        return ""
    account = "key-" + uuid.uuid4().hex[:16]
    item = _query(account)
    item[S.kSecValueData] = Foundation.NSData.dataWithBytes_length_(text.encode("utf-8"), len(text.encode("utf-8")))
    item[S.kSecAttrLabel] = "Bubbl: a key pasted into Bubbl's Settings"
    err, _ = S.SecItemAdd(item, None)
    return (PREFIX + account).encode().hex() if err == 0 else ""


def _account(hexed):
    try:
        ref = bytes.fromhex(hexed or "").decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    return ref[len(PREFIX):] if ref.startswith(PREFIX) else None


def unprotect(hexed):
    account = _account(hexed)
    if not account:
        return ""                                    # not one of ours (a Windows blob copied across): it cannot be read here
    with _lock:                                      # two parts of Bubbl wanting it at once: still one question
        if account in _known:
            return _known[account]
        q = _query(account); q[S.kSecReturnData] = True; q[S.kSecMatchLimit] = S.kSecMatchLimitOne
        err, data = S.SecItemCopyMatching(q, None)
        if err in REFUSED:
            print("   (macOS did not let Bubbl read its saved key: open Bubbl again and choose Always Allow, or paste the key into Settings again)")
            _known[account] = ""
        if err != 0 or data is None:
            return ""
        _known[account] = bytes(data).decode("utf-8", "replace")
        return _known[account]


def forget(hexed):
    """Delete the Keychain item behind a reference (the tests clean up with it). True if it went."""
    account = _account(hexed); _known.pop(account, None)
    return bool(account) and S.SecItemDelete(_query(account)) == 0
