"""ACL MQTT y configuración de broker local para Lazarillo.

Estado de evidencia: la evaluación de reglas está MEDIDA en tests host
(SIMULADO, contra la misma semántica de comodines que ``mqtt/lazarillo_topics``).
Los textos generados para Mosquitto son DISEÑO: NO PROBADO contra un broker
real; la puesta en marcha real necesita el despliegue local (Brecha 2/3) y
validación en la máquina de Nico con su autorización.

Modelo:
- Denegación por defecto. Las reglas se evalúan EN ORDEN y gana la primera
  que casa (principal, operación y filtro de tópico).
- ``allow`` es lo único exportable a ``acl_file`` de Mosquitto (que no
  expresa denegación explícita); el exportador rechaza reglas ``deny`` para
  no prometer una semántica que Mosquitto no cumple.
- Un tag solo puede publicar en SUS tópicos; ni siquiera lee los de otros.
- La CSI queda fuera de la autoridad de alarmas también en ACL: ningún
  principal CSI recibe permiso sobre ``ALERTAS_TOPIC`` (filtro canónico,
  definido en mqtt/lazarillo_topics.py; aquí no se copia el literal).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mqtt"))
from lazarillo_topics import (  # noqa: E402
    ALERTAS_TOPIC, topic_match, valid_filter, valid_publish_topic)

OPS = ("read", "write", "readwrite")
EFFECTS = ("allow", "deny")


class AclError(ValueError):
    pass


class AclRule:
    def __init__(self, principal, effect, op, topic_filter):
        if effect not in EFFECTS:
            raise AclError(f"efecto inválido {effect!r}")
        if op not in OPS:
            raise AclError(f"operación inválida {op!r}")
        if not valid_filter(topic_filter):
            raise AclError(f"filtro inválido {topic_filter!r}")
        if not isinstance(principal, str) or not principal:
            raise AclError("principal requerido")
        self.principal = principal
        self.effect = effect
        self.op = op
        self.filter = topic_filter

    def covers(self, op):
        return self.op == op or self.op == "readwrite"

    def __repr__(self):
        return f"AclRule({self.principal!r}, {self.effect}, {self.op}, {self.filter!r})"


def check(rules, principal, op, topic):
    """True si la primera regla que casa permite; False en cualquier otro caso."""
    if op == "write" and not valid_publish_topic(topic):
        return False
    for rule in rules:
        if rule.principal == principal and rule.covers(op) and topic_match(rule.filter, topic):
            return rule.effect == "allow"
    return False


def default_policy(tag_ids=(), puente="puente", ha="homeassistant", operador="operador", admin="admin", servicio="servicio"):
    """Política por defecto del despliegue local. Deny-by-default.

    - tag<N>: write solo en sus ``uwb/tag/<id>/status`` y ``.../diag``.
    - puente: read telemetría de tags; write ``lazarillo/#`` y ``homeassistant/#``.
    - homeassistant: read ``lazarillo/#``; write solo su ``homeassistant/status``.
    - servicio: read solo lo que el servicio en vivo se suscribe
      (uwb/tag/+/status y el legacy lazarillo/csi/+/activity); sin write.
    - operador: read todo; sin write (los comandos futuros requerirán rol mayor).
    - admin: readwrite ``#``.
    """
    rules = []
    for tag in tag_ids:
        rules.append(AclRule(f"tag{tag}", "allow", "write", f"uwb/tag/{tag}/status"))
        rules.append(AclRule(f"tag{tag}", "allow", "write", f"uwb/tag/{tag}/diag"))
    rules.append(AclRule(puente, "allow", "read", "uwb/tag/+/status"))
    rules.append(AclRule(puente, "allow", "read", "uwb/tag/+/diag"))
    rules.append(AclRule(puente, "allow", "write", "lazarillo/#"))
    rules.append(AclRule(puente, "allow", "write", "homeassistant/#"))
    rules.append(AclRule(ha, "allow", "read", "lazarillo/#"))
    rules.append(AclRule(ha, "allow", "write", "homeassistant/status"))
    rules.append(AclRule(servicio, "allow", "read", "uwb/tag/+/status"))
    rules.append(AclRule(servicio, "allow", "read", "lazarillo/csi/+/activity"))
    rules.append(AclRule(operador, "allow", "read", "#"))
    rules.append(AclRule(admin, "allow", "readwrite", "#"))
    return rules


# ---------- Exportadores Mosquitto (texto de DISEÑO, NO PROBADO en broker real) ----------

def acl_file_text(rules):
    """Genera el acl_file de Mosquitto. Rechaza reglas deny: Mosquitto no las expresa."""
    out = []
    current = None
    for rule in rules:
        if rule.effect != "allow":
            raise AclError("Mosquitto acl_file no expresa 'deny'; usa denegación por defecto")
        if rule.principal != current:
            out.append(f"user {rule.principal}")
            current = rule.principal
        if rule.op == "readwrite":
            out.append(f"topic read {rule.filter}")
            out.append(f"topic write {rule.filter}")
        else:
            out.append(f"topic {rule.op} {rule.filter}")
    return "\n".join(out) + "\n"


def parse_acl_file(text):
    """Lee un acl_file generado por acl_file_text (subconjunto: user + topic)."""
    rules = []
    principal = None
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if parts[0] == "user":
            principal = parts[1].strip()
        elif parts[0] == "topic" and principal is not None:
            op, filt = parts[1].split(None, 1)
            rules.append(AclRule(principal, "allow", op, filt.strip()))
        else:
            raise AclError(f"línea {n} fuera del subconjunto soportado: {line!r}")
    return rules


def mosquitto_conf_text(password_file="/etc/lazarillo/mosquitto/passwords",
                        acl_file="/etc/lazarillo/mosquitto/acl",
                        cafile="/etc/lazarillo/tls/ca.crt",
                        certfile="/etc/lazarillo/tls/server.crt",
                        keyfile="/etc/lazarillo/tls/server.key",
                        host="127.0.0.1", port=8883):
    """Config de broker local: TLS + contraseñas + ACL, solo loopback.

    DISEÑO NO PROBADO: validar contra el Mosquitto real en la máquina destino
    antes de darlo por desplegado.
    """
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise AclError(f"broker solo loopback: {host!r} rechazado")
    return (
        "# Lazarillo - broker MQTT local (GENERADO por security/mqtt_acl.py; DISEÑO NO PROBADO)\n"
        f"listener {port} {host}\n"
        "allow_anonymous false\n"
        f"password_file {password_file}\n"
        f"acl_file {acl_file}\n"
        f"cafile {cafile}\n"
        f"certfile {certfile}\n"
        f"keyfile {keyfile}\n"
        "tls_version tlsv1.3\n"
    )


PASSWORD_FILE_NOTES = (
    "El password_file se crea en la máquina destino con `mosquitto_passwd -c/-b` "
    "(herramienta externa, no ejecutada aquí). Las contraseñas se generan con "
    "security/auth.py (mint_token) y NUNCA se escriben en el repo. Ver docs/SEGURIDAD.md."
)
