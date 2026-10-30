"""Port Python de calculateMedian + kalmanFilterDistance de uwb_tag.ino
(mediana 5, Kalman con q_eff = q + 2*innov^2 tope 1.0, clamp medida >= 0.2).
Validado contra el codigo REAL compilado en host por
test_distfilter_vs_firmware.py. No es la fuente de verdad: lo es el sketch."""
import numpy as np


class FirmwareDistFilter:
    W = 5

    def __init__(self, n):
        self.buf = np.zeros((n, self.W)); self.idx = np.zeros(n, int)
        self.init = np.zeros(n, bool)
        self.kx = np.zeros(n); self.kp = np.zeros(n)
        self.q = 0.06; self.r = 0.06

    def update(self, i, meas):
        # orden del firmware: mediana primero, luego Kalman (clamp dentro del Kalman)
        if not self.init[i]:
            self.buf[i, :] = meas; self.init[i] = True
        self.buf[i, self.idx[i]] = meas; self.idx[i] = (self.idx[i] + 1) % self.W
        med = float(np.sort(self.buf[i])[self.W // 2])
        m = max(med, 0.2)
        inn = m - self.kx[i]
        q = min(self.q + 2.0 * inn * inn, 1.0)
        self.kp[i] += q
        k = self.kp[i] / (self.kp[i] + self.r)
        self.kx[i] += k * (m - self.kx[i])
        self.kp[i] *= (1 - k)
        return self.kx[i]
