"""Añade Indoor-UWB/mqtt al path sin depender del cwd."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mqtt"))
