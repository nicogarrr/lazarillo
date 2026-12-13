"""Contrato host de la pulsera BLE y productor simulado honesto (iter9).

Espejo en Python de la trama v1 de 20 bytes que ya parsea el kiosco
(``apps/lazarilloos/.../band/BleFrames.java`` + ``BandEvent.java``): misma
tabla de kinds/certezas/habitaciones/estados, mismos centinelas de ausencia
(0xFF/0xFFFF/0xFFFFFFFF -> None, nunca un 0 inventado) y mismo rechazo
fail-closed de cualquier valor fuera de rango. Si un lado cambia la tabla,
el vector dorado de ``test_ble_band.py`` debe cambiar en los dos.

Esto NO es un productor real: no hay pulsera ni firmware que emita estas
tramas todavia (el puente Android es diseno sin probar en hardware). El
unico productor de este modulo es simulado, nace apagado tras flag y cada
observacion que emite lleva ``source='bridge-sim'``, ``evidence=
'SIMULATED'`` y ``simulated=True`` para que ninguna aguas abajo pueda
confundirla con telemetria real. La observacion es advisory: no lleva
identidad de persona (tag_id no es una persona), no decide alarmas y la
certeza de caida es solo la que la fuente afirmo (NOT_INFERRED por
defecto; aqui nadie infiere una caida).
"""
import struct

SCHEMA = "lazarillo/ble-band/observation/1"
FRAME_LEN = 20
FRAME_VERSION = 1
_STRUCT = struct.Struct("<BBBBHBBIq")  # 20 B sin padding: ver BleFrames.java

KINDS = ("state", "zone_change", "battery", "fall", "button", "offline")
CERTAINTIES = ("NOT_INFERRED", "CANDIDATO", "OBSERVADO")
ROOMS = ("UNKNOWN", "dormitorio", "cama", "salon", "sofa", "bano", "cocina")
ZONE_STATES = ("unknown", "ok", "no_fix", "offline")
SOURCE_BLE = "bridge"
SOURCE_SIM = "bridge-sim"
EVIDENCE_SIMULATED = "SIMULATED"
EVIDENCE_UNVERIFIED = "UNVERIFIED_TRANSPORT"


def _index(table, value, campo):
    if value not in table:
        raise ValueError("%s fuera de tabla: %r" % (campo, value))
    return table.index(value)


def _opt_int(value, campo, lo, hi):
    if value is None:
        return None
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("%s fuera de %d-%d: %r" % (campo, lo, hi, value))
    return value


def validate_observation(obs):
    """Valida una observacion del contrato; devuelve copia normalizada.

    Fail-closed: esquema exacto, tablas cerradas, ausencia = None y
    coherencia fuente/evidencia (lo simulado no puede disfrazarse de real
    ni al reves). No anade campos: lo que la fuente no dijo sigue ausente.
    """
    if not isinstance(obs, dict):
        raise ValueError("observacion BLE: objeto requerido")
    if obs.get("schema") != SCHEMA:
        raise ValueError("observacion BLE: schema %r no soportado" % obs.get("schema"))
    kind = obs.get("kind")
    _index(KINDS, kind, "kind")
    certainty = obs.get("fall_certainty", "NOT_INFERRED")
    _index(CERTAINTIES, certainty, "fall_certainty")
    room = obs.get("room")
    if room is not None:
        _index(ROOMS, room, "room")
    zone_state = obs.get("zone_state")
    if zone_state is not None:
        _index(ZONE_STATES, zone_state, "zone_state")
    tag_id = _opt_int(obs.get("tag_id"), "tag_id", 0, 0xFFFE)
    battery = _opt_int(obs.get("band_battery"), "band_battery", 0, 100)
    seq = _opt_int(obs.get("seq"), "seq", 0, 0xFFFFFFFE)
    occurred = obs.get("occurred_at_utc_s")
    if type(occurred) is not int or occurred < 0:
        raise ValueError("occurred_at_utc_s entero >=0 requerido")
    source = obs.get("source")
    evidence = obs.get("evidence")
    simulated = obs.get("simulated")
    if source == SOURCE_SIM:
        if evidence != EVIDENCE_SIMULATED or simulated is not True:
            raise ValueError("bridge-sim exige evidence=SIMULATED y simulated=true")
    elif source == SOURCE_BLE:
        if evidence != EVIDENCE_UNVERIFIED or simulated is not False:
            raise ValueError("bridge exige evidence=UNVERIFIED_TRANSPORT y simulated=false")
    else:
        raise ValueError("source BLE desconocida: %r" % (source,))
    if obs.get("alarm_control", "NONE") != "NONE":
        raise ValueError("la pulsera no controla alarmas")
    if obs.get("person_association", "UNKNOWN") != "UNKNOWN":
        raise ValueError("tag_id no identifica a una persona")
    return {
        "schema": SCHEMA, "kind": kind, "tag_id": tag_id, "room": room,
        "zone_state": zone_state, "band_battery": battery,
        "fall_certainty": certainty, "seq": seq,
        "occurred_at_utc_s": occurred, "source": source,
        "evidence": evidence, "simulated": simulated,
        "alarm_control": "NONE", "person_association": "UNKNOWN",
    }


def parse_frame(frame):
    """Trama v1 de 20 B -> observacion (source=bridge, sin verificar).

    Espejo de BleFrames.parse: cualquier valor fuera de rango es error y
    la trama se descarta entera, nunca se repara.
    """
    if not isinstance(frame, (bytes, bytearray)) or len(frame) != FRAME_LEN:
        raise ValueError("trama BLE de %s bytes, esperaba %d"
                         % (len(frame) if hasattr(frame, "__len__") else "?", FRAME_LEN))
    (version, kind, certainty, batt, tag, room, zone_state, seq,
     occurred) = _STRUCT.unpack(bytes(frame))
    if version != FRAME_VERSION:
        raise ValueError("version de trama %d, solo se entiende la %d"
                         % (version, FRAME_VERSION))
    if kind >= len(KINDS):
        raise ValueError("kind desconocido: %d" % kind)
    if certainty >= len(CERTAINTIES):
        raise ValueError("certeza de caida desconocida: %d" % certainty)
    if batt != 0xFF and batt > 100:
        raise ValueError("bateria fuera de rango: %d" % batt)
    if room != 0xFF and room >= len(ROOMS):
        raise ValueError("habitacion desconocida: %d" % room)
    if zone_state != 0xFF and zone_state >= len(ZONE_STATES):
        raise ValueError("estado de zona desconocido: %d" % zone_state)
    if occurred < 0:
        raise ValueError("occurred_at negativo")
    return validate_observation({
        "schema": SCHEMA, "kind": KINDS[kind],
        "tag_id": None if tag == 0xFFFF else tag,
        "room": None if room == 0xFF else ROOMS[room],
        "zone_state": None if zone_state == 0xFF else ZONE_STATES[zone_state],
        "band_battery": None if batt == 0xFF else batt,
        "fall_certainty": CERTAINTIES[certainty],
        "seq": None if seq == 0xFFFFFFFF else seq,
        "occurred_at_utc_s": occurred, "source": SOURCE_BLE,
        "evidence": EVIDENCE_UNVERIFIED, "simulated": False,
    })


def build_frame(obs):
    """Observacion -> trama v1 (espejo de BleFrames.build; para tests/sim).

    Solo campos de la trama: source/evidence no viajan en el cable, asi que
    construir una trama no convierte lo simulado en real; quien la parsee
    la vera como bridge sin verificar y debe tratarla como tal.
    """
    o = validate_observation(obs)
    return _STRUCT.pack(
        FRAME_VERSION, _index(KINDS, o["kind"], "kind"),
        _index(CERTAINTIES, o["fall_certainty"], "fall_certainty"),
        0xFF if o["band_battery"] is None else o["band_battery"],
        0xFFFF if o["tag_id"] is None else o["tag_id"],
        0xFF if o["room"] is None else _index(ROOMS, o["room"], "room"),
        0xFF if o["zone_state"] is None else _index(ZONE_STATES, o["zone_state"], "zone_state"),
        0xFFFFFFFF if o["seq"] is None else o["seq"],
        o["occurred_at_utc_s"])


class SimulatedBleBandProducer:
    """Productor simulado tras flag: guion explicito, nada inventado.

    Nace apagado (``enabled=False``): producir con el flag apagado es un
    error ruidoso, no silencio que parezca ausencia de eventos. El guion
    es obligatorio y cada evento se re-etiqueta como simulado aunque el
    guion diga otra cosa: este productor no puede emitir telemetria real.
    """

    def __init__(self, script, enabled=False):
        if type(enabled) is not bool:
            raise ValueError("enabled debe ser bool")
        self.enabled = enabled
        self._script = list(script) if script else []

    def produce(self):
        """[(topic, observacion)] listos para Consumer.ingest, en orden."""
        if not self.enabled:
            raise ValueError(
                "productor BLE simulado apagado (ble_band_enabled=false): "
                "no se emite nada")
        if not self._script:
            raise ValueError("simulador BLE sin guion: no hay eventos que emitir")
        out = []
        for raw in self._script:
            obs = dict(raw)
            obs.update(schema=SCHEMA, source=SOURCE_SIM,
                       evidence=EVIDENCE_SIMULATED, simulated=True)
            obs = validate_observation(obs)
            if obs["tag_id"] is None:
                raise ValueError("evento simulado sin tag_id: identidad no se adivina")
            out.append(("lazarillo/band/%d/event" % obs["tag_id"], obs))
        return out

    @staticmethod
    def demo_morning(base_utc_s, tag_id=7):
        """Guion de ejemplo (espejo de SimulatedBandBridge.demoMorning).

        Todo es explicitamente simulado; el ultimo evento no lleva bateria
        para que la ausencia siga siendo None aguas abajo.
        """
        def ev(kind, room, zone_state, batt, seq, at):
            return {"kind": kind, "tag_id": tag_id, "room": room,
                    "zone_state": zone_state, "band_battery": batt,
                    "fall_certainty": "NOT_INFERRED", "seq": seq,
                    "occurred_at_utc_s": at}
        return [
            ev("state", "dormitorio", "ok", 78, 41, base_utc_s),
            ev("zone_change", "bano", "ok", None, 42, base_utc_s + 900),
            ev("zone_change", "cocina", "ok", None, 43, base_utc_s + 1800),
            ev("button", None, None, None, 44, base_utc_s + 3600),
            ev("zone_change", "UNKNOWN", "no_fix", None, 45, base_utc_s + 5400),
        ]
