#!/usr/bin/env python3
"""Comisionado de Home Assistant para Lazarillo (brecha 5 de docs/PRODUCTO_ESTADO.md).

Lo que hace:
1. Valida una configuración de producto (mismo esquema ``SCHEMA_PRODUCT`` de
   contracts/identifiers.py que config.sim.json) ANTES de anunciar nada: esquema, unidades, frame,
   etiqueta de evidencia, plano/zonas (validador compartido zones_plan de
   Indoor-UWB/mqtt, no una copia) y anclas finitas. Config inválida ->
   se rechaza; el comisionado nunca anuncia entidades desde datos sin validar.
2. Genera el plan de comisionado REUTILIZANDO mqtt/ha_discovery.py: mensajes
   discovery de zonas + availability del puente. Los tags los anuncia el
   puente al aparecer (identidad estable por id), no el comisionado.
3. Por defecto: REVISIÓN EN SECO. Imprime el informe y no publica nada.
4. --publish sim: publica en el broker simulado en proceso [SIMULADO].
   --publish mqtt --mqtt-host 127.0.0.1: publica en un broker MQTT real que
   escuche en loopback [MEDIDO local]. Cualquier host no loopback se
   rechaza: nunca el broker/HA real de Nico sin una orden suya explícita.

NO PROBADO contra una instalación real de Home Assistant: los payloads de
discovery se validan funcionalmente con ha_sim.SimHA [simulado] y el
transporte con un broker local real [medido en sandbox], pero HA no ha
parseado estas entidades. Eso queda para el comisionado en casa de Nico.
"""
import argparse
import json
import sys
from pathlib import Path

_MQTT = Path(__file__).resolve().parents[2] / "mqtt"
_CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
for _ruta in (_MQTT, _CONTRACTS):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))

from lazarillo_topics import (  # noqa: E402
    BRIDGE_AVAILABILITY, ONLINE, valid_publish_topic, topic_match)
from zones_plan import validate_plan, is_finite  # noqa: E402
from ha_discovery import plan_discovery, dumps  # noqa: E402
from identifiers import SCHEMA_PRODUCT  # noqa: E402, contrato unico de schemas

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
SCHEMA = SCHEMA_PRODUCT
EVIDENCE_LABELS = ("SIMULADO", "MEDIDO", "SIMULATED_CONFIGURATION_NOT_INSTALLATION")


def validate_config(cfg):
    """Rechaza (ValueError) cualquier config que no sea comisionable.

    No relanza la validación completa del entry offline (lazarillo.py): aquí
    se valida lo que el comisionado HA USA (plano, anclas como referencia de
    instalación, frame y evidencia), con la misma filosofía de rechazo.
    """
    if not isinstance(cfg, dict):
        raise ValueError("config debe ser un objeto JSON")
    if cfg.get("schema") != SCHEMA:
        raise ValueError(f"schema debe ser {SCHEMA!r}")
    if cfg.get("units") != "m":
        raise ValueError("units debe ser 'm' (el plano y HA hablan en metros)")
    if not isinstance(cfg.get("frame_id"), str) or not cfg["frame_id"]:
        raise ValueError("frame_id (cadena no vacía) requerido")
    ev = cfg.get("evidence")
    if not isinstance(ev, str) or not any(tag in ev for tag in ("SIMULADO", "MEDIDO", "SIMULATED")):
        raise ValueError("evidence debe etiquetar la procedencia (SIMULADO/MEDIDO/...)")
    plan = validate_plan(cfg.get("plan"))  # ValueError con detalle si el plano no vale
    anchors = cfg.get("anchors_m")
    if not isinstance(anchors, dict) or not anchors:
        raise ValueError("anchors_m (id -> [x,y,z]) requerido")
    for aid, p in anchors.items():
        if (not isinstance(p, list) or len(p) != 3
                or any(not is_finite(v) or abs(v) > 500 for v in p)):
            raise ValueError(f"ancla {aid!r}: [x,y,z] finitos |v|<=500 m requeridos")
    mag = cfg.get("max_age_ms")
    if not isinstance(mag, int) or isinstance(mag, bool) or mag <= 0:
        raise ValueError("max_age_ms entero positivo requerido")
    return plan


def discovery_plan(cfg, prefix="homeassistant"):
    """[(topic, payload_json, retain)] de comisionado: availability + zonas."""
    plan = validate_config(cfg)
    msgs = [(BRIDGE_AVAILABILITY, ONLINE, True)]
    for topic, payload in plan_discovery(plan, prefix):
        msgs.append((topic, dumps(payload), True))
    for topic, _, _ in msgs:
        if not valid_publish_topic(topic):
            raise ValueError(f"tópico de discovery inválido: {topic!r}")
    return msgs


def review_report(cfg, prefix="homeassistant"):
    """Informe de revisión en seco: qué se publicaría, con etiquetas."""
    msgs = discovery_plan(cfg, prefix)
    lines = [
        "REVISIÓN DE COMISIONADO HA (en seco: no se ha publicado nada)",
        f"  frame_id: {cfg['frame_id']}   evidence: {cfg['evidence']}",
        f"  zonas: {len(cfg['plan']['zones'])}   anclas: {len(cfg['anchors_m'])}",
        f"  mensajes retained a publicar: {len(msgs)} (1 availability + "
        f"{len(msgs) - 1} discovery de zona; los tags se anuncian al aparecer)",
        "  etiqueta: discovery [SIMULADO hasta que HA real lo parsee; NO PROBADO en HA]",
        "  tópicos:",
    ]
    lines += [f"    {t}  (retain={r})" for t, _, r in msgs]
    return "\n".join(lines)


class PahoLoopbackClient:
    """Adapter paho con la misma forma que SimClient (publish/subscribe).

    SOLO loopback: es la guardia del carril (no conectar el broker/HA de
    Nico). Requiere paho-mqtt instalado (pip install paho-mqtt, €0).
    """

    def __init__(self, host, port, name="lazarillo-commissioning", timeout_s=10):
        if host not in LOOPBACK_HOSTS:
            raise ValueError(
                f"solo se permite loopback {LOOPBACK_HOSTS}; host rechazado: {host!r}. "
                "Conectar al broker real de Nico necesita su orden explícita.")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("puerto 1..65535 requerido")
        import paho.mqtt.client as mqtt
        self._subs = []
        self._in_callback = False
        self._c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name)
        self._c.on_message = lambda c, u, m: self._dispatch(m.topic, m.payload.decode("utf-8", "replace"))
        self._c.connect(host, port, keepalive=30)
        self._c.loop_start()
        self._timeout = timeout_s

    def publish(self, topic, payload, retain=False):
        info = self._c.publish(topic, payload, retain=retain)
        if self._in_callback:
            # Dentro de un callback, el hilo de red de paho ES este hilo:
            # esperar aquí bloquearía el propio loop (deadlock). La
            # confirmación la da el flujo de la prueba que lee después.
            return
        info.wait_for_publish(timeout=self._timeout)
        if not info.is_published():
            raise RuntimeError(f"publicación no confirmada en {self._timeout}s: {topic}")

    def subscribe(self, filt, cb):
        self._subs.append((filt, cb))
        self._c.subscribe(filt)

    def _dispatch(self, topic, payload):
        self._in_callback = True
        try:
            for filt, cb in list(self._subs):
                if topic_match(filt, topic):
                    cb(topic, payload)
        finally:
            self._in_callback = False

    def close(self):
        self._c.loop_stop()
        self._c.disconnect()


def publish_plan(msgs, client):
    for topic, payload, retain in msgs:
        client.publish(topic, payload, retain=retain)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True, help="config de producto JSON a validar")
    ap.add_argument("--prefix", default="homeassistant", help="prefijo discovery de HA")
    ap.add_argument("--publish", choices=("sim", "mqtt"), help="sin flag: revisión en seco")
    ap.add_argument("--mqtt-host", default="127.0.0.1")
    ap.add_argument("--mqtt-port", type=int, default=1883)
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text())
    if not a.publish:
        print(review_report(cfg, a.prefix))
        return 0
    msgs = discovery_plan(cfg, a.prefix)
    if a.publish == "sim":
        from sim_broker import SimBroker
        broker = SimBroker()
        publish_plan(msgs, broker.connect("commissioning-sim"))
        print(f"PUBLICADO [SIMULADO, broker en proceso]: {len(msgs)} mensajes retained")
        return 0
    client = PahoLoopbackClient(a.mqtt_host, a.mqtt_port)
    try:
        publish_plan(msgs, client)
    finally:
        client.close()
    print(f"PUBLICADO [MEDIDO local, broker real en loopback {a.mqtt_host}:{a.mqtt_port}]: "
          f"{len(msgs)} mensajes retained. HA real: NO PROBADO.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
