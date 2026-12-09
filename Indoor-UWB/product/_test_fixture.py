"""Fixtures de test: config sim con un solver falso SOLO para validacion.

El instalador comprueba que el fichero del solver existe; estos tests no
ejecutan Rust (no hay binario aqui). Los tests que si ejercitan refinamiento
de rangos usan `LAZARILLO_SOLVER` de verdad (modules/fusion/test_consumer.py).
"""
import atexit
import json
import tempfile
from pathlib import Path

from lazarillo import Product

HERE = Path(__file__).resolve().parent
_TEMP = []


def _cleanup():
    while _TEMP:
        _TEMP.pop().cleanup()


atexit.register(_cleanup)


def product_config(fake_solver=True):
    """Devuelve (config, ruta_config). Con fake_solver crea un dir temporal."""
    cfg = json.loads((HERE / 'config.sim.json').read_text())
    if not fake_solver:
        return cfg, HERE / 'config.sim.json'
    tmp = tempfile.TemporaryDirectory()
    _TEMP.append(tmp)
    d = Path(tmp.name)
    (d / 'solver-bin').write_text('')
    cfg['solver'] = 'solver-bin'
    path = d / 'config.json'
    path.write_text(json.dumps(cfg))
    return cfg, path


def make_product(fake_solver=True):
    cfg, path = product_config(fake_solver)
    return Product(cfg, path.resolve().parent)
