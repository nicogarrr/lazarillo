#!/usr/bin/env python3
"""Tests host del motor de politica de alertas a personas
(Indoor-UWB/alerts/). TODO SIMULADO: sin hardware, sin envio real, sin
validacion clinica. Los umbrales son hipotesis [supuesto].

Cubiertas: niveles y mapeo de fuentes, candidato vs observado, escalado
con/sin acuse (ack), frescura de evidencia, TTL por silencio de fuente,
cooldown (nunca de AVISO/CRITICO), dedupe, rate-limit (nunca de CRITICO),
hint CSI como priorizador (nunca suprime), contrato fall=NOT_INFERRED,
guarda anti claims clinicos, destinatarios simbolicos obligatorios,
identidad nunca adivinada, tag no puesto como anotacion INFO, no_datos
como aviso de dispositivo, reloj monotono, volcado JSONL e integracion
con eldercare/rules.py (dia normal = 0 mensajes; 40 min en aseo =
VIGILANCIA + AVISO + resuelto).

Uso: python3 test_alerts_policy.py   (rc != 0 si falla algo)
Escribe ademas results/alertas_resumen.txt (determinista).
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))                       # alerts/
sys.path.insert(0, str(HERE.parent.parent / 'eldercare'))  # integracion

import cola     # noqa: E402
import policy   # noqa: E402
import rules    # noqa: E402
import textos   # noqa: E402

CFG = {'recipients': {'cuidador_principal': ['cuidador-1'],
                      'contacto_secundario': ['contacto-1']}}
T0 = 12 * 3600.0  # mediodia; evita franjas de noche en la integracion


def motor(**kw):
    cfg = dict(CFG)
    cfg.update(kw)
    return policy.MotorAlertas(cfg)


def ev_elder(tipo, t, **kw):
    d = {'source': 'eldercare', 'type': tipo, 'tag': 'T1',
         'evidence_t': t, 'fall': 'NOT_INFERRED'}
    d.update(kw)
    return d


def ev_base(estado, t, **kw):
    d = {'source': 'baseline_uwb', 'state': estado, 'tag': 'T1',
         'evidence_t': t, 'zone': 'salon'}
    d.update(kw)
    return d


class TestNivelesYMapeo(unittest.TestCase):
    def test_vigilancia_encola_un_mensaje(self):
        m = motor()
        r = m.procesar(ev_elder('vigilancia', 100.0, zone='aseo', still_s=950), 100.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'VIGILANCIA')
        self.assertEqual(r[0]['certeza'], 'OBSERVADO')
        self.assertEqual(r[0]['destinatarios'], ['cuidador-1'])
        self.assertIn(textos.MARCA, r[0]['texto'])
        self.assertIn(textos.ETIQUETA, r[0]['texto'])
        self.assertEqual(r[0]['fall'], 'NOT_INFERRED')

    def test_aviso_nivel(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        self.assertEqual(r[0]['nivel'], 'AVISO')
        self.assertIn('verificar en persona', r[0]['texto'])

    def test_dedupe_misma_clave_no_reenvia(self):
        m = motor()
        m.procesar(ev_elder('vigilancia', 100.0, zone='aseo', still_s=950), 100.0)
        r = m.procesar(ev_elder('vigilancia', 160.0, zone='aseo', still_s=1010), 160.0)
        self.assertEqual(r, [])
        self.assertEqual(m.contadores['dedupe'], 1)
        self.assertEqual(len(m.canal), 1)

    def test_subida_de_nivel_misma_alerta(self):
        m = motor()
        m.procesar(ev_elder('vigilancia', 100.0, zone='aseo', still_s=950), 100.0)
        r = m.procesar(ev_elder('aviso', 200.0, zone='aseo', still_s=1600), 200.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'AVISO')
        self.assertEqual(r[0]['accion'], 'subir')
        abiertas = m.abiertas()
        self.assertEqual(len(abiertas), 1)
        self.assertEqual(abiertas[0]['nivel'], 'AVISO')

    def test_bajada_de_nivel_no_baja(self):
        m = motor()
        m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        r = m.procesar(ev_elder('vigilancia', 200.0, zone='aseo', still_s=1700), 200.0)
        self.assertEqual(r, [])
        self.assertEqual(m.abiertas()[0]['nivel'], 'AVISO')

    def test_resuelto_cierra_y_avisa(self):
        m = motor()
        m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        r = m.procesar(ev_elder('resuelto', 300.0, zone='aseo'), 300.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'INFO')
        self.assertEqual(r[0]['accion'], 'resolver')
        self.assertEqual(m.abiertas(), [])
        self.assertEqual(m.historial[0]['estado'], 'RESUELTA')

    def test_cierre_sin_aviso_abierto_no_hace_nada(self):
        m = motor()
        r = m.procesar(ev_elder('resuelto', 100.0), 100.0)
        self.assertEqual(r, [])
        self.assertEqual(len(m.canal), 0)


class TestEscalado(unittest.TestCase):
    def test_aviso_escala_sin_ack(self):
        m = motor()
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        self.assertEqual(m.tick(899.0), [])
        r = m.tick(900.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['accion'], 'escalar')
        self.assertEqual(sorted(r[0]['destinatarios']), ['contacto-1', 'cuidador-1'])
        self.assertEqual(m.tick(3500.0), [])  # cadena agotada (antes del TTL)

    def test_ack_frena_escalado(self):
        m = motor()
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        aid = m.abiertas()[0]['id']
        self.assertTrue(m.ack(aid, 100.0, 'cuidador-1'))
        self.assertEqual(m.tick(1000.0), [])
        self.assertEqual(m.tick(3500.0), [])  # antes del TTL (3600)

    def test_ack_desconocido_y_quien_real(self):
        m = motor()
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        self.assertFalse(m.ack('A-9999', 10.0, 'cuidador-1'))
        with self.assertRaises(ValueError):
            m.ack('A-0001', 10.0, '+34600000000')

    def test_critico_escala_y_repite(self):
        m = motor()
        m.procesar(ev_base('confirmed_down', 0.0), 0.0)
        r1 = m.tick(120.0)
        self.assertEqual([x['destinatarios'] for x in r1], [['cuidador-1']])
        r2 = m.tick(420.0)
        self.assertEqual(sorted(r2[0]['destinatarios']), ['contacto-1', 'cuidador-1'])
        r3 = m.tick(1020.0)  # repite_cada_s = 600
        self.assertEqual(len(r3), 1)
        aid = m.abiertas()[0]['id']
        m.ack(aid, 1100.0, 'cuidador-1')
        self.assertEqual(m.tick(3500.0), [])  # ack frena el resto (antes del TTL)

    def test_escalado_nunca_baja_nivel(self):
        m = motor()
        m.procesar(ev_base('confirmed_down', 0.0), 0.0)
        for msg in m.tick(120.0) + m.tick(420.0):
            self.assertEqual(msg['nivel'], 'CRITICO')


class TestFrescuraYTTL(unittest.TestCase):
    def test_evidencia_vieja_rechazada(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, evidence_t=0.0), 100.0)
        self.assertEqual(r, [])
        self.assertEqual(m.contadores['stale'], 1)
        self.assertEqual(m.abiertas(), [])

    def test_evidencia_del_futuro_rechazada(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, evidence_t=200.0), 100.0)
        self.assertEqual(r, [])
        self.assertEqual(m.contadores['stale'], 1)

    def test_ttl_expira_por_falta_de_datos(self):
        m = motor()
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        r = m.tick(3700.0)  # ttl 3600
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['accion'], 'expirar')
        self.assertEqual(r[0]['nivel'], 'INFO')
        self.assertIn('FALTA DE DATOS', r[0]['texto'])
        self.assertIn('no asumas', r[0]['texto'])
        self.assertEqual(m.historial[0]['estado'], 'EXPIRADA')

    def test_evidencia_refrescada_no_expira(self):
        m = motor()
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        m.procesar(ev_elder('aviso', 3000.0, zone='aseo', still_s=4600), 3000.0)
        m.ack(m.abiertas()[0]['id'], 3100.0, 'cuidador-1')  # frena el escalado
        self.assertEqual(m.tick(3700.0), [])  # evidencia fresca (700 s < ttl)


class TestCooldownYRateLimit(unittest.TestCase):
    def test_cooldown_difiere_vigilancia(self):
        m = motor(cooldown_watch_s=600)
        m.procesar(ev_elder('vigilancia', 0.0, zone='aseo', still_s=950), 0.0)
        m.procesar(ev_elder('resuelto', 10.0, zone='aseo'), 10.0)
        r = m.procesar(ev_elder('vigilancia', 100.0, zone='aseo', still_s=950), 100.0)
        self.assertEqual(r, [])                       # mensaje diferido
        self.assertEqual(m.contadores['cooldown'], 1)
        self.assertEqual(len(m.abiertas()), 1)        # el aviso EXISTE y se ve
        self.assertEqual(m.tick(600.0), [])
        r = m.tick(610.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['accion'], 'silenciada')
        r = m.procesar(ev_elder('resuelto', 700.0, zone='aseo'), 700.0)
        self.assertEqual(len(r), 1)                   # ahora si se notifica el cierre

    def test_aviso_nunca_se_enfria(self):
        m = motor(cooldown_watch_s=600)
        m.procesar(ev_elder('vigilancia', 0.0, zone='aseo', still_s=950), 0.0)
        m.procesar(ev_elder('resuelto', 10.0, zone='aseo'), 10.0)
        r = m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'AVISO')

    def test_resolver_aviso_no_deja_cooldown(self):
        m = motor(cooldown_watch_s=600)
        m.procesar(ev_elder('aviso', 0.0, zone='aseo', still_s=1600), 0.0)
        m.procesar(ev_elder('resuelto', 10.0, zone='aseo'), 10.0)
        r = m.procesar(ev_elder('vigilancia', 20.0, zone='aseo', still_s=950), 20.0)
        self.assertEqual(len(r), 1)  # solo se enfria tras VIGILANCIA/INFO

    def test_rate_limit_por_clave(self):
        m = motor(cooldown_watch_s=0,
                  rate_limit={'por_clave': 3, 'ventana_clave_s': 3600,
                              'global': 99, 'ventana_global_s': 3600})
        for i in range(3):
            t = float(i * 100)
            m.procesar(ev_elder('vigilancia', t, zone='aseo', still_s=950), t)
            m.procesar(ev_elder('resuelto', t + 50, zone='aseo'), t + 50)
        # envios: v1,r1,v2,r2 (4) -> v3 supera el limite y queda silenciada;
        # r3 no notifica porque v3 nunca llego a notificarse (nada que resolver)
        self.assertEqual(len(m.canal), 4)
        self.assertEqual(m.contadores['rate_limit'], 1)

    def test_rate_limit_global(self):
        m = motor(cooldown_watch_s=0,
                  rate_limit={'por_clave': 99, 'ventana_clave_s': 3600,
                              'global': 2, 'ventana_global_s': 3600})
        for i, tag in enumerate(('T1', 'T2', 'T3')):
            m.procesar(ev_elder('vigilancia', 0.0, tag=tag, zone='aseo',
                                still_s=950), 0.0 + i)
        self.assertEqual(len(m.canal), 2)
        self.assertEqual(m.contadores['rate_limit'], 1)

    def test_critico_salta_rate_limit(self):
        m = motor(cooldown_watch_s=0,
                  rate_limit={'por_clave': 99, 'ventana_clave_s': 3600,
                              'global': 2, 'ventana_global_s': 3600})
        m.procesar(ev_elder('vigilancia', 0.0, tag='T1', zone='aseo', still_s=950), 0.0)
        m.procesar(ev_elder('vigilancia', 1.0, tag='T2', zone='aseo', still_s=950), 1.0)
        r = m.procesar(ev_base('confirmed_down', 2.0), 2.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'CRITICO')


class TestCandidatoVsObservado(unittest.TestCase):
    def test_baseline_candidato_es_aviso_suave(self):
        m = motor()
        r = m.procesar(ev_base('candidate', 100.0), 100.0)
        self.assertEqual(r[0]['nivel'], 'VIGILANCIA')
        self.assertEqual(r[0]['certeza'], 'CANDIDATO')
        self.assertIn('CANDIDATO', r[0]['texto'])
        self.assertIn('verificacion automatica', r[0]['texto'])
        self.assertNotIn('se ha caido', r[0]['texto'].lower())

    def test_baseline_confirmado_sube_a_critico(self):
        m = motor()
        m.procesar(ev_base('candidate', 100.0), 100.0)
        r = m.procesar(ev_base('confirmed_down', 105.0), 105.0)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['nivel'], 'CRITICO')
        self.assertEqual(r[0]['certeza'], 'OBSERVADO')
        self.assertEqual(len(m.abiertas()), 1)  # misma alerta, subida
        self.assertIn('SIN confirmacion humana', r[0]['texto'])

    def test_baseline_normal_descarta_candidato(self):
        m = motor()
        m.procesar(ev_base('candidate', 100.0), 100.0)
        r = m.procesar(ev_base('normal', 110.0), 110.0)
        self.assertEqual(r[0]['accion'], 'descartar')
        self.assertIn('descartado por el propio algoritmo', r[0]['texto'])
        self.assertEqual(m.historial[0]['estado'], 'DESCARTADA')

    def test_baseline_normal_resuelve_confirmado(self):
        m = motor()
        m.procesar(ev_base('confirmed_down', 100.0), 100.0)
        r = m.procesar(ev_base('normal', 500.0), 500.0)
        self.assertEqual(r[0]['accion'], 'resolver')
        self.assertEqual(m.historial[0]['estado'], 'RESUELTA')


class TestReglasDuras(unittest.TestCase):
    def test_csi_prioriza_nunca_suprime(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600,
                                csi=True), 100.0)
        self.assertEqual(len(r), 1)  # el aviso SALE IGUAL con estancia "vacia"
        self.assertEqual(r[0]['prioridad_csi'], 'POR_VERIFICAR')
        self.assertIn('nunca suprime', r[0]['texto'])

    def test_csi_confirma_presencia_solo_anota(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600,
                                csi=False), 100.0)
        self.assertEqual(r[0]['prioridad_csi'], 'CONFIRMADA_PRESENCIA')

    def test_csi_presente_no_borra_caida(self):
        # El baseline UWB es la autoridad de caida; una observacion CSI de
        # presencia contemporanea NO cierra ni rebaja esa alerta.
        m = motor()
        m.procesar(ev_base('confirmed_down', 100.0), 100.0)
        m.procesar(ev_elder('aviso', 101.0, zone='salon', still_s=1600,
                            csi=False), 101.0)
        caida = [a for a in m.abiertas() if a['regla'] == 'caida']
        self.assertEqual(len(caida), 1)
        self.assertEqual(caida[0]['estado'], 'ABIERTA')
        self.assertEqual(caida[0]['nivel'], 'CRITICO')

    def test_contrato_fall_not_inferred(self):
        m = motor()
        with self.assertRaises(ValueError):
            m.procesar(ev_elder('aviso', 100.0, fall='CAIDA_DETECTADA'), 100.0)

    def test_evento_sin_tag_rechazado(self):
        m = motor()
        with self.assertRaises(ValueError):
            m.procesar({'source': 'eldercare', 'type': 'aviso',
                        'evidence_t': 100.0}, 100.0)

    def test_tipo_desconocido_rechazado(self):
        m = motor()
        with self.assertRaises(ValueError):
            m.procesar(ev_elder('terremoto', 100.0), 100.0)

    def test_reloj_no_monotono(self):
        m = motor()
        m.procesar(ev_elder('vigilancia', 100.0, zone='aseo', still_s=950), 100.0)
        with self.assertRaises(ValueError):
            m.procesar(ev_elder('vigilancia', 50.0, zone='aseo', still_s=950), 50.0)
        with self.assertRaises(ValueError):
            m.tick(50.0)

    def test_tag_no_puesto_es_info_y_no_toca_avisos(self):
        m = motor()
        m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        r = m.procesar(ev_elder('tag_no_puesto_sospecha', 200.0), 200.0)
        self.assertEqual(r[0]['nivel'], 'INFO')
        self.assertIn('no suprime', r[0]['texto'])
        self.assertEqual(len(m.abiertas()), 2)  # el AVISO sigue abierto
        self.assertEqual(m.abiertas()[0]['nivel'], 'AVISO')

    def test_no_datos_es_dispositivo_no_persona(self):
        m = motor()
        r = m.procesar(ev_elder('no_datos', 100.0, gap_s=950), 100.0)
        self.assertEqual(r[0]['nivel'], 'INFO')
        self.assertIn('DISPOSITIVO', r[0]['texto'])
        self.assertIn('no un aviso sobre la persona', r[0]['texto'])
        r = m.procesar(ev_elder('datos_ok', 300.0), 300.0)
        self.assertIn('vuelven a llegar datos', r[0]['texto'])

    def test_identidad_nunca_adivinada(self):
        m = motor()
        r = m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        self.assertIn('persona sin identificar (tag T1)', r[0]['texto'])
        m2 = motor(personas={'T1': 'Mayora'})
        r2 = m2.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
        self.assertIn('Mayora', r2[0]['texto'])


class TestTextosYCanal(unittest.TestCase):
    def test_toda_plantilla_pasa_la_guarda(self):
        ctx = {'tag': 'T1', 'zone': 'aseo', 'still_s': 1600, 'csi': True,
               'gap_s': 900, 'regla': 'inmovilidad', 'certeza': 'OBSERVADO'}
        for accion in ('abrir', 'subir', 'escalar', 'resolver', 'descartar',
                       'expirar', 'silenciada'):
            for regla in ('inmovilidad', 'caida', 'datos', 'datos_ok', 'tag'):
                c = dict(ctx, regla=regla)
                for nivel in ('INFO', 'VIGILANCIA', 'AVISO', 'CRITICO'):
                    try:
                        t = textos.render(accion, nivel, c)
                    except textos.ErrorTexto:
                        continue  # combinacion sin plantilla: debe fallar
                    textos.validar_texto(t)

    def test_guarda_rechaza_claims_clinicos(self):
        for malo in ('[Lazarillo SIMULADO] Es un diagnostico medico. (%s)' % textos.ETIQUETA,
                     '[Lazarillo SIMULADO] Se ha caido. (%s)' % textos.ETIQUETA,
                     '[Lazarillo SIMULADO] Caida confirmada. (%s)' % textos.ETIQUETA,
                     '[Lazarillo SIMULADO] Monitorizacion medica activa. (%s)' % textos.ETIQUETA):
            with self.assertRaises(textos.ErrorTexto):
                textos.validar_texto(malo)

    def test_guarda_exige_marca_y_etiqueta(self):
        with self.assertRaises(textos.ErrorTexto):
            textos.validar_texto('Aviso alto: alguien lleva mucho quieto.')
        with self.assertRaises(textos.ErrorTexto):
            textos.validar_texto('')

    def test_sin_destinatarios_falla_en_voz_alta(self):
        m = policy.MotorAlertas()  # recipients vacio
        with self.assertRaises(ValueError):
            m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)

    def test_destinatario_real_rechazado_en_config(self):
        for malo in ('+34600000000', '612345678', 'nico@gmail.com',
                     'https://wa.me/123', 'Cuidador Uno'):
            with self.assertRaises(ValueError):
                policy.MotorAlertas({'recipients': {'cuidador_principal': [malo]}})

    def test_escalado_con_rol_sin_destinatarios_falla(self):
        with self.assertRaises(ValueError):
            policy.MotorAlertas({'recipients': {'cuidador_principal': ['cuidador-1']}})

    def test_canal_rechaza_canal_real(self):
        c = cola.ColaSimulada()
        with self.assertRaises(cola.ErrorCanal):
            c.encolar({'canal': 'telegram', 'destinatarios': ['cuidador-1'],
                       'texto': 'x'})
        with self.assertRaises(cola.ErrorCanal):
            c.encolar({'canal': 'sim_queue', 'destinatarios': ['612345678'],
                       'texto': 'x'})

    def test_jsonl_determinista(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'out' / 'cola.jsonl'
            c = cola.ColaSimulada(ruta)
            m = policy.MotorAlertas(CFG, canal=c)
            m.procesar(ev_elder('aviso', 100.0, zone='aseo', still_s=1600), 100.0)
            lineas = ruta.read_text(encoding='utf-8').strip().split('\n')
            self.assertEqual(len(lineas), 1)
            reg = json.loads(lineas[0])
            self.assertEqual(reg['canal'], 'sim_queue')
            self.assertEqual(reg['evidencia'], textos.ETIQUETA)
            self.assertEqual(reg['destinatarios'], ['cuidador-1'])


PLAN = {'version': 1, 'units': 'm', 'zones': [
    {'id': 'salon',      'polygon': [[0, 0], [5, 0], [5, 4], [0, 4]]},
    {'id': 'dormitorio', 'polygon': [[0, 5], [5, 5], [5, 9], [0, 9]]},
    {'id': 'aseo',       'polygon': [[6, 0], [9, 0], [9, 3], [6, 3]]},
    {'id': 'pasillo',    'polygon': [[6, 4], [9, 4], [9, 9], [6, 9]]},
]}
SALON, ASEO = (2, 2), (7.5, 1.5)


def alimentar(m, mon, eventos_previos=0):
    """Vuelca los eventos nuevos del ElderMonitor en el motor."""
    salida = []
    for e in mon.events[eventos_previos:]:
        salida += m.procesar({'source': 'eldercare', 'type': e['type'],
                              'tag': 'T1', 'zone': e.get('zone'),
                              'still_s': e.get('still_s'), 'gap_s': e.get('gap_s'),
                              'evidence_t': e['t'], 'fall': 'NOT_INFERRED',
                              'label': e.get('label')}, e['t'])
    return salida, len(mon.events)


class TestIntegracionEldercare(unittest.TestCase):
    def test_dia_normal_cero_mensajes(self):
        m = motor()
        mon = rules.ElderMonitor(PLAN)
        n = 0
        # rutina: alterna estancias cada pocos minutos durante 12 h
        t = T0
        pos = [SALON, (2, 7), SALON, (7.5, 7)]
        for i in range(144):
            x, y = pos[i % len(pos)]
            mon.step(t, x, y, fix_valid=True, age_ms=50)
            msgs, n = alimentar(m, mon, n)
            self.assertEqual(msgs, [])
            t += 300
        self.assertEqual(len(m.canal), 0)

    def test_40_minutos_en_aseo_aviso_completo(self):
        m = motor()
        mon = rules.ElderMonitor(PLAN)
        n = 0
        t = T0
        for k in range(41):  # 40 min quieta en el aseo (watch 900 / alert 1500)
            mon.step(t + k * 60, ASEO[0], ASEO[1], fix_valid=True, age_ms=50)
        msgs, n = alimentar(m, mon, n)
        niveles = [x['nivel'] for x in msgs]
        self.assertEqual(niveles, ['VIGILANCIA', 'AVISO'])
        acciones = [x['accion'] for x in msgs]
        self.assertEqual(acciones, ['abrir', 'subir'])
        # se mueve: resuelto
        mon.step(t + 41 * 60, SALON[0], SALON[1], fix_valid=True, age_ms=50)
        msgs, n = alimentar(m, mon, n)
        self.assertEqual([x['accion'] for x in msgs], ['resolver'])
        self.assertEqual(len(m.canal), 3)
        for reg in m.canal.mensajes:
            textos.validar_texto(reg['texto'])


class TestEscenarioDeterminista(unittest.TestCase):
    def test_resumen_escenario(self):
        """Escenario fijo -> results/alertas_resumen.txt (determinista)."""
        m = motor()
        lineas = []

        def volcar(msgs, t):
            for x in msgs:
                lineas.append('t=%6.0f %-10s %-10s %-8s %s' % (
                    x['t'], x['nivel'], x['accion'], x['certeza'],
                    ','.join(x['destinatarios'])))

        # 1) inmovilidad: vigilancia -> aviso -> resuelto
        volcar(m.procesar(ev_elder('vigilancia', 0.0, zone='aseo', still_s=950), 0.0), 0.0)
        volcar(m.procesar(ev_elder('aviso', 600.0, zone='aseo', still_s=1600), 600.0), 600.0)
        volcar(m.tick(1500.0), 1500.0)  # escalado del AVISO sin ack
        volcar(m.procesar(ev_elder('resuelto', 1600.0, zone='aseo'), 1600.0), 1600.0)
        # 2) baseline: candidato -> confirmado -> ack -> normal
        volcar(m.procesar(ev_base('candidate', 2000.0), 2000.0), 2000.0)
        volcar(m.procesar(ev_base('confirmed_down', 2005.0), 2005.0), 2005.0)
        volcar(m.tick(2125.0), 2125.0)  # primer escalado CRITICO
        m.ack(m.abiertas()[0]['id'], 2130.0, 'cuidador-1')
        volcar(m.tick(3000.0), 3000.0)  # ack frena el resto
        volcar(m.procesar(ev_base('normal', 3100.0), 3100.0), 3100.0)
        # 3) dispositivo: no_datos -> datos_ok
        volcar(m.procesar(ev_elder('no_datos', 4000.0, gap_s=950), 4000.0), 4000.0)
        volcar(m.procesar(ev_elder('datos_ok', 4300.0), 4300.0), 4300.0)

        esperado = [
            't=     0 VIGILANCIA abrir      OBSERVADO cuidador-1',
            't=   600 AVISO      subir      OBSERVADO cuidador-1',
            't=  1500 AVISO      escalar    OBSERVADO cuidador-1,contacto-1',
            't=  1600 INFO       resolver   OBSERVADO cuidador-1',
            't=  2000 VIGILANCIA abrir      CANDIDATO cuidador-1',
            't=  2005 CRITICO    subir      OBSERVADO cuidador-1',
            't=  2125 CRITICO    escalar    OBSERVADO cuidador-1',
            't=  3100 INFO       resolver   OBSERVADO cuidador-1',
            't=  4000 INFO       abrir      OBSERVADO cuidador-1',
            't=  4300 INFO       abrir      OBSERVADO cuidador-1',
        ]
        self.assertEqual(lineas, esperado)
        res = HERE / 'results' / 'alertas_resumen.txt'
        res.parent.mkdir(parents=True, exist_ok=True)
        res.write_text('# Escenario determinista del motor de alertas '
                       '(SIMULADO)\n' + '\n'.join(lineas) + '\n',
                       encoding='utf-8')


if __name__ == '__main__':
    unittest.main(verbosity=1)
