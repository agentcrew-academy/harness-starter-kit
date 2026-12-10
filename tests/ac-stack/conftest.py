# Lets pytest import _support the same way `python3 -m unittest discover -t tests/ac-stack` does.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
