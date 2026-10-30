"""clean_rows.py - filas no medidas del CSV del collector (contrato MQTT).

El tag publica fix_valid=false cuando la posicion es la RETENIDA del ciclo
anterior (no una medida). Esas filas se descartan antes del replay.

LIMITE (importante): descartar filas NO elimina el hueco temporal. El replay
rellena todo hueco > interpolation_threshold (100 ms) con prediccion GPR/lineal,
asi que entre dos vecinas medidas separadas por filas invalidas el movimiento
mostrado es ESTIMADO, no medido. gap_report() cuantifica esos huecos para que
se informe; no se afirma que el replay muestre solo datos medidos.

CSV antiguo sin fix_valid y ya ordenado: el contenido de filas no cambia.
Si no estaba ordenado por timestamp, se ordena (estable) y se informa.
"""
import numpy as np
import pandas as pd

_TRUE = {"true", "1", "1.0", "t", "yes"}
_FALSE = {"false", "0", "0.0", "f", "no"}


def parse_fix_valid(series):
    """-> array object: True / False / None (desconocido: vacio, NaN, texto raro)."""
    out = []
    for v in series:
        if isinstance(v, (bool, np.bool_)):
            out.append(bool(v))
            continue
        if v is None or (isinstance(v, float) and np.isnan(v)):
            out.append(None)
            continue
        t = str(v).strip().lower()
        out.append(True if t in _TRUE else False if t in _FALSE else None)
    return np.array(out, dtype=object)


def drop_unmeasured_rows(df):
    """Devuelve (df_limpio, info). Columnas x,y,z se fuerzan a numerico."""
    info = {"total": len(df), "bad_timestamp": 0, "fix_invalid": 0, "fix_unknown": 0,
            "non_finite_xy": 0, "z_non_finite": 0, "reordered": False, "kept": 0}
    df = df.copy()
    for c in ("x", "y", "z"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "timestamp" in df.columns:
        ts = pd.to_datetime(df["timestamp"], errors="coerce")
        bad_ts = ts.isna().to_numpy()
        info["bad_timestamp"] = int(bad_ts.sum())
        df["timestamp"] = ts
        df = df[~bad_ts]
        if not df["timestamp"].is_monotonic_increasing:
            info["reordered"] = True
            df = df.sort_values("timestamp", kind="stable")
    keep = np.ones(len(df), dtype=bool)
    if "fix_valid" in df.columns:
        fv = parse_fix_valid(df["fix_valid"])
        bad = np.array([v is False for v in fv], dtype=bool)
        info["fix_invalid"] = int(bad.sum())
        info["fix_unknown"] = int(sum(v is None for v in fv))
        keep &= ~bad
    nf = ~np.isfinite(df[["x", "y"]].to_numpy(dtype=float)).all(axis=1)
    info["non_finite_xy"] = int((nf & keep).sum())
    keep &= ~nf
    if "z" in df.columns:
        info["z_non_finite"] = int((~np.isfinite(df["z"].to_numpy(dtype=float)) & keep).sum())
        # z no numerica: NaN (nunca 0.0 inventado); el replay solo usa x,y
    out = df[keep].reset_index(drop=True)
    info["kept"] = len(out)
    return out, info


def gap_report(ts_ms, threshold_ms=100.0):
    """ts_ms: tiempos (ms) de filas medidas, ordenados. Devuelve dict de huecos
    mayores que threshold_ms, que el replay rellena con ESTIMACION."""
    d = np.diff(np.asarray(ts_ms, dtype=float))
    g = d[d > threshold_ms]
    return {"n_gaps": int(len(g)), "gap_total_ms": float(g.sum()) if len(g) else 0.0,
            "gap_max_ms": float(g.max()) if len(g) else 0.0,
            "span_ms": float(np.sum(d)) if len(d) else 0.0}


def kalman_filter_series(kf, positions, ts_ms, dt_min=0.001, dt_max=1.0):
    """Filtra UNA vez por muestra medida con el dt REAL entre muestras.
    (Antes se filtraba en cada frame de salida, 60 fps, con dt fijo de 20 ms: la misma
    medida se aplicaba ~4 veces y la velocidad estimada no correspondia al tiempo real.)"""
    pos = np.asarray(positions, dtype=float)
    out = np.empty_like(pos)
    for i in range(len(pos)):
        dt = 0.02 if i == 0 else float(np.clip((ts_ms[i] - ts_ms[i - 1]) / 1000.0, dt_min, dt_max))
        out[i] = np.asarray(kf.process(pos[i], dt), dtype=float)[:2]
    return out


def lerp_between(ts_ms, pos, target_ms, max_gap_ms):
    """Interpolacion lineal entre las dos muestras que rodean target_ms (sin escalones a
    la tasa de muestreo). None si no hay muestra a ambos lados o el hueco supera max_gap_ms."""
    i = int(np.searchsorted(ts_ms, target_ms))
    if i <= 0 or i >= len(ts_ms):
        return None
    t0, t1 = ts_ms[i - 1], ts_ms[i]
    if t1 - t0 > max_gap_ms or t1 <= t0:
        return None
    a = (target_ms - t0) / (t1 - t0)
    return pos[i - 1] * (1 - a) + pos[i] * a
