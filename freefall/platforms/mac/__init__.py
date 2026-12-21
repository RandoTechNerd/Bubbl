"""Bubbl on macOS: a stub for now (phase 1 of the Mac port).

Only where Bubbl keeps its things is real. Everything else raises NotImplementedError naming the method (see base.py),
so Bubbl's modules import and its logic runs on a Mac, and each missing piece shows up by name.

What each piece will use when it is filled in:
- input: Quartz CGEventCreateKeyboardEvent / CGEventCreateMouseEvent / CGEventPost (needs the Accessibility permission)
- keys: Windows virtual-key codes (hands.VK) mapped to macOS key codes; Ctrl shortcuts become Cmd where the Mac uses Cmd
- clipboard: NSPasteboard (text, PNG/TIFF pictures, file URLs); NSPasteboard.ConcealedType for private copies
- windows: CGWindowListCopyWindowInfo to list them, NSRunningApplication / AXUIElement to raise, move and close them
- screens: NSScreen.frame / visibleFrame (flipped to top-left origin, in raw pixels)
- reading: the Accessibility API (AXUIElement: AXRole, AXTitle, AXValue, AXPosition, AXSize; skip AXSecureTextField)
- secrets: the login Keychain (Security framework), in place of DPAPI
"""
import os

from platforms.base import Platform


class MacPlatform(Platform):
    name = "mac"

    def default_data_root(self):
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support")

    def home_folder(self, kind):
        return os.path.join(os.path.expanduser("~"), {"videos": "Movies"}.get(kind, kind.title()))
