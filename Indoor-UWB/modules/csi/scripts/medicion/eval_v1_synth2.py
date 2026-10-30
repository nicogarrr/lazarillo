import sys, json, numpy as np
from datetime import datetime, timezone
sys.path.insert(0, "/tmp/ruview/archive/v1")
sys.path.insert(0, "/tmp/ruview/archive/v1/data/proof")
from src.hardware.csi_extractor import CSIData
from src.core.csi_processor import CSIProcessor
import importlib.util
spec = importlib.util.spec_from_file_location("gen", "/tmp/ruview/archive/v1/data/proof/generate_reference_signal.py")
gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
params = gen.generate_deterministic_parameters()
CONFIG = {"sampling_rate": 100, "window_size": 56, "overlap": 0.5, "noise_threshold": -60,
          "human_detection_threshold": 0.8, "smoothing_factor": 0.9, "max_history_size": 500,
          "enable_preprocessing": True, "enable_feature_extraction": True, "enable_human_detection": True}

def run(frames, tag):
    proc = CSIProcessor(dict(CONFIG))
    n_det=0; confs=[]
    for f in frames:
        csi = CSIData(timestamp=datetime.now(timezone.utc),
                      amplitude=np.array(f["amplitude"]), phase=np.array(f["phase"]),
                      frequency=5.21e9, bandwidth=20e6, num_subcarriers=56,
                      num_antennas=3, snr=15.0, metadata={})
        pre = proc.preprocess_csi_data(csi)
        feat = proc.extract_features(pre)
        res = proc.detect_human_presence(feat)
        proc.add_to_history(csi)
        confs.append(res.confidence)
        if res.human_detected: n_det+=1
    print(f"{tag:<34} detected={n_det}/{len(frames)} ({100*n_det/len(frames):.1f}%) conf_med={np.median(confs):.3f}")

run(gen.generate_csi_frames(params), "CON persona (breathing+walking)")
p2 = dict(params); p2["breathing_depth"]=0.0; p2["walking_depth"]=0.0
run(gen.generate_csi_frames(p2), "SIN persona (modulacion 0)")
# pure noise control
rng = np.random.RandomState(7)
noise_frames = [{"amplitude": np.abs(rng.randn(3,56))*0.1, "phase": rng.uniform(-np.pi,np.pi,(3,56))} for _ in range(1000)]
run(noise_frames, "ruido puro (sin canal)")
