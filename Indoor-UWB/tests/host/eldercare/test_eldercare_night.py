#!/usr/bin/env python3
"""Tests host de las reglas de bienestar nocturno (eldercare/night.py).

TODO SIMULADO: noche sintetica con sensor de cama, puerta/presencia de bano y
eventos de Eldercare. Ningun umbral esta validado clinicamente y el modulo no
detecta caidas: solo clasifica eventos externos.

Uso: python3 test_eldercare_night.py   (rc != 0 si falla algo)
Escribe ademas tests/results/eldercare_noche_demo.txt (determinista).
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent.parent / 'eldercare'))
import night  # noqa: E402
import rules  # noqa: E402

PLAN = {'version': 1, 'units': 'm', 'zones': [
    {'id': 'salon',      'polygon': [[0, 0], [5, 0], [5, 4], [0, 4]]},
    {'id': 'dormitorio', 'polygon': [[0, 5], [5, 5], [5, 9], [0, 9]]},
    {'id': 'aseo',       'polygon': [[6, 0], [9, 0], [9, 3], [6, 3]]},
    {'id': 'pasillo',    'polygon': [[6, 4], [9, 4], [9, 9], [6, 9]]},
]}

NOCHE = 23 * 3600


def events_of(m, kind):
    return [e for e in m.events if e['type'] == kind]


def summary_events(summary, kind):
    return [e for e in summary['events'] if e['type'] == kind]


def feed_block(m, t, minutes, **kw):
    r = None
    for k in range(minutes):
        r = m.step(t + k * 60, **kw)
    return r, t + minutes * 60


class TestConfig(unittest.TestCase):
    def test_umbral_cama_invalido(self):
        with self.assertRaises(ValueError):
            night.NightMonitor(bed_return_watch_s=3000, bed_return_alert_s=2000)

    def test_umbral_bano_invalido(self):
        with self.assertRaises(ValueError):
            night.NightMonitor(bathroom_s=0)

    def test_ventana_invalida(self):
        with self.assertRaises(ValueError):
            night.NightMonitor(night_windows=((25 * 60, 8 * 60),))

    def test_offset_debe_ser_entero(self):
        with self.assertRaises(ValueError):
            night.NightMonitor(utc_offset_min=1.5)

    def test_gracia_negativa(self):
        with self.assertRaises(ValueError):
            night.NightMonitor(morning_grace_s=-1)

    def test_etiqueta_siempre(self):
        m = night.NightMonitor()
        r = m.step(NOCHE, bed_occupied=True, in_bathroom=False,
                   zone='dormitorio')
        self.assertIn('SIMULADO', r['label'])
        self.assertEqual(r['fall'], 'NOT_INFERRED')
        self.assertTrue(r['simulated'])


class TestNocheNormal(unittest.TestCase):
    def _noche_normal(self):
        m = night.NightMonitor()
        t = NOCHE
        _, t = feed_block(m, t, 180, bed_occupied=True, in_bathroom=False,
                          zone='dormitorio')             # 23:00-01:59
        m.step(t, bed_occupied=False, in_bathroom=False, zone='pasillo')
        m.step(t + 60, bed_occupied=False, in_bathroom=True, zone='aseo')
        m.step(t + 120, bed_occupied=False, in_bathroom=True, zone='aseo')
        m.step(t + 180, bed_occupied=False, in_bathroom=True, zone='aseo')
        m.step(t + 240, bed_occupied=False, in_bathroom=False, zone='pasillo')
        m.step(t + 300, bed_occupied=True, in_bathroom=False,
               zone='dormitorio')                        # vuelve 02:05
        t += 360
        _, t = feed_block(m, t, 114, bed_occupied=True, in_bathroom=False,
                          zone='dormitorio')             # 02:06-03:59
        m.step(t, bed_occupied=False, in_bathroom=False, zone='pasillo')
        m.step(t + 60, bed_occupied=False, in_bathroom=False, zone='pasillo')
        m.step(t + 120, bed_occupied=False, in_bathroom=False, zone='pasillo')
        m.step(t + 180, bed_occupied=True, in_bathroom=False,
               zone='dormitorio')                        # vuelve 04:03
        t += 240
        _, t = feed_block(m, t, 176, bed_occupied=True, in_bathroom=False,
                          zone='dormitorio')             # 04:04-06:59
        m.step(t, bed_occupied=False, in_bathroom=False, zone='pasillo')
        return m

    def test_sin_avisos_y_resumen(self):
        m = self._noche_normal()
        self.assertEqual(events_of(m, night.CAMA_SIN_RETORNO), [])
        self.assertEqual(events_of(m, night.NO_VUELVE_CAMA), [])
        self.assertEqual(events_of(m, night.BANO_PROLONGADO), [])
        s = m.night_summary()
        self.assertEqual(s['exits'], 3)
        self.assertEqual(s['bathroom_visits'], 1)
        self.assertEqual(s['minutes_out'], 8.0)
        self.assertEqual(s['bed_down'], NOCHE)
        self.assertEqual(s['bed_up'], NOCHE + 8 * 3600)
        self.assertTrue(s['simulated'])
        self.assertEqual(s['confidence_label'], 'alta')
        self.assertEqual(s['fall'], 'NOT_INFERRED')

    def test_salida_y_vuelta_son_informativas(self):
        m = self._noche_normal()
        self.assertEqual(len(events_of(m, night.SALIDA_CAMA)), 3)
        self.assertEqual(len(events_of(m, night.VUELTA_CAMA)), 2)


class TestSalidaSinRetorno(unittest.TestCase):
    def test_veinte_y_cuarenta_y_cinco_minutos(self):
        m = night.NightMonitor()
        m.step(NOCHE, bed_occupied=True, in_bathroom=False, zone='dormitorio')
        m.step(NOCHE + 60, bed_occupied=False, in_bathroom=False,
               zone='pasillo')
        for k in range(2, 47):
            m.step(NOCHE + k * 60, bed_occupied=False, in_bathroom=False,
                   zone='pasillo')
        watch = events_of(m, night.CAMA_SIN_RETORNO)
        alert = events_of(m, night.NO_VUELVE_CAMA)
        self.assertEqual(len(watch), 1)
        self.assertEqual(watch[0]['t'], NOCHE + 21 * 60)
        self.assertEqual(watch[0]['message_key'], 'night_bed_no_return_20m')
        self.assertEqual(len(alert), 1)
        self.assertEqual(alert[0]['t'], NOCHE + 46 * 60)
        self.assertEqual(alert[0]['reason'], 'tiempo')
        self.assertEqual(m.night_summary()['exits'], 1)

    def test_no_duplica_por_muestras(self):
        m = night.NightMonitor()
        m.step(NOCHE, bed_occupied=True, in_bathroom=False, zone='dormitorio')
        m.step(NOCHE + 60, bed_occupied=False, in_bathroom=False,
               zone='pasillo')
        for k in range(2, 80):
            m.step(NOCHE + k * 60, bed_occupied=False, in_bathroom=False,
                   zone='pasillo')
        self.assertEqual(len(events_of(m, night.CAMA_SIN_RETORNO)), 1)
        self.assertEqual(len(events_of(m, night.NO_VUELVE_CAMA)), 1)


class TestBanoProlongado(unittest.TestCase):
    def test_veinte_minutos_en_bano(self):
        m = night.NightMonitor()
        m.step(NOCHE, bed_occupied=True, in_bathroom=False, zone='dormitorio')
        m.step(NOCHE + 10 * 60, bed_occupied=False, in_bathroom=True,
               zone='aseo')
        for k in range(11, 36):
            m.step(NOCHE + k * 60, bed_occupied=False, in_bathroom=True,
                   zone='aseo')
        ev = events_of(m, night.BANO_PROLONGADO)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['t'], NOCHE + 30 * 60)
        self.assertEqual(ev[0]['message_key'], 'night_bathroom_long')
        # El episodio ya avisado no se duplica como "no vuelve a la cama".
        self.assertEqual(events_of(m, night.CAMA_SIN_RETORNO), [])
        self.assertEqual(events_of(m, night.NO_VUELVE_CAMA), [])

    def test_puerta_reed_abre_y_cierra_visita(self):
        m = night.NightMonitor()
        m.step(NOCHE, bed_occupied=True, bathroom_door_open=False)
        m.step(NOCHE + 60, bed_occupied=False,
               bathroom_door_open=True)              # abre al salir
        for k in range(2, 25):
            m.step(NOCHE + k * 60, bed_occupied=False,
                   bathroom_door_open=True)
        m.step(NOCHE + 25 * 60, bed_occupied=False,
               bathroom_door_open=False)             # cierra: dentro
        for k in range(26, 47):
            m.step(NOCHE + k * 60, bed_occupied=False,
                   bathroom_door_open=False)
        ev = events_of(m, night.BANO_PROLONGADO)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['t'], NOCHE + 45 * 60)
        self.assertEqual(m.night_summary()['bathroom_visits'], 1)
        m.step(NOCHE + 47 * 60, bed_occupied=True, bathroom_door_open=True)
        self.assertEqual(len(events_of(m, night.BANO_PROLONGADO)), 1)


class TestAmanecer(unittest.TestCase):
    def test_no_vuelve_a_la_cama_al_amanecer(self):
        m = night.NightMonitor(night_windows=((22 * 60, 6 * 60),),
                               bed_return_watch_s=600,
                               bed_return_alert_s=12 * 3600)
        m.step(2 * 3600, bed_occupied=True, in_bathroom=False,
               zone='dormitorio')
        m.step(2 * 3600 + 60, bed_occupied=False, in_bathroom=False,
               zone='pasillo')
        for k in range(2, 242):
            m.step(2 * 3600 + k * 60, bed_occupied=False, in_bathroom=False,
                   zone='pasillo')
        ev = events_of(m, night.NO_VUELVE_CAMA)
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['reason'], 'amanecer')
        self.assertFalse(m.night_summary()['night'])

    def test_levantarse_por_la_manana_no_avisa(self):
        m = night.NightMonitor()
        _, t = feed_block(m, NOCHE, 480, bed_occupied=True, in_bathroom=False,
                          zone='dormitorio')            # hasta 07:00
        m.step(t, bed_occupied=False, in_bathroom=False, zone='pasillo')
        for k in range(1, 121):
            m.step(t + k * 60, bed_occupied=False, in_bathroom=False,
                   zone='pasillo')
        self.assertEqual(events_of(m, night.CAMA_SIN_RETORNO), [])
        self.assertEqual(events_of(m, night.NO_VUELVE_CAMA), [])
        s = m.night_summary()
        self.assertEqual(s['exits'], 1)
        self.assertEqual(s['bed_up'], NOCHE + 8 * 3600)


class TestEventosReutilizados(unittest.TestCase):
    def test_inmovilidad_en_bano_reutiliza_eldercare(self):
        nm = night.NightMonitor()
        nm.step(NOCHE, bed_occupied=True, in_bathroom=False,
                zone='dormitorio')
        nm.step(NOCHE + 60, bed_occupied=False, in_bathroom=True, zone='aseo')
        em = rules.ElderMonitor(PLAN)
        for k in range(30):
            t = NOCHE + 60 + k * 60
            before = len(em.events)
            em.step(t, 7.5, 1.5, wall_t=t)
            fresh = em.events[before:]
            if fresh:
                for event in fresh:
                    nm.step(t, bed_occupied=False, in_bathroom=True,
                            zone='aseo', elder_event=event)
            else:
                nm.step(t, bed_occupied=False, in_bathroom=True, zone='aseo')
        inm = events_of(nm, night.INMOVILIDAD)
        self.assertEqual([e['level'] for e in inm], ['vigilancia', 'aviso'])
        self.assertTrue(all(e['zone'] == 'bano' for e in inm))
        self.assertTrue(all(e['reused'] for e in inm))
        self.assertTrue(all(e['fall'] == 'NOT_INFERRED' for e in inm))
        self.assertEqual(events_of(nm, night.CAIDA_CANDIDATA), [])

    def test_caida_candidata_se_reenvia_sin_confirmar(self):
        nm = night.NightMonitor()
        nm.step(NOCHE, bed_occupied=True, in_bathroom=False,
                zone='dormitorio')
        nm.step(NOCHE + 60, bed_occupied=True, in_bathroom=False,
                zone='dormitorio',
                elder_event={'type': 'fall_candidate', 'zone': 'dormitorio',
                             't': NOCHE + 60})
        ev = events_of(nm, night.CAIDA_CANDIDATA)
        self.assertEqual(len(ev), 1)
        self.assertFalse(ev[0]['confirmed'])
        self.assertEqual(ev[0]['fall'], 'CANDIDATO')
        self.assertEqual(ev[0]['zone'], 'dormitorio')
        self.assertEqual(nm.night_summary()['fall'], 'NOT_INFERRED')

    def test_evento_fuera_de_dormitorio_o_bano_se_ignora(self):
        nm = night.NightMonitor()
        nm.step(NOCHE, bed_occupied=True, in_bathroom=False,
                zone='dormitorio',
                elder_event={'type': 'aviso', 'zone': 'salon', 't': NOCHE})
        self.assertEqual(nm.events, [])

    def test_evento_repetido_no_se_duplica(self):
        nm = night.NightMonitor()
        ev = {'type': 'aviso', 'zone': 'aseo', 't': NOCHE, 'still_s': 1500}
        nm.step(NOCHE, bed_occupied=True, in_bathroom=False,
                zone='dormitorio', elder_event=ev)
        nm.step(NOCHE + 60, bed_occupied=True, in_bathroom=False,
                zone='dormitorio', elder_event=ev)
        self.assertEqual(len(events_of(nm, night.INMOVILIDAD)), 1)


class TestDatos(unittest.TestCase):
    def test_dia_no_es_noche(self):
        m = night.NightMonitor()
        m.step(12 * 3600, bed_occupied=False, in_bathroom=False, zone='salon')
        for k in range(1, 60):
            m.step(12 * 3600 + k * 60, bed_occupied=False, in_bathroom=False,
                   zone='salon')
        s = m.night_summary()
        self.assertEqual(s['exits'], 0)
        self.assertEqual(s['events'], [])
        self.assertFalse(s['night'])
        self.assertEqual(s['confidence'], 0.0)
        self.assertEqual(s['confidence_label'], 'baja')

    def test_reloj_no_creciente_se_rechaza(self):
        m = night.NightMonitor()
        m.step(NOCHE, bed_occupied=True, in_bathroom=False, zone='dormitorio')
        m.step(NOCHE - 60, bed_occupied=True, in_bathroom=False,
               zone='dormitorio')
        self.assertEqual(m.rejected, 1)

    def test_confianza_sin_sensor_de_cama_es_baja(self):
        m = night.NightMonitor()
        for k in range(10):
            m.step(NOCHE + k * 60, in_bathroom=False, zone='dormitorio')
        s = m.night_summary()
        self.assertEqual(s['confidence'], 0.0)
        self.assertEqual(s['confidence_label'], 'baja')

    def test_confianza_media_sin_sensor_de_bano(self):
        m = night.NightMonitor()
        for k in range(10):
            m.step(NOCHE + k * 60, bed_occupied=True)
        s = m.night_summary()
        self.assertEqual(s['confidence_label'], 'media')


def demo():
    """Escribe un resumen deterministico de dos noches sinteticas."""
    m = TestNocheNormal()._noche_normal()
    normal = m.night_summary()
    incidente = night.NightMonitor()
    incidente.step(NOCHE, bed_occupied=True, in_bathroom=False,
                   zone='dormitorio')
    incidente.step(NOCHE + 60, bed_occupied=False, in_bathroom=False,
                   zone='pasillo')
    for k in range(2, 47):
        incidente.step(NOCHE + k * 60, bed_occupied=False, in_bathroom=False,
                       zone='pasillo')
    alerta = incidente.night_summary()
    lines = ['# Demo SIMULADA de bienestar nocturno (sin hardware).',
             '# Ningun umbral esta validado clinicamente; no detecta caidas.',
             'noche normal: salidas=%d banos=%d fuera=%.1f min conf=%s'
             % (normal['exits'], normal['bathroom_visits'],
                normal['minutes_out'], normal['confidence_label']),
             'noche con salida sin retorno: eventos=%s conf=%s'
             % (','.join(e['type'] for e in alerta['events']),
                alerta['confidence_label'])]
    out = HERE.parent.parent / 'results' / 'eldercare_noche_demo.txt'
    out.write_text('\n'.join(lines) + '\n')
    return normal, alerta


class TestDemo(unittest.TestCase):
    def test_demo_determinista(self):
        normal, alerta = demo()
        self.assertEqual(normal['exits'], 3)
        self.assertEqual(len(summary_events(alerta, 'cama_sin_retorno')), 1)
        self.assertEqual(len(summary_events(alerta, 'no_vuelve_cama')), 1)


if __name__ == '__main__':
    unittest.main(verbosity=1)
