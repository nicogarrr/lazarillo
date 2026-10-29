import sys, csv, json, numpy as np
sys.path.insert(0,"/tmp/work")
from ruview_edge_port import EdgeNode

def load(path):
    iq=[]
    with open(path) as f:
        for row in csv.DictReader(f):
            if row["type"]!="CSI_DATA": continue
            iq.append(json.loads(row["data"]))
    return np.array(iq, dtype=np.int16)

B="/tmp/data/presence2026/data/raw/"
mx=0
for p in ["pilot/session_C_empty_20260502_1240.csv","pilot/session_D_occupied_still_20260502_1317.csv",
          "pilot/session_E_occupied_moving_20260502_1404.csv","pilot/session_F_empty_20260503_1537.csv",
          "first_test/session_PLB_occupied_still_20260405_1850.csv"]:
    iq = load(B+p)
    node = EdgeNode(iq.shape[1]//2, 29.4, fall_thresh=1e9)
    acc=[]
    prev_v=0.0
    for k in range(len(iq)):
        node.process(iq[k])
        i0=(node.h_idx-1)%256; i1=(node.h_idx-2)%256
        v=node.ph_hist[i0]-node.ph_hist[i1]
        acc.append(abs(v-prev_v)); prev_v=v
    acc=np.array(acc)
    print(f"{p.split('/')[-1]:<46} max accel={acc.max():.3f}  p99.9={np.percentile(acc,99.9):.3f}")

# synthetic coherent trace: quiet then a hard fall (phase ramps 8 rad in 0.3 s at 30 Hz)
fs=30.0
iq = np.zeros((600, 128), dtype=np.int16)  # 64 subcarriers, I/Q
node = EdgeNode(64, fs, fall_thresh=15.0)
phase_val = 0.0
alerts=[]
for k in range(600):
    if k < 300:
        phase_val += np.random.normal(0, 0.02)      # quiet breathing-ish noise
    elif k < 309:                                    # fall: 8 rad in 0.3 s
        phase_val += 8.0/9.0
    else:
        phase_val += np.random.normal(0, 0.02)
    # encode phase into I/Q of subcarrier 10 (make it dominant variance)
    frame = np.zeros(128, dtype=np.int16)
    frame[20] = int(50*np.cos(phase_val)); frame[21] = int(50*np.sin(phase_val))
    o = node.process(frame)
    if o["fall"]: alerts.append(k)
print(f"\ncaida sintetica coherente (8 rad en 0.3 s): alertas={alerts} (latencia frames: {[a-300 for a in alerts]})")
