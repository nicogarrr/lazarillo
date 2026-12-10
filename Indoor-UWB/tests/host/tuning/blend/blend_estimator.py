"""blend_estimator.py - mezcla ONLINE de dos estimadores de posicion.

Responde a la pregunta de Nico "podemos crear una mezcla?" sobre los
resultados [SIMULADO] de la comparativa de estimadores (tuning/README.md,
PR #181): ninguna alternativa domina (el EKF afinado gana XY en pista pero
pierde Z; el firmware conserva Z mejor; GTSAM es offline y ~60x mas caro).

Este modulo combina POR CICLO la salida del pipeline del firmware
(x, y, z, fix) con la de un filtro alternativo online (p. ej. EKF
posicion+velocidad sobre fixes Gauss-Newton), sin tocar ninguno de los dos.
Es solo stdlib (math) y sin estado global: traducible a C mas adelante.

Reglas candidatas (todas: Z siempre del firmware salvo fallback; el EKF
pierde Z en movimiento rapido y el firmware la conserva con sus limites y
prefiltros [SIMULADO, tuning_compare.json]):

  axis         XY del alternativo, Z del firmware.
  speed_gate   XY del alternativo solo cuando la velocidad estimada por el
               propio filtro alternativo supera v_gate (histeresis v_hyst:
               entra > v_gate, sale < v_gate - v_hyst); en reposo/lento, XY
               del firmware. Seleccion por regimen SIN usar verdad-terreno.
  innov_weight XY = w*alt + (1-w)*fw, w = 1/(1+(innov/i0)^2); innov es la
               innovacion del ultimo update del alternativo (|fix GN -
               prediccion|). Un fix que salta mucho respecto a la prediccion
               (sospecha NLOS/outlier) devuelve el peso al firmware.
  rms_weight   XY = w*alt + (1-w)*fw, w = clip(1 - gn_rms/r0, 0, 1); gn_rms
               es el RMS residual del fix Gauss-Newton del ciclo.

Fallbacks (todas las reglas): si solo un estimador tiene fix en el ciclo, se
usa entero; si ninguno tiene, no hay fix. La mascara de fix de la mezcla es
la UNION de las dos mascaras (se reporta fix_rate en la evaluacion).

TODO [SIMULADO]: ninguna de estas reglas ha tocado hardware; la evaluacion
(evaluate_blend.py) usa el banco de escenarios con separacion
afinado/retenido. No es un estimador default: el firmware no cambia.
"""

MODES = ("axis", "speed_gate", "innov_weight", "rms_weight")


class BlendConfig:
    def __init__(self, mode="axis", v_gate=2.0, v_hyst=0.3, i0=0.5, r0=0.3):
        if mode not in MODES:
            raise ValueError("mode desconocido: %r (validos: %s)" % (mode, MODES))
        if v_hyst < 0 or v_hyst >= v_gate:
            raise ValueError("v_hyst debe cumplir 0 <= v_hyst < v_gate")
        if i0 <= 0 or r0 <= 0:
            raise ValueError("i0 y r0 deben ser > 0")
        self.mode = mode
        self.v_gate = float(v_gate)
        self.v_hyst = float(v_hyst)
        self.i0 = float(i0)
        self.r0 = float(r0)

    def as_dict(self):
        return dict(mode=self.mode, v_gate=self.v_gate, v_hyst=self.v_hyst,
                    i0=self.i0, r0=self.r0)

    @staticmethod
    def from_dict(d):
        return BlendConfig(**{k: d[k] for k in ("mode", "v_gate", "v_hyst",
                                                "i0", "r0") if k in d})


class BlendEstimator:
    """Mezcla causal por ciclo. fw/alt: None o (x, y, z)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._fast = False  # estado de la histeresis de speed_gate

    def reset(self):
        self._fast = False

    def _weight(self, alt_speed, alt_innov, gn_rms):
        """Peso w en [0,1] de la XY del alternativo (1 = toda del alt)."""
        c = self.cfg
        if c.mode == "axis":
            return 1.0
        if c.mode == "speed_gate":
            v = alt_speed if alt_speed is not None else 0.0
            if self._fast:
                self._fast = v >= c.v_gate - c.v_hyst
            else:
                self._fast = v > c.v_gate
            return 1.0 if self._fast else 0.0
        if c.mode == "innov_weight":
            if alt_innov is None:
                return 1.0  # sin update este ciclo: nada que desconfiar
            r = alt_innov / c.i0
            return 1.0 / (1.0 + r * r)
        # rms_weight
        if gn_rms is None:
            return 1.0
        w = 1.0 - gn_rms / c.r0
        return 0.0 if w < 0.0 else (1.0 if w > 1.0 else w)

    def step(self, fw, alt, alt_speed=None, alt_innov=None, gn_rms=None):
        """Un ciclo. Devuelve (x, y, z, fix) con fix 0/1."""
        if fw is None and alt is None:
            return (0.0, 0.0, 0.0, 0)
        if fw is None:
            return (alt[0], alt[1], alt[2], 1)
        if alt is None:
            return (fw[0], fw[1], fw[2], 1)
        w = self._weight(alt_speed, alt_innov, gn_rms)
        x = w * alt[0] + (1.0 - w) * fw[0]
        y = w * alt[1] + (1.0 - w) * fw[1]
        return (x, y, fw[2], 1)
