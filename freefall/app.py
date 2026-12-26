"""Entry point for the installed app. One exe plays both parts:
    Bubbl.exe            the voice steerer (starts the lens itself)
    Bubbl.exe --zoomer   OK Zoomer, the lens and bubble display
    Bubbl.exe --page     one window that Bubbl built from HTML (a clock, a timer, whatever was asked for)
    Bubbl.exe --testpad  Bubbl's Test Pad, a practice window ("Hey Bubbl, open the test pad")
    Bubbl.exe --webcam   the webcam window (hats, name tags, pictures that follow a face)
    Bubbl.exe --prompter the prompter window (a script that follows the voice)
    Bubbl.exe --version  prints the version (0.4.3 beta)
On a Mac the same parts are inside Bubbl.app, and two more that need the app's own Python:
    --bluetooth          connects or disconnects one Bluetooth device (platforms/mac/bluetooth.py)
    --permissions        prints what macOS allows a newly started Bubbl (platforms/mac/permissions.py)
    --selfcheck          looks whether everything is inside the app (tests/app_selfcheck.py)
    --tether             runs a test copy's lens for as long as the test lives (platforms/tether.py)
"""
import multiprocessing
import os
import sys

multiprocessing.freeze_support()                                           # a library's helper process must not start a second Bubbl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # magnifier.py lives one folder up in the repo

from mag import stage                                                      # before anything that reads the settings folder or the port
stage.live_beside()

if "--version" in sys.argv:
    from mag.base import BUBBL_LABEL
    print(f"Bubbl {BUBBL_LABEL}")
elif sys.argv[1:2] == ["--tether"]:
    from platforms import tether
    del sys.argv[1]
    tether.main()
elif sys.argv[1:2] == ["--bluetooth"]:
    from platforms.mac import bluetooth
    del sys.argv[1]
    exec(bluetooth._SWITCH)
elif sys.argv[1:2] == ["--permissions"]:
    import json
    from platforms.mac import permissions
    print(json.dumps(permissions.status()))
elif "--selfcheck" in sys.argv:
    import runpy
    sys.argv.remove("--selfcheck")
    runpy.run_path(os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "tests", "app_selfcheck.py"), run_name="__main__")
elif "--testpad" in sys.argv:
    import runpy
    sys.argv.remove("--testpad")
    pad = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "tests", "test_pad.py")
    sys.argv = [pad] + sys.argv[1:]                                        # the log file it writes to, if one was given
    runpy.run_path(pad, run_name="__main__")
elif "--webcam" in sys.argv:
    sys.argv.remove("--webcam")
    from mag import webcam_view
    code = webcam_view.main()
    os._exit(code)                                                         # a stuck camera driver must not keep it alive
elif "--prompter" in sys.argv:
    from mag import prompter_view
    os._exit(prompter_view.main())
elif "--page" in sys.argv:
    from mag import page_view
    os._exit(page_view.main())
elif "--zoomer" in sys.argv:
    sys.argv.remove("--zoomer")
    import magnifier
    magnifier.main()
else:
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        import aisetups                                                    # an app opened from Finder gets a short PATH: claude, node and blender would not be found
        os.environ["PATH"] = aisetups.search_path()
    if not any(a in sys.argv for a in ("--once", "--text", "-h", "--help")) and not stage.wait_for_turn():
        sys.exit(0)
    import freefall
    freefall.main()
