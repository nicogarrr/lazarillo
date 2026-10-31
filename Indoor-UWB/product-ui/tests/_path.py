"""Rutas de importación del carril sin depender del cwd."""
import sys
from pathlib import Path
_HERE = Path(__file__).resolve().parent
for p in (_HERE.parents[1] / "mqtt", _HERE.parent / "ha"):
    sp = str(p)
    if sp not in sys.path:
        sys.path.insert(0, sp)
