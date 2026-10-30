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

# --- contrato MQTT: perdidas, reinicios, payloads invalidos, stale fixes ---
c3 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
def msg(seq, boot=1, **kw):
    m = {"tag_id": 1, "timestamp_ms": seq*66, "seq": seq, "boot_id": boot,
         "position": {"x": 4.0, "y": 2.0, "z": 1.2}, "fix_valid": True,
         "anchor_distances": {"1": 3.0}, "anchor_nlos": {"1": 1}, "utc_s": 1700000000, "utc_ms": 250}
    m.update(kw); return json.dumps(m)
for sq in (1, 2, 5):                      # hueco: faltan 3 y 4
    c3.process_position_data(msg(sq), 1700000000.0)
check("perdidas por hueco de seq = 2", c3.stats['lost_msgs'] == 2)
c3.process_position_data(msg(5), 1700000000.0)
check("seq duplicado contado", c3.stats['dup_or_reordered'] == 1)
c3.process_position_data(msg(1, boot=2), 1700000000.0)   # reinicio: seq vuelve a 1
check("reinicio (boot_id) no es perdida", c3.stats['reboots'] == 1 and c3.stats['lost_msgs'] == 2)
c3.process_position_data(msg(2, boot=2, fix_valid=False), 1700000000.0)
c3.positions_handle.flush()
n_rows = len(open(c3.positions_file).read().strip().split("\n"))
check("fix_valid=False contado como stale y fuera de area", c3.stats['stale_fixes'] == 1
      and c3.stats['positions_in_bounds'] + c3.stats['positions_out_bounds'] == c3.stats['position_messages'] - 1)
for bad in ('{"tag_id":1,"position":{"x":null,"y":1,"z":1}}', '{"tag_id":1,"position":{"x":NaN,"y":1,"z":1}}',
            '{"tag_id":1}', '[1,2]'):
    c3.process_position_data(bad, 1700000000.0)
check("payloads invalidos descartados y contados (4)", c3.stats['invalid_payloads'] == 4)
for bad in ('{"tag_id":1,"position":{}}', '{"tag_id":1,"position":{"x":"4","y":1,"z":1}}',
            '{"tag_id":1,"position":{"x":true,"y":1,"z":1}}', '{"tag_id":1,"position":{"x":1,"y":1}}',
            '{rota', ''):
    c3.process_position_data(bad, 1700000000.0)
check("{} / x='4' / x=true / z ausente / JSON roto / vacio -> invalidos (+6)", c3.stats['invalid_payloads'] == 10)
c3.positions_handle.flush()
rows3 = open(c3.positions_file).read().strip().split("\n")
check("payload invalido no escribe fila", len(rows3) == n_rows)
h3 = rows3[0].split(","); d3 = dict(zip(h3, rows3[1].split(",")))
check("boot_id/utc_ms/nlos escritos", d3["boot_id"] == "1" and d3["utc_ms"] == "250" and d3["anchor_1_nlos"] == "1" and d3["anchor_2_nlos"] == "")
check("todas las filas tienen igual numero de columnas", all(len(r.split(",")) == len(h3) for r in rows3))
# --- v3: validacion estructural previa, boots retirados, fix_valid tipado ---
c6 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
for sq, bt in ((1, 10), (2, 10), (1, 20), (3, 10), (4, 10), (2, 20)):   # A -> B -> retrasados de A -> B
    c6.process_position_data(msg(sq, boot=bt), 1700000000.0)
check("A->B->retrasado de A: 1 solo reinicio", c6.stats['reboots'] == 1)
check("retrasados de A clasificados, sin cambiar estado", c6.stats['delayed_old_boot'] == 2)
check("seq de B intacto (B:1,2 sin perdida ni duplicado)", c6.stats['lost_msgs'] == 0 and c6.stats['dup_or_reordered'] == 0
      and c6._seq_state[1]['boot'] == 20 and c6._seq_state[1]['seq'] == 2)
c6.positions_handle.flush()
base = len(open(c6.positions_file).read().strip().split("\n"))
before = dict(c6.stats); before['anchor_stats'] = None
def ovr(**kw):
    m = json.loads(msg(9)); m.update(kw); return json.dumps(m)
bads = [msg(9, fix_valid="false"), msg(9, fix_valid=0), msg(9, fix_valid=1), msg(9, fix_valid=None),
        msg(9, anchor_nlos=None), msg(9, anchor_nlos=[1]), msg(9, anchor_nlos={"1": "x"}),
        msg(9, anchor_distances={"1": "3"}), msg(9, anchor_rssi=5), msg(9, sigma_m=[0.1, "a"]), msg(9, sigma_m=0.1),
        msg(9, fix_age_ms="5"), msg(9, utc_s="x"), msg(9, utc_ms=-1), msg(9, z_clamped="False"),
        ovr(seq="9"), ovr(seq=True), ovr(boot_id="a"), msg(9, tag_id="1"), msg(9, timestamp_ms="1")]
for b in bads:
    c6.process_position_data(b, 1700000000.0)
check("%d payloads mal tipados -> invalid_payloads, sin excepcion" % len(bads), c6.stats['invalid_payloads'] == len(bads))
c6.positions_handle.flush()
check("invalidos no escriben fila", len(open(c6.positions_file).read().strip().split("\n")) == base)
check("invalidos no tocan estadisticas de validos",
      all(c6.stats[k] == before[k] for k in ('positions_valid', 'stale_fixes', 'positions_in_bounds', 'positions_out_bounds', 'lost_msgs', 'reboots', 'delayed_old_boot', 'dup_or_reordered')))
# fix_valid False tipado bool: stale, no medido
c6.process_position_data(msg(3, boot=20, fix_valid=False), 1700000000.0)
check("fix_valid=False (bool) cuenta stale y no medido", c6.stats['stale_fixes'] == 1
      and c6.stats['positions_in_bounds'] + c6.stats['positions_out_bounds'] == c6.stats['positions_valid'] - 1)
# nlos con valores validos (bool/int/ausente) no lanza
c6.process_position_data(msg(4, boot=20, anchor_nlos={"1": True, "2": 0}), 1700000000.0)
check("anchor_nlos bool/int valido aceptado", c6.stats['invalid_payloads'] == len(bads))

# denominador del % de area: solo fixes medidos (sin stale ni invalidos)
meas = c3.stats['positions_in_bounds'] + c3.stats['positions_out_bounds']
check("medidos = validos - stale", meas == c3.stats['positions_valid'] - c3.stats['stale_fixes'] and meas == 5)
check("position_messages incluye invalidos (16) pero no es el denominador", c3.stats['position_messages'] == 16)
# wrap uint32, boot_id ausente, seq invalido
c4 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
for sq in (2**32 - 2, 2**32 - 1, 0, 1, 3):
    c4.process_position_data(msg(sq, boot=7), 1700000000.0)
check("wrap 2^32 sin perdida falsa; hueco real tras wrap = 1", c4.stats['lost_msgs'] == 1 and c4.stats['dup_or_reordered'] == 0)
c4.process_position_data(msg(1, boot=7), 1700000000.0)
check("seq atras tras wrap = reordered", c4.stats['dup_or_reordered'] == 1 and c4.stats['lost_msgs'] == 1)
c5 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
def nb(seq):
    m = json.loads(msg(seq)); m.pop("boot_id"); return json.dumps(m)
for sq in (1, 9, 2):
    c5.process_position_data(nb(sq), 1700000000.0)
check("boot_id ausente: ni reinicio ni perdida inventados", c5.stats['reboots'] == 0 and c5.stats['lost_msgs'] == 0)
c5.process_position_data(msg(10, boot=5), 1700000000.0); c5.process_position_data(msg(20, boot=5), 1700000000.0)
check("boot_id aparece tras ausente: sin reinicio; luego hueco real = 9", c5.stats['reboots'] == 0 and c5.stats['lost_msgs'] == 9)
c5.process_position_data(msg(21, boot=4), 1700000000.0)
check("boot_id menor (aleatorio) = reinicio, no orden", c5.stats['reboots'] == 1)
c5.process_position_data(msg(2**32, boot=4), 1700000000.0); c5.process_position_data(msg(-1, boot=4), 1700000000.0)
check("seq fuera de uint32 ignorado", c5.stats['reboots'] == 1 and c5.stats['lost_msgs'] == 9)
c6 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
c6.process_position_data(msg(10, boot=8), 1700000000.0)
c6.process_position_data(nb(1000), 1700000000.0)
c6.process_position_data(msg(11, boot=8), 1700000000.0)
check("mensaje legacy entre paquetes con boot no corrompe secuencia", c6.stats['lost_msgs'] == 0 and c6.stats['dup_or_reordered'] == 0)
c3.cleanup(); c3.cleanup()

# --- units / extremo a extremo collector -> clean_rows (reinicio, duplicado, retrasado) ---
c7 = col.UWBDataCollector(output_dir=tmp, mqtt_server="127.0.0.1")
def m7(sq, bt, x=1.0, **kw):
    d = {"tag_id": 1, "timestamp_ms": sq * 66, "seq": sq, "boot_id": bt, "units": "m", "fix_valid": True,
         "position": {"x": x, "y": 2.0, "z": 1.0}, "anchor_distances": {"1": 3.0}}
    d.update(kw); return json.dumps(d)
n0 = sum(1 for _ in open(c7.positions_file))
c7.process_position_data(m7(1, 5, units="cm"), 1700000000.0)
c7.process_position_data(m7(2, 5, units="mm"), 1700000000.0)
c7.process_position_data(m7(3, 5, units=None), 1700000000.0)
check("units != 'm' (cm/mm/null) rechazado, sin fila y contado", sum(1 for _ in open(c7.positions_file)) == n0 and c7.stats['bad_units'] == 3 and c7.stats['invalid_payloads'] == 3 and c7.stats['positions_valid'] == 0)
c7.process_position_data(json.dumps({"tag_id": 1, "seq": 1, "boot_id": 5, "position": {"x": 1, "y": 1, "z": 1}}), 1700000000.0)
check("sin campo units (firmware antiguo) sigue aceptado", c7.stats['positions_valid'] == 1)
# secuencia: A:1,2,2(dup),4(pierde 3),3(reordenado) -> reinicio B:1,2 -> A:5(retrasado) -> B:3
seqs = [(1, 5), (2, 5), (2, 5), (4, 5), (3, 5), (1, 9), (2, 9), (5, 5), (3, 9)]
c8 = col.UWBDataCollector(output_dir=os.path.join(tmp, "e2e"), mqtt_server="127.0.0.1")
for k, (sq, bt) in enumerate(seqs):
    c8.process_position_data(m7(sq, bt, x=float(k)), 1700000000.0 + k * 0.066)
st8 = c8.stats
check("collector: dup=2 (dup+reordenado), perdidos=1, reinicios=1, retrasado=1", (st8['dup_or_reordered'], st8['lost_msgs'], st8['reboots'], st8['delayed_old_boot']) == (2, 1, 1, 1))
import pandas as pd
sys.path.insert(0, os.path.join(ROOT, "replay"))
from clean_rows import drop_unmeasured_rows
o8, i8 = drop_unmeasured_rows(pd.read_csv(c8.positions_file))
check("collector y replay: sin metadata invalida en este CSV", i8['seq_invalid_meta'] == 0 and i8['tag_invalid'] == 0)
check("replay aplica el MISMO contrato que el collector (mismos contadores)", (i8['seq_dup_or_reordered'], i8['seq_lost'], i8['reboots'], i8['seq_old_boot']) == (2, 1, 1, 1))
check("replay conserva solo filas nuevas: x=0,1,3,5,6,8 (sin dup/reordenado/retrasado)", list(o8['x']) == [0.0, 1.0, 3.0, 5.0, 6.0, 8.0])
c9 = col.UWBDataCollector(output_dir=os.path.join(tmp, "meta"), mqtt_server="127.0.0.1")
for label, kw in (("tag_id null", {"tag_id": None}), ("tag_id texto", {"tag_id": "1"}), ("tag_id fraccional", {"tag_id": 1.5}),
                  ("tag_id bool", {"tag_id": True}), ("tag_id >= 2^31", {"tag_id": 2**31}),
                  ("boot_id 5.9", {"boot_id": 5.9}), ("boot_id negativo", {"boot_id": -1}), ("boot_id 2^32", {"boot_id": 2**32}),
                  ("boot_id texto", {"boot_id": "5"}), ("seq 1.5", {"seq": 1.5})):
    before = c9.stats['positions_valid']
    c9.process_position_data(m7(1, 5, **kw), 1700000000.0)
    check("collector rechaza metadata invalida: " + label, c9.stats['positions_valid'] == before)
check("collector: 10 invalidos contados, ninguna fila ni estado de seq", c9.stats['invalid_payloads'] == 10 and c9._seq_state == {} and sum(1 for _ in open(c9.positions_file)) == 1)
c9.cleanup()
c8.cleanup()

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
