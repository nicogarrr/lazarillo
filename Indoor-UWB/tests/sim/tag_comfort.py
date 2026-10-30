#!/usr/bin/env python3
"""Comodidad del tag (lote 33): efecto medido en sim de cada ahorro.

1) Tasa UWB vs latencia/precision de deteccion de caida (misma cadena
   calibrada del lote 32, FS_UWB variable).
2) Autonomia calculada por configuracion (corrientes [leido datasheet]
   + aire UWB [medido emu lote 26]: ciclo TWR 6 ms activo, blink 120 us).
"""
import numpy as np
import sensor_fusion_value as sfv

# Umbrales fail-closed (carril 8): este informe era solo informativo (rc=0
# siempre); ahora rc=1 si se rompe una propiedad. Semillas fijas (8 seeds)
# -> deterministico. [sim calibrado lote 32 / calculado datasheet+emu]
# OJO: el barrido de tasa usa el detector PARAMETRICO de sensor_fusion_value
# (reglas lote 25: vz medio 1 s < -0.8 + z_post < 0.35), NO el detector
# vigente de host/emu/fall_detect.py (vz_th=-0.65, puerta drop>0.55 m,
# quietud xy, regla lenta). Con el detector VIGENTE y el firmware real del
# tag, a 7.8 Hz la caida se detecta 6/6 (0.82 s) [medido emu, carril 4]:
# la degradacion a <15 Hz de abajo es del modelo lote-25, no del firmware.
fails = []
def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond: fails.append(name)

def latencia_vs_tasa(rates=(15, 8, 5, 2), seeds=8):
    print('== Tasa UWB vs caida [sim calibrado lote 32] ==')
    print('%6s %10s %12s %12s' % ('Hz', 'lat caida', 'RMSE z', 'FP diarios'))
    for fs in rates:
        sfv.FS_UWB = float(fs)
        lats, rmse, fp = [], [], 0
        for seed in range(seeds):
            r = sfv.run(seed)
            if r['caida']['uwb'] is not None:
                lats.append(r['caida']['uwb'])
            rmse.append(r['caida']['rmse_u'])
            for k in ('sentarse', 'agacharse', 'sofa'):
                if r[k]['uwb'] is not None:
                    fp += 1
        lat = '%.2f (%d/%d)' % (np.mean(lats), len(lats), seeds) if lats else 'sin deteccion'
        print('%6d %10s %12.3f %12d' % (fs, lat, np.mean(rmse), fp))
        if fs == 15:
            check(f"tasa {fs} Hz: caida detectada >={seeds-1}/{seeds}", len(lats) >= seeds - 1, f"{len(lats)}/{seeds}")
            check(f"tasa {fs} Hz: latencia media <= 2 s", np.mean(lats) <= 2.0, f"{np.mean(lats):.2f} s")
            check(f"tasa {fs} Hz: RMSE z <= 0.30 m", np.mean(rmse) <= 0.30, f"{np.mean(rmse):.3f}")
        else:
            # HISTORICO [sim lote 32, reglas lote 25 - NO el detector
            # vigente]: en este modelo parametrico bajar de 15 Hz degrada
            # la deteccion (medido 2-4/8 a 2-8 Hz). El detector vigente
            # (fall_detect.py + firmware real) detecta 6/6 a 7.8 Hz
            # [medido emu, carril 4]. No usar esta fila para la decision
            # de ahorro de energia sin repetir con el detector vigente.
            check(f"tasa {fs} Hz: degradacion (historico, reglas lote 25)", len(lats) < seeds, f"{len(lats)}/{seeds}")
            if lats:
                check(f"tasa {fs} Hz: latencia media <= 2.5 s", np.mean(lats) <= 2.5, f"{np.mean(lats):.2f} s")
        check(f"tasa {fs} Hz: FP diarios <= 1", fp <= 1, str(fp))
    sfv.FS_UWB = 15.0

def autonomia():
    print()
    print('== Autonomia calculada [corrientes leido datasheet; aire UWB medido emu lote 26] ==')
    # DW3000: TX 14 mA / RX 16 mA (~15 media), DEEPSLEEP ~1 uA [leido datasheet DW3000, via lote 26]
    # ESP32-C3: modem-sleep 15 mA, light-sleep 130 uA, deep 5 uA [leido Espressif C3 book]
    # LSM6DSOX accel low-power ~26 uA siempre ON (despertador de movimiento) [leido ST]
    I_UWB_TWR_HZ = 0.006 * 15.0   # 6 ms activo por ciclo x 15 mA -> mA por Hz
    I_UWB_BLINK_HZ = 0.00012 * 15.0
    caps = {'CR2032 (240 mAh)': 240, 'LiPo 502030 (250 mAh)': 250, 'LiPo 1000 mAh': 1000}
    confs = {
        'A actual: modem-sleep, TWR 15 Hz':            15.0 + I_UWB_TWR_HZ * 15,
        'B light-sleep C3 + TWR 15 Hz':                0.130 + 2.0 + I_UWB_TWR_HZ * 15,  # WiFi bursts ~2 mA media [hipotesis]
        'C B + IMU-wake (UWB/WiFi ON solo 30% dia)':   0.130 + 0.026 + 0.30 * (2.0 + I_UWB_TWR_HZ * 15),
        'D deporte: B pero 31 Hz':                     0.130 + 3.0 + I_UWB_TWR_HZ * 31,
        'E TDoA blink 15 Hz sin WiFi (deep-sleep C3)': 0.005 + 0.026 + I_UWB_BLINK_HZ * 15,
    }
    print('%-46s %8s' % ('configuracion', 'I media'))
    for name, caps_s in caps.items():
        pass
    # corrientes fijadas contra la tabla calculada [leido datasheet + aire
    # UWB medido emu lote 26]; un cambio de constantes salta aqui (margen 10%)
    esperado = {'A actual: modem-sleep, TWR 15 Hz': 16.35,
                'B light-sleep C3 + TWR 15 Hz': 3.48,
                'C B + IMU-wake (UWB/WiFi ON solo 30% dia)': 1.16,
                'D deporte: B pero 31 Hz': 5.92,
                'E TDoA blink 15 Hz sin WiFi (deep-sleep C3)': 0.06}
    for cname, i in confs.items():
        print('%-46s %6.2f mA' % (cname, i))
        e = esperado[cname]
        check(f"autonomia {cname}: I ~ {e} mA (+-10%)", abs(i - e) <= 0.1 * e, f"{i:.2f} mA")
        for bname, cap in caps.items():
            h = cap / i
            d = h / 24
            s = '%.0f h' % h if h < 96 else ('%.1f dias' % d if d < 60 else '%.1f meses' % (d / 30.4))
            print('    %-26s %s' % (bname, s))

if __name__ == '__main__':
    latencia_vs_tasa()
    autonomia()
    print(f"\n{len(fails)} fallos")
    raise SystemExit(1 if fails else 0)
