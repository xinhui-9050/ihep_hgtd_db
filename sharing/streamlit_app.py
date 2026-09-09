"""Cloud entrypoint: always read-only, never selected by a browser parameter."""
from pathlib import Path
import runpy

import matplotlib

matplotlib.use("Agg")
runpy.run_path(str(Path(__file__).with_name("app.py")), init_globals={"READ_ONLY": True})
