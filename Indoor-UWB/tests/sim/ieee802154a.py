#!/usr/bin/env python3
"""ieee802154a.py - canal UWB IEEE 802.15.4a (CM1 residencial LOS, CM2 residencial NLOS).

Implementacion propia del modelo estocastico de Saleh-Valenzuela en clusters del
informe final del grupo 802.15.4a (Molisch et al., doc. 15-04-0662-02-004a).
Parametros [leido del informe, Tabla de CM1-CM4]:
  https://www.ieee802.org/15/pub/04/15-04-0662-02-004a-channel-model-final-report-r1.pdf
  (mismos valores en MERL TR-2003-73, mismos autores)

Que aporta al tunel de viento (Indoor-UWB/tests/sim):
  - PDP realista por enlace tag-anchor en casa (LOS/NLOS), con estadisticas
    publicadas contra las que validar (exceso medio, spread rms, NP10dB, NP85%).
  - Sesgo de deteccion del primer camino (leading edge) -> error de ranging
    positivo en NLOS, la fuente fisica del p_nlos de dw3000_sim.py. [simulado]

Toda cifra generada aqui es SIMULADA; las dianas de validacion son del informe.
"""
import numpy as np

# Parametros del informe 802.15.4a [leido]. Las dianas (mean_excess_ns, rms_ds_ns,
# np10db, np85) son las "Model Characteristics" publicadas para validar.
CM = {
    "CM1": dict(Lambda=0.0233, lam=2.5, Gamma=7.1, gamma=4.3,
                sigma_db=3.3941, sigmax_db=3.0, los=True,
                mean_excess_ns=5.0, rms_ds_ns=5.0, np10db=12.5, np85=20.8),
    "CM2": dict(Lambda=0.4, lam=0.5, Gamma=5.5, gamma=6.7,
                sigma_db=3.3941, sigmax_db=3.0, los=False,
                mean_excess_ns=9.9, rms_ds_ns=8.0, np10db=15.3, np85=33.9),
}

C_M_S = 299792458.0


def generate_pdp(model="CM1", seed=None, max_delay_ns=300.0):
    """Una realizacion de la PDP.

    Devuelve (delays_ns, amps): delays en ns desde el primer camino posible y
    amplitudes reales con signo (fase 0/pi, modelo 15.4a en banda base).
    Energia total normalizada a 1 (convencion del informe); la sombra lognormal
    X (sigmax_db) se devuelve aparte como ganancia de bloque.
    """
    p = CM[model]
    rng = np.random.default_rng(seed)
    delays, amps = [], []
    t_cluster = 0.0 if p["los"] else rng.exponential(1.0 / p["Lambda"])
    while t_cluster <= max_delay_ns:
        k_cluster = 10.0 ** (rng.normal(0.0, p["sigma_db"]) / 20.0)
        t_ray = 0.0
        while t_cluster + t_ray <= max_delay_ns:
            k_ray = 10.0 ** (rng.normal(0.0, p["sigma_db"]) / 20.0)
            power = np.exp(-t_cluster / p["Gamma"]) * np.exp(-t_ray / p["gamma"])
            amp = np.sqrt(power) * k_cluster * k_ray * rng.choice([-1.0, 1.0])
            delays.append(t_cluster + t_ray)
            amps.append(amp)
            t_ray += rng.exponential(1.0 / p["lam"])
        t_cluster += rng.exponential(1.0 / p["Lambda"])
    delays = np.asarray(delays)
    amps = np.asarray(amps)
    amps /= np.sqrt(np.sum(amps ** 2))  # energia de la realizacion = 1
    shadow = 10.0 ** (rng.normal(0.0, p["sigmax_db"]) / 20.0)
    return delays, amps * shadow


def pdp_stats(delays_ns, amps):
    """Exceso medio, spread rms, NP10dB y NP(85%) de una realizacion.
    Convencion del informe: retardos de EXCESO, relativos al primer camino."""
    e = amps ** 2
    delays_ns = delays_ns - delays_ns.min()
    w = e / e.sum()
    mean_excess = float(np.sum(w * delays_ns))
    rms = float(np.sqrt(np.sum(w * delays_ns ** 2) - mean_excess ** 2))
    edb = 10.0 * np.log10(e / e.max())
    np10 = int(np.sum(edb >= -10.0))
    order = np.argsort(-e)
    cum = np.cumsum(e[order])
    np85 = int(np.searchsorted(cum, 0.85 * e.sum()) + 1)
    return dict(mean_excess_ns=mean_excess, rms_ds_ns=rms, np10db=np10, np85=np85)


def first_path_bias_ns(delays_ns, amps, threshold=0.3):
    """Sesgo de deteccion del primer camino, modelo discreto simplificado
    [simulado]: el receptor marca el primer camino cuya energia supera
    `threshold` x la del camino mas fuerte (leading edge del DW3000).
    En NLOS el primer camino geometrico suele quedar bajo el umbral y el
    detector salta a un camino posterior -> error POSITIVO de ranging.
    Devuelve ns respecto al primer camino verdadero; multiplicar por c."""
    e = amps ** 2
    idx = int(np.argmax(e >= threshold * e.max()))
    return float(delays_ns[idx] - delays_ns.min())


def demo(n=200):
    """Validacion contra las dianas publicadas [simulado vs leido]."""
    for model in ("CM1", "CM2"):
        p = CM[model]
        stats = [pdp_stats(*generate_pdp(model, seed=s)) for s in range(n)]
        me = np.mean([s["mean_excess_ns"] for s in stats])
        rms = np.mean([s["rms_ds_ns"] for s in stats])
        np10 = np.mean([s["np10db"] for s in stats])
        np85 = np.mean([s["np85"] for s in stats])
        print(f"{model}: exceso medio {me:.1f} ns (diana {p['mean_excess_ns']}) | "
              f"rms {rms:.1f} ns (diana {p['rms_ds_ns']}) | "
              f"NP10dB {np10:.1f} (diana {p['np10db']}) | NP85% {np85:.1f} (diana {p['np85']})")
    for model in ("CM1", "CM2"):
        b = [first_path_bias_ns(*generate_pdp(model, seed=s)) for s in range(n)]
        print(f"{model}: sesgo leading-edge medio {np.mean(b):.2f} ns = "
              f"{np.mean(b) * C_M_S / 1e9:.2f} m, >30 cm en {100*np.mean(np.asarray(b)*C_M_S/1e9>0.3):.0f}% de realizaciones [simulado]")


if __name__ == "__main__":
    demo()
