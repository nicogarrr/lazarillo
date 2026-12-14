#!/usr/bin/env python3
"""Instalador de configuración Lazarillo (brecha 1 de docs/PRODUCTO_ESTADO.md).

Genera y valida el JSON de configuración de Indoor-UWB/product/lazarillo.py a
partir de medidas reales del operador (anclas + plano) o del registro
manual de tools/scan-room con una escala medida. Contrato de aceptar/rechazar:
geometría medida, IDs/centros de ancla, marco/unidades, controles
independientes, residuos de escala y versión de configuración.

Nada de esto es evidencia de hardware: la geometría aceptada es
MEASURED_GEOMETRY_NOT_INSTALLATION (medida por el operador, no verificada en
una instalación real). Los umbrales geométricos son heurísticos de contrato
(SUPUESTO ajustable), no validación de precisión. La salida de scan-room es
SOLO REVISIÓN: jamás pasa a configuración sin baseline y controles medidos.

Sin red, sin sockets, sin escritura fuera de --out. No instala servicios ni
toca firmware (esas son otras brechas).
"""
import argparse
import ipaddress
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

# Reutiliza el validador de plan compartido (mqtt/zones_plan.py -> una sola
# fuente, mqtt/zones_core.py), el mismo que usa la entrada de producto y
# scan-room. No se reimplementa aquí.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'mqtt'))
# IDs de esquema y etiquetas de evidencia: unica fuente de verdad en contracts/.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'contracts'))
from zones_plan import validate_plan, is_finite  # noqa: E402
from identifiers import (  # noqa: E402
    SCHEMA_PRODUCT, SCHEMA_INSTALLER,
    EVIDENCE_SIMULATED_CONFIG, EVIDENCE_MEASURED_GEOMETRY,
)

# Aliases conservados por compatibilidad (tests y llamadores externos leen
# installer.SCHEMA / installer.EVIDENCE_*); los valores vienen de contracts/.
SCHEMA = SCHEMA_PRODUCT
INSTALLER_ID = SCHEMA_INSTALLER
EVIDENCE_SIM = EVIDENCE_SIMULATED_CONFIG
EVIDENCE_MEASURED = EVIDENCE_MEASURED_GEOMETRY
ALLOWED_EVIDENCE = (EVIDENCE_SIM, EVIDENCE_MEASURED)
_MODULES = str(Path(__file__).resolve().parents[1] / 'modules')
if _MODULES not in sys.path:
    sys.path.insert(0, _MODULES)
from espectre.espectre_motion import validate_devices as validate_espectre_devices

ALLOWED_KEYS = {'schema', 'evidence', 'frame_id', 'units', 'plan', 'anchors_m',
                'zone_nodes', 'udp_sources', 'max_age_ms', 'csi_max_age_ms',
                'solver_timeout_s', 'imu_enabled', 'espectre_devices',
                'network', 'solver', 'provenance', 'alerts', 'service'}

# Umbrales de contrato (heurísticos, SUPUESTO documentado; no miden precisión).
MIN_ANCHORS = 4          # multilateración 3D necesita >= 4 no coplanares
MAX_ANCHORS = 64
MIN_PAIR_M = 0.30        # centros de antena físicamente distintos
WARN_PAIR_M = 0.50
MIN_XY_TRIANGLE_M2 = 0.25  # proyección XY casi colineal -> geometría débil
MIN_Z_SPAN_M = 0.30      # anclas a la misma altura -> z no resoluble (lección del TFG)
MIN_TETRA_VOLUME_M3 = 0.01  # anclas en un plano INCLINADO -> z no resoluble aunque el span z pase
ABS_XY_MAX_M = 200.0     # límite de cordura para vivienda/pista indoor
Z_MAX_M = 10.0           # altura de centro de antena (mismo rango que scan-room)
DEFAULT_TOLERANCE_M = 0.05  # cinta/láser de obra; ajustable con --tolerance-m
SCALE_MIN, SCALE_MAX = 0.2, 5.0  # corrección de escala plausible desde escaneo
MAX_AGE_MS_RANGE = (1, 60000)
ID_RE = __import__('re').compile(r'^[A-Za-z0-9_-]{1,64}$')


class Reject(Exception):
    """Rechazo de contrato con una o varias razones."""


def _dist(a, b):
    return math.dist(a, b)


def _cross(u, v):
    return [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]


def _max_tetra_volume(pts):
    """Volumen máximo de tetraedro aproximado en O(n^2) (greedy: par más
    lejano, punto que maximiza área, punto que maximiza altura sobre ese
    plano). Cota inferior del máximo real: si ni este supera el umbral, las
    anclas son casi coplanares (incluido un plano INCLINADO, que los chequeos
    de span z y triángulo XY no detectan) y la z no es resoluble."""
    if len(pts) < 4:
        return 0.0
    dmax, pair = -1.0, (0, 1)
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            d = _dist(pts[i], pts[j])
            if d > dmax:
                dmax, pair = d, (i, j)
    a, b = pts[pair[0]], pts[pair[1]]
    ab = [b[k] - a[k] for k in range(3)]

    def area(c):
        ac = [c[k] - a[k] for k in range(3)]
        return math.sqrt(sum(x * x for x in _cross(ab, ac)))

    c = max(pts, key=area)
    n = _cross(ab, [c[k] - a[k] for k in range(3)])

    def vol(p):
        return abs(sum(n[k] * (p[k] - a[k]) for k in range(3))) / 6

    return max((vol(p) for p in pts), default=0.0)


def _anchor_geometry(anchors_m):
    """Métricas y problemas de geometría de anclas. Umbrales heurísticos."""
    reasons, warnings = [], []
    ids = list(anchors_m)
    pts = [anchors_m[i] for i in ids]
    if not MIN_ANCHORS <= len(pts) <= MAX_ANCHORS:
        reasons.append(f'anclas: se requieren {MIN_ANCHORS}..{MAX_ANCHORS}, recibidas {len(pts)}')
    min_pair = math.inf
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            min_pair = min(min_pair, _dist(pts[i], pts[j]))
    if len(pts) >= 2:
        if min_pair < MIN_PAIR_M:
            reasons.append(f'anclas casi coincidentes: par mínimo {min_pair:.3f} m < {MIN_PAIR_M} m')
        elif min_pair < WARN_PAIR_M:
            warnings.append(f'par de anclas a {min_pair:.3f} m (< {WARN_PAIR_M} m): verifica la medida')
    max_tri = 0.0
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            for k in range(j + 1, len(pts)):
                (x1, y1, _), (x2, y2, _), (x3, y3, _) = pts[i], pts[j], pts[k]
                max_tri = max(max_tri, abs((x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)) / 2)
    if len(pts) >= 3 and max_tri < MIN_XY_TRIANGLE_M2:
        reasons.append(f'proyección XY casi colineal: triángulo máximo {max_tri:.3f} m² < {MIN_XY_TRIANGLE_M2} m²')
    if pts:
        z_span = max(p[2] for p in pts) - min(p[2] for p in pts)
        if len(pts) >= MIN_ANCHORS and z_span < MIN_Z_SPAN_M:
            reasons.append(f'anclas a la misma altura: span z {z_span:.3f} m < {MIN_Z_SPAN_M} m; z no resoluble')
    else:
        z_span = 0.0
    tetra = _max_tetra_volume(pts)
    if len(pts) >= MIN_ANCHORS and tetra < MIN_TETRA_VOLUME_M3:
        reasons.append(f'anclas casi coplanares (plano posiblemente inclinado): volumen máximo de tetraedro '
                       f'{tetra:.4f} m^3 < {MIN_TETRA_VOLUME_M3} m^3; z no resoluble')
    metrics = {'min_pair_m': None if min_pair is math.inf else round(min_pair, 4),
               'max_xy_triangle_m2': round(max_tri, 4), 'z_span_m': round(z_span, 4),
               'max_tetra_volume_m3': round(_max_tetra_volume(pts), 4)}
    return reasons, warnings, metrics


def _check_anchors_value(anchors_m):
    reasons = []
    if not isinstance(anchors_m, dict):
        return ['anchors_m: objeto {"id": [x,y,z]} requerido'], []
    for k, v in anchors_m.items():
        if not isinstance(k, str) or not ID_RE.match(k):
            reasons.append(f'ancla: id inválido {k!r} ([A-Za-z0-9_-])')
            continue
        if (not isinstance(v, list) or len(v) != 3 or any(not is_finite(c) for c in v)
                or abs(v[0]) > ABS_XY_MAX_M or abs(v[1]) > ABS_XY_MAX_M
                or not 0 <= v[2] <= Z_MAX_M):
            reasons.append(f'ancla {k}: [x,y,z] finitos, |x|,|y|<= {ABS_XY_MAX_M:g} m y 0<=z<= {Z_MAX_M:g} m requeridos')
    return reasons, []


def _check_controls(anchors_m, controls, tolerance_m, distance_kind='3d'):
    """Residuos |medido - geometría| de distancias de control independientes.

    distance_kind '3d': recta entre centros de antena (build).
    'horizontal': distancia en planta, z excluida (import-scan: la cinta mide
    en el suelo y las alturas de antena son medidas directas)."""
    reasons, records = [], []
    for c in controls:
        pair = c['pair']
        if pair[0] not in anchors_m or pair[1] not in anchors_m:
            reasons.append(f'control {pair}: ancla desconocida')
            continue
        a, b = anchors_m[pair[0]], anchors_m[pair[1]]
        geom = math.hypot(a[0]-b[0], a[1]-b[1]) if distance_kind == 'horizontal' else _dist(a, b)
        residual = abs(c['measured_m'] - geom)
        records.append({'pair': list(pair), 'measured_m': c['measured_m'],
                        'geometry_m': round(geom, 4), 'residual_m': round(residual, 4)})
        if residual > tolerance_m:
            reasons.append(f'control {pair}: residuo {residual:.3f} m > tolerancia {tolerance_m} m')
    return reasons, records


def _norm_controls(raw):
    if not isinstance(raw, list) or not raw:
        raise Reject(['controles: lista no vacía de {"pair": ["A","B"], "measured_m": M} requerida'])
    out = []
    for c in raw:
        if (not isinstance(c, dict) or not isinstance(c.get('pair'), list) or len(c['pair']) != 2
                or any(not isinstance(p, str) for p in c['pair']) or c['pair'][0] == c['pair'][1]
                or not is_finite(c.get('measured_m')) or c['measured_m'] <= 0):
            raise Reject([f'control mal formado: {c!r}'])
        out.append({'pair': list(c['pair']), 'measured_m': float(c['measured_m'])})
    return out


def _check_zone_nodes(cfg):
    reasons = []
    zn = cfg.get('zone_nodes')
    if not isinstance(zn, dict):
        return ['zone_nodes: objeto requerido']
    zone_ids = {z['id'] for z in cfg['plan']['zones']}
    for node, zone in zn.items():
        if not isinstance(node, str) or not ID_RE.match(node):
            reasons.append(f'zone_nodes: id de nodo inválido {node!r}')
        if zone not in zone_ids:
            reasons.append(f'zone_nodes: nodo {node} apunta a zona inexistente {zone!r}')
    udp = cfg.get('udp_sources')
    if not isinstance(udp, dict):
        return reasons + ['udp_sources: objeto requerido']
    for node, ip in udp.items():
        if node not in zn:
            reasons.append(f'udp_sources: nodo {node} sin zona asignada en zone_nodes')
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            reasons.append(f'udp_sources: IP inválida {ip!r}')
            continue
        # Config offline: solo loopback. Direccionamiento vivo es de la brecha 2.
        if not addr.is_loopback:
            reasons.append(f'udp_sources: {ip} no es loopback; la config offline solo admite fuentes locales')
    return reasons


def _check_solver(cfg, base, require_solver_file=True):
    solver = cfg.get('solver')
    if not isinstance(solver, str) or not solver:
        return ['solver: ruta relativa requerida']
    p = Path(solver)
    if p.is_absolute():
        return ['solver: ruta absoluta no admitida (config portable)']
    if not require_solver_file:
        return []
    resolved = (base / p).resolve()
    if not resolved.is_file():
        return [f'solver: no existe {solver} (resuelto desde {base})']
    return []


def validate_config(cfg, base, require_solver_file=True):
    """Devuelve (accepted, reasons, warnings, report). No lanza por contrato.

    ``require_solver_file=False`` is for callers that cannot resolve a base
    directory (e.g. commissioning from an in-memory dict): every other check
    is identical, so accept/reject parity is preserved with a base.
    """
    reasons, warnings = [], []
    if not isinstance(cfg, dict):
        return False, ['config: objeto JSON requerido'], [], {}
    unknown = set(cfg) - ALLOWED_KEYS
    if unknown:
        reasons.append(f'claves desconocidas (¿errata?): {sorted(unknown)}')
    if cfg.get('schema') != SCHEMA:
        reasons.append(f'schema: se requiere {SCHEMA!r}')
    if cfg.get('units') != 'm':
        reasons.append("units: solo 'm'")
    if cfg.get('network') != 'DISABLED':
        reasons.append("network: la config de producto offline exige 'DISABLED'")
    if cfg.get('imu_enabled') is not False:
        reasons.append('imu_enabled: el IMU experimental va desactivado (false)')
    ev = cfg.get('evidence')
    if ev not in ALLOWED_EVIDENCE:
        reasons.append(f'evidence: se requiere una etiqueta honesta {ALLOWED_EVIDENCE}, recibida {ev!r}')
    fid = cfg.get('frame_id')
    if not isinstance(fid, str) or not ID_RE.match(fid):
        reasons.append('frame_id: texto [A-Za-z0-9_-] no vacío requerido')
    try:
        validate_plan(cfg.get('plan'))
    except ValueError as e:
        reasons.append(f'plan: {e}')
    age = cfg.get('max_age_ms')
    if not isinstance(age, int) or isinstance(age, bool) or not MAX_AGE_MS_RANGE[0] <= age <= MAX_AGE_MS_RANGE[1]:
        reasons.append(f'max_age_ms: entero {MAX_AGE_MS_RANGE[0]}..{MAX_AGE_MS_RANGE[1]} requerido')
    # CSI edge-vitals run at ~1 Hz: optional, independent from UWB freshness.
    csi_age = cfg.get('csi_max_age_ms', 2000)
    if not isinstance(csi_age, int) or isinstance(csi_age, bool) or not MAX_AGE_MS_RANGE[0] <= csi_age <= MAX_AGE_MS_RANGE[1]:
        reasons.append(f'csi_max_age_ms: entero {MAX_AGE_MS_RANGE[0]}..{MAX_AGE_MS_RANGE[1]} requerido (default 2000)')
    # Optional solver IPC timeout (seconds).
    solver_timeout = cfg.get('solver_timeout_s', 2.0)
    if (not isinstance(solver_timeout, (int, float)) or isinstance(solver_timeout, bool)
            or not math.isfinite(solver_timeout) or not 0 < solver_timeout <= 60):
        reasons.append('solver_timeout_s: numero finito 0 < t <= 60 requerido (default 2)')
    anchors = cfg.get('anchors_m')
    r, _ = _check_anchors_value(anchors)
    reasons += r
    metrics = {}
    if not r:
        r2, w2, metrics = _anchor_geometry(anchors)
        reasons += r2
        warnings += w2
    if isinstance(cfg.get('plan'), dict) and isinstance(cfg['plan'].get('zones'), list) \
            and all(isinstance(z, dict) and 'id' in z for z in cfg['plan']['zones']):
        reasons += _check_zone_nodes(cfg)
        try:
            validate_espectre_devices(cfg.get('espectre_devices', {}),
                                      [z['id'] for z in cfg['plan']['zones']])
        except ValueError as e:
            reasons.append(str(e))
    else:
        reasons += ['zone_nodes/udp_sources: no verificables sin plan válido']
    reasons += _check_solver(cfg, base, require_solver_file)
    prov = cfg.get('provenance')
    if prov is None:
        if ev == EVIDENCE_MEASURED:
            reasons.append(f'provenance: obligatoria con evidence {EVIDENCE_MEASURED} '
                           '(quién midió, cuándo, con qué controles); sin ella la config es de revisión')
    else:
        reasons += _check_provenance(cfg, prov)
    report = {'geometry': metrics, 'evidence': ev}
    return not reasons, reasons, warnings, report


def _check_provenance(cfg, prov):
    reasons = []
    if not isinstance(prov, dict) or prov.get('installer') != INSTALLER_ID:
        return [f'provenance: bloque generado por {INSTALLER_ID} requerido']
    tol = prov.get('control_tolerance_m')
    if not is_finite(tol) or tol <= 0:
        reasons.append('provenance: control_tolerance_m positivo requerido')
        tol = None
    kind = prov.get('distance_kind', '3d')
    if kind not in ('3d', 'horizontal'):
        reasons.append(f'provenance: distance_kind {kind!r} desconocido')
        kind = None
    if not isinstance(cfg.get('anchors_m'), dict) or tol is None or kind is None:
        return reasons
    try:
        controls = _norm_controls(prov.get('controls', []))
    except Reject as e:
        return reasons + [f'provenance: {r}' for r in e.args[0]]
    r2, records = _check_controls(cfg['anchors_m'], controls, tol, kind)
    reasons += [f'provenance: {r}' for r in r2]
    recorded = {(tuple(r['pair'])): r for r in prov.get('controls', []) if isinstance(r, dict)}
    for r in records:
        rec = recorded.get(tuple(r['pair']))
        if rec is None:
            reasons.append(f'provenance: control {r["pair"]} no registrado (config editada tras generar?)')
        elif abs(rec.get('residual_m', -1) - r['residual_m']) > 1e-9 or rec.get('residual_m', 0) > tol:
            reasons.append(f'provenance: residuo de control {r["pair"]} desactualizado o fuera de tolerancia')
    return reasons


def _load_json(path, what):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise Reject([f'{what}: no se pudo leer {path}: {e}'])


def _norm_anchors(raw, what):
    """Acepta {"1":[x,y,z]} o [{id,x,y,z}] (estilo scan-room)."""
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}
    if isinstance(raw, list):
        out = {}
        for a in raw:
            if not isinstance(a, dict) or 'id' not in a:
                raise Reject([f'{what}: ancla mal formada {a!r}'])
            out[str(a['id'])] = [a.get('x'), a.get('y'), a.get('z')]
        return out
    raise Reject([f'{what}: objeto o lista de anclas requerido'])


def _make_config(frame_id, plan, anchors_m, zone_nodes, udp_sources, max_age_ms,
                 solver, evidence, provenance):
    return {'schema': SCHEMA, 'evidence': evidence, 'frame_id': frame_id, 'units': 'm',
            'plan': plan, 'anchors_m': anchors_m, 'zone_nodes': zone_nodes,
            'udp_sources': udp_sources, 'max_age_ms': max_age_ms, 'imu_enabled': False,
            'network': 'DISABLED', 'solver': solver, 'provenance': provenance}


def _finish(args, cfg, provenance_extra):
    out = Path(args.out)
    cfg['provenance'].update(provenance_extra)
    ok, reasons, warnings, report = validate_config(cfg, out.parent)
    for w in warnings:
        print(f'AVISO: {w}', file=sys.stderr)
    if not ok:
        for r in reasons:
            print(f'RECHAZADO: {r}', file=sys.stderr)
        return 2
    out.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'accepted': True, 'written': str(out),
                      'evidence': cfg['evidence'],
                      'geometry': report['geometry'],
                      'controls': cfg['provenance']['controls'],
                      'note': 'Geometría MEDIDA por el operador; NO verificada en hardware ni instalación real.'},
                     ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args):
    cfg = _load_json(args.config, 'config')
    ok, reasons, warnings, report = validate_config(cfg, Path(args.config).resolve().parent)
    for w in warnings:
        print(f'AVISO: {w}', file=sys.stderr)
    if not ok:
        for r in reasons:
            print(f'RECHAZADO: {r}', file=sys.stderr)
        return 2
    print(json.dumps({'accepted': True, **report}, ensure_ascii=False))
    return 0


def cmd_build(args):
    anchors = _norm_anchors(_load_json(args.anchors, 'anclas'), 'anclas')
    plan = _load_json(args.plan, 'plano')
    controls = _norm_controls(_load_json(args.controls, 'controles'))
    zn = _load_json(args.zone_nodes, 'zone_nodes') if args.zone_nodes else {}
    udp = _load_json(args.udp_sources, 'udp_sources') if args.udp_sources else {}
    reasons, records = _check_controls(anchors, controls, args.tolerance_m)
    if reasons:
        raise Reject(reasons)
    provenance = {'installer': INSTALLER_ID,
                  'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'source': 'measured-build',
                  'evidence_note': 'Geometría medida por el operador; NO verificada en hardware ni instalación real.',
                  'scale_from_baseline': None, 'distance_kind': '3d',
                  'controls': records, 'control_tolerance_m': args.tolerance_m}
    cfg = _make_config(args.frame_id, plan, anchors, zn, udp, args.max_age_ms,
                       args.solver, EVIDENCE_MEASURED, provenance)
    return _finish(args, cfg, {})


def _scan_points(review):
    """Extrae puntos de ancla de un export de scan-room (review-only)."""
    if not isinstance(review, dict):
        raise Reject(['escaneo: objeto JSON requerido'])
    if isinstance(review.get('review_only_anchorsPos'), list) and isinstance(review.get('anchors'), list):
        return _norm_anchors(review['anchors'], 'escaneo')
    a = review.get('anchors')
    if isinstance(a, dict) and isinstance(a.get('points'), list):
        return _norm_anchors(a['points'], 'escaneo')
    raise Reject(['escaneo: sin anclas registradas (anchors pendientes); nada que importar'])


def _parse_pair_m(text, what):
    try:
        a, b, m = text.split(':')
        m = float(m)
    except ValueError:
        raise Reject([f'{what}: formato A:B:METROS requerido, recibido {text!r}'])
    if a == b or not math.isfinite(m) or m <= 0:
        raise Reject([f'{what}: par distinto y distancia positiva requeridos'])
    return a, b, m


def cmd_import_scan(args):
    review = _load_json(args.scan_review, 'escaneo')
    anchors = _scan_points(review)
    plan = _load_json(args.plan, 'plano')
    ba, bb, bm = _parse_pair_m(args.baseline, 'baseline')
    for aid in (ba, bb):
        if aid not in anchors:
            raise Reject([f'baseline: ancla {aid} no registrada en el escaneo'])
    # Distancia medida en horizontal; z del escaneo son alturas de antena ya
    # medidas en metros, así que la escala se aplica solo a x,y.
    (x1, y1, _), (x2, y2, _) = anchors[ba], anchors[bb]
    scan_d = math.hypot(x1 - x2, y1 - y2)
    if scan_d < 0.05:
        raise Reject(['baseline: par demasiado corto en el escaneo (< 0.05 m)'])
    scale = bm / scan_d
    if not SCALE_MIN <= scale <= SCALE_MAX:
        raise Reject([f'escala medida {scale:.3f} fuera de [{SCALE_MIN}, {SCALE_MAX}]: revisa unidades del escaneo'])
    controls = []
    seen = {(ba, bb), (bb, ba)}
    for text in args.control:
        a, b, m = _parse_pair_m(text, 'control')
        if (a, b) in seen:
            raise Reject(['control: debe ser INDEPENDIENTE del par del baseline'])
        seen.add((a, b)); seen.add((b, a))
        controls.append({'pair': [a, b], 'measured_m': m})
    scaled = {k: [round(v[0] * scale, 4), round(v[1] * scale, 4), v[2]] for k, v in anchors.items()}
    # Controles horizontales: la cinta mide en planta; z queda como medida de altura.
    reasons = []
    records = []
    for c in controls:
        (ax, ay, _), (bx, by, _) = scaled[c['pair'][0]], scaled[c['pair'][1]]
        geom = math.hypot(ax - bx, ay - by)
        residual = abs(c['measured_m'] - geom)
        records.append({'pair': c['pair'], 'measured_m': c['measured_m'],
                        'geometry_m': round(geom, 4), 'residual_m': round(residual, 4)})
        if residual > args.tolerance_m:
            reasons.append(f'control {c["pair"]}: residuo {residual:.3f} m > tolerancia {args.tolerance_m} m')
    if reasons:
        raise Reject(reasons)
    provenance = {'installer': INSTALLER_ID,
                  'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'source': 'scan-review-import',
                  'evidence_note': 'Anclas de revisión manual de scan-room reescaladas con baseline MEDIDO; NO verificado en hardware ni instalación real.',
                  'scan_review': {k: review.get(k) for k in ('label', 'source', 'transform') if k in review},
                  'scale_from_baseline': {'pair': [ba, bb], 'measured_m': bm,
                                          'scan_m': round(scan_d, 4), 'scale': round(scale, 6)},
                  'distance_kind': 'horizontal',
                  'controls': records, 'control_tolerance_m': args.tolerance_m}
    cfg = _make_config(args.frame_id, plan, scaled, {}, {}, args.max_age_ms,
                       args.solver, EVIDENCE_MEASURED, provenance)
    return _finish(args, cfg, {})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('validate', help='valida una config de producto contra el contrato')
    p.add_argument('config')
    p.set_defaults(fn=cmd_validate)
    for name, helptext in [('build', 'genera config desde medidas de anclas + plano + controles'),
                           ('import-scan', 'registra anclas review-only de scan-room con escala medida')]:
        p = sub.add_parser(name, help=helptext)
        p.add_argument('--plan', required=True, help='JSON de plano (zones_plan, version 1, metros)')
        p.add_argument('--frame-id', required=True)
        p.add_argument('--solver', required=True, help='ruta del solver relativa a la config de salida')
        p.add_argument('--max-age-ms', type=int, default=500)
        p.add_argument('--tolerance-m', type=float, default=DEFAULT_TOLERANCE_M)
        p.add_argument('--out', required=True)
        p.set_defaults(fn=cmd_build if name == 'build' else cmd_import_scan)
        if name == 'build':
            p.add_argument('--anchors', required=True, help='JSON {"id":[x,y,z]} o [{id,x,y,z}]')
            p.add_argument('--controls', required=True, help='JSON [{"pair":["A","B"],"measured_m":M}]')
            p.add_argument('--zone-nodes')
            p.add_argument('--udp-sources')
        else:
            p.add_argument('scan_review', help='anchors-review-only.json o scan-review-*.json de scan-room')
            p.add_argument('--baseline', required=True, help='IDA:IDB:METROS medidos en horizontal')
            p.add_argument('--control', action='append', required=True,
                           help='IDA:IDB:METROS de control independiente (repetible)')
    args = ap.parse_args(argv)
    if getattr(args, 'tolerance_m', 1) <= 0:
        print('RECHAZADO: --tolerance-m positivo requerido', file=sys.stderr)
        return 2
    try:
        return args.fn(args)
    except Reject as e:
        for r in e.args[0]:
            print(f'RECHAZADO: {r}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
