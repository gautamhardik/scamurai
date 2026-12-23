"""The app object for platforms that import one instead of running `scamurai serve` (see docs/DEPLOY.md)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))  # works whether or not the package is installed

from scamurai.web.app import create_app  # noqa: E402

app = create_app()
