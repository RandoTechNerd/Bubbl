"""Secrets on macOS: kept in the login Keychain (a generic password, service "Bubbl"), readable only by this Mac account.

The settings file keeps only a hex reference, "kc:" and the item's account name, in the place where Windows keeps its
DPAPI blob, so the rest of Bubbl stores and reads both the same way. The key itself never touches the settings file.
"""
import uuid

import Foundation
import Security as S

SERVICE = "Bubbl"
PREFIX = "kc:"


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
    q = _query(account); q[S.kSecReturnData] = True; q[S.kSecMatchLimit] = S.kSecMatchLimitOne
    err, data = S.SecItemCopyMatching(q, None)
    if err != 0 or data is None:
        return ""
    return bytes(data).decode("utf-8", "replace")


def forget(hexed):
    """Delete the Keychain item behind a reference (the tests clean up with it). True if it went."""
    account = _account(hexed)
    return bool(account) and S.SecItemDelete(_query(account)) == 0
