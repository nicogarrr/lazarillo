#!/usr/bin/env python3
"""Tests host de los scripts de pipeline (collector / precision_analysis).

Collector: se inyecta un stub de paho.mqtt (no instalado en host) y se
verifica que process_position_data escribe las columnas de telemetria del
firmware (lote 4/5) al final del CSV, sin romper las columnas originales.
precision_analysis: CSV sintetico con z_clamped -> esas filas se excluyen.
"""
import json, os, sys, types, tempfile, subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# --- stub paho.mqtt antes de importar el collector ---
paho = types.ModuleType("paho"); mqtt = types.ModuleType("paho.mqtt"); client_mod = types.ModuleType("paho.mqtt.client"); enums = types.ModuleType("paho.mqtt.enums")
class _V2: VERSION2 = 2
class _Client:
    def __init__(self, *a, **k): pass
    def __getattr__(self, name): return lambda *a, **k: None
enums.CallbackAPIVersion = _V2; mqtt.Client = _Client; mqtt.enums = enums; client_mod.Client = _Client
paho.mqtt = mqtt
sys.modules.setdefault("paho", paho); sys.modules.setdefault("paho.mqtt", mqtt)
sys.modules.setdefault("paho.mqtt.client", client_mod); sys.modules.setdefault("paho.mqtt.enums", enums)

sys.path.insert(0, os.path.join(ROOT, "mqtt"))
import uwb_data_collector as col

fails = []
def check(name, cond):
    print(("OK  " if cond else "FAIL") + " " + name)
    if not cond: fails.append(name)

tmp = tempfile.mkdtemp()
c = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
payload = {
    "tag_id": 1, "timestamp_ms": 12345, "seq": 77, "boot_id": 999,
    "position": {"x": 4.0, "y": 2.0, "z": 1.2},
    "anchor_distances": {"1": 3.1, "2": 4.2, "3": 2.5, "4": 5.0, "5": 6.1, "6": 1.9},
    "anchor_rssi": {"1": -45.5, "2": -60.2, "3": -50.0},
    "anchor_fp": {"1": -50.5, "2": -66.2},
    "sigma_m": [0.05, 0.05, 0.2], "fix_valid": True, "fix_age_ms": 66,
    "z_clamped": False, "utc_s": None,
}
c.process_position_data(json.dumps(payload), 1700000000.0)
c.positions_handle.close()
rows = open(c.positions_file).read().strip().split("\n")
hdr, row = rows[0].split(","), rows[1].split(",")
check("header original intacto (12 primeras)", hdr[:12] == "timestamp,tag_id,x,y,z,anchor_1_dist,anchor_2_dist,anchor_3_dist,anchor_4_dist,anchor_5_dist,anchor_6_dist,device_timestamp".split(","))
check("columnas telemetria presentes", all(k in hdr for k in ["sigma_x","sigma_y","sigma_z","fix_valid","fix_age_ms","z_clamped","seq","utc_s","anchor_1_rssi","anchor_6_rssi"]))
d = dict(zip(hdr, row))
check("sigma_z parseado", d.get("sigma_z") == "0.2")
check("rssi A1 parseado", d.get("anchor_1_rssi") == "-45.5")
check("rssi A4 ausente -> vacio", d.get("anchor_4_rssi") == "")
check("fp A1 parseado", d.get("anchor_1_fp") == "-50.5")
check("fp A3 ausente -> vacio", d.get("anchor_3_fp") == "")
check("columnas fp presentes", all(f"anchor_{i}_fp" in hdr for i in range(1,7)))
check("seq parseado", d.get("seq") == "77")
check("utc_s null -> vacio", d.get("utc_s") == "")
check("z_clamped parseado", d.get("z_clamped") == "False")

# mensaje legacy sin telemetria: columnas nuevas vacias, sin excepcion
c2 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
legacy = {"tag_id": 2, "timestamp_ms": 1, "position": {"x": 1, "y": 1, "z": 1}, "anchor_distances": {"1": 2.0}}
c2.process_position_data(json.dumps(legacy), 1700000001.0)
c2.positions_handle.close()
row2 = open(c2.positions_file).read().strip().split("\n")[1].split(",")
check("legacy: fila completa sin excepcion", len(row2) == len(hdr))

# --- precision_analysis: filtrado z_clamped ---
import pandas as pd
csv_path = os.path.join(tmp, "synth.csv")
pd.DataFrame({
    "timestamp": pd.date_range("2026-01-01", periods=20, freq="66ms").astype(str),
    "x": [4.0]*20, "y": [2.0]*20, "z": [1.0]*10 + [1.0]*10,
    "z_clamped": [False]*10 + [True]*10,
}).to_csv(csv_path, index=False)
r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "precision_analysis.py"), csv_path, "--gt-x", "4.0", "--gt-y", "2.0", "--gt-z", "1.0"],
                   capture_output=True, text=True)
check("precision_analysis corre", r.returncode == 0)
check("precision_analysis excluye z_clamped", "Excluded z_clamped rows: 10" in r.stdout)
check("precision_analysis reporta z bias", "Z bias:" in r.stdout)

print("\n%d fallos" % len(fails))
sys.exit(1 if fails else 0)
