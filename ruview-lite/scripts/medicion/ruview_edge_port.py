"""Faithful port of RuView esp32-csi-node edge_processing.c presence/fall pipeline.
Source: ruvnet/RuView @ 3686bc77, firmware/esp32-csi-node/main/edge_processing.c
  - extract_phase: atan2(Q, I) per subcarrier              (edge_processing.c:146)
  - unwrap_phase: incremental unwrap vs prev frame         (edge_processing.c:154)
  - Welford variance per subcarrier over whole stream      (edge_processing.c:1126)
  - top-K=8 by variance, recomputed every 100 frames       (edge_processing.c:1134, nvs_config.c default 8)
  - primary_phase = phase of top-variance subcarrier       (edge_processing.c:1141)
  - motion_energy = variance of last 20 primary_phase      (edge_processing.c:1182-1194)
  - presence_score = motion_energy                         (edge_processing.c:1197)
  - autocalibration: first 1200 frames, thresh=mean+3*sigma (min 0.01) (edge_processing.c:540-566, EDGE_CALIB_FRAMES=1200, SIGMA_MULT=3)
  - presence flag: hysteresis 0.5x, clear after 5 frames   (edge_processing.c:505-533, HYST=0.5, CLEAR_FRAMES=5)
  - fall: accel=|d(velocity)|>15.0 for 3 consec frames, cooldown 5s (edge_processing.c:1218-1244, nvs_config.c:73)
"""
import numpy as np

EDGE_CALIB_FRAMES = 1200
EDGE_CALIB_SIGMA_MULT = 3.0
EDGE_PRESENCE_HYST_RATIO = 0.5
EDGE_PRESENCE_CLEAR_FRAMES = 5
EDGE_FALL_CONSEC_MIN = 3
EDGE_FALL_COOLDOWN_MS = 5000
TOP_K = 8

class EdgeNode:
    def __init__(self, n_sc, sample_rate, fall_thresh=15.0, calib_frames=EDGE_CALIB_FRAMES,
                 fixed_presence_thresh=None):
        self.n_sc = n_sc; self.fs = sample_rate
        self.fall_thresh = fall_thresh
        self.calib_frames = calib_frames
        self.fixed_thresh = fixed_presence_thresh
        self.prev_phase = None
        self.w_n = np.zeros(n_sc); self.w_mean = np.zeros(n_sc); self.w_m2 = np.zeros(n_sc)
        self.top_k = None
        self.ph_hist = np.zeros(256); self.h_idx = 0; self.h_len = 0
        self.calib_sum = 0.0; self.calib_sumsq = 0.0; self.calib_count = 0
        self.calibrated = False; self.adaptive_thresh = 0.0
        self.presence = False; self.below_count = 0
        self.prev_velocity = 0.0
        self.fall_consec = 0; self.fall_last_alert_ms = -1e18; self.fall_detected = False
        self.frame_count = 0

    def process(self, iq):
        """iq: int array len 2*n_sc (interleaved I,Q). Returns dict of outputs."""
        i = iq[0::2].astype(np.float64); q = iq[1::2].astype(np.float64)
        raw = np.arctan2(q, i)
        if self.prev_phase is None:
            phases = raw
        else:
            diff = raw - self.prev_phase
            diff = np.where(diff > np.pi, diff - 2*np.pi, diff)
            diff = np.where(diff < -np.pi, diff + 2*np.pi, diff)
            phases = self.prev_phase + diff
        self.prev_phase = phases
        # Welford update
        self.w_n += 1
        delta = phases - self.w_mean
        self.w_mean += delta / self.w_n
        self.w_m2 += delta * (phases - self.w_mean)
        # top-K every 100 frames
        if self.frame_count % 100 == 1 or self.top_k is None:
            var = self.w_m2 / np.maximum(self.w_n, 1)
            k = min(TOP_K, self.n_sc)
            self.top_k = np.argsort(var)[::-1][:k]
        self.frame_count += 1
        primary = phases[self.top_k[0]]
        self.ph_hist[self.h_idx] = primary
        self.h_idx = (self.h_idx + 1) % 256
        self.h_len = min(self.h_len + 1, 256)
        out = {"presence": self.presence, "fall": False, "motion": 0.0,
               "threshold": None, "calibrated": self.calibrated}
        if self.h_len >= 10:
            window = min(self.h_len, 20)
            idx = (self.h_idx - 1 - np.arange(window)) % 256
            w = self.ph_hist[idx]
            motion = float(np.var(w))
        else:
            motion = 0.0
        out["motion"] = motion
        score = motion
        # calibration
        if not self.calibrated and self.fixed_thresh is None:
            self.calib_sum += score; self.calib_sumsq += score*score; self.calib_count += 1
            if self.calib_count >= self.calib_frames:
                mean = self.calib_sum / self.calib_count
                var = self.calib_sumsq / self.calib_count - mean*mean
                sigma = np.sqrt(var) if var > 0 else 0.001
                self.adaptive_thresh = max(mean + EDGE_CALIB_SIGMA_MULT*sigma, 0.01)
                self.calibrated = True
        if self.fixed_thresh is not None:
            threshold = self.fixed_thresh
        elif self.calibrated:
            threshold = self.adaptive_thresh
        else:
            threshold = 0.05
        out["threshold"] = threshold; out["calibrated"] = self.calibrated
        # hysteresis flag
        low = threshold * EDGE_PRESENCE_HYST_RATIO
        if score > threshold:
            self.below_count = 0; self.presence = True
        elif score >= low:
            self.below_count = 0
        else:
            self.below_count = min(self.below_count + 1, 255)
            if self.presence and self.below_count >= EDGE_PRESENCE_CLEAR_FRAMES:
                self.below_count = 0; self.presence = False
        out["presence"] = self.presence
        # fall detection (needs >=3 history)
        if self.h_len >= 3:
            i0 = (self.h_idx - 1) % 256; i1 = (self.h_idx - 2) % 256
            velocity = self.ph_hist[i0] - self.ph_hist[i1]
            accel = abs(velocity - self.prev_velocity)
            self.prev_velocity = velocity
            if accel > self.fall_thresh:
                self.fall_consec += 1
            else:
                self.fall_consec = 0
            now_ms = self.frame_count / self.fs * 1000.0
            if self.fall_consec >= EDGE_FALL_CONSEC_MIN and (now_ms - self.fall_last_alert_ms) >= EDGE_FALL_COOLDOWN_MS:
                self.fall_detected = True; self.fall_last_alert_ms = now_ms; self.fall_consec = 0
                out["fall"] = True
            elif self.fall_consec == 0:
                self.fall_detected = False
        out["fall_state"] = self.fall_detected
        return out
