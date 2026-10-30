"""Autenticación y autorización del servicio local Lazarillo.

Estado de evidencia: MEDIDO únicamente en las pruebas host de
``tests/`` (stdlib, sin red). El modelo es DISEÑO; el servicio en vivo
(Brecha 2, ``Indoor-UWB/service/``) es quien lo enchufa. NO PROBADO
contra un servicio desplegado.

Decisiones de seguridad:
- El servicio solo escucha en loopback (guarda del piloto). ``require_loopback``
  lo hace fallar ruidosamente si alguien lo configura contra una IP externa.
- Los tokens NUNCA se guardan en claro: en disco solo SHA-256 del token.
  El fichero de tokens vive FUERA del repo (ver ``secretos.py``).
- Comparación con ``hmac.compare_digest`` (tiempo constante).
- Las credenciales no silencian invariantes: ningún rol puede marcar una
  caída como confirmada (la inferencia de caída es NOT_INFERRED), y la CSI
  nunca suprime alarmas. La autorización solo cubre operación, no verdad
  clínica.
"""
import hashlib
import hmac
import re
import secrets as _secrets
from pathlib import Path

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")
ROLES = ("admin", "operador", "dispositivo", "lectura")

# Acciones del futuro servicio local. Contrato con Indoor-UWB/service/:
# el servicio pide authorize(token, accion) antes de ejecutar cada operación.
_ACTIONS = {
    "admin": {"leer_estado", "ver_salud", "confirmar_evento", "escribir_config", "administrar_credenciales"},
    "operador": {"leer_estado", "ver_salud", "confirmar_evento"},
    "lectura": {"leer_estado", "ver_salud"},
    "dispositivo": {"publicar_telemetria"},
}

_PRINCIPAL_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
TOKEN_PREFIX = "lzr_"
TOKEN_BYTES = 24  # 192 bits: suficiente para uso local, MEDIDO solo como generación stdlib


class AuthError(ValueError):
    """Configuración o credencial inválida."""


def require_loopback(host):
    """Exige loopback. Cualquier otra bind address es AuthError (fail-closed)."""
    if host not in LOOPBACK_HOSTS:
        raise AuthError(f"servicio solo loopback: {host!r} rechazado")


def hash_token(token):
    if not isinstance(token, str) or len(token) < 16:
        raise AuthError("token demasiado corto o inválido")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_token():
    """Token nuevo en claro; se muestra UNA vez al operador y solo se guarda su hash."""
    return TOKEN_PREFIX + _secrets.token_hex(TOKEN_BYTES)


class TokenStore:
    """Fichero de tokens: líneas ``principal:rol:sha256hex(token)``.

    El fichero debe vivir fuera del repo con permisos 0600 (lo valida
    ``secretos.load_secret_file`` al cargarlo el servicio).
    """

    def __init__(self, path):
        self.path = Path(path)
        self._entries = {}
        if not self.path.is_file():
            raise AuthError(f"fichero de tokens inexistente: {self.path}")
        for n, line in enumerate(self.path.read_text().splitlines(), 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split(":")
            if len(parts) != 3:
                raise AuthError(f"línea {n}: formato principal:rol:hash esperado")
            principal, rol, digest = parts
            if not _PRINCIPAL_RE.match(principal):
                raise AuthError(f"línea {n}: principal inválido {principal!r}")
            if rol not in ROLES:
                raise AuthError(f"línea {n}: rol desconocido {rol!r}")
            if not _HASH_RE.match(digest):
                raise AuthError(f"línea {n}: hash sha256 inválido")
            if principal in self._entries:
                raise AuthError(f"línea {n}: principal duplicado {principal!r}")
            self._entries[principal] = (rol, digest)

    def authenticate(self, token):
        """Devuelve el principal si el token existe, None si no. Tiempo constante."""
        if not isinstance(token, str) or not token:
            return None
        try:
            digest = hash_token(token)
        except AuthError:
            return None
        found = None
        for principal, (_rol, stored) in self._entries.items():
            if hmac.compare_digest(digest, stored):
                found = principal  # no early-return: mantiene tiempo constante por entrada
        return found

    def role(self, principal):
        entry = self._entries.get(principal)
        return entry[0] if entry else None

    def authorize(self, token, action):
        """(principal, permitido). Token desconocido -> (None, False). Fail-closed."""
        principal = self.authenticate(token)
        if principal is None:
            return None, False
        return principal, authorize(self.role(principal), action)


def authorize(rol, action):
    """Matriz rol -> acción. Acción desconocida o rol desconocido: denegado."""
    return action in _ACTIONS.get(rol, set())


def mint_token(path, principal, rol):
    """Crea token nuevo, añade su hash al store (0600) y devuelve el token en claro.

    El valor devuelto se entrega al operador una vez y no se vuelve a guardar.
    """
    if rol not in ROLES:
        raise AuthError(f"rol desconocido {rol!r}")
    if not _PRINCIPAL_RE.match(principal):
        raise AuthError(f"principal inválido {principal!r}")
    token = generate_token()
    p = Path(path)
    with p.open("a") as f:
        f.write(f"{principal}:{rol}:{hash_token(token)}\n")
    p.chmod(0o600)
    return token
