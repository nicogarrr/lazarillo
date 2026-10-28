#!/usr/bin/env python3
"""dw3000_sim.py - simulador de rangos del DW3000 para el banco de pruebas.

Modelo por anchor y ciclo:
  - LOS:    d_medida = d_real + N(0, sigma_los)
  - NLOS:   con prob p_nlos, bias positivo U(bias_min, bias_max) (el tipico
            sesgo positivo UWB por rebotes) y sigma mayor
  - dropout: con prob p_drop el anchor no responde este ciclo
  - dead:    anchors muertos permanentemente (p.ej. {3, 6})
  - RSSI:   rssi = -78 - 20*log10(d_medida) + N(0, 1) [- 5 si NLOS]
            (modelo log-distancia; calibrado para dar -80..-95 dBm en la sala,
             en el rango que usa el firmware: peso = 10^((rssi+90)/20))

El DW3000 real NO se emula (SPI, tiempos de radio, TDMA): solo el dato que el
firmware consume tras convertToCM()/getSignalStrength().
"""
import math
import random


def rssi_model(d: float) -> float:
    """RSSI determinista en funcion de la distancia (para replay de CSVs)."""
    return -78.0 - 20.0 * math.log10(max(d, 0.1))


class RangeSim:
    def __init__(self, anchors, sigma_los=0.10, p_nlos=0.0,
                 nlos_bias=(0.10, 0.50), sigma_nlos=0.15, p_drop=0.0,
                 dead=frozenset(), seed=1):
        self.anchors = anchors
        self.sigma_los = sigma_los
        self.p_nlos = p_nlos
        self.nlos_bias = nlos_bias
        self.sigma_nlos = sigma_nlos
        self.p_drop = p_drop
        self.dead = dead  # indices 0-based
        self.rng = random.Random(seed)

    def cycle(self, px, py, pz):
        """Devuelve (d[6], s[6], r[6]) para una posicion verdadera."""
        d = [0.0] * len(self.anchors)
        s = [-120.0] * len(self.anchors)
        r = [0] * len(self.anchors)
        for i, (ax, ay, az) in enumerate(self.anchors):
            if i in self.dead:
                continue
            if self.rng.random() < self.p_drop:
                continue
            true_d = math.sqrt((px-ax)**2 + (py-ay)**2 + (pz-az)**2)
            nlos = self.rng.random() < self.p_nlos
            if nlos:
                meas = (true_d + self.rng.uniform(*self.nlos_bias)
                        + self.rng.gauss(0.0, self.sigma_nlos))
                rssi = rssi_model(meas) - 5.0 + self.rng.gauss(0.0, 1.0)
            else:
                meas = true_d + self.rng.gauss(0.0, self.sigma_los)
                rssi = rssi_model(meas) + self.rng.gauss(0.0, 1.0)
            d[i] = max(meas, 0.0)
            s[i] = rssi
            r[i] = 1
        return d, s, r


def load_anchors(sketch_path):
    """Parsea anchorsPos del sketch (fuente unica de verdad de la geometria)."""
    import re
    src = open(sketch_path, encoding="utf-8").read()
    m = re.search(r"anchorsPos\[NUM_ANCHORS\]\[3\]\s*=\s*\{(.*?)\};", src, re.S)
    if not m:
        raise SystemExit("no se encontro anchorsPos en el sketch")
    pts = re.findall(r"\{\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\}", m.group(1))
    return [(float(x), float(y), float(z)) for x, y, z in pts]
