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

_ROOT = Path(__file__).resolve().parents[2]
_CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
for _p in (_ROOT / "mqtt", _ROOT / "installer", _CONTRACTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lazarillo_topics import (  # noqa: E402
    BRIDGE_AVAILABILITY, ONLINE, valid_publish_topic, topic_match)
from zones_plan import validate_plan  # noqa: E402
from ha_discovery import plan_discovery, dumps  # noqa: E402
from identifiers import SCHEMA_PRODUCT  # noqa: E402, contrato unico de schemas
from installer import validate_config as validate_product_config  # noqa: E402

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
SCHEMA = SCHEMA_PRODUCT
EVIDENCE_LABELS = ("SIMULADO", "MEDIDO", "SIMULATED_CONFIGURATION_NOT_INSTALLATION")


def validate_config(cfg, base=None):
    """Rechaza (ValueError) cualquier config que no sea comisionable.

    Usa EXACTAMENTE el validador del instalador (mismo contrato que la entrada
    de producto): esquema/unidades/frame/evidencia/plano/anclas/geometría/
    zone_nodes/udp_sources/solver. ``base`` (directorio de la config) activa
    la comprobación de que el solver existe; sin base se omite SOLO esa
    comprobación de fichero (el resto es idéntico, paridad accept/reject).
    Devuelve el plano validado.
    """
    if not isinstance(cfg, dict):
        raise ValueError("config debe ser un objeto JSON")
    base_path = Path(base) if base is not None else Path.cwd()
    ok, reasons, _warnings, _report = validate_product_config(
        cfg, base_path, require_solver_file=base is not None)
    if not ok:
        raise ValueError("; ".join(reasons))
    return validate_plan(cfg.get("plan"))


def discovery_plan(cfg, prefix="homeassistant", base=None):
    """[(topic, payload_json, retain)] de comisionado: availability + zonas."""
    plan = validate_config(cfg, base=base)
    msgs = [(BRIDGE_AVAILABILITY, ONLINE, True)]
    for topic, payload in plan_discovery(plan, prefix):
        msgs.append((topic, dumps(payload), True))
    for topic, _, _ in msgs:
        if not valid_publish_topic(topic):
            raise ValueError(f"tópico de discovery inválido: {topic!r}")
    return msgs


def review_report(cfg, prefix="homeassistant", base=None):
    """Informe de revisión en seco: qué se publicaría, con etiquetas."""
    msgs = discovery_plan(cfg, prefix, base=base)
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
    cfg_path = Path(a.config)
    cfg = json.loads(cfg_path.read_text())
    base = cfg_path.resolve().parent
    if not a.publish:
        print(review_report(cfg, a.prefix, base=base))
        return 0
    msgs = discovery_plan(cfg, a.prefix, base=base)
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
