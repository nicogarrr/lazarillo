#!/usr/bin/env python3
"""Broker simulado: entrega, comodines, retained y borrado. [simulado]"""
import unittest
import _path  # noqa: F401
from sim_broker import SimBroker


class Entrega(unittest.TestCase):
    def setUp(self):
        self.b = SimBroker()
        self.a = self.b.connect("a")
        self.c = self.b.connect("c")

    def test_solo_suscriptores_que_casan(self):
        got = []
        self.c.subscribe("uwb/tag/+/status", lambda t, p: got.append((t, p)))
        self.a.publish("uwb/tag/1/status", "{}")
        self.a.publish("uwb/tag/1/diag", "{}")
        self.assertEqual(got, [("uwb/tag/1/status", "{}")])

    def test_comodin_almohadilla(self):
        got = []
        self.c.subscribe("lazarillo/#", lambda t, p: got.append(t))
        self.a.publish("lazarillo/bridge/availability", "online", retain=True)
        self.a.publish("otro/topic", "x")
        self.assertEqual(got, ["lazarillo/bridge/availability"])

    def test_publicar_con_comodin_falla(self):
        for bad in ("a/+/b", "a/#", ""):
            with self.assertRaises(ValueError, msg=bad):
                self.a.publish(bad, "x")

    def test_payload_no_texto_falla(self):
        with self.assertRaises(ValueError):
            self.a.publish("a/b", {"json": "sin serializar"})

    def test_unsubscribe(self):
        got = []
        self.c.subscribe("a/#", lambda t, p: got.append(t))
        self.a.publish("a/1", "x")
        self.c.unsubscribe("a/#")
        self.a.publish("a/2", "x")
        self.assertEqual(got, ["a/1"])

    def test_close_desconecta(self):
        got = []
        self.c.subscribe("a/#", lambda t, p: got.append(t))
        self.c.close()
        self.a.publish("a/1", "x")
        self.assertEqual(got, [])
        with self.assertRaises(RuntimeError):
            self.c.publish("a/1", "x")


class Retained(unittest.TestCase):
    def setUp(self):
        self.b = SimBroker()
        self.a = self.b.connect("a")

    def test_retained_a_suscriptor_tardio(self):
        self.a.publish("t/1", "v1", retain=True)
        got = []
        self.b.connect("c").subscribe("t/#", lambda t, p: got.append((t, p)))
        self.assertEqual(got, [("t/1", "v1")])

    def test_no_retained_no_se_guarda(self):
        self.a.publish("t/1", "v1")
        got = []
        self.b.connect("c").subscribe("t/#", lambda t, p: got.append(t))
        self.assertEqual(got, [])

    def test_retained_vacio_borra(self):
        self.a.publish("t/1", "v1", retain=True)
        self.a.publish("t/1", "", retain=True)
        self.assertIsNone(self.b.retained("t/1"))
        self.assertEqual(self.b.retained_topics(), [])
        got = []
        self.b.connect("c").subscribe("t/#", lambda t, p: got.append(t))
        self.assertEqual(got, [])

    def test_sobreescritura(self):
        self.a.publish("t/1", "v1", retain=True)
        self.a.publish("t/1", "v2", retain=True)
        self.assertEqual(self.b.retained("t/1"), "v2")


if __name__ == "__main__":
    unittest.main()
