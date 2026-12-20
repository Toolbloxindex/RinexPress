"""Run directly from a built source tree."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from rinexpress.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
