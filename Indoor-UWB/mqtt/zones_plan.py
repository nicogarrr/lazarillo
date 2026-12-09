"""Plan de zonas de Lazarillo: fachada compatible de ``zones_core``.

SIMULADO. La semantica (formato v1, metros, poligonos simples, borde
excluido, prioridad y franja ``z_min``/``z_max``) vive en UNA sola fuente:
``mqtt/zones_core.py``. Este modulo solo reexporta la API historica que usan
producto, HA, instalador y tests.

Campos opcionales documentados en ``zones_core``: ``name``, ``kind``,
``priority`` (desempata zonas anidadas; empate a la maxima -> None),
``z_min``/``z_max`` (solo filtra con ``z`` finita) e ``inhibits_fall``.

Sin inferencia automatica de zonas: los poligonos los define/registra el
usuario (a mano o desde un escaneo registrado, ver tools/scan-room).
"""
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from zones_core import is_finite, validate_plan, zone_at  # noqa: E402,F401

__all__ = ("is_finite", "validate_plan", "zone_at")
