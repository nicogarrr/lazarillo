"""Tópicos MQTT de Lazarillo. Solo construye y valida cadenas: no abre conexiones.

Procedencia de cada familia:
- ``uwb/tag/<id>/status`` y ``uwb/tag/<id>/diag``: EXISTENTES, los publica el
  firmware real del tag [leído de Indoor-UWB/firmware/tag/uwb_tag/uwb_tag.ino].
- ``lazarillo/...``: NUEVOS, los publica el puente (bridge.py) en servidor
  [diseño; probado únicamente contra el broker simulado, sim_broker.py].
- ``homeassistant/...``: auto-discovery de Home Assistant
  [leído: doc MQTT discovery de HA y Indoor-UWB/modules/csi/docs/integrations/home-assistant.md].
- ``lazarillo/csi/<node>/activity``: hint de actividad CSI por nodo
  [leído: modules/fusion/consumer.py]. Solo construye/parsea: CSI NUNCA
  suprime alarmas.
- ``lazarillo/alertas``: canal de alertas a personas (expuesto para otros
  carriles; este módulo no publica ni decide alertas).
- ``lazarillo/band/<tag>/event``: observacion de pulsera BLE host
  (``modules/fusion/ble_band.py``). Hoy solo la emite el productor
  SIMULADO tras flag; no hay pulsera real. Advisory: nunca decide alarmas
  ni identifica a una persona.
"""
import re

# ---------- Existentes: los publica el firmware del tag ----------
def fw_status_topic(tag):
    """Estado JSON del tag (posición, sigma, fix...). Un mensaje por ciclo de ranging."""
    return f"uwb/tag/{tag}/status"

def fw_diag_topic(tag):
    """Diagnóstico crudo por ancla; solo existe si el firmware se compila con UWB_DIAG_RAW."""
    return f"uwb/tag/{tag}/diag"

FW_STATUS_FILTER = "uwb/tag/+/status"

# ---------- Nuevos: los publica el puente ----------
BRIDGE_AVAILABILITY = "lazarillo/bridge/availability"  # online/offline, retained (LWT con broker real)
ONLINE = "online"
OFFLINE = "offline"
UNKNOWN_ZONE = "UNKNOWN"

def tag_state_topic(tag):
    """JSON fino {x,y,z,zone,fix_valid,seq}; como mucho a state_hz; no retained."""
    return f"lazarillo/tag/{tag}/state"

def tag_zone_topic(tag):
    """Zona actual (id de zona o UNKNOWN); retained; solo al cambiar."""
    return f"lazarillo/tag/{tag}/zone"

def zone_occupied_topic(zone):
    """ON/OFF; retained."""
    return f"lazarillo/zone/{zone}/occupied"

def zone_occupancy_topic(zone):
    """JSON {"count": n, "tags": [...]}; retained."""
    return f"lazarillo/zone/{zone}/occupancy"

# ---------- CSI / alertas: builders para otros carriles (sin publicar) ----------
CSI_ACTIVITY_FILTER = "lazarillo/csi/+/activity"
ALERTAS_TOPIC = "lazarillo/alertas"
_CSI_NODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

def csi_activity_topic(node):
    """'lazarillo/csi/<node>/activity'; el mismo formato que consume fusion."""
    node = str(node)
    if not _CSI_NODE_RE.match(node):
        raise ValueError(f"node CSI inválido: {node!r}")
    return f"lazarillo/csi/{node}/activity"

def parse_csi_activity_topic(topic):
    """'lazarillo/csi/salon/activity' -> 'salon'; cualquier otra cosa -> None."""
    if not isinstance(topic, str):
        return None
    m = re.fullmatch(r"lazarillo/csi/([A-Za-z0-9_-]{1,64})/activity", topic)
    return m.group(1) if m else None

def parse_fw_status_topic(topic):
    """'uwb/tag/7/status' -> 7; cualquier otra cosa -> None."""
    parts = topic.split("/")
    if len(parts) == 4 and parts[0] == "uwb" and parts[1] == "tag" and parts[3] == "status" and parts[2].isdigit():
        return int(parts[2])
    return None

# ---------- Pulsera BLE host (advisory; hoy solo productor simulado) ----------
BAND_EVENT_FILTER = "lazarillo/band/+/event"

def band_event_topic(tag):
    """'lazarillo/band/7/event'; tag entero >=0 (la identidad no se adivina)."""
    if type(tag) is not int or tag < 0:
        raise ValueError(f"tag de pulsera invalido: {tag!r}")
    return f"lazarillo/band/{tag}/event"

def parse_band_event_topic(topic):
    """'lazarillo/band/7/event' -> 7; cualquier otra cosa -> None."""
    if not isinstance(topic, str):
        return None
    m = re.fullmatch(r"lazarillo/band/(\d+)/event", topic)
    return int(m.group(1)) if m else None

# ---------- Auto-discovery de Home Assistant ----------
def discovery_topic(component, node_id, object_id, prefix="homeassistant"):
    """<prefix>/<component>/<node_id>/<object_id>/config; se publica retained."""
    return f"{prefix}/{component}/{node_id}/{object_id}/config"

# ---------- Validación y comodines MQTT ----------
def valid_publish_topic(topic):
    """Un tópico de publicación no lleva comodines ni niveles vacíos extremos."""
    return (isinstance(topic, str) and topic and "+" not in topic and "#" not in topic
            and not topic.startswith("/") and not topic.endswith("/") and "//" not in topic
            and len(topic) <= 200)

def valid_filter(filt):
    """Filtro de suscripción: '#' solo al final y precedido de '/', '+' ocupa un nivel entero."""
    if not isinstance(filt, str) or not filt:
        return False
    levels = filt.split("/")
    for i, lv in enumerate(levels):
        if "#" in lv and (lv != "#" or i != len(levels) - 1):
            return False
        if "+" in lv and lv != "+":
            return False
    return True

def topic_match(filt, topic):
    """Reglas de comodines MQTT: '+' un nivel, '#' el resto (incluidos 0 niveles).

    Sin trato especial para '$SYS': el broker simulado no tiene tópicos de sistema.
    """
    if not valid_filter(filt):
        raise ValueError(f"filtro inválido: {filt!r}")
    fl = filt.split("/")
    tl = topic.split("/")
    for i, f in enumerate(fl):
        if f == "#":
            return True
        if i >= len(tl):
            return False
        if f != "+" and f != tl[i]:
            return False
    return len(tl) == len(fl)
