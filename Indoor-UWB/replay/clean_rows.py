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


def _strict_int(series, lo, hi):
    """-> (valor float, presente, valido). presente = no vacio/NaN. valido = presente, numerico,
    finito, ENTERO (5.0 vale, 5.9 no) y en [lo, hi]. Nunca trunca ni redondea."""
    raw = pd.Series(series).reset_index(drop=True)
    blank = (raw.isna() | (raw.astype(str).str.strip() == "")).to_numpy()
    num = pd.to_numeric(raw, errors="coerce").to_numpy(dtype=float)
    ok = np.isfinite(num)
    ok[ok] = (num[ok] == np.floor(num[ok])) & (num[ok] >= lo) & (num[ok] <= hi)
    return num, ~blank, ok & ~blank


def classify_seq(df):
    """Contrato tag_id/boot_id/seq del collector, aplicado al CSV EN ORDEN DE FICHERO (llegada).
    Devuelve (mascara_conservar, info).
    Politica de metadata INVALIDA (explicita): una fila con tag_id vacio/no entero/fuera de int32,
    o con boot_id o seq PRESENTES pero no enteros uint32 (5.9, -1, 2^32, texto), se DESCARTA y se
    cuenta (tag_invalid / seq_invalid_meta). No se trunca ni se redondea nunca.
    Metadata AUSENTE no es invalida: columnas inexistentes o celdas vacias (firmware antiguo) ->
    la fila se conserva sin afirmar nada de perdidas ni reinicios.
    Por tag_id y boot_id: seq debe avanzar (mod 2^32); repetido o hacia atras = duplicado/
    reordenado (descartado: un mensaje tardio pintaria un salto hacia atras); boot_id ya retirado =
    mensaje retrasado de un arranque anterior (descartado); boot_id nuevo = reinicio (aceptado)."""
    n = len(df)
    keep = np.ones(n, dtype=bool)
    info = {"seq_dup_or_reordered": 0, "seq_old_boot": 0, "seq_lost": 0, "reboots": 0,
            "seq_invalid_meta": 0, "tag_invalid": 0}
    if "tag_id" in df.columns:
        tag, _, tok = _strict_int(df["tag_id"], -2**31, 2**31 - 1)
        keep &= tok
        info["tag_invalid"] = int((~tok).sum())
    else:
        tag = np.zeros(n)
    if "seq" not in df.columns or "boot_id" not in df.columns:
        return keep, info
    seq, spres, sok = _strict_int(df["seq"], 0, 2**32 - 1)
    boot, bpres, bok = _strict_int(df["boot_id"], 0, 2**32 - 1)
    bad = keep & ((spres & ~sok) | (bpres & ~bok))
    keep &= ~bad
    info["seq_invalid_meta"] = int(bad.sum())
    state = {}
    for i in range(n):
        if not (keep[i] and sok[i] and bok[i]):
            continue   # invalida ya descartada; ausente (legacy) conservada sin afirmar nada
        sq, bt, tg = int(seq[i]), int(boot[i]), int(tag[i])
        st = state.get(tg)
        if st is None:
            state[tg] = {"boot": bt, "seq": sq, "retired": set()}
            continue
        if bt != st["boot"]:
            if bt in st["retired"]:
                keep[i] = False
                info["seq_old_boot"] += 1
                continue
            st["retired"].add(st["boot"])
            st["boot"], st["seq"] = bt, sq
            info["reboots"] += 1
            continue
        d = (sq - st["seq"]) % 2**32
        if d == 0 or d >= 2**31:
            keep[i] = False
            info["seq_dup_or_reordered"] += 1
            continue
        info["seq_lost"] += d - 1
        st["seq"] = sq
    return keep, info


def drop_unmeasured_rows(df):
    """Devuelve (df_limpio, info). Columnas x,y,z se fuerzan a numerico."""
    info = {"total": len(df), "bad_timestamp": 0, "fix_invalid": 0, "fix_unknown": 0,
            "non_finite_xy": 0, "z_non_finite": 0, "reordered": False, "kept": 0,
            "seq_dup_or_reordered": 0, "seq_old_boot": 0, "seq_lost": 0, "reboots": 0,
            "seq_invalid_meta": 0, "tag_invalid": 0}
    df = df.copy()
    sk, si = classify_seq(df)   # ANTES de ordenar: seq se evalua en orden de llegada
    info.update(si)
    df = df[sk].copy()
    if "tag_id" in df.columns:
        df["tag_id"] = pd.to_numeric(df["tag_id"], errors="raise").astype("int64") if len(df) else df["tag_id"]  # ya validado entero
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
