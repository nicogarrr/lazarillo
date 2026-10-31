#!/usr/bin/env python3
"""Comisionado HA contra un broker MQTT REAL en loopback (127.0.0.1).

[MEDIDO local en sandbox] el transporte: discovery retained, suscriptor
tardío que recibe los retained, y el puente publicando estados que el HA
simulado convierte en entidades — todo por TCP de verdad. NO PROBADO:
Home Assistant real, auth/TLS del broker y cualquier red que no sea loopback.

Requiere: pip install amqtt paho-mqtt (€0). Si faltan, sale con código 2 y
lo dice en voz alta: este test nunca se salta en silencio; se ejecuta con
`bash run_tests.sh --with-live-broker`.
"""
import asyncio
import json
import sys
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for p in (_HERE.parents[1] / "mqtt", _HERE.parent / "ha"):
    sys.path.insert(0, str(p))

try:
    import paho.mqtt.client as mqtt
    from amqtt.broker import Broker
except ImportError as e:
    print(f"NO EJECUTADO: falta {e.name}; instala: pip install amqtt paho-mqtt")
    sys.exit(2)

from bridge import Bridge
from ha_sim import SimHA
from commissioning import discovery_plan, publish_plan, PahoLoopbackClient

PLAN = {"version": 1, "units": "m", "zones": [
    {"id": "salon", "name": "Salón", "polygon": [[0, 0], [4, 0], [4, 4], [0, 4]]}]}
PORT = 18884


def lanzar_broker():
    cfg = {"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{PORT}"}},
           "sys_interval": 0,
           "auth": {"allow-anonymous": True, "plugins": ["auth_anonymous"]}}
    ready = threading.Event()

    async def serve():
        b = Broker(cfg)
        await b.start()
        ready.set()
        await asyncio.Event().wait()

    threading.Thread(target=lambda: asyncio.run(serve()), daemon=True).start()
    if not ready.wait(10):
        print("FALLO: el broker local no arrancó en 10 s")
        sys.exit(1)


class Recorder:
    """Suscriptor paho que alimenta SimHA con TODO lo que llega (orden TCP)."""

    def __init__(self, ha):
        self.ha = ha
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="recorder")
        self.c.on_message = lambda c, u, m: ha.handle(m.topic, m.payload.decode("utf-8", "replace"))
        self.c.connect("127.0.0.1", PORT, 30)
        self.c.subscribe([("homeassistant/#", 0), ("lazarillo/#", 0)])
        self.c.loop_start()

    def close(self):
        self.c.loop_stop()
        self.c.disconnect()


def espera(cond, msg, timeout=8):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if cond():
            return
        time.sleep(0.05)
    print(f"FALLO: {msg}")
    sys.exit(1)


def main():
    lanzar_broker()

    # 1) Comisionado por TCP: los retained los recibe un suscriptor TARDÍO.
    cli = PahoLoopbackClient("127.0.0.1", PORT)
    publish_plan(discovery_plan({"schema": "lazarillo/product/1",
                                 "evidence": "SIMULATED_CONFIGURATION_NOT_INSTALLATION",
                                 "frame_id": "demo", "units": "m", "plan": PLAN,
                                 "anchors_m": {"0": [0, 0, 0]}, "max_age_ms": 500}), cli)
    time.sleep(0.5)  # que el broker procese los QoS0 antes de cerrar
    cli.close()
    tardio = []
    c2 = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tardio")
    c2.on_message = lambda c, u, m: tardio.append(m.topic)
    c2.connect("127.0.0.1", PORT, 30)
    c2.subscribe("homeassistant/#")
    c2.loop_start()
    # 1 zona -> 2 configs discovery; availability va por lazarillo/#, no por este filtro
    espera(lambda: len(tardio) >= 2, "el suscriptor tardío no recibió los discovery retained")
    c2.loop_stop(); c2.disconnect()
    print(f"ok comisionado: {len(tardio)} discovery retained entregados a suscriptor tardío")

    # 2) Puente + estados de tag por el broker real -> entidades del HA sim.
    ha = SimHA()
    rec = Recorder(ha)
    time.sleep(0.3)
    bridge = Bridge(PLAN)
    puente = PahoLoopbackClient("127.0.0.1", PORT, name="puente-test")
    bridge.attach(puente)
    time.sleep(0.5)  # SUBSCRIBE procesada por el broker antes de publicar el tag
    tag = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tag7")
    tag.connect("127.0.0.1", PORT, 30)
    tag.loop_start()
    tag.publish("uwb/tag/7/status", json.dumps(
        {"position": {"x": 1.5, "y": 2.5, "z": None}, "fix_valid": True, "seq": 1}))
    espera(lambda: ha.entity("sensor.lazarillo_tag7_position_x") is not None
           and ha.entity("sensor.lazarillo_tag7_position_x")["state"] == "1.5",
           "la entidad de posición no llegó con estado 1.5")
    espera(lambda: ha.entity("binary_sensor.lazarillo_zone_salon_occupied") is not None
           and ha.entity("binary_sensor.lazarillo_zone_salon_occupied")["state"] == "on",
           "la ocupación del salón no llegó a on")
    bridge.detach()
    espera(lambda: all(not e["available"] for e in ha.entities().values()),
           "availability offline no propagó a las entidades")
    tag.loop_stop(); tag.disconnect(); puente.close(); rec.close()
    print("ok puente: entidades, estados, ocupación y availability por broker real local")
    print("LIVE BROKER TEST: VERDE [MEDIDO local loopback; HA real NO PROBADO]")


if __name__ == "__main__":
    main()
