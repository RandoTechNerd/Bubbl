"""The download: Bubbl.app and a shortcut to Applications in a window drawn by mac_art.py.
Run by build_mac.sh:  python ../tools/mac_dmg.py dist/Bubbl.app build dist/Bubbl.dmg
dmgbuild writes the window's layout itself, so Finder is never driven and nothing asks for permission.
"""
import os
import re
import struct
import sys

import dmgbuild

from mac_art import APP_AT, FOLDER_AT, ICON, WINDOW

BAR = 28                                                       # Finder counts the title bar in the window's height


def applications(path):
    """A Finder alias to the Applications folder, wearing its icon. (macOS 26 draws a plain symlink to it as an empty dashed box.)
    An alias remembers which disk it was made on: that is blanked, so the download says nothing about this Mac, and Finder goes by
    the path, /Applications, on whichever Mac opens it. Checked before it is used."""
    import AppKit
    import Foundation as F
    if os.path.exists(path): os.remove(path)
    url, here = F.NSURL.fileURLWithPath_(path), F.NSURL.fileURLWithPath_("/Applications"); kind = F.NSURLBookmarkCreationSuitableForBookmarkFile
    data, err = here.bookmarkDataWithOptions_includingResourceValuesForKeys_relativeToURL_error_(kind, None, None, None); assert data, err
    b = bytearray(bytes(data)); head = struct.unpack_from("<I", b, 12)[0]; toc = head + struct.unpack_from("<I", b, head)[0]
    n = struct.unpack_from("<I", b, toc + 16)[0]
    for i in range(n):                                         # the alias's own list of what it holds: (what, where, 0)
        key, at, _ = struct.unpack_from("<III", b, toc + 20 + 12 * i); at += head; size = struct.unpack_from("<I", b, at)[0]
        if key == 0x2011: b[at + 8:at + 8 + size] = b"00000000-0000-4000-8000-000000000000"[:size]       # the disk's id
        elif key == 0x2010: b[at + 8:at + 8 + size] = b"Mac"[:size].ljust(size, b" ")                     # its name
        elif key in (0x1040, 0x2012, 0x2013): b[at + 8:at + 8 + size] = bytes(size)                      # its size, and dates
    ok, err = F.NSURL.writeBookmarkData_toURL_options_error_(F.NSData.dataWithBytes_length_(bytes(b), len(b)), url, kind, None); assert ok, err
    ws = AppKit.NSWorkspace.sharedWorkspace(); assert ws.setIcon_forFile_options_(ws.iconForFile_("/Applications"), path, 0)
    got, err = F.NSURL.URLByResolvingAliasFileAtURL_options_error_(url, F.NSURLBookmarkResolutionWithoutUI | F.NSURLBookmarkResolutionWithoutMounting, None)
    assert got and got.path() == "/Applications", err
    left = re.findall(rb"[0-9A-F]{8}-[0-9A-F-]{27}", open(path, "rb").read()); assert all(x.startswith(b"00000000") for x in left), left
    return path


def main():
    app, art, out = (os.path.abspath(p) for p in sys.argv[1:4])
    name = os.path.basename(app.rstrip("/")); dmgbuild.build_dmg(out, name[:-4], settings={
        "format": "ULFO", "filesystem": "HFS+", "files": [app, applications(os.path.join(art, "Applications"))],      # not hide_extensions: that marks the app in a way its signature refuses
        "icon": os.path.join(art, "Bubbl.icns"), "background": os.path.join(art, "installer.tiff"),
        "window_rect": ((260, 200), (WINDOW[0], WINDOW[1] + BAR)), "default_view": "icon-view", "icon_size": ICON, "text_size": 14,
        "icon_locations": {name: APP_AT, "Applications": FOLDER_AT},
        "show_status_bar": False, "show_tab_view": False, "show_toolbar": False, "show_pathbar": False, "show_sidebar": False,
    })


if __name__ == "__main__":
    main()
