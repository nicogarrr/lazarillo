#!/usr/bin/env python3
"""UI estática: marcador de simulación siempre visible, móvil-first, sin
recursos externos y sin claims clínicos. Chequeos de texto sobre el código
que se sirve [no es un test de navegador; render visual NO PROBADO]."""
import json
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / "ui"


def leer(name):
    return (UI / name).read_text(encoding="utf-8")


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
