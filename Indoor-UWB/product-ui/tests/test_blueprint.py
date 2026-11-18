#!/usr/bin/env python3
"""Blueprint de HA: estructura y guardas de contenido.

Si PyYAML está disponible se parsea de verdad; si no, chequeos de texto
(explícito por salida estándar, nunca un salto silencioso). La ejecución del
blueprint en un HA real queda NO PROBADA en ambos casos."""
import unittest
from pathlib import Path

BP = Path(__file__).resolve().parent.parent / "ha" / "blueprint_lazarillo_zona_ocupada.yaml"


class Blueprint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = BP.read_text(encoding="utf-8")

    def test_estructura_yaml(self):
        try:
            import yaml
        except ImportError:
            print("PyYAML no instalado: chequeos de texto (parseo YAML NO ejecutado)")
            for clave in ("blueprint:", "domain: automation", "input:", "trigger:", "action:"):
                self.assertIn(clave, self.text)
            return
        # HA define la etiqueta !input; para parsear aquí se acepta cualquier
        # etiqueta desconocida devolviendo su valor (no ejecuta nada).
        class HALoader(yaml.SafeLoader):
            pass
        HALoader.add_multi_constructor("!", lambda l, tag, n: l.construct_scalar(n))
        doc = yaml.load(self.text, Loader=HALoader)
        self.assertIn("blueprint", doc)
        self.assertEqual(doc["blueprint"]["domain"], "automation")
        for clave in ("zone_occupied", "wait_minutes", "notify_service"):
            self.assertIn(clave, doc["blueprint"]["input"])
        self.assertEqual(doc["trigger"][0]["platform"], "state")
        self.assertTrue(doc["action"][0]["service"].startswith("notify."))
        self.assertEqual(doc.get("mode"), "single")

    def test_guardas(self):
        # Nunca entidades de caída o vitales: Lazarillo no las mide (lección RuView).
        limpio = self.text.lower()
        for permitida in ("no detecta caídas", "sin detección de caídas",
                          "detección de caídas", "comprueba el panel"):
            limpio = limpio.replace(permitida, "")
        for prohibido in ("fall", "caída", "caida", "vital", "heart", "breath"):
            self.assertNotIn(prohibido, limpio)
        # Aviso informativo, sin claims clínicos, sin supresión de alarmas.
        self.assertIn("NO es monitorización médica", self.text)
        self.assertIn("NUNCA suprime", self.text)
        # El destinatario lo elige quien instala; no hay servicio fijo.
        self.assertNotIn("notify.mobile_app", self.text)
        # Inerte por diseño: nada se instala solo.
        self.assertIn("INERTE", self.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
