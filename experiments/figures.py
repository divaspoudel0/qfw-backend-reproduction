from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from repro import plots

if __name__ == "__main__":
    plots.build_all()
