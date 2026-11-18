#!/usr/bin/env python3
"""Identificadores canónicos del contrato único de datos Lazarillo.

ANTES los IDs de esquema vivían como strings literales repetidos en varios
módulos (installer, product, service...): una copia podía divergir sin que
nadie lo notara. ESTE módulo es la única fuente de verdad. Los módulos
deben importar estas constantes, no reescribir el literal.

Es un módulo HOJA: 100% stdlib, sin red/egress y **sin importar nada de
`mqtt/`** (ese carril pertenece a otro agente). Los `$id` siguen la regla de
versionado de `contracts/CONTRATO_DATOS.md`: `lazarillo/<dominio>/<mensaje>/N`.
Un cambio incompatible añade una constante NUEVA (versión N+1); nunca se
reescribe el valor de una existente.
"""

import re

# ---------------------------------------------------------------------------
# IDs de esquema: valor EXACTO del `$id` en contracts/schemas/*.schema.json
# y de los campos `schema` de las configs de producto/servicio/snapshot.
# ---------------------------------------------------------------------------

SCHEMA_PRODUCT = 'lazarillo/product/1'
"""Config de producto offline, validada por installer.validate_config."""

SCHEMA_SERVICE = 'lazarillo/service/1'
"""Config del servicio en vivo, validada por service.validate_service_config."""

SCHEMA_SNAPSHOT = 'lazarillo/operator-snapshot/1'
"""Snapshot de operación entre backend y UI (product-ui/ha/snapshot.py)."""

SCHEMA_CSI_OBSERVATION = 'lazarillo/csi/observation/1'
"""Observación CSI canónica (schemas/csi-observation.schema.json)."""

SCHEMA_UWB_STATUS = 'lazarillo/uwb/tag_status/1'
"""Mensaje MQTT `uwb.tag.status` del firmware (schemas/uwb-tag-status.schema.json)."""

SCHEMA_UWB_WS = 'lazarillo/uwb/tag_ws/1'
"""Documento `/ws` y `/data` del tag (schemas/uwb-tag-ws.schema.json)."""

SCHEMA_FUSION_ALERT = 'lazarillo/fusion/fall_alert/1'
"""Salida `fusion.fall_alert` de la capa de fusión (schemas/fusion-fall-alert.schema.json)."""

SCHEMA_INSTALLER = 'lazarillo/installer/1'
"""Marcador de procedencia del instalador (`provenance.installer`)."""

SCHEMA_IDS = (
    SCHEMA_PRODUCT,
    SCHEMA_SERVICE,
    SCHEMA_SNAPSHOT,
    SCHEMA_CSI_OBSERVATION,
    SCHEMA_UWB_STATUS,
    SCHEMA_UWB_WS,
    SCHEMA_FUSION_ALERT,
    SCHEMA_INSTALLER,
)
"""Registro de todos los IDs canónicos. Sin duplicados: es contrato."""

SCHEMAS_BY_KIND = {
    'product': SCHEMA_PRODUCT,
    'service': SCHEMA_SERVICE,
    'snapshot': SCHEMA_SNAPSHOT,
    'csi_observation': SCHEMA_CSI_OBSERVATION,
    'uwb_status': SCHEMA_UWB_STATUS,
    'uwb_ws': SCHEMA_UWB_WS,
    'fusion_alert': SCHEMA_FUSION_ALERT,
    'installer': SCHEMA_INSTALLER,
}
"""Alias legible -> ID canónico, para `validate_schema_id(value, kind)`."""

_SCHEMA_ID_RE = re.compile(r'^lazarillo/(?:[a-z0-9_-]+/)+[0-9]+$')


def validate_schema_id(value, kind):
    """Devuelve True si `value` es el ID canónico de `kind`.

    `kind` admite tanto un alias de `SCHEMAS_BY_KIND` ('service', 'product'...)
    como el propio ID canónico, para poder escribir
    `validate_schema_id(cfg['schema'], SCHEMA_SERVICE)`.

    Lanza ValueError (fail-closed, como el resto del contrato) si el `kind` es
    desconocido, si `value` no tiene forma `lazarillo/<...>/<versión>` o si no
    coincide con el valor canónico. Nunca normaliza ni acepta variantes.
    """
    expected = SCHEMAS_BY_KIND.get(kind, kind)
    if expected not in SCHEMA_IDS:
        raise ValueError('kind de esquema desconocido: %r' % (kind,))
    if not isinstance(value, str) or not _SCHEMA_ID_RE.match(value):
        raise ValueError('ID de esquema mal formado: %r' % (value,))
    if value != expected:
        raise ValueError('ID de esquema incorrecto: %r (se requiere %r)'
                         % (value, expected))
    return True


# ---------------------------------------------------------------------------
# Etiquetas de evidencia.
#
# Regla del repo (contracts/CONTRATO_DATOS.md y
# Indoor-UWB/product-ui/ha/snapshot.py): TODA salida declara su procedencia y
# el marcador de simulación nunca se oculta. Las tres etiquetas BASE son las
# que admite el snapshot de operación; las CUALIFICADAS son la misma clase con
# el detalle que cada carril necesita. Ninguna cualificada afirma hardware
# real: SIMULATED_* es SIMULADO; MEASURED_* es MEDIDO *declarado por el
# operador* (no verificado en instalación); no existe atajo a "REAL".
# ---------------------------------------------------------------------------

EVIDENCE_SIMULADO = 'SIMULADO'
EVIDENCE_MEDIDO = 'MEDIDO'
EVIDENCE_MIXTO = 'MIXTO'

EVIDENCE_BASE_LABELS = (EVIDENCE_SIMULADO, EVIDENCE_MEDIDO, EVIDENCE_MIXTO)
EVIDENCE_LABELS = EVIDENCE_BASE_LABELS  # alias legible para los consumidores

EVIDENCE_SIMULATED_CONFIG = 'SIMULATED_CONFIGURATION_NOT_INSTALLATION'
EVIDENCE_MEASURED_GEOMETRY = 'MEASURED_GEOMETRY_NOT_INSTALLATION'
EVIDENCE_SIMULATED_SERVICE = 'SIMULATED_SERVICE_LOOPBACK_NOT_HARDWARE'
EVIDENCE_OFFLINE_REPLAY = 'OFFLINE_REPLAY_NOT_HARDWARE'
EVIDENCE_OFFLINE_ADVISORY = 'OFFLINE_REPLAY'

EVIDENCE_QUALIFIED_LABELS = (
    EVIDENCE_SIMULATED_CONFIG,
    EVIDENCE_MEASURED_GEOMETRY,
    EVIDENCE_SIMULATED_SERVICE,
    EVIDENCE_OFFLINE_REPLAY,
    EVIDENCE_OFFLINE_ADVISORY,
)

EVIDENCE_BASE_BY_QUALIFIED = {
    EVIDENCE_SIMULATED_CONFIG: EVIDENCE_SIMULADO,
    EVIDENCE_MEASURED_GEOMETRY: EVIDENCE_MEDIDO,
    EVIDENCE_SIMULATED_SERVICE: EVIDENCE_SIMULADO,
    EVIDENCE_OFFLINE_REPLAY: EVIDENCE_SIMULADO,
    EVIDENCE_OFFLINE_ADVISORY: EVIDENCE_SIMULADO,
}
"""Toda etiqueta cualificada se puede reducir a una base honesta."""


def evidence_kind(value):
    """Devuelve la etiqueta BASE (SIMULADO/MEDIDO/MIXTO) de `value`.

    Una etiqueta base se devuelve tal cual; una cualificada se reduce por
    `EVIDENCE_BASE_BY_QUALIFIED`. Cualquier otra se rechaza (fail-closed),
    para que una etiqueta inventada no se cuele como evidencia válida.
    """
    if value in EVIDENCE_BASE_LABELS:
        return value
    if value in EVIDENCE_BASE_BY_QUALIFIED:
        return EVIDENCE_BASE_BY_QUALIFIED[value]
    raise ValueError('etiqueta de evidencia desconocida: %r' % (value,))
