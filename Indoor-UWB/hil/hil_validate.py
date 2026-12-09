#!/usr/bin/env python3
"""Arnes HIL UWB/CSI: valida capturas CSV/JSONL sin ejecutar hardware.

Comprueba, sobre ficheros ya capturados:
  - IDs de tag y ancla frente a una declaracion (anclas levantadas).
  - Timestamps parseables, monotonos y sin huecos por encima del umbral.
  - Unidades explicitas (m, ms, us) y valores fisicamente plausibles.
  - Frescura (fix_age_ms, cadencia MQTT/CSI) y huecos de secuencia/tiempo.
  - Verdad de terreno EXTERNA: error 2D/3D y residuo de distancias por ancla.

No abre MQTT, no habla con placas y no certifica precision. Un PASS solo
significa que la captura cumple el formato y los umbrales configurados; la
bondad de la verdad la declara el operador (ver docs/HIL-UWB.md).

Codigos de salida: 0 PASS, 1 hallazgos de validacion, 2 uso/IO/entrada ausente.
Solo stdlib (Python 3.8+).
"""
import argparse
import bisect
import csv
import json
import math
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone

FORMAT = "lazarillo-hil/1"
TRUTH_SOURCES = ("tape", "survey", "mocap", "external_vision", "other_external")
TRUTH_FORBIDDEN = ("solver", "uwb", "self", "fusion", "kalman")
FW_STATUS_RE = re.compile(r"^uwb/tag/(\d+)/status$")
ANCHOR_COL_RE = re.compile(r"^anchor_(\d+)_dist(_m)?$")

RANGE_COLUMNS = (
    "Tag_ID",
    "Timestamp_ms",
    "Anchor_ID",
    "Raw_Distance_m",
    "Filtered_Distance_m",
    "Signal_Power_dBm",
    "Anchor_Status",
)


class HarnessError(Exception):
    pass


@dataclass
class Options:
    max_gap_ms: float = 2000.0
    max_fix_age_ms: float = 500.0
    max_range_m: float = 100.0
    max_position_m: float = 1000.0
    truth_tolerance_m: float = 0.30
    range_tolerance_m: float = 0.50
    truth_bracket_s: float = 2.0
    naive_timezone: str = "utc"
    require_truth: bool = False
    require_all_anchors: bool = True
    min_anchors_fix: int = 3
    max_seq_gaps: int = 0
    max_gap_s: float = 5.0
    csi_max_gap_ms: float = 2000.0
    csi_max_age_s: float = 10.0
    csi_nodes: set = field(default_factory=set)
    now_s: float = None
    assume_units: str = None
    strict: bool = False


@dataclass
class Declarations:
    anchors: dict = field(default_factory=dict)
    tags: set = field(default_factory=set)
    frame: str = None
    source: str = None


@dataclass
class Report:
    name: str
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def fail(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    @property
    def ok(self):
        return not self.errors

    def as_dict(self):
        return {
            "name": self.name,
            "ok": self.ok,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "stats": self.stats,
        }


def _finite(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _as_float(value):
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _as_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        out = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return out


def _p95(values):
    if not values:
        return None
    ordered = sorted(values)
    idx = int(round(0.95 * (len(ordered) - 1)))
    return ordered[idx]


def _median(values):
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _round(value, digits=3):
    return None if value is None else round(float(value), digits)


def parse_time(value, naive_timezone="utc"):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        if naive_timezone == "local":
            dt = dt.astimezone()
        else:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def has_timezone(value):
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return False
    return dt.tzinfo is not None


def load_declarations(path):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise HarnessError("no se puede leer --anchors %s: %s" % (path, exc))
    except ValueError as exc:
        raise HarnessError("--anchors no es JSON valido: %s" % exc)
    if not isinstance(data, dict):
        raise HarnessError("--anchors debe ser un objeto JSON")

    raw = None
    if isinstance(data.get("anchors_m"), dict):
        raw = data["anchors_m"]
    elif isinstance(data.get("anchors"), dict):
        raw = data["anchors"]
    elif isinstance(data.get("anchors"), list):
        raw = {}
        for item in data["anchors"]:
            if isinstance(item, dict) and "id" in item:
                xyz = item.get("xyz_m")
                if xyz is None and all(k in item for k in ("x", "y", "z")):
                    xyz = [item["x"], item["y"], item["z"]]
                raw[str(item["id"])] = xyz
    if not isinstance(raw, dict) or not raw:
        raise HarnessError(
            "--anchors necesita 'anchors_m', 'anchors' (dict) o "
            "'anchors' (lista con id/xyz_m)"
        )

    anchors = {}
    for key, xyz in raw.items():
        anchor_id = str(key).strip()
        if not anchor_id:
            raise HarnessError("ancla con id vacio en --anchors")
        if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
            raise HarnessError("ancla %s sin xyz_m de 3 componentes" % anchor_id)
        point = tuple(_as_float(v) for v in xyz)
        if any(v is None for v in point):
            raise HarnessError("ancla %s con coordenada no finita" % anchor_id)
        anchors[anchor_id] = point

    tags = set()
    for item in data.get("tags") or []:
        tag = _as_int(item.get("id")) if isinstance(item, dict) else _as_int(item)
        if tag is None:
            raise HarnessError("tag invalido en --anchors: %r" % (item,))
        tags.add(tag)

    units = data.get("units")
    if units is not None and units != "m":
        raise HarnessError("--anchors declara units=%r; se exige 'm'" % units)
    return Declarations(
        anchors=anchors,
        tags=tags,
        frame=data.get("frame_id") or data.get("frame"),
        source=path,
    )


def load_truth(path, options, report):
    samples = []
    try:
        handle = open(path, encoding="utf-8-sig")
    except OSError as exc:
        raise HarnessError("no se puede leer --truth %s: %s" % (path, exc))
    with handle:
        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError as exc:
                report.fail("truth linea %d: JSON invalido (%s)" % (line_no, exc))
                continue
            if not isinstance(item, dict):
                report.fail("truth linea %d: no es un objeto JSON" % line_no)
                continue
            when = parse_time(item.get("t"))
            if when is None:
                report.fail(
                    "truth linea %d: 't' debe ser ISO 8601 con zona horaria"
                    % line_no
                )
                continue
            xyz = item.get("xyz_m")
            if not isinstance(xyz, (list, tuple)) or len(xyz) != 3:
                report.fail("truth linea %d: xyz_m debe tener 3 componentes" % line_no)
                continue
            point = tuple(_as_float(v) for v in xyz)
            if any(v is None for v in point):
                report.fail("truth linea %d: xyz_m no finito" % line_no)
                continue
            source = item.get("source")
            if source in TRUTH_FORBIDDEN:
                report.fail(
                    "truth linea %d: fuente %r no es independiente (prohibidas: %s)"
                    % (line_no, source, ", ".join(TRUTH_FORBIDDEN))
                )
                continue
            if source not in TRUTH_SOURCES:
                report.fail(
                    "truth linea %d: source debe ser una de %s"
                    % (line_no, ", ".join(TRUTH_SOURCES))
                )
                continue
            tol = _as_float(item.get("tolerance_m"))
            if tol is None or tol <= 0:
                report.fail("truth linea %d: tolerance_m positiva requerida" % line_no)
                continue
            samples.append((when, point, source, tol))
    if not samples:
        report.fail("truth sin muestras validas")
        return []
    samples.sort(key=lambda row: row[0])
    worst = max(row[3] for row in samples)
    if worst > options.truth_tolerance_m:
        report.fail(
            "truth declara tolerancia %.3f m > umbral %.3f m: no puede certificar "
            "ese umbral" % (worst, options.truth_tolerance_m)
        )
    report.stats["truth_samples"] = len(samples)
    report.stats["truth_source"] = sorted({row[2] for row in samples})
    report.stats["truth_tolerance_m_max"] = _round(worst)
    return samples


def _interpolate_truth(truth, when, bracket_s):
    if not truth:
        return None
    times = [row[0] for row in truth]
    pos = bisect.bisect_left(times, when)
    if pos < len(truth) and abs(times[pos] - when) <= 1e-6:
        return truth[pos][1]
    left = truth[pos - 1] if pos > 0 else None
    right = truth[pos] if pos < len(truth) else None
    if left and right and (right[0] - left[0]) <= bracket_s:
        span = right[0] - left[0]
        if span <= 0:
            return left[1]
        ratio = (when - left[0]) / span
        return tuple(
            left[1][i] + ratio * (right[1][i] - left[1][i]) for i in range(3)
        )
    nearest = None
    if left and abs(when - left[0]) <= bracket_s:
        nearest = left
    if right and abs(right[0] - when) <= bracket_s:
        if nearest is None or abs(when - right[0]) < abs(when - nearest[0]):
            nearest = right
    return nearest[1] if nearest else None


def _check_geometry(report, observations, truth, declarations, options, dim):
    aligned = 0
    pos_errors = []
    range_errors = []
    for when, tag, reported, distances in observations:
        expected = _interpolate_truth(truth, when, options.truth_bracket_s)
        if expected is None:
            continue
        aligned += 1
        if reported is not None:
            dx = reported[0] - expected[0]
            dy = reported[1] - expected[1]
            if dim == 3:
                dz = reported[2] - expected[2]
                pos_errors.append(math.sqrt(dx * dx + dy * dy + dz * dz))
            else:
                pos_errors.append(math.sqrt(dx * dx + dy * dy))
        for anchor_id, measured in distances.items():
            anchor = declarations.anchors.get(str(anchor_id))
            if anchor is None:
                continue
            dx = anchor[0] - expected[0]
            dy = anchor[1] - expected[1]
            dz = anchor[2] - expected[2]
            range_errors.append(abs(measured - math.sqrt(dx * dx + dy * dy + dz * dz)))

    report.stats["truth_aligned"] = aligned
    report.stats["truth_unaligned"] = len(observations) - aligned
    if aligned == 0:
        report.warn(
            "sin muestras alineables con la verdad (hueco > %.1f s o reloj distinto)"
            % options.truth_bracket_s
        )
    if pos_errors:
        rmse = math.sqrt(
            (sum(e * e for e in pos_errors) / len(pos_errors))
        )
        p95 = _p95(pos_errors)
        report.stats["position_error_rmse_m"] = _round(rmse)
        report.stats["position_error_p95_m"] = _round(p95)
        report.stats["position_error_max_m"] = _round(max(pos_errors))
        if p95 > options.truth_tolerance_m:
            report.fail(
                "posicion vs verdad: p95 %.3f m > %.3f m"
                % (p95, options.truth_tolerance_m)
            )
    if range_errors:
        p95 = _p95(range_errors)
        report.stats["range_residual_p95_m"] = _round(p95)
        report.stats["range_residual_max_m"] = _round(max(range_errors))
        if p95 > options.range_tolerance_m:
            report.fail(
                "distancias vs geometria+verdad: p95 %.3f m > %.3f m"
                % (p95, options.range_tolerance_m)
            )


def validate_ranges_csv(path, declarations, options):
    report = Report(name="ranges:%s" % os.path.basename(path))
    try:
        handle = open(path, encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise HarnessError("no se puede leer --ranges %s: %s" % (path, exc))
    with handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [col for col in RANGE_COLUMNS if col not in header]
        if missing:
            report.fail(
                "cabecera sin columnas requeridas: %s (unidades explicitas: _m/_ms)"
                % ", ".join(missing)
            )
            report.stats["header"] = header
            return report
        for col in header:
            if re.search(r"_(cm|mm|us|ns)$", col):
                report.fail(
                    "columna %s no usa las unidades SI del contrato (_m/_ms)" % col
                )

        rows = 0
        bad_times = 0
        bad_dist = 0
        bad_power = 0
        bad_status = 0
        unknown_anchors = set()
        unknown_tags = set()
        tags = set()
        anchors_seen = {}
        per_tag_times = {}
        per_pair_times = {}
        raw_filter_delta = []

        for line_no, row in enumerate(reader, 2):
            if None in row:
                report.fail("linea %d: columnas extra sin cabecera" % line_no)
                continue
            rows += 1
            tag = _as_int(row.get("Tag_ID"))
            anchor = _as_int(row.get("Anchor_ID"))
            when = _as_int(row.get("Timestamp_ms"))
            if tag is None or tag <= 0:
                report.fail("linea %d: Tag_ID invalido %r" % (line_no, row.get("Tag_ID")))
                continue
            if anchor is None or anchor <= 0:
                report.fail(
                    "linea %d: Anchor_ID invalido %r" % (line_no, row.get("Anchor_ID"))
                )
                continue
            if when is None or when < 0:
                bad_times += 1
                continue
            if declarations.tags and tag not in declarations.tags:
                unknown_tags.add(tag)
            if str(anchor) not in declarations.anchors:
                unknown_anchors.add(anchor)
            tags.add(tag)
            anchors_seen.setdefault(tag, set()).add(str(anchor))
            per_tag_times.setdefault(tag, []).append(when)
            per_pair_times.setdefault((tag, anchor), []).append(when)

            raw = _as_float(row.get("Raw_Distance_m"))
            filtered = _as_float(row.get("Filtered_Distance_m"))
            if raw is None or filtered is None:
                bad_dist += 1
            else:
                if raw < 0 or filtered < 0 or raw > options.max_range_m or filtered > options.max_range_m:
                    bad_dist += 1
                raw_filter_delta.append(abs(raw - filtered))

            power = _as_float(row.get("Signal_Power_dBm"))
            if power is None or not (-150.0 <= power <= 0.0):
                bad_power += 1

            status = _as_int(row.get("Anchor_Status"))
            if status is None or status != 1:
                bad_status += 1

        if rows == 0:
            report.fail("CSV sin filas de datos")
            return report
        if bad_times:
            report.fail("%d fila(s) con Timestamp_ms invalido o negativo" % bad_times)
        if bad_dist:
            report.fail(
                "%d fila(s) con distancia no finita, negativa o > %.1f m"
                % (bad_dist, options.max_range_m)
            )
        if bad_power:
            report.warn("%d fila(s) con potencia fuera de [-150, 0] dBm" % bad_power)
        if bad_status:
            report.warn("%d fila(s) con Anchor_Status != 1" % bad_status)
        if unknown_anchors:
            report.fail(
                "anclas no declaradas: %s"
                % ", ".join(str(a) for a in sorted(unknown_anchors))
            )
        if unknown_tags:
            report.fail(
                "tags no declarados: %s"
                % ", ".join(str(t) for t in sorted(unknown_tags))
            )

        for tag, times in per_tag_times.items():
            for prev, cur in zip(times, times[1:]):
                if cur < prev:
                    report.fail(
                        "tag %d: timestamp retrocede (%d -> %d ms)" % (tag, prev, cur)
                    )
                    break
            gaps = [b - a for a, b in zip(times, times[1:]) if b >= a]
            over = [g for g in gaps if g > options.max_gap_ms]
            if over:
                report.fail(
                    "tag %d: %d hueco(s) > %.0f ms (max %d ms)"
                    % (tag, len(over), options.max_gap_ms, max(over))
                )
            if declarations.anchors and options.require_all_anchors:
                missing = set(declarations.anchors) - anchors_seen.get(tag, set())
                if missing:
                    report.fail(
                        "tag %d sin respuestas de anclas declaradas: %s"
                        % (tag, ", ".join(sorted(missing)))
                    )

        for (tag, anchor), times in per_pair_times.items():
            gaps = [b - a for a, b in zip(times, times[1:]) if b >= a]
            over = [g for g in gaps if g > options.max_gap_ms]
            if over:
                report.fail(
                    "tag %d/ancla %d: %d hueco(s) > %.0f ms"
                    % (tag, anchor, len(over), options.max_gap_ms)
                )

        intervals = []
        for times in per_tag_times.values():
            intervals.extend(b - a for a, b in zip(times, times[1:]) if b >= a)
        median_ms = _median(intervals)
        if median_ms is not None:
            report.stats["median_interval_ms"] = _round(median_ms)
            if median_ms < 1.0:
                report.warn(
                    "intervalo mediano %.3f: la columna dice _ms; revisa si son us"
                    % median_ms
                )
            if median_ms > 60000.0:
                report.warn(
                    "intervalo mediano %.0f ms: revisa si Timestamp_ms son segundos"
                    % median_ms
                )
        if raw_filter_delta:
            delta_p95 = _p95(raw_filter_delta)
            report.stats["raw_vs_filtered_p95_m"] = _round(delta_p95)
            if delta_p95 > 5.0:
                report.warn(
                    "raw vs filtered p95 %.2f m: filtro sospechoso" % delta_p95
                )

        report.stats.update(
            {
                "rows": rows,
                "tags": sorted(tags),
                "anchors_declared": sorted(declarations.anchors),
                "anchors_seen": sorted(
                    {a for seen in anchors_seen.values() for a in seen}, key=int
                ),
                "gap_threshold_ms": options.max_gap_ms,
                "status_bad_rows": bad_status,
            }
        )
    return report


def validate_positions_csv(path, declarations, truth, options):
    report = Report(name="positions:%s" % os.path.basename(path))
    try:
        handle = open(path, encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise HarnessError("no se puede leer --positions %s: %s" % (path, exc))
    with handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        required = ("timestamp", "tag_id", "x", "y")
        missing = [col for col in required if col not in header]
        if missing:
            report.fail("cabecera sin columnas requeridas: %s" % ", ".join(missing))
            return report
        distance_cols = {}
        for col in header:
            match = ANCHOR_COL_RE.match(col)
            if match:
                distance_cols[col] = match.group(1)
        if not distance_cols:
            report.fail("sin columnas anchor_<id>_dist")
        unsuffixed = [col for col in distance_cols if not col.endswith("_m")]
        if options.assume_units not in (None, "m"):
            report.fail("--assume-units solo admite 'm'")
        elif unsuffixed and options.assume_units is None:
            report.fail(
                "unidades no declaradas: usa columnas *_m o --assume-units m "
                "(no se asume en silencio)"
            )
        elif unsuffixed:
            report.warn(
                "columnas *_dist sin sufijo de unidad; se usa --assume-units m"
            )

        rows = 0
        tags = set()
        unknown_tags = set()
        unknown_anchors = set()
        per_tag_times = {}
        observations = []
        zero_distances = 0
        distance_values = 0
        bad_rows = 0
        naive_times = 0

        for line_no, row in enumerate(reader, 2):
            if None in row:
                report.fail("linea %d: columnas extra sin cabecera" % line_no)
                continue
            rows += 1
            tag = _as_int(row.get("tag_id"))
            when = parse_time(row.get("timestamp"), options.naive_timezone)
            if when is not None and not has_timezone(row.get("timestamp")):
                naive_times += 1
            x = _as_float(row.get("x"))
            y = _as_float(row.get("y"))
            if tag is None or tag <= 0 or when is None or x is None or y is None:
                bad_rows += 1
                continue
            if abs(x) > options.max_position_m or abs(y) > options.max_position_m:
                report.fail("linea %d: posicion fuera de rango" % line_no)
                continue
            if declarations.tags and tag not in declarations.tags:
                unknown_tags.add(tag)
            tags.add(tag)
            per_tag_times.setdefault(tag, []).append(when)
            distances = {}
            for col, anchor_id in distance_cols.items():
                value = _as_float(row.get(col))
                if value is None:
                    report.fail("linea %d: %s no numerico" % (line_no, col))
                    continue
                if str(anchor_id) not in declarations.anchors:
                    unknown_anchors.add(anchor_id)
                    continue
                distance_values += 1
                if value == 0:
                    zero_distances += 1
                    continue
                if value < 0 or value > options.max_range_m:
                    report.fail(
                        "linea %d: %s fuera de [0, %.1f] m"
                        % (line_no, col, options.max_range_m)
                    )
                    continue
                distances[anchor_id] = value
            observations.append((when, tag, (x, y), distances))

        if rows == 0:
            report.fail("CSV sin filas de datos")
            return report
        if bad_rows:
            report.fail("%d fila(s) con tag, timestamp o x/y invalidos" % bad_rows)
        if unknown_tags:
            report.fail(
                "tags no declarados: %s"
                % ", ".join(str(t) for t in sorted(unknown_tags))
            )
        if unknown_anchors:
            report.fail(
                "columnas de anclas no declaradas: %s"
                % ", ".join(sorted(unknown_anchors))
            )
        if distance_values and zero_distances / distance_values > 0.2:
            report.warn(
                "%.0f%% de distancias son 0 (sin medida); revisa huecos"
                % (100.0 * zero_distances / distance_values)
            )
        if naive_times:
            report.warn(
                "%d timestamp(s) sin zona horaria; se interpretan como %s "
                "(--naive-timezone)"
                % (naive_times, options.naive_timezone)
            )
        for tag, times in per_tag_times.items():
            for prev, cur in zip(times, times[1:]):
                if cur < prev:
                    report.fail("tag %d: timestamp retrocede" % tag)
                    break
            gaps = [b - a for a, b in zip(times, times[1:]) if b >= a]
            over = [g for g in gaps if g * 1000.0 > options.max_gap_ms]
            if over:
                report.fail(
                    "tag %d: %d hueco(s) > %.0f ms"
                    % (tag, len(over), options.max_gap_ms)
                )

        report.stats.update(
            {
                "rows": rows,
                "tags": sorted(tags),
                "distance_columns": len(distance_cols),
                "naive_timestamps": naive_times,
                "naive_timezone": options.naive_timezone,
            }
        )
        if truth is None:
            if options.require_truth:
                report.fail("--require-truth: falta --truth independiente")
            else:
                report.warn(
                    "sin --truth: solo formato; no se valida exactitud "
                    "(un PASS aqui no es un PASS HIL)"
                )
        elif not truth:
            report.fail("--truth sin muestras validas: no hay verdad para validar")
        else:
            _check_geometry(
                report, observations, truth, declarations, options, dim=2
            )
    return report


def validate_mqtt_jsonl(path, declarations, truth, options):
    report = Report(name="mqtt:%s" % os.path.basename(path))
    try:
        handle = open(path, encoding="utf-8-sig")
    except OSError as exc:
        raise HarnessError("no se puede leer --mqtt %s: %s" % (path, exc))
    with handle:
        messages = 0
        skipped_topics = 0
        malformed = 0
        tags = set()
        unknown_tags = set()
        unknown_anchors = set()
        seen_anchors = set()
        stale = 0
        seq_gaps = 0
        state = {}
        observations = []
        wall_clock = 0
        no_clock = 0
        last_received = None
        last_wall = None
        received_gaps = 0
        low_anchor_cycles = 0
        missing_fix_age = 0
        without_distances = 0

        for line_no, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError as exc:
                report.fail("linea %d: JSON invalido (%s)" % (line_no, exc))
                malformed += 1
                continue
            if not isinstance(item, dict):
                report.fail("linea %d: no es un objeto JSON" % line_no)
                malformed += 1
                continue
            payload = item.get("payload")
            topic = item.get("topic")
            received = _as_float(item.get("received_s"))
            if not isinstance(payload, dict):
                if "tag_id" in item:
                    payload = item
                else:
                    report.fail("linea %d: falta payload" % line_no)
                    malformed += 1
                    continue
            match = FW_STATUS_RE.match(topic or "")
            if not match:
                if topic:
                    skipped_topics += 1
                    continue
                if "tag_id" not in payload:
                    report.fail("linea %d: sin topic ni tag_id" % line_no)
                    malformed += 1
                    continue
                payload_tag = _as_int(payload.get("tag_id"))
            else:
                payload_tag = int(match.group(1))
            messages += 1

            tag = _as_int(payload.get("tag_id"))
            if tag is None or tag <= 0:
                report.fail("linea %d: tag_id invalido" % line_no)
                continue
            if payload_tag is not None and payload_tag != tag:
                report.fail(
                    "linea %d: topic tag %s != payload tag %s"
                    % (line_no, payload_tag, tag)
                )
            if declarations.tags and tag not in declarations.tags:
                unknown_tags.add(tag)
            tags.add(tag)

            if payload.get("units") != "m":
                report.fail(
                    "linea %d: units=%r (se exige 'm')"
                    % (line_no, payload.get("units"))
                )
            fix_valid = payload.get("fix_valid")
            if not isinstance(fix_valid, bool):
                report.fail("linea %d: fix_valid debe ser booleano" % line_no)
                continue
            position = payload.get("position")
            reported = None
            if position is not None:
                if not isinstance(position, dict):
                    report.fail("linea %d: position no es objeto" % line_no)
                else:
                    xyz = tuple(_as_float(position.get(k)) for k in ("x", "y", "z"))
                    if all(v is not None for v in xyz):
                        if any(abs(v) > options.max_position_m for v in xyz):
                            report.fail("linea %d: position fuera de rango" % line_no)
                        else:
                            reported = xyz
                    elif fix_valid:
                        report.fail(
                            "linea %d: fix_valid con position no finita" % line_no
                        )
            elif fix_valid:
                report.fail("linea %d: fix_valid sin position" % line_no)

            seq = _as_int(payload.get("seq"))
            if seq is None or seq < 0:
                report.fail("linea %d: seq invalido" % line_no)
                continue
            boot = _as_int(payload.get("boot_id"))
            if boot is None:
                boot = 0
            entry = state.get(tag)
            if entry is not None and entry["boot"] == boot:
                if seq <= entry["seq"]:
                    report.fail(
                        "linea %d: seq no creciente para tag %d (%d -> %d)"
                        % (line_no, tag, entry["seq"], seq)
                    )
                elif seq > entry["seq"] + 1:
                    seq_gaps += 1
            elif entry is not None:
                report.warn(
                    "tag %d: boot_id cambia %s -> %s (seq se reinicia)"
                    % (tag, entry["boot"], boot)
                )
            stamp = _as_int(payload.get("timestamp_ms"))
            if stamp is not None:
                if stamp < 0:
                    report.fail("linea %d: timestamp_ms negativo" % line_no)
                elif (
                    entry is not None
                    and entry["boot"] == boot
                    and entry["stamp"] is not None
                ):
                    delta = stamp - entry["stamp"]
                    if delta < 0:
                        report.fail(
                            "linea %d: timestamp_ms retrocede para tag %d"
                            % (line_no, tag)
                        )
                    elif delta > options.max_gap_ms:
                        report.fail(
                            "linea %d: hueco de timestamp_ms %d > %.0f"
                            % (line_no, delta, options.max_gap_ms)
                        )
            state[tag] = {"boot": boot, "seq": seq, "stamp": stamp}

            fix_age = payload.get("fix_age_ms", "absent")
            if fix_age == "absent" or fix_age is None:
                if fix_valid:
                    missing_fix_age += 1
            else:
                age = _as_float(fix_age)
                if age is None or age < 0:
                    report.fail("linea %d: fix_age_ms invalido" % line_no)
                elif age > options.max_fix_age_ms:
                    stale += 1

            distances = {}
            raw_distances = payload.get("anchor_distances")
            if raw_distances is None:
                without_distances += 1
            if raw_distances is not None:
                if not isinstance(raw_distances, dict):
                    report.fail("linea %d: anchor_distances no es objeto" % line_no)
                else:
                    for key, value in raw_distances.items():
                        anchor_id = str(key)
                        if anchor_id not in declarations.anchors:
                            unknown_anchors.add(anchor_id)
                            continue
                        seen_anchors.add(anchor_id)
                        dist = _as_float(value)
                        if dist is None or dist < 0 or dist > options.max_range_m:
                            report.fail(
                                "linea %d: distancia invalida de ancla %s"
                                % (line_no, anchor_id)
                            )
                            continue
                        distances[anchor_id] = dist
            if fix_valid and distances and len(distances) < options.min_anchors_fix:
                low_anchor_cycles += 1
            for field_name in ("anchor_rssi", "anchor_fp"):
                values = payload.get(field_name)
                if values is None:
                    continue
                if not isinstance(values, dict):
                    report.fail("linea %d: %s no es objeto" % (line_no, field_name))
                    continue
                for key, value in values.items():
                    number = _as_float(value)
                    if number is None or not (-150.0 <= number <= 0.0):
                        report.warn(
                            "linea %d: %s[%s] fuera de [-150, 0] dBm"
                            % (line_no, field_name, key)
                        )

            if received is not None:
                if last_received is not None:
                    if received < last_received:
                        report.fail("linea %d: received_s retrocede" % line_no)
                    elif received - last_received > options.max_gap_s:
                        received_gaps += 1
                last_received = received

            when = None
            utc_s = _as_float(payload.get("utc_s"))
            utc_ms = _as_float(payload.get("utc_ms"))
            if utc_s is not None and utc_s > 1e9:
                when = utc_s + (utc_ms or 0.0) / 1000.0
                wall_clock += 1
            elif received is not None and received > 1e9:
                when = received
                wall_clock += 1
            else:
                no_clock += 1
            if when is not None:
                last_wall = when
                observations.append(
                    (when, tag, reported if fix_valid else None, distances)
                )

        if options.now_s is not None and last_wall is not None:
            age = options.now_s - last_wall
            if age < -1.0:
                report.fail("captura MQTT con reloj futuro (%.1f s)" % -age)
            elif age > options.max_gap_s:
                report.fail(
                    "captura MQTT vieja: ultimo mensaje hace %.1f s > %.1f s"
                    % (age, options.max_gap_s)
                )

        if messages == 0:
            report.fail("JSONL sin mensajes uwb/tag/<id>/status")
            return report
        if skipped_topics:
            report.warn("%d mensaje(s) de otros topicos ignorados" % skipped_topics)
        if malformed:
            report.fail("%d mensaje(s) mal formados" % malformed)
        if unknown_tags:
            report.fail(
                "tags no declarados: %s"
                % ", ".join(str(t) for t in sorted(unknown_tags))
            )
        if unknown_anchors:
            report.fail(
                "anclas no declaradas: %s" % ", ".join(sorted(unknown_anchors))
            )
        if declarations.anchors and options.require_all_anchors:
            missing = set(declarations.anchors) - seen_anchors
            if missing:
                report.fail(
                    "anclas declaradas sin ninguna distancia: %s"
                    % ", ".join(sorted(missing))
                )
        if seq_gaps > options.max_seq_gaps:
            report.fail(
                "%d hueco(s) de seq (max permitido %d)"
                % (seq_gaps, options.max_seq_gaps)
            )
        if stale:
            report.fail(
                "%d mensaje(s) con fix_age_ms > %.0f ms o dato viejo"
                % (stale, options.max_fix_age_ms)
            )
        if received_gaps:
            report.fail(
                "%d hueco(s) de received_s > %.1f s"
                % (received_gaps, options.max_gap_s)
            )
        if low_anchor_cycles:
            report.warn(
                "%d ciclo(s) con < %d anclas respondiendo"
                % (low_anchor_cycles, options.min_anchors_fix)
            )
        if missing_fix_age:
            report.fail(
                "%d mensaje(s) con fix_age_ms nulo y fix_valid" % missing_fix_age
            )
        if without_distances:
            report.warn(
                "%d mensaje(s) sin anchor_distances: no se validan anclas por ciclo"
                % without_distances
            )

        report.stats.update(
            {
                "messages": messages,
                "tags": sorted(tags),
                "anchors_seen": sorted(seen_anchors),
                "wall_clock_messages": wall_clock,
                "messages_without_wall_clock": no_clock,
                "max_fix_age_ms": options.max_fix_age_ms,
            }
        )
        if truth is None:
            if options.require_truth:
                report.fail("--require-truth: falta --truth independiente")
            else:
                report.warn(
                    "sin --truth: solo formato/frescura; no se valida exactitud"
                )
        elif not truth:
            report.fail("--truth sin muestras validas: no hay verdad para validar")
        elif wall_clock == 0:
            report.warn(
                "sin utc_s ni received_s epoch: no se puede alinear la verdad"
            )
        else:
            _check_geometry(
                report, observations, truth, declarations, options, dim=3
            )
    return report


def validate_csi_csv(path, options):
    report = Report(name="csi:%s" % os.path.basename(path))
    try:
        handle = open(path, encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise HarnessError("no se puede leer --csi %s: %s" % (path, exc))
    with handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [col for col in ("type", "local_timestamp", "data") if col not in header]
        if missing:
            report.fail(
                "cabecera CSI sin columnas requeridas: %s (local_timestamp en us)"
                % ", ".join(missing)
            )
            return report
        rows = 0
        non_data = 0
        bad_times = 0
        bad_data = 0
        nodes = set()
        per_node_times = {}
        per_node_sc = {}
        seq_state = {}
        seq_gaps = 0
        last_epoch_us = None

        for line_no, row in enumerate(reader, 2):
            if None in row:
                report.fail("linea %d: columnas extra sin cabecera" % line_no)
                continue
            if row.get("type") != "CSI_DATA":
                non_data += 1
                continue
            rows += 1
            node = (row.get("node_id") or row.get("mac") or "").strip()
            if not node:
                report.fail("linea %d: sin node_id ni mac" % line_no)
                continue
            if options.csi_nodes and node not in options.csi_nodes:
                report.fail("linea %d: nodo %s no declarado" % (line_no, node))
            nodes.add(node)
            stamp = _as_int(row.get("local_timestamp"))
            if stamp is None or stamp < 0:
                bad_times += 1
                continue
            per_node_times.setdefault(node, []).append(stamp)
            if stamp > 1e12:
                last_epoch_us = stamp if last_epoch_us is None else max(last_epoch_us, stamp)
            try:
                data = json.loads(row.get("data") or "")
            except ValueError:
                bad_data += 1
                continue
            if not isinstance(data, list) or len(data) < 2 or len(data) % 2:
                bad_data += 1
                continue
            if any(not _finite(v) for v in data):
                bad_data += 1
                continue
            if any(abs(float(v)) > 32768.0 for v in data):
                report.warn("linea %d: I/Q fuera de int16" % line_no)
            subcarriers = len(data) // 2
            previous = per_node_sc.get(node)
            if previous is None:
                per_node_sc[node] = subcarriers
            elif previous != subcarriers:
                report.fail(
                    "nodo %s: subportadoras cambian (%d -> %d)"
                    % (node, previous, subcarriers)
                )
            seq = _as_int(row.get("seq"))
            if seq is not None:
                previous_seq = seq_state.get(node)
                if previous_seq is not None and seq <= previous_seq:
                    report.fail("nodo %s: seq no creciente" % node)
                elif previous_seq is not None and seq > previous_seq + 1:
                    seq_gaps += 1
                seq_state[node] = seq

        if rows == 0:
            report.fail("CSI sin filas type=CSI_DATA")
            return report
        if non_data:
            report.stats["non_csi_rows"] = non_data
        if bad_times:
            report.fail("%d fila(s) con local_timestamp invalido" % bad_times)
        if bad_data:
            report.fail("%d fila(s) con data I/Q invalido" % bad_data)
        if seq_gaps > options.max_seq_gaps:
            report.fail(
                "%d hueco(s) de seq CSI (max %d)" % (seq_gaps, options.max_seq_gaps)
            )
        for node, times in per_node_times.items():
            for prev, cur in zip(times, times[1:]):
                if cur < prev:
                    report.fail("nodo %s: local_timestamp retrocede" % node)
                    break
            deltas = [b - a for a, b in zip(times, times[1:]) if b >= a]
            over = [d for d in deltas if d / 1000.0 > options.csi_max_gap_ms]
            if over:
                report.fail(
                    "nodo %s: %d hueco(s) > %.0f ms"
                    % (node, len(over), options.csi_max_gap_ms)
                )
            median_us = _median(deltas)
            if median_us is not None:
                if median_us < 1000.0:
                    report.warn(
                        "nodo %s: intervalo mediano %.0f us (< 1 ms); revisa unidades"
                        % (node, median_us)
                    )
                if median_us > 5000000.0:
                    report.warn(
                        "nodo %s: intervalo mediano %.0f us; captura con pausas"
                        % (node, median_us)
                    )
        if last_epoch_us is not None and options.now_s is not None:
            age = options.now_s - last_epoch_us / 1e6
            if age < -1.0:
                report.fail("CSI con timestamp futuro (%.1f s)" % -age)
            elif age > options.csi_max_age_s:
                report.fail(
                    "CSI viejo: ultimo frame hace %.1f s > %.1f s"
                    % (age, options.csi_max_age_s)
                )
            report.stats["csi_age_s"] = _round(age)
        elif last_epoch_us is not None:
            report.stats["csi_last_epoch_s"] = _round(last_epoch_us / 1e6)

        report.stats.update(
            {
                "frames": rows,
                "nodes": sorted(nodes),
                "subcarriers": per_node_sc,
                "timestamp_unit": "us",
                "gap_threshold_ms": options.csi_max_gap_ms,
            }
        )
    return report


def build_parser():
    parser = argparse.ArgumentParser(
        description="Valida capturas HIL UWB/CSI (CSV/JSONL) sin hardware."
    )
    parser.add_argument("--ranges", action="append", default=[], metavar="CSV")
    parser.add_argument("--positions", action="append", default=[], metavar="CSV")
    parser.add_argument("--mqtt", action="append", default=[], metavar="JSONL")
    parser.add_argument("--csi", action="append", default=[], metavar="CSV")
    parser.add_argument("--anchors", metavar="JSON")
    parser.add_argument("--truth", metavar="JSONL")
    parser.add_argument("--json-out", metavar="PATH")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--require-truth", action="store_true")
    parser.add_argument("--allow-missing-anchors", action="store_true")
    parser.add_argument("--assume-units", choices=("m",))
    parser.add_argument("--naive-timezone", choices=("utc", "local"), default="utc")
    parser.add_argument("--max-gap-ms", type=float, default=2000.0)
    parser.add_argument("--max-gap-s", type=float, default=5.0)
    parser.add_argument("--max-fix-age-ms", type=float, default=500.0)
    parser.add_argument("--max-range-m", type=float, default=100.0)
    parser.add_argument("--max-position-m", type=float, default=1000.0)
    parser.add_argument("--truth-tolerance-m", type=float, default=0.30)
    parser.add_argument("--range-tolerance-m", type=float, default=0.50)
    parser.add_argument("--truth-bracket-s", type=float, default=2.0)
    parser.add_argument("--min-anchors-fix", type=int, default=3)
    parser.add_argument("--max-seq-gaps", type=int, default=0)
    parser.add_argument("--csi-max-gap-ms", type=float, default=2000.0)
    parser.add_argument("--csi-max-age-s", type=float, default=10.0)
    parser.add_argument("--csi-node", action="append", default=[], metavar="ID")
    parser.add_argument("--now-s", type=float)
    return parser


def parse_options(args):
    if args.max_gap_ms <= 0 or args.max_gap_s <= 0 or args.max_fix_age_ms <= 0:
        raise HarnessError("los umbrales de hueco/frescura deben ser > 0")
    if args.truth_tolerance_m <= 0 or args.range_tolerance_m <= 0:
        raise HarnessError("las tolerancias deben ser > 0")
    if args.min_anchors_fix < 0 or args.max_seq_gaps < 0:
        raise HarnessError("--min-anchors-fix y --max-seq-gaps deben ser >= 0")
    return Options(
        max_gap_ms=args.max_gap_ms,
        max_fix_age_ms=args.max_fix_age_ms,
        max_range_m=args.max_range_m,
        max_position_m=args.max_position_m,
        truth_tolerance_m=args.truth_tolerance_m,
        range_tolerance_m=args.range_tolerance_m,
        truth_bracket_s=args.truth_bracket_s,
        naive_timezone=args.naive_timezone,
        require_truth=args.require_truth,
        require_all_anchors=not args.allow_missing_anchors,
        min_anchors_fix=args.min_anchors_fix,
        max_seq_gaps=args.max_seq_gaps,
        max_gap_s=args.max_gap_s,
        csi_max_gap_ms=args.csi_max_gap_ms,
        csi_max_age_s=args.csi_max_age_s,
        csi_nodes=set(args.csi_node),
        now_s=args.now_s,
        assume_units=args.assume_units,
        strict=args.strict,
    )


def run(args):
    options = parse_options(args)
    if not (args.ranges or args.positions or args.mqtt or args.csi):
        raise HarnessError(
            "indica al menos uno de --ranges, --positions, --mqtt o --csi"
        )
    needs_anchors = bool(args.ranges or args.positions or args.mqtt)
    if needs_anchors and not args.anchors:
        raise HarnessError(
            "--anchors es obligatorio para UWB (IDs y anclas declaradas)"
        )
    if args.require_truth and not args.truth:
        raise HarnessError("--require-truth exige --truth")
    declarations = (
        load_declarations(args.anchors)
        if args.anchors
        else Declarations()
    )
    if args.truth and not (args.positions or args.mqtt):
        raise HarnessError("--truth solo aplica a --positions o --mqtt")

    reports = []
    for path in args.ranges:
        reports.append(validate_ranges_csv(path, declarations, options))
    truth = None
    if args.truth:
        truth_report = Report(name="truth:%s" % os.path.basename(args.truth))
        truth = load_truth(args.truth, options, truth_report)
        reports.append(truth_report)
    for path in args.positions:
        reports.append(validate_positions_csv(path, declarations, truth, options))
    for path in args.mqtt:
        reports.append(validate_mqtt_jsonl(path, declarations, truth, options))
    for path in args.csi:
        reports.append(validate_csi_csv(path, options))

    if options.strict:
        for report in reports:
            if report.warnings:
                report.errors.extend("strict: %s" % w for w in report.warnings)

    counts = {"errors": sum(len(r.errors) for r in reports),
              "warnings": sum(len(r.warnings) for r in reports)}
    overall = counts["errors"] == 0
    if args.json_out:
        payload = {
            "format": FORMAT,
            "ok": overall,
            "anchors": args.anchors,
            "truth": args.truth,
            "reports": [r.as_dict() for r in reports],
        }
        try:
            with open(args.json_out, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        except OSError as exc:
            raise HarnessError("no se puede escribir --json-out: %s" % exc)

    for report in reports:
        print("[%s] %s" % ("PASS" if report.ok else "FAIL", report.name))
        for error in report.errors:
            print("  FAIL %s" % error)
        for warning in report.warnings:
            print("  WARN %s" % warning)
        if report.stats:
            print("  stats %s" % json.dumps(report.stats, ensure_ascii=False, sort_keys=True))
    print(
        "RESULTADO: %s (%d error(es), %d aviso(s))"
        % ("PASS" if overall else "FAIL", counts["errors"], counts["warnings"])
    )
    return 0 if overall else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except HarnessError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
