import json, csv, sys, glob, os
import numpy as np
sys.path.insert(0, "/tmp/work")
from ruview_edge_port import EdgeNode

BASE = "/tmp/data/presence2026/data/raw"
rows_cache = {}

def load_session(path):
    if path in rows_cache: return rows_cache[path]
    iq_list, ts = [], []
    with open(path) as f:
        r = csv.DictReader(f)
        for row in r:
            if row["type"] != "CSI_DATA": continue
            data = json.loads(row["data"])
            iq_list.append(data)
            ts.append(int(row["local_timestamp"]))
    iq = np.array(iq_list, dtype=np.int16)
    ts = np.array(ts, dtype=np.int64)
    rows_cache[path] = (iq, ts)
    return iq, ts

sessions = []
for d in ["pilot", "first_test"]:
    for csv_path in sorted(glob.glob(f"{BASE}/{d}/*.csv")):
        meta_path = csv_path.replace(".csv", "_meta.json")
        meta = json.load(open(meta_path))
        label = meta["session"]["label"]
        status = meta["timing"]["status"]
        sessions.append((os.path.basename(csv_path), csv_path, label, status))

print(f"{'session':<46} {'label':<16} {'status':<8} {'frames':>6} {'fs':>5}")
results = {}
for name, path, label, status in sessions:
    iq, ts = load_session(path)
    dt = np.diff(ts)/1e6
    fs = 1.0/np.median(dt) if len(dt) else 30.0
    n_sc = iq.shape[1]//2
    node = EdgeNode(n_sc, fs)
    pres = np.zeros(len(iq), dtype=bool)
    motion = np.zeros(len(iq)); thr = np.zeros(len(iq))
    calib_at = None
    for k in range(len(iq)):
        o = node.process(iq[k])
        pres[k] = o["presence"]; motion[k] = o["motion"]; thr[k] = o["threshold"] or 0
        if o["calibrated"] and calib_at is None: calib_at = k
    results[name] = dict(label=label, status=status, fs=fs, n=len(iq), pres=pres,
                         motion=motion, thr=thr, calib_at=calib_at, iq=iq, ts=ts)
    print(f"{name:<46} {label:<16} {status:<8} {len(iq):>6} {fs:>5.1f}")

np.save("/tmp/work/loaded.npy", np.array(list(results.keys())))
import pickle
with open("/tmp/work/results.pkl","wb") as f:
    pickle.dump({k:{kk:vv for kk,vv in v.items() if kk!='iq'} for k,v in results.items()}, f)
print("saved")
