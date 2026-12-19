"""Run the whole pipeline: generate -> clean -> KPIs -> forecast -> insights."""
import subprocess
import sys
from pathlib import Path

for step in ("generate", "clean", "kpis", "forecast", "insights"):
    subprocess.run([sys.executable, str(Path(__file__).parent / "src" / f"{step}.py")], check=True)
