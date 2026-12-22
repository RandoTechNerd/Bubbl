"""Entry point for the installed app. One exe plays both parts:
    Bubbl.exe            the voice steerer (starts the lens itself)
    Bubbl.exe --zoomer   OK Zoomer, the lens and bubble display
    Bubbl.exe --page     one window that Bubbl built from HTML (a clock, a timer, whatever was asked for)
    Bubbl.exe --testpad  Bubbl's Test Pad, a practice window ("Hey Bubbl, open the test pad")
    Bubbl.exe --webcam   the webcam window (hats, name tags, pictures that follow a face)
    Bubbl.exe --prompter the prompter window (a script that follows the voice)
    Bubbl.exe --version  prints the version (0.4.3)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # magnifier.py lives one folder up in the repo

if "--version" in sys.argv:
    from mag.base import BUBBL_VERSION
    print(f"Bubbl {BUBBL_VERSION}")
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
    import freefall
    freefall.main()
