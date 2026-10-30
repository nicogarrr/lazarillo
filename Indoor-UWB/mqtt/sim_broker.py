"""Broker MQTT SIMULADO, en proceso, para pruebas y demos locales.

Implementa lo mínimo con semántica MQTT: comodines '+' y '#', mensajes
retained (con borrado al publicar retained vacío) y entrega síncrona a los
suscriptores. NO tiene sockets, QoS, auth, sesiones persistentes, $SYS ni
last-will real. Nunca sustituye a un broker de verdad (Mosquitto, EMQX...):
sirve para probar el puente sin red, a €0 y de forma determinista.
"""
from lazarillo_topics import topic_match, valid_filter, valid_publish_topic


class SimBroker:
    def __init__(self):
        self._subs = []        # (SimClient, filtro, callback) en orden de llegada
        self._retained = {}    # tópico -> payload
        self.messages = []     # log de todo lo publicado: (cliente, tópico, payload, retain)

    def connect(self, name="sim"):
        return SimClient(self, name)

    # ---- internos (los llama SimClient) ----
    def _publish(self, client, topic, payload, retain):
        if not valid_publish_topic(topic):
            raise ValueError(f"tópico de publicación inválido: {topic!r}")
        if not isinstance(payload, str):
            raise ValueError("payload de texto requerido (JSON serializado)")
        if retain:
            if payload == "":
                self._retained.pop(topic, None)   # retained vacío = borrar
            else:
                self._retained[topic] = payload
        self.messages.append((client.name, topic, payload, retain))
        for sub_client, filt, cb in list(self._subs):
            if topic_match(filt, topic):
                cb(topic, payload)

    def _subscribe(self, client, filt, cb):
        if not valid_filter(filt):
            raise ValueError(f"filtro inválido: {filt!r}")
        entry = (client, filt, cb)
        self._subs.append(entry)
        for topic, payload in list(self._retained.items()):  # retained a suscriptores nuevos
            if topic_match(filt, topic):
                cb(topic, payload)
        return entry

    def _unsubscribe(self, client, filt):
        self._subs = [s for s in self._subs if not (s[0] is client and s[1] == filt)]

    def _disconnect(self, client):
        self._subs = [s for s in self._subs if s[0] is not client]

    # ---- inspección para tests ----
    def retained(self, topic):
        return self._retained.get(topic)

    def retained_topics(self):
        return sorted(self._retained)


class SimClient:
    """Vista de un cliente sobre el SimBroker; misma forma que necesita bridge.py:
    publish(topic, payload, retain=False) y subscribe(filtro, callback)."""

    def __init__(self, broker, name):
        self.broker = broker
        self.name = name
        self.connected = True

    def publish(self, topic, payload, retain=False):
        if not self.connected:
            raise RuntimeError("cliente desconectado")
        self.broker._publish(self, topic, payload, retain)

    def subscribe(self, filt, cb):
        if not self.connected:
            raise RuntimeError("cliente desconectado")
        return self.broker._subscribe(self, filt, cb)

    def unsubscribe(self, filt):
        self.broker._unsubscribe(self, filt)

    def close(self):
        self.connected = False
        self.broker._disconnect(self)
