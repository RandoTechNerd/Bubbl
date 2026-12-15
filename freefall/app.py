"""Entry point for the installed app. One exe plays both parts:
    FreeFall.exe            the voice steerer (starts the lens itself)
    FreeFall.exe --zoomer   OK Zoomer, the lens and bubble display
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # magnifier.py lives one folder up in the repo

if "--zoomer" in sys.argv:
    sys.argv.remove("--zoomer")
    import magnifier
    magnifier.main()
else:
    import freefall
    freefall.main()
