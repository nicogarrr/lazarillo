#!/usr/bin/env python3
"""UI estática: marcador de simulación siempre visible, móvil-first, sin
recursos externos y sin claims clínicos. Chequeos de texto sobre el código
que se sirve [no es un test de navegador; render visual NO PROBADO]."""
import json
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"
RAIZ = Path(__file__).resolve().parents[3]
IDENTIFIERS = RAIZ / "contracts" / "identifiers.py"


def leer(name):
    # UTF-8 explícito: el locale por defecto en Windows es cp1252 y rompe
    # los acentos del HTML/JS (los checks de texto son sensibles a ellos).
    return (UI / name).read_text(encoding="utf-8")


def schemas_del_contrato():
    """Carga contracts/identifiers.py y devuelve sus constantes SCHEMA_*.

    Se descubren por nombre en lugar de suponer un identificador concreto:
    el contrato es la unica fuente y aqui solo se comprueba que el JS no
    diverge de el.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("lz_identifiers", IDENTIFIERS)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return {k: v for k, v in vars(modulo).items()
            if k.startswith("SCHEMA") and isinstance(v, str)}


class Estatico(unittest.TestCase):
    def test_viewport_movil(self):
        self.assertIn('name="viewport"', leer("index.html"))
        self.assertIn("width=device-width", leer("index.html"))

    def test_banner_siempre_visible(self):
        html = leer("index.html")
        js = leer("app.js")
        css = leer("styles.css")
        self.assertIn('id="provenance-banner"', html)
        self.assertIn("sticky", css)  # fijo arriba
        # El JS nunca oculta el banner: ninguna línea que lo menciona toca display/visibility/hidden.
        for line in js.splitlines():
            if "provenance-banner" in line or "banner" in line:
                self.assertNotRegex(line, r"display\s*=\s*['\"]none|visibility|hidden")

    def test_sin_recursos_externos(self):
        for name in ("index.html", "styles.css", "app.js"):
            txt = leer(name)
            self.assertIsNone(re.search(r"https?://", txt), f"{name} referencia red externa")
            self.assertNotIn("cdn", txt.lower())

    def test_sin_claims_clinicos(self):
        html = leer("index.html")
        self.assertIn("no envía nada a nadie", html)
        self.assertNotIn("médic", html.lower().replace("no es monitorización médica", ""))
        self.assertNotIn("caída", html.lower())

    def test_fuente_solo_relativa(self):
        js = leer("app.js")
        self.assertIn('p.includes("://")', js)  # rechaza URLs absolutas
        self.assertNotIn("WebSocket", js)        # sin canales vivos en este prototipo

    def test_fixture_declara_simulacion(self):
        snap = json.loads(leer("demo_snapshot.json"))
        self.assertEqual(snap["evidence"], "SIMULADO")
        self.assertEqual(snap["schema"], "lazarillo/operator-snapshot/1")

    def test_ocupacion_sin_confirmar_visible(self):
        js = leer("app.js")
        self.assertIn("ocupación sin confirmar", js)  # UNKNOWN, no "ocupada" a ciegas
        self.assertIn("occupied === true", js)        # el resumen solo cuenta confirmadas

    def test_banner_error_si_procedencia_desconocida(self):
        # evidence fuera de catálogo -> banner de ERROR, nunca silencio
        self.assertIn("PROCEDENCIA DESCONOCIDA", leer("app.js"))

    def test_schema_snapshot_igual_al_contrato(self):
        # El JS mantiene su literal (no se toca JS), pero debe coincidir con
        # la definición única en contracts/identifiers.py (otro worktree).
        self.assertTrue(IDENTIFIERS.is_file(),
                        "falta contracts/identifiers.py: otro worktree debe crearlo")
        contrato = set(schemas_del_contrato().values())
        hallado = re.search(r'snap\.schema !== "([^"]+)"', leer("app.js"))
        self.assertIsNotNone(hallado, "app.js debe validar snap.schema contra un literal")
        self.assertIn(hallado[1], contrato,
                      f"el literal del JS {hallado[1]!r} no está en contracts/identifiers.py")

    def test_banner_no_ocultable(self):
        # REGLA DURA: ninguna ruta del JS puede ocultar el banner de procedencia.
        js = leer("app.js")
        prohibidos = (
            r"banner\.style\.(display|visibility)",
            r"banner\.style\s*=\s*[^;]*display",
            r"banner\.hidden\s*=",
            r"banner\.remove\(",
            r"classList\.(remove|toggle)\([^)]*banner",
            r"setAttribute\(\s*['\"]hidden",
            r"display\s*[:=]\s*['\"]none",
            r"visibility\s*[:=]\s*['\"]hidden",
        )
        for patron in prohibidos:
            self.assertIsNone(re.search(patron, js),
                              f"app.js podría ocultar el banner: {patron}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
