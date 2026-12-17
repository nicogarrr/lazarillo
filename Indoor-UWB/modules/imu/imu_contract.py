#!/usr/bin/env python3
"""Validador y monitor del contrato IMU opcional de Lazarillo (v1).

Spec completa: Indoor-UWB/docs/CONTRATO_IMU.md.

Diseno (alineado con mqtt/uwb_data_collector.py y el firmware del tag):
- El IMU es OPCIONAL: el sistema funciona UWB-only si no hay IMU, sin errores.
- Dos tipos de mensaje en el topic `uwb/tag/<TAG_ID>/imu`:
    * `imu_features`: agregados de una ventana (p. ej. 1 s @ 100 Hz). Es el
      latido del sensor; su ausencia sostenida significa IMU perdido.
    * `imu_event`: evento de impacto candidato publicado en el momento
      (camino de baja latencia para la alarma candidata).
- Convenciones heredadas del status UWB: `seq`, `boot_id`, `utc_s`/`utc_ms`
  (utc_s=0 => reloj no sincronizado, NO se rechaza), unidades explicitas,
  null legitimo solo donde se indica, y NUNCA inventar un 0 cuando falta
  el dato. Tipos estrictos: bool no es int; NaN/Inf no son numeros.
- Todo lo que aqui se decide es [CONTRATO]: no afirma precision real de
  ningun sensor. Los umbrales de deteccion viven en la capa de fusion y en
  los tests simulados, no en este validador.

Stdlib only: este modulo debe poder portarse a MicroPython/C++ sin
dependencias (stack 0 EUR).
"""
import json
import math

# Version del contrato que implementa este modulo.
CONTRACT_VERSION = 1

# Tipos de mensaje reconocidos por el contrato v1.
TYPE_FEATURES = "imu_features"
TYPE_EVENT = "imu_event"

# Valores de evento reconocidos en v1.
EVENT_IMPACT = "impact_candidate"

# Constantes fisicas usadas solo para el monitor de deriva (bias).
G_NOMINAL = 9.81  # m/s2; el |a| en reposo debe rondar G [leido: fisica basica]


def _is_num(v):
    """Numero finito (bool no cuenta; NaN/Inf no cuentan)."""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _is_u32(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2**32


def _is_num_or_none(v):
    return v is None or _is_num(v)


class ImuMessage(object):
    """Mensaje IMU normalizado y validado. No construir a mano: usar
    `validate_imu_payload`."""

    __slots__ = ("mtype", "tag_id", "seq", "boot_id", "utc_s", "utc_ms",
                 "clock_synced", "fs_hz", "window_ms", "samples", "dropped",
                 "acc", "gyro", "still", "free_fall_ms", "impact_m_s2",
                 "temp_c", "event", "peak_m_s2", "free_fall_ms_before",
                 "raw")

    def __repr__(self):
        return "ImuMessage(%s tag=%s seq=%s boot=%s)" % (
            self.mtype, self.tag_id, self.seq, self.boot_id)


def _validate_common(data, msg):
    """Campos comunes a ambos tipos. Devuelve False si invalido."""
    # v: version del contrato. Obligatoria; una version desconocida se
    # rechaza entera (mejor silencio contado que interpretar mal).
    if data.get("v") != CONTRACT_VERSION:
        return False
    tag_id = data.get("tag_id", 0)
    if not isinstance(tag_id, int) or isinstance(tag_id, bool) \
            or not (-2**31 <= tag_id < 2**31):
        return False
    msg.tag_id = tag_id
    for k in ("seq", "boot_id"):
        val = data.get(k)
        if not _is_u32(val):
            return False
        setattr(msg, k, val)
    # utc_s: 0 = reloj no sincronizado (legitimo, se marca y sigue).
    utc_s = data.get("utc_s", 0)
    if not _is_u32(utc_s):
        return False
    utc_ms = data.get("utc_ms", 0)
    if not _is_u32(utc_ms) or utc_ms > 999:
        return False
    msg.utc_s = utc_s
    msg.utc_ms = utc_ms
    msg.clock_synced = utc_s > 1700000000  # mismo criterio que el firmware
    return True


def _validate_stats_block(blk, keys):
    """Bloque {mean_m, sd_m, max_m, min_m}: numeros finitos obligatorios
    salvo los listados en `keys` como anulables."""
    if not isinstance(blk, dict):
        return None
    out = {}
    for k in ("mean_m", "sd_m", "max_m", "min_m"):
        v = blk.get(k)
        if k in keys:
            if not _is_num_or_none(v):
                return None
        elif not _is_num(v):
            return None
        out[k] = v
    if out["sd_m"] is not None and out["sd_m"] < 0:
        return None
    return out


def validate_imu_payload(payload):
    """Valida un payload (str/bytes JSON o dict ya parseado) del topic IMU.

    Devuelve (ImuMessage, None) si es valido o (None, motivo:str) si no.
    Nunca lanza excepcion por contenido: un payload hostil solo cuenta como
    invalido. Campos desconocidos se ignoran (compatibilidad hacia v>1 en
    campos nuevos); una `v` desconocida se rechaza.
    """
    if isinstance(payload, (str, bytes)):
        try:
            data = json.loads(payload)
        except ValueError:
            return None, "json_roto"
    else:
        data = payload  # ya parseado (dict, lista, numero...)
    if not isinstance(data, dict):
        return None, "no_objeto"

    mtype = data.get("type")
    if mtype not in (TYPE_FEATURES, TYPE_EVENT):
        return None, "type_desconocido"

    # Unidades explicitas obligatorias (espejo del chequeo units=='m' del
    # collector: cm escritos como m darian magnitudes x100).
    units = data.get("units")
    if not isinstance(units, dict):
        return None, "units_ausentes"
    if units.get("acc") != "m/s2" or units.get("gyro") != "rad/s":
        return None, "units_incorrectas"

    msg = ImuMessage()
    msg.mtype = mtype
    msg.raw = None  # no retenemos el dict crudo: el consumidor no lo necesita
    if not _validate_common(data, msg):
        return None, "cabecera_invalida"

    if mtype == TYPE_FEATURES:
        fs_hz = data.get("fs_hz")
        window_ms = data.get("window_ms")
        samples = data.get("samples")
        dropped = data.get("dropped")
        if not (_is_num(fs_hz) and fs_hz > 0):
            return None, "fs_hz_invalido"
        if not (_is_num(window_ms) and 0 < window_ms <= 60000):
            return None, "window_ms_invalido"
        if not (_is_u32(samples) and samples > 0):
            return None, "samples_invalido"
        if not _is_u32(dropped):
            return None, "dropped_invalido"
        msg.fs_hz = float(fs_hz)
        msg.window_ms = float(window_ms)
        msg.samples = samples
        msg.dropped = dropped
        acc = _validate_stats_block(data.get("acc"), keys=())
        if acc is None:
            return None, "acc_invalido"
        gyro_blk = data.get("gyro")
        if gyro_blk is None:
            gyro = None  # giroscopo opcional (acelerometro solo es valido)
        else:
            gyro = _validate_stats_block(gyro_blk, keys=("mean_m", "min_m"))
            if gyro is None:
                return None, "gyro_invalido"
        msg.acc = acc
        msg.gyro = gyro
        still = data.get("still")
        if not isinstance(still, bool):
            return None, "still_invalido"
        msg.still = still
        # free_fall_ms: milisegundos de caida libre detectados en la ventana.
        ff = data.get("free_fall_ms", 0)
        if not (_is_num(ff) and 0 <= ff <= msg.window_ms):
            return None, "free_fall_ms_invalido"
        msg.free_fall_ms = float(ff)
        # impact_m_s2: pico |a| del mayor impacto de la ventana, o null.
        imp = data.get("impact_m_s2")
        if not _is_num_or_none(imp):
            return None, "impact_invalido"
        msg.impact_m_s2 = imp
        temp = data.get("temp_c")
        if not _is_num_or_none(temp):
            return None, "temp_invalida"
        msg.temp_c = temp
        msg.event = None
        msg.peak_m_s2 = None
        msg.free_fall_ms_before = None
    else:  # imu_event
        event = data.get("event")
        if event != EVENT_IMPACT:
            return None, "event_desconocido"
        peak = data.get("peak_m_s2")
        if not (_is_num(peak) and peak > 0):
            return None, "peak_invalido"
        ffb = data.get("free_fall_ms_before", 0)
        if not (_is_num(ffb) and ffb >= 0):
            return None, "ffb_invalido"
        msg.event = event
        msg.peak_m_s2 = float(peak)
        msg.free_fall_ms_before = float(ffb)
        # Campos de ventana no aplican al evento.
        msg.fs_hz = None
        msg.window_ms = None
        msg.samples = None
        msg.dropped = None
        msg.acc = None
        msg.gyro = None
        msg.still = None
        msg.free_fall_ms = None
        msg.impact_m_s2 = None
        msg.temp_c = None
    return msg, None


# --- Monitor de presencia, perdida y deriva -----------------------------

# Modos del monitor (los consume la capa de fusion):
MODO_DESCONOCIDO = "unknown"        # aun no sabemos si el tag lleva IMU
MODO_UWB_ONLY = "uwb_only"          # capability sensors.imu == false
MODO_IMU_OK = "imu_ok"              # features frescas
MODO_IMU_PERDIDO = "imu_lost"       # IMU esperado pero sin features frescas
MODO_IMU_BIAS = "imu_bias_suspect"  # features frescas pero deriva de bias

# Parametros del monitor [hipotesis de diseno, pendientes de hardware]:
TIMEOUT_VENTANAS = 2.5    # edad maxima de features = 2.5 x window_ms
BIAS_EMA_ALFA = 0.2       # EMA del |a| medio en reposo
BIAS_SOSPECHA_MS2 = 1.5   # |EMA - G| sostenida que marca deriva [hipotesis]
BIAS_RECUPERA_MS2 = 0.8   # histéresis de recuperacion [hipotesis]
BIAS_MIN_VENTANAS = 5     # ventanas quietas consecutivas para marcar/limpiar


class ImuMonitor(object):
    """Estado de salud del IMU de UN tag: presencia, frescura y deriva.

    - `note_capability(has_imu)`: del status UWB ("sensors":{"imu":bool}).
      False => uwb_only permanente (no esperamos mensajes IMU). True solo
      acorta la espera: los mensajes son la verdad de presencia.
    - `ingest_valid(msg, now_s)`: False si esta repetido o fuera de orden.
    - `mode(now_s)`: modo actual segun frescura/deriva.

    Reboots: un cambio de boot_id reinicia seq y la EMA (un boot nuevo no
    hereda bias). Huecos de seq dentro del mismo boot se cuentan.
    """

    def __init__(self):
        self.capability = None      # None/True/False (del status UWB)
        self.last_features_s = None
        self.last_window_ms = None
        self.last_seq = None
        self.last_boot = None
        self._previous_boots = []
        self.stale_payloads = 0
        self.lost_msgs = 0
        self.reboots = 0
        self.invalid_payloads = 0
        self._bias_ema = None
        self._bias_run = 0          # ventanas quietas consecutivas fuera/dentro
        self.bias_suspect = False
        self.events = []            # imu_event recientes (peak, ffb, t)
        self.last_still = None      # bool del ultimo features
        self.last_acc = None        # dict acc del ultimo features

    def note_capability(self, has_imu):
        if self.capability is None:
            self.capability = bool(has_imu)

    def ingest_valid(self, msg, now_s):
        """Ingesta un ImuMessage validado. `now_s` en segundos (reloj del
        consumidor; NUNCA se confia en utc_s para frescura: puede ir a 0).
        Devuelve True si se incorpora al estado; False si es tardio o repetido."""
        # No rejuvenecer el sensor con un duplicado ni con una entrega
        # tardia. El contrato usa una secuencia u32 por tag y por arranque,
        # compartida entre ventanas y eventos. Exactamente media vuelta es
        # ambigua. El historial de arranques es deliberadamente acotado.
        if self.last_boot is not None and msg.boot_id != self.last_boot:
            if msg.boot_id in self._previous_boots:
                self.stale_payloads += 1
                return False
            self._previous_boots.append(self.last_boot)
            del self._previous_boots[:-8]
            self.reboots += 1
            self.last_features_s = self.last_window_ms = None
            self.last_still = self.last_acc = None
            self._bias_ema = None
            self._bias_run = 0
            self.bias_suspect = False
            self.events = []
            self.last_seq = None
        self.last_boot = msg.boot_id
        if self.last_seq is not None:
            delta = (msg.seq - self.last_seq) % 2**32
            if not 0 < delta < 2**31:
                self.stale_payloads += 1
                return False
            self.lost_msgs += delta - 1
        self.last_seq = msg.seq
        if msg.mtype == TYPE_FEATURES:
            self.last_features_s = now_s
            self.last_window_ms = msg.window_ms
            self.last_still = msg.still
            self.last_acc = msg.acc
            self._update_bias(msg)
        else:
            self.events.append((now_s, msg.peak_m_s2,
                                msg.free_fall_ms_before))
            # Acotar el historial: 64 eventos recientes bastan para fusion.
            del self.events[:-64]
        if self.capability is None:
            self.capability = True  # los mensajes son la verdad de presencia
        return True

    def ingest_payload(self, payload, now_s):
        """Atajo: valida y, si valido, ingesta. Devuelve (ok, motivo)."""
        msg, why = validate_imu_payload(payload)
        if msg is None:
            self.invalid_payloads += 1
            return False, why
        if not self.ingest_valid(msg, now_s):
            return False, "stale_payload"
        return True, None

    def _update_bias(self, msg):
        """Deriva de bias: solo se estima en ventanas quietas sin impacto,
        donde |a| medio debe rondar G [leido]. Un bias de +b desplaza el
        |a| en reposo ~b; la sospecha inhabilita la puerta de caida libre
        (|a|<umbral dejaria de alcanzarse) pero NO la de pico de impacto."""
        if not msg.still or msg.impact_m_s2 is not None \
                or msg.free_fall_ms > 0:
            self._bias_run = 0
            return
        m = msg.acc["mean_m"]
        if self._bias_ema is None:
            self._bias_ema = m
        else:
            self._bias_ema += BIAS_EMA_ALFA * (m - self._bias_ema)
        err = abs(self._bias_ema - G_NOMINAL)
        if not self.bias_suspect and err > BIAS_SOSPECHA_MS2:
            self._bias_run += 1
            if self._bias_run >= BIAS_MIN_VENTANAS:
                self.bias_suspect = True
        elif self.bias_suspect and err < BIAS_RECUPERA_MS2:
            self._bias_run += 1
            if self._bias_run >= BIAS_MIN_VENTANAS:
                self.bias_suspect = False
        else:
            self._bias_run = 0

    def age_s(self, now_s):
        if self.last_features_s is None:
            return None
        return now_s - self.last_features_s

    def timeout_s(self):
        win = self.last_window_ms if self.last_window_ms else 1000.0
        return TIMEOUT_VENTANAS * win / 1000.0

    def mode(self, now_s):
        if self.capability is False:
            return MODO_UWB_ONLY
        age = self.age_s(now_s)
        if age is None:
            # capability True sin mensajes aun: a la espera del primer latido
            return MODO_DESCONOCIDO if self.capability else MODO_DESCONOCIDO
        if age > self.timeout_s():
            return MODO_IMU_PERDIDO
        if self.bias_suspect:
            return MODO_IMU_BIAS
        return MODO_IMU_OK

    def recent_events(self, now_s, max_age_s=5.0):
        return [e for e in self.events if now_s - e[0] <= max_age_s]
