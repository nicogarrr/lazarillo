#!/usr/bin/env python3
"""dw3000_sim.py - simulador de rangos del DW3000 para el banco de pruebas.

Modelo por anchor y ciclo (todas las fuentes son opcionales y combinables):

  - LOS:      d_medida = d_real + N(0, sigma_los)
  - NLOS:     con prob p_nlos, sesgo POSITIVO U(bias_min, bias_max) (rebotes)
              y sigma mayor; el sesgo crece al caer la potencia (modelo
              potencia-dependiente, cf. Shalaby et al. 2022)
  - dropout:  con prob p_drop el anchor no responde este ciclo
  - dead:     anchors muertos permanentemente (p.ej. {3, 6})
  - bias_anchor[i]: sesgo CONSTANTE por anchor (delay de antena mal calibrado,
              error en la posicion medida del anchor). Calibrable desde CSV
              con calibrate_from_csv.py. ES LA CAUSA DOMINANTE DE LA Z MALA
              (ver INFORME): se proyecta a z ~4.5x mas que a xy.
  - outliers heavy-tail: con prob p_out, error extra U(0.5, 2.0) m con signo
              (multitrayecto fuerte / deteccion erronea del primer camino)
  - deriva de reloj: paseo aleatorio lento de modo comun (+-2 cm tipico;
              en DS-TWR la deriva se cancela casi toda, queda el residuo)
  - patron de antena vertical: sesgo k_el * |angulo_elevacion| (hipotesis;
              calibrar girando el tag, checklist fisico)
  - cuerpo humano: si un "cuerpo" (punto movil) cruza la linea tag-anchor,
              atenuacion + sesgo positivo extra U(0.1, 0.3) m
  - RSSI:     rssi = -78 - 20*log10(d_medida) + N(0, 1) [-5 NLOS] [-8 cuerpo]
  - barrido secuencial (positions=): el firmware no mide las 6 anclas a la
    vez, las recorre dentro del slot TDMA (33 ms); con el tag en movimiento
    cada rango pertenece a una posicion distinta. positions[i] es la
    posicion verdadera del tag cuando se midio el ancla i.

El DW3000 real NO se emula (SPI, timestamps de 15.65 ps, TDMA en el aire):
solo el dato que el firmware consume tras convertToCM()/getSignalStrength().
"""
import math
import random


def rssi_model(d: float) -> float:
    """RSSI determinista en funcion de la distancia (para replay de CSVs)."""
    return -78.0 - 20.0 * math.log10(max(d, 0.1))


class RangeSim:
    def __init__(self, anchors, sigma_los=0.10, p_nlos=0.0,
                 nlos_bias=(0.10, 0.50), sigma_nlos=0.15, p_drop=0.0,
                 dead=frozenset(), seed=1,
                 bias_anchor=None, p_out=0.0, clock_drift=False,
                 k_el=0.0, body=None, rssi_sigma=3.6):
        self.anchors = anchors
        self.sigma_los = sigma_los
        self.p_nlos = p_nlos
        self.nlos_bias = nlos_bias
        self.sigma_nlos = sigma_nlos
        self.p_drop = p_drop
        self.dead = dead  # indices 0-based
        self.rng = random.Random(seed)
        self.bias_anchor = bias_anchor or [0.0] * len(anchors)
        self.p_out = p_out
        self.clock_drift = clock_drift
        self._drift = 0.0
        self.k_el = k_el          # m de sesgo por radian de elevacion
        self.body = body          # (x, y, radio_m) o None; se mueve con set_body()
        # dispersion RSSI por muestra [medido CSV uwb_ranging_*, lote 19:
        # sigma residual 3.6 dB tras quitar tendencia -20log10(d)].
        # El valor anterior del repo era 1.0 dB (demasiado limpio); pasar
        # rssi_sigma=1.0 reproduce el banco historico.
        if not math.isfinite(rssi_sigma) or rssi_sigma < 0:
            raise ValueError("rssi_sigma must be finite and nonnegative")
        self.rssi_sigma = rssi_sigma

    def set_body(self, xy):
        self.body = (xy[0], xy[1], 0.35) if xy else None

    def _body_blocks(self, p, a):
        if not self.body:
            return False
        bx, by, br = self.body
        # distancia del punto (bx,by) al segmento p->a en 2D
        px, py, _ = p; ax, ay, _ = a
        vx, vy = ax - px, ay - py
        L2 = vx * vx + vy * vy
        if L2 < 1e-9:
            return False
        t = max(0.0, min(1.0, ((bx - px) * vx + (by - py) * vy) / L2))
        cx, cy = px + t * vx, py + t * vy
        return math.hypot(bx - cx, by - cy) < br

    def cycle(self, px, py, pz, positions=None):
        """Devuelve (d[6], s[6], r[6]) para una posicion verdadera.

        positions (opcional): posicion verdadera por ancla, para el barrido
        secuencial; sin el, todas comparten (px, py, pz) como siempre y la
        secuencia RNG no cambia."""
        d = [0.0] * len(self.anchors)
        s = [-120.0] * len(self.anchors)
        r = [0] * len(self.anchors)
        if self.clock_drift:
            # OU lento: deriva comun residual post DS-TWR (~minutos)
            self._drift += self.rng.gauss(0.0, 0.0005)
            self._drift *= 0.999
        for i, (ax, ay, az) in enumerate(self.anchors):
            if i in self.dead:
                continue
            if self.rng.random() < self.p_drop:
                continue
            qx, qy, qz = positions[i] if positions is not None else (px, py, pz)
            true_d = math.sqrt((qx-ax)**2 + (qy-ay)**2 + (qz-az)**2)
            el = math.atan2(abs(qz - az), math.hypot(qx-ax, qy-ay) + 1e-9)
            bias = self.bias_anchor[i] + self._drift + self.k_el * el
            nlos = self.rng.random() < self.p_nlos
            body = self._body_blocks((qx, qy, qz), (ax, ay, az))
            if nlos:
                # sesgo positivo; mayor cuanto peor la potencia (Shalaby 2022)
                b0 = self.rng.uniform(*self.nlos_bias)
                bias += b0 + 0.15 * max(0.0, (rssi_model(true_d) + 90.0) / -10.0)
                sigma = self.sigma_nlos
            else:
                sigma = self.sigma_los
            if body:
                bias += self.rng.uniform(0.10, 0.30)
                sigma = max(sigma, 0.12)
            meas = true_d + bias + self.rng.gauss(0.0, sigma)
            if self.p_out > 0 and self.rng.random() < self.p_out:
                meas += self.rng.choice([-1, 1]) * self.rng.uniform(0.5, 2.0)
            rssi = rssi_model(max(meas, 0.1)) + self.rng.gauss(0.0, self.rssi_sigma)
            if nlos:
                rssi -= 5.0
            if body:
                rssi -= 8.0
            d[i] = max(meas, 0.0)
            s[i] = rssi
            r[i] = 1
        return d, s, r


def load_anchors(sketch_path):
    """Parsea la geometria de anclas del sketch (fuente unica de verdad).

    El sketch declara el default de fabrica en anchorsPosDefault y lo copia al
    array runtime anchorsPos en el boot (loadAnchorConfig). Sin config de casa
    en NVS el valor efectivo es el default: se parsea el bloque inicializado,
    sea anchorsPosDefault (sketch con config runtime) o anchorsPos (sketches
    antiguos con el array const).
    """
    import re
    src = open(sketch_path, encoding="utf-8").read()
    m = re.search(r"anchorsPosDefault\[NUM_ANCHORS\]\[3\]\s*=\s*\{(.*?)\};", src, re.S)
    if not m:
        m = re.search(r"anchorsPos\[NUM_ANCHORS\]\[3\]\s*=\s*\{(.*?)\};", src, re.S)
    if not m:
        raise SystemExit("no se encontro anchorsPosDefault ni anchorsPos en el sketch")
    pts = re.findall(r"\{\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\}", m.group(1))
    return [(float(x), float(y), float(z)) for x, y, z in pts]
