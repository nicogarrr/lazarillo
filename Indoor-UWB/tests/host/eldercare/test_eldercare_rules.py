#!/usr/bin/env python3
"""Tests host de las reglas de aviso para el escenario "ancianos"
(Indoor-UWB/eldercare/rules.py). TODO SIMULADO: posiciones sinteticas sobre
un plano de 4 estancias; ningun umbral esta validado clinicamente.

Cubiertas: rutina normal sin falsos positivos, sueno nocturno, siesta,
inmovilidad en aseo (aviso), inmovilidad en marco de puerta (UNKNOWN),
flapping de zona, tag no puesto (contrato IMU simulado), huecos de datos
(pausan, no reinician; NO_DATOS es aviso de dispositivo, no de persona),
hint CSI como priorizador (nunca suprime), reloj no creciente, NaN,
cooldown de VIGILANCIA (nunca de AVISO) e histeresis de zona.

Uso: python3 test_eldercare_rules.py   (rc != 0 si falla algo)
Escribe ademas tests/results/eldercare_dia_tipo.txt (determinista).
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent.parent / 'eldercare'))
import rules  # noqa: E402

PLAN = {'version': 1, 'units': 'm', 'zones': [
    {'id': 'salon',      'polygon': [[0, 0], [5, 0], [5, 4], [0, 4]]},
    {'id': 'dormitorio', 'polygon': [[0, 5], [5, 5], [5, 9], [0, 9]]},
    {'id': 'aseo',       'polygon': [[6, 0], [9, 0], [9, 3], [6, 3]]},
    {'id': 'pasillo',    'polygon': [[6, 4], [9, 4], [9, 9], [6, 9]]},
]}
# t = segundos desde medianoche local (utc_offset_min=0 en los tests)
SALON, DORM, ASEO, PUERTA = (2, 2), (2, 7), (7.5, 1.5), (2, 4.5)


def feed_still(m, t0, minutes, pos, dt=60, **kw):
    r = None
    for k in range(int(minutes * 60 / dt)):
        r = m.step(t0 + k * dt, pos[0], pos[1], **kw)
    return r, t0 + int(minutes * 60 / dt) * dt


def feed_move(m, t0, minutes, pos, dt=60, **kw):
    # vaivén de 0.5 m (> radio 0.25): quietud reiniciada en cada muestra
    r = None
    for k in range(int(minutes * 60 / dt)):
        r = m.step(t0 + k * dt, pos[0] + (0.5 if k % 2 else 0.0), pos[1], **kw)
    return r, t0 + int(minutes * 60 / dt) * dt


def events_of(m, kind):
    return [e for e in m.events if e['type'] == kind]


class TestConfig(unittest.TestCase):
    def test_plan_invalido(self):
        with self.assertRaises(ValueError):
            rules.ElderMonitor({'version': 2, 'units': 'm', 'zones': []})

    def test_umbral_invalido(self):
        with self.assertRaises(ValueError):
            rules.ElderMonitor(PLAN, rules={'aseo': {'watch_s': -5}})

    def test_watch_mayor_que_alert(self):
        with self.assertRaises(ValueError):
            rules.ElderMonitor(PLAN, rules={'aseo': {'watch_s': 2000}})

    def test_noche_invalida(self):
        with self.assertRaises(ValueError):
            rules.ElderMonitor(PLAN, night_windows=((25 * 60, 8 * 60),))

    def test_etiqueta_siempre(self):
        m = rules.ElderMonitor(PLAN)
        r = m.step(0, *SALON)
        self.assertIn('SIMULADO', r['label'])
        self.assertEqual(r['fall'], 'NOT_INFERRED')
        for e in m.events:
            self.assertIn('SIMULADO', e['label'])

    def test_max_age_configurable(self):
        # Default legacy 500 follows scan-room; Product passes the validated
        # config value so the slow layer cannot silently reject a fix that
        # Consumer already accepted (e.g. max_age_ms=1000).
        m = rules.ElderMonitor(PLAN)
        m.step(0, *SALON, age_ms=501)
        self.assertIsNone(m.last_valid_t)
        m = rules.ElderMonitor(PLAN, max_age_ms=1000)
        m.step(0, *SALON, age_ms=800)
        self.assertEqual(m.last_valid_t, 0)
        with self.assertRaises(ValueError):
            rules.ElderMonitor(PLAN, max_age_ms=0)
        with self.assertRaises(ValueError):
            rules.ElderMonitor(PLAN, max_age_ms=float('nan'))


class TestBaseTiempo(unittest.TestCase):
    """H7: la franja dia/noche usa epoch de pared (wall_t), NUNCA el reloj de
    ordenacion (monotono en vivo). Epoch fijo, sin depender del dia real."""

    NOCHE = 1767313800.0   # 2026-01-02 00:30:00 UTC (dentro de 22:00-08:00)
    DIA = 1767268800.0     # 2026-01-01 12:00:00 UTC

    def test_noche_no_usa_t_monotonico(self):
        m = rules.ElderMonitor(PLAN)
        # t de ordenacion cae a "mediodia" (12:00) si se usara como epoch;
        # wall_t fijo cae de noche. El codigo viejo avisaba en dormitorio.
        r, _ = feed_still(m, 12 * 3600, 4 * 60, DORM, wall_t=self.NOCHE)
        self.assertTrue(r['night'])
        self.assertEqual(r['state'], 'OK')
        self.assertEqual(events_of(m, 'aviso'), [])

    def test_dia_no_usa_t_monotonico(self):
        m = rules.ElderMonitor(PLAN)
        # t de ordenacion cae de noche (23:00) si se usara como epoch;
        # wall_t fijo es mediodia: 3 h20 quieto en cama de dia SI avisa.
        r, _ = feed_still(m, 23 * 3600, 200, DORM, wall_t=self.DIA)
        self.assertFalse(r['night'])
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_sin_wall_t_mantiene_modo_legacy(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 23 * 3600, 60, DORM)  # sin wall_t: t=epoch legacy
        self.assertTrue(r['night'])


class TestSinFalsosPositivos(unittest.TestCase):
    def test_dia_normal_sin_avisos(self):
        m = rules.ElderMonitor(PLAN)
        t = 7 * 3600
        _, t = feed_move(m, t, 30, DORM)           # se levanta, se mueve
        _, t = feed_move(m, t, 2, PUERTA)          # cruza al pasillo/aseo
        _, t = feed_still(m, t, 12, ASEO)          # aseo normal (< 15 min)
        _, t = feed_move(m, t, 2, PUERTA)
        _, t = feed_move(m, t, 240, SALON)         # manana activa en salon
        _, t = feed_still(m, t, 60, SALON)         # descanso sofa 1 h (< 90)
        _, t = feed_move(m, t, 300, SALON)         # tarde activa
        _, t = feed_move(m, t, 2, PUERTA)
        _, t = feed_move(m, t, 15, DORM)           # se acuesta 23:30 aprox
        self.assertEqual(events_of(m, 'vigilancia'), [])
        self.assertEqual(events_of(m, 'aviso'), [])

    def test_sueno_nocturno_sin_avisos(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 23 * 3600, 8 * 60, DORM)  # 23:00 -> 07:00
        self.assertEqual(events_of(m, 'vigilancia'), [])
        self.assertEqual(events_of(m, 'aviso'), [])
        self.assertEqual(r['state'], 'OK')
        self.assertTrue(r['night'])

    def test_siesta_sofa_vigilancia_sin_aviso(self):
        m = rules.ElderMonitor(PLAN)
        r, t = feed_still(m, 15 * 3600, 100, SALON)  # siesta 100 min
        self.assertEqual(len(events_of(m, 'vigilancia')), 1)
        self.assertEqual(events_of(m, 'aviso'), [])
        self.assertEqual(r['state'], 'VIGILANCIA')
        r, _ = feed_move(m, t, 3, SALON)           # se despierta
        self.assertEqual(r['state'], 'OK')
        self.assertEqual(len(events_of(m, 'resuelto')), 1)

    def test_flapping_de_puerta_sin_avisos(self):
        m = rules.ElderMonitor(PLAN)
        t = 10 * 3600
        pos = [SALON, PUERTA, ASEO, PUERTA]
        for k in range(60):                        # 60 min cruzando puertas
            p = pos[k % len(pos)]
            m.step(t + k * 60, p[0] + (k % 2) * 0.4, p[1])
        self.assertEqual(events_of(m, 'vigilancia'), [])
        self.assertEqual(events_of(m, 'aviso'), [])


class TestAvisos(unittest.TestCase):
    def test_inmovil_en_aseo_aviso(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 30, ASEO)
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(r['rule_zone'], 'aseo')
        self.assertEqual(len(events_of(m, 'vigilancia')), 1)
        self.assertEqual(len(events_of(m, 'aviso')), 1)
        ev = events_of(m, 'aviso')[0]
        self.assertGreaterEqual(ev['still_s'], 1500)

    def test_inmovil_en_marco_de_puerta_no_se_ignora(self):
        # borde entre salon y dormitorio: zona UNKNOWN con fixes validos
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 50, PUERTA)
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(r['rule_zone'], rules.UNKNOWN_ZONE)
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_dormitorio_de_dia_si_avisa(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 200, DORM)   # 3h20 de dia en cama
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_pasillo_aviso_rapido(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 20, (7.5, 6.5))
        self.assertEqual(r['state'], 'AVISO')       # transito: 10/15 min
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_hint_csi_prioriza_pero_nunca_suprime(self):
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 30, ASEO, csi_room_empty=True)
        self.assertEqual(r['state'], 'AVISO')       # el aviso sale igual
        self.assertEqual(r['priority'], 'POR_VERIFICAR')
        m2 = rules.ElderMonitor(PLAN)
        r2, _ = feed_still(m2, 12 * 3600, 30, ASEO, csi_room_empty=False)
        self.assertEqual(r2['priority'], 'CONFIRMADA_PRESENCIA')

    def test_csi_vacio_no_cierra_aviso(self):
        m = rules.ElderMonitor(PLAN)
        r, t = feed_still(m, 12 * 3600, 30, ASEO, csi_room_empty=True)
        self.assertEqual(r['state'], 'AVISO')
        r, _ = feed_still(m, t, 10, ASEO, csi_room_empty=True)
        # estancia "vacia" segun CSI: el aviso SIGUE abierto (solo prioriza)
        self.assertEqual(r['state'], 'AVISO')
        self.assertTrue(r['csi_room_empty'])
        self.assertEqual(r['priority'], 'POR_VERIFICAR')
        self.assertEqual(events_of(m, 'resuelto'), [])
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_estado_refleja_hint_csi_y_lo_limpia(self):
        m = rules.ElderMonitor(PLAN)
        r, t = feed_still(m, 12 * 3600, 2, ASEO, csi_room_empty=False)
        self.assertFalse(r['csi_room_empty'])
        m.update_csi_hint(None)          # observacion caducada/sin dato
        r = m.step(t + 60, *ASEO)
        self.assertIsNone(r['csi_room_empty'])

    def test_cooldown_solo_vigilancia_nunca_aviso(self):
        m = rules.ElderMonitor(PLAN, cooldown_watch_s=1200)
        r, t = feed_still(m, 12 * 3600, 16, ASEO)    # VIGILANCIA (15 min)
        self.assertEqual(r['state'], 'VIGILANCIA')
        _, t = feed_move(m, t, 2, PUERTA)            # se resuelve
        r, t = feed_still(m, t, 17, ASEO)            # quietud otra vez
        # dentro del cooldown la VIGILANCIA se suprime (16 min > 15)...
        self.assertEqual(r['state'], 'OK')
        self.assertEqual(len(events_of(m, 'vigilancia')), 1)
        # ...pero el AVISO nunca se enfria: al pasar de 25 min sale igual
        r, t = feed_still(m, t, 10, ASEO)
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(len(events_of(m, 'aviso')), 1)


class TestCasosLimite(unittest.TestCase):
    def test_tag_no_puesto_no_suprime_baseline_por_defecto(self):
        # contrato IMU (piloto): experimento separado, desactivado por
        # defecto, NO ruta de alarmas; baseline UWB no suprimible.
        m = rules.ElderMonitor(PLAN)
        r, _ = feed_still(m, 12 * 3600, 200, DORM, tag_worn=False)
        self.assertEqual(r['state'], 'AVISO')           # el baseline avisa igual
        self.assertIn('TAG_NO_PUESTO_SOSPECHA', r['tag_worn_note'])
        self.assertEqual(len(events_of(m, 'aviso')), 1)
        ev = events_of(m, 'tag_no_puesto_sospecha')
        self.assertEqual(len(ev), 1)                    # una sola anotacion
        self.assertFalse(ev[0]['supprime'])

    def test_tag_no_puesto_supresion_solo_optin_experimental(self):
        m = rules.ElderMonitor(PLAN, tag_worn_suppresses=True)
        r, _ = feed_still(m, 12 * 3600, 200, DORM, tag_worn=False)
        self.assertEqual(r['state'], 'TAG_NO_PUESTO')
        self.assertEqual(events_of(m, 'vigilancia'), [])
        self.assertEqual(events_of(m, 'aviso'), [])

    def test_hueco_largo_es_no_datos_no_persona(self):
        m = rules.ElderMonitor(PLAN)
        m.step(10 * 3600, *SALON)
        r = m.step(10 * 3600 + 2000, *SALON)         # 33 min sin muestras
        # al volver hay datos: el hueco queda registrado como aviso de
        # dispositivo (no_datos), nunca como inmovilidad de la persona
        self.assertEqual(r['state'], 'OK')
        ev = events_of(m, 'no_datos')
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['gap_s'], 2000)
        self.assertEqual(events_of(m, 'aviso'), [])
        self.assertTrue(any(e['type'] == 'datos_ok' for e in m.events))
        self.assertEqual(r['still_s'], 0)            # el hueco no sumo quietud

    def test_hueco_pausa_pero_no_reinicia_quietud(self):
        m = rules.ElderMonitor(PLAN)
        t = 12 * 3600
        _, t = feed_still(m, t, 11, ASEO)            # 600 s quieto con evidencia
        m.step(t + 300, *ASEO)                       # hueco de 6 min (> 120)
        r, _ = feed_still(m, t + 360, 15, ASEO)      # 900 s mas de quietud
        # 600 + 900 = 1500 s con evidencia -> AVISO pese al hueco
        self.assertEqual(r['state'], 'AVISO')
        self.assertEqual(len(events_of(m, 'vigilancia')), 1)
        self.assertEqual(len(events_of(m, 'aviso')), 1)

    def test_reloj_no_creciente_se_rechaza(self):
        m = rules.ElderMonitor(PLAN)
        m.step(100, *SALON)
        m.step(50, *SALON)                           # rechazada
        m.step(100, *SALON)                          # igual: rechazada
        self.assertEqual(m.rejected, 2)
        r = m.step(101, *SALON)
        self.assertEqual(r['state'], 'OK')

    def test_nan_es_muestra_invalida(self):
        m = rules.ElderMonitor(PLAN)
        m.step(0, *SALON)
        r = m.step(60, float('nan'), 2)
        self.assertEqual(r['zone'], 'salon')         # no cambia de zona
        self.assertEqual(r['state'], 'OK')

    def test_histeresis_de_zona(self):
        m = rules.ElderMonitor(PLAN, zone_confirm_s=10)
        _, t = feed_move(m, 0, 5, SALON)
        m.step(t, *DORM)                             # una muestra aislada
        r = m.step(t + 60, *SALON)                   # y vuelta
        self.assertEqual(r['zone'], 'salon')         # no hubo salto de zona

    def test_primera_muestra_ok(self):
        m = rules.ElderMonitor(PLAN)
        r = m.step(0, *SALON)
        self.assertEqual(r['state'], 'OK')
        self.assertEqual(r['dwell_s'], 0)
        self.assertEqual(r['still_s'], 0)


def dia_tipo():
    """Dos dias sinteticos completos. Dia 1: rutina normal -> 0 avisos.
    Dia 2: incluye 40 min inmovil en el aseo -> 1 VIGILANCIA + 1 AVISO,
    resueltos al moverse. Determinista. [SIMULADO]"""
    m = rules.ElderMonitor(PLAN)
    lines = ['# Dia tipo SIMULADO del escenario ancianos (sin hardware).',
             '# Ningun umbral esta validado clinicamente [supuesto].']
    t = 0
    for dia in (1, 2):
        start_events = len(m.events)
        _, t = feed_still(m, t, 7 * 60, DORM)            # duerme 00:00-07:00
        _, t = feed_move(m, t, 20, DORM)
        _, t = feed_move(m, t, 2, PUERTA)
        _, t = feed_still(m, t, 12, ASEO)                # aseo normal
        _, t = feed_move(m, t, 2, PUERTA)
        _, t = feed_move(m, t, 300, SALON)               # manana
        _, t = feed_still(m, t, 60, SALON)               # descanso sofa
        _, t = feed_move(m, t, 120, SALON)
        if dia == 2:
            _, t = feed_move(m, t, 2, PUERTA)
            _, t = feed_still(m, t, 40, ASEO)            # <-- evento: inmovil 40 min
            _, t = feed_move(m, t, 2, PUERTA)            # se recupera y sale
            _, t = feed_move(m, t, 240, SALON)
        else:
            _, t = feed_move(m, t, 362, SALON)
        _, t = feed_move(m, t, 2, PUERTA)
        _, t = feed_move(m, t, 20, DORM)                 # se acuesta ~23:30
        new = m.events[start_events:]
        n_w = len([e for e in new if e['type'] == 'vigilancia'])
        n_a = len([e for e in new if e['type'] == 'aviso'])
        lines.append('dia %d: vigilancia=%d aviso=%d resueltos=%d [SIMULADO]'
                     % (dia, n_w, n_a, len([e for e in new if e['type'] == 'resuelto'])))
        for e in new:
            lines.append('  t=%7.0f %-10s zona=%-9s quietud=%6.0f s'
                         % (e['t'], e['type'], str(e.get('zone')), e.get('still_s', 0)))
    out = HERE.parent.parent / 'results' / 'eldercare_dia_tipo.txt'
    out.write_text('\n'.join(lines) + '\n')
    return m


class TestDiaTipo(unittest.TestCase):
    def test_escenario_completo(self):
        m = dia_tipo()
        self.assertEqual(len(events_of(m, 'vigilancia')), 1)
        self.assertEqual(len(events_of(m, 'aviso')), 1)
        self.assertEqual(len(events_of(m, 'resuelto')), 1)
        self.assertEqual(m.rejected, 0)


if __name__ == '__main__':
    unittest.main(verbosity=1)
