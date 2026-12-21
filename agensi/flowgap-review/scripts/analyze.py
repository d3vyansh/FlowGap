"""Development launcher. The package builder ships analyzer/offline.py directly."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[3] / "analyzer/offline.py"), run_name="__main__")
