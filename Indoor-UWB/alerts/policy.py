#!/usr/bin/env python3
"""Motor de politica de alertas a personas (brecha 6 de docs/PRODUCTO_ESTADO.md).

SIMULADO / DISENO: sin hardware, sin validacion clinica, sin envio real.
Decide QUE avisos merecen mensaje a personas, con que nivel, texto y
escalado, y los entrega a una cola local SIMULADA (cola.py). Nada aqui
abre sockets ni contacta con nadie; los destinatarios son etiquetas
simbolicas configuradas de forma explicita (aprobacion pendiente de Nico).

Reglas duras heredadas de lo medido en el repo:
- CSI prioriza, NUNCA suprime [medido real lotes 37/43]: el hint CSI solo
  anota prioridad en el texto; no existe ruta de codigo que cierre o baje
  un aviso por CSI.
- El motor NO infiere caidas: todo aviso de estancia exige
  fall='NOT_INFERRED' y un evento eldercare que afirme otra cosa se
  rechaza. El baseline UWB es la unica autoridad de caida y sus estados
  (candidate/confirmed_down) se anuncian como salida de algoritmo,
  nunca como hecho.
- IMU experimental OFF: el motor no acepta advisory IMU como decision;
  tag_no_puesto es solo anotacion informativa (nivel INFO).
- Candidato != observado: un CANDIDATO se anuncia "en verificacion
  automatica"; solo el estado decidido por la capa de origen es OBSERVADO.
- AVISO/CRITICO nunca se enfrian ni se limitan (regla 8 de eldercare +
  "alarmas con escalado obligatorio" de docs/ARQUITECTURA_FUSION.md);
  cooldown y rate-limit solo acotan VIGILANCIA/INFO.
- Sin destinatarios configurados no se encola nada: error en voz alta.
- Frescura: evidencia mas vieja que max_evidence_age_s se rechaza; un
  aviso abierto cuya fuente calla mas de ttl_s se cierra EXPIRADA con un
  mensaje de dispositivo (NUNCA redactado como "la persona esta bien").
- Identidad nunca adivinada: sin alias configurado se dice
  "persona sin identificar (tag X)".

Reloj: todo llega por parametro t (segundos, monotono no decreciente);
el motor no lee el reloj del sistema. Stdlib only (0 EUR).
"""
import importlib.util
import math
from pathlib import Path


def _carga(nombre):
    p = Path(__file__).resolve().parent / (nombre + '.py')
    spec = importlib.util.spec_from_file_location('lazarillo_alertas_' + nombre, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


textos = _carga('textos')
cola = _carga('cola')

INFO, VIGILANCIA, AVISO, CRITICO = textos.INFO, textos.VIGILANCIA, textos.AVISO, textos.CRITICO
_ORDEN = {INFO: 0, VIGILANCIA: 1, AVISO: 2, CRITICO: 3}

ABIERTA, RESUELTA, EXPIRADA, DESCARTADA = 'ABIERTA', 'RESUELTA', 'EXPIRADA', 'DESCARTADA'
R_INMOVILIDAD, R_CAIDA, R_DATOS, R_TAG = 'inmovilidad', 'caida', 'datos', 'tag'

# Niveles que nunca se enfrian ni se limitan (regla 8 eldercare; escalado
# obligatorio del baseline en docs/ARQUITECTURA_FUSION.md).
_SIN_FRENO = (AVISO, CRITICO)

# Umbrales por defecto: SUPUESTO (hipotesis de partida, a calibrar con el
# protocolo de capturas; sin validacion clinica ni en hardware).
ESCALADO_POR_DEFECTO = {
    INFO: (),
    VIGILANCIA: (),
    AVISO: ({'tras_s': 900, 'roles': ['cuidador_principal', 'contacto_secundario']},),
    CRITICO: ({'tras_s': 120, 'roles': ['cuidador_principal']},
              {'tras_s': 300, 'roles': ['cuidador_principal', 'contacto_secundario'],
               'repite_cada_s': 600}),
}

CONFIG_POR_DEFECTO = {
    'recipients': {},        # rol -> [etiquetas simbolicas]; OBLIGATORIO para encolar
    'personas': {},          # tag -> alias opcional; NUNCA se adivina identidad
    'zone_names': {},        # id de zona -> nombre legible opcional
    'max_evidence_age_s': 30,
    'ttl_s': 3600,           # silencio de la fuente -> EXPIRADA
    'cooldown_watch_s': 1800,  # solo VIGILANCIA/INFO tras resolverse
    'rate_limit': {'por_clave': 3, 'ventana_clave_s': 3600,
                   'global': 20, 'ventana_global_s': 3600},
    'escalation': ESCALADO_POR_DEFECTO,
}

_MAPA_ELDERCARE = {
    'vigilancia': ('abrir', R_INMOVILIDAD, VIGILANCIA, 'OBSERVADO'),
    'aviso': ('abrir', R_INMOVILIDAD, AVISO, 'OBSERVADO'),
    'resuelto': ('cerrar_resuelta', R_INMOVILIDAD, None, None),
    'no_datos': ('abrir', R_DATOS, INFO, 'OBSERVADO'),
    'datos_ok': ('cerrar_datos_ok', R_DATOS, None, None),
    'tag_no_puesto_sospecha': ('abrir', R_TAG, INFO, 'OBSERVADO'),
}
_MAPA_BASELINE = {
    'candidate': ('abrir', R_CAIDA, VIGILANCIA, 'CANDIDATO'),
    'confirmed_down': ('abrir', R_CAIDA, CRITICO, 'OBSERVADO'),
    'normal': ('cerrar_baseline', R_CAIDA, None, None),
}


def _finito(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _mapear(ev):
    """Evento de origen -> (accion, regla, nivel, certeza). Falla en voz alta."""
    src = ev.get('source')
    if src == 'eldercare':
        if 'fall' in ev and ev['fall'] != 'NOT_INFERRED':
            raise ValueError('eldercare nunca infiere caida (fall=%r)' % (ev['fall'],))
        tipo = ev.get('type')
        if tipo not in _MAPA_ELDERCARE:
            raise ValueError('tipo eldercare desconocido: %r' % (tipo,))
        return _MAPA_ELDERCARE[tipo]
    if src == 'baseline_uwb':
        st = ev.get('state')
        if st not in _MAPA_BASELINE:
            raise ValueError('estado baseline_uwb desconocido: %r' % (st,))
        return _MAPA_BASELINE[st]
    raise ValueError('source desconocida: %r' % (src,))


class MotorAlertas:
    """Maquina de estados de avisos a personas para tags/personas."""

    def __init__(self, config=None, canal=None):
        cfg = dict(CONFIG_POR_DEFECTO)
        if config:
            cfg.update(config)
        cfg['rate_limit'] = dict(CONFIG_POR_DEFECTO['rate_limit'],
                                 **(config or {}).get('rate_limit', {}))
        cfg['escalation'] = dict(ESCALADO_POR_DEFECTO,
                                 **(config or {}).get('escalation', {}))
        # validacion de configuracion (falla en voz alta, nunca silenciosa)
        rec = cfg['recipients']
        if not isinstance(rec, dict):
            raise ValueError('recipients debe ser rol -> [etiquetas]')
        for rol, dests in rec.items():
            if not isinstance(dests, (list, tuple)) or not dests:
                raise ValueError('rol %r sin etiquetas' % (rol,))
            for d in dests:
                if not cola.es_simbolico(d):
                    raise ValueError('destinatario no simbolico en %r: %r' % (rol, d))
        for nivel, pasos in cfg['escalation'].items():
            if nivel not in _ORDEN:
                raise ValueError('nivel de escalado desconocido: %r' % (nivel,))
            for paso in pasos:
                if not _finito(paso.get('tras_s')) or paso['tras_s'] <= 0:
                    raise ValueError('escalado con tras_s no positivo')
                for rol in paso.get('roles', ()):
                    if rec and rol not in rec:
                        # recipients vacio = modo sin entrega: falla al
                        # encolar, no al construir (ver test_sin_destinatarios)
                        raise ValueError('escalado usa rol sin destinatarios: %r' % (rol,))
                if 'repite_cada_s' in paso and (not _finito(paso['repite_cada_s'])
                                                or paso['repite_cada_s'] <= 0):
                    raise ValueError('repite_cada_s no positivo')
        for k in ('max_evidence_age_s', 'ttl_s'):
            if not _finito(cfg[k]) or cfg[k] <= 0:
                raise ValueError('%s debe ser positivo y finito' % k)
        if not _finito(cfg['cooldown_watch_s']) or cfg['cooldown_watch_s'] < 0:
            raise ValueError('cooldown_watch_s debe ser >= 0')
        rl = cfg['rate_limit']
        for k in ('por_clave', 'ventana_clave_s', 'global', 'ventana_global_s'):
            if not _finito(rl[k]) or rl[k] <= 0:
                raise ValueError('rate_limit.%s debe ser positivo' % k)
        self.cfg = cfg
        self.canal = canal if canal is not None else cola.ColaSimulada()
        self._abiertas = {}
        self.historial = []
        self.contadores = {'dedupe': 0, 'cooldown': 0, 'rate_limit': 0,
                           'stale': 0, 'rechazados': 0}
        self._cooldown_hasta = {}
        self._envios_clave = {}
        self._envios_global = []
        self._n = 0
        self._t = None

    # -- consulta ---------------------------------------------------------
    def abiertas(self):
        return [dict(a) for a in self._abiertas.values()]

    # -- internos ---------------------------------------------------------
    def _reloj(self, t):
        if not _finito(t) or t < 0:
            raise ValueError('t debe ser finito y >= 0')
        if self._t is not None and t < self._t:
            raise ValueError('reloj no monotono: %s < %s' % (t, self._t))
        self._t = t

    def _roles_para(self, nivel):
        return ['cuidador_principal']

    def _destinatarios(self, roles):
        dests = []
        for rol in roles:
            if rol not in self.cfg['recipients']:
                raise ValueError('sin destinatarios configurados para el rol %r' % (rol,))
            dests.extend(self.cfg['recipients'][rol])
        return dests

    def _ctx(self, alerta):
        m = alerta['meta']
        return {'tag': alerta['tag'], 'regla': alerta['regla'],
                'certeza': alerta['certeza'],
                'alias': self.cfg['personas'].get(str(alerta['tag'])),
                'zone': m.get('zone'),
                'zone_name': self.cfg['zone_names'].get(str(m.get('zone'))),
                'still_s': m.get('still_s'), 'csi': m.get('csi'),
                'gap_s': m.get('gap_s')}

    def _limitado(self, key, t):
        rl = self.cfg['rate_limit']
        vc = [x for x in self._envios_clave.get(key, []) if t - x < rl['ventana_clave_s']]
        self._envios_clave[key] = vc
        self._envios_global = [x for x in self._envios_global
                               if t - x < rl['ventana_global_s']]
        return len(vc) >= rl['por_clave'] or len(self._envios_global) >= rl['global']

    def _enviar(self, alerta, accion, t, roles=None, nivel_msg=None, fuerza=False,
                regla_txt=None):
        nivel = nivel_msg or alerta['nivel']
        key = alerta['key']
        if not fuerza and nivel not in _SIN_FRENO and self._limitado(key, t):
            self.contadores['rate_limit'] += 1
            return None
        ctx = self._ctx(alerta)
        if regla_txt is not None:
            ctx['regla'] = regla_txt
        texto = textos.render(accion, nivel, ctx)
        msg = {'alerta_id': alerta['id'], 'canal': 'sim_queue', 'nivel': nivel,
               'accion': accion, 'destinatarios': self._destinatarios(
                   roles if roles is not None else self._roles_para(nivel)),
               'texto': texto, 't': t, 'certeza': alerta['certeza'],
               'prioridad_csi': ('POR_VERIFICAR' if alerta['meta'].get('csi') is True
                                 else 'CONFIRMADA_PRESENCIA' if alerta['meta'].get('csi') is False
                                 else 'SIN_CSI'),
               'fall': alerta['fall'], 'evidencia_origen': alerta.get('label')}
        reg = self.canal.encolar(msg)
        self._limitado(key,t)  # prune rate history even for urgent, never rate-limit it
        self._envios_clave.setdefault(key, []).append(t)
        self._envios_global.append(t)
        alerta['msgs'] += 1
        return reg

    def _programar_escalado(self, alerta, t):
        pasos = self.cfg['escalation'].get(alerta['nivel'], ())
        alerta['esc_paso'] = 0
        alerta['prox_esc_t'] = t + pasos[0]['tras_s'] if pasos else None

    def _cerrar(self, alerta, estado):
        alerta['estado'] = estado
        self._abiertas.pop(alerta['key'], None)
        self.historial.append(dict(alerta))
        if alerta['nivel'] not in _SIN_FRENO and self.cfg['cooldown_watch_s'] > 0:
            self._cooldown_hasta[alerta['key']] = self._t + self.cfg['cooldown_watch_s']

    # -- entrada ----------------------------------------------------------
    def procesar(self, ev, t):
        """Traga un evento de origen; devuelve los mensajes encolados."""
        self._reloj(t)
        if not isinstance(ev, dict):
            raise ValueError('evento no es un dict')
        accion, regla, nivel, certeza = _mapear(ev)
        tag = ev.get('tag')
        if tag is None:
            self.contadores['rechazados'] += 1
            raise ValueError('evento sin tag: identidad nunca se adivina')
        et = ev.get('evidence_t')
        if not _finito(et) or et > t or t - et > self.cfg['max_evidence_age_s']:
            # evidencia vieja o del futuro: se rechaza, NUNCA se avisa con ella
            self.contadores['stale'] += 1
            return []
        key = (str(tag), regla)
        meta = {'zone': ev.get('zone'), 'still_s': ev.get('still_s'),
                'csi': ev.get('csi'), 'gap_s': ev.get('gap_s')}
        fall = ev.get('fall', 'NOT_INFERRED') if regla != R_CAIDA else ev.get('state')
        salida = []

        if accion == 'abrir':
            a = self._abiertas.get(key)
            if a is not None:
                a['evidence_t'] = et
                a['meta'].update({k: v for k, v in meta.items() if v is not None})
                if _ORDEN[nivel] > _ORDEN[a['nivel']]:
                    # subida de nivel (p. ej. vigilancia->aviso, candidato->CRITICO):
                    # misma alerta, nuevo mensaje, escalado del nivel nuevo
                    a['nivel'], a['certeza'], a['fall'] = nivel, certeza, fall
                    a['pendiente'] = None
                    self._programar_escalado(a, t)
                    m = self._enviar(a, 'subir', t, fuerza=nivel in _SIN_FRENO)
                    if m:
                        salida.append(m)
                else:
                    self.contadores['dedupe'] += 1  # refresco silencioso
                return salida
            self._n += 1
            a = {'id': 'A-%04d' % self._n, 'key': key, 'tag': str(tag),
                 'regla': regla, 'nivel': nivel, 'certeza': certeza, 'fall': fall,
                 'estado': ABIERTA, 'opened_t': t, 'evidence_t': et,
                 'ack': None, 'msgs': 0, 'meta': meta, 'pendiente': None,
                 'label': ev.get('label')}
            self._abiertas[key] = a
            self._programar_escalado(a, t)
            en_frio = (nivel not in _SIN_FRENO
                       and t < self._cooldown_hasta.get(key, 0))
            if en_frio:
                # cooldown: el aviso EXISTE y se ve en abiertas(), pero el
                # mensaje se difiere al fin del cooldown (anti tormenta)
                self.contadores['cooldown'] += 1
                a['pendiente'] = self._cooldown_hasta[key]
            else:
                m = self._enviar(a, 'abrir', t, fuerza=nivel in _SIN_FRENO)
                if m:
                    salida.append(m)
            return salida

        # cierres
        a = self._abiertas.get(key)
        if a is None:
            self.contadores['dedupe'] += 1  # cierre sin aviso abierto: nada que hacer
            return salida
        a['evidence_t'] = et
        if accion == 'cerrar_baseline' and a['certeza'] == 'CANDIDATO':
            if a['msgs'] > 0:
                m = self._enviar(a, 'descartar', t, nivel_msg=INFO, fuerza=True)
                if m:
                    salida.append(m)
            self._cerrar(a, DESCARTADA)
        else:
            if a['msgs'] > 0 and not a['pendiente']:
                if accion == 'cerrar_datos_ok':
                    m = self._enviar(a, 'abrir', t, nivel_msg=INFO, fuerza=True,
                                     regla_txt='datos_ok')
                else:
                    m = self._enviar(a, 'resolver', t, nivel_msg=INFO, fuerza=True)
                if m:
                    salida.append(m)
            self._cerrar(a, RESUELTA)
        return salida

    def ack(self, alerta_id, t, quien):
        """Acuse de recibo explicito; frena el escalado de esa alerta."""
        self._reloj(t)
        if not cola.es_simbolico(quien):
            raise ValueError('quien ack no simbolico: %r' % (quien,))
        for a in self._abiertas.values():
            if a['id'] == alerta_id:
                a['ack'] = {'t': t, 'quien': quien}
                a['prox_esc_t'] = None
                return True
        return False

    def tick(self, t):
        """Avanza el reloj: escalados sin acuse, mensajes diferidos y TTL.

        Pensado para replay offline y para el futuro servicio vivo: sin
        tick periodico no hay escalado ni caducidad (documentado en README).
        """
        self._reloj(t)
        salida = []
        for a in list(self._abiertas.values()):
            if a['pendiente'] is not None and t >= a['pendiente']:
                a['pendiente'] = None
                m = self._enviar(a, 'silenciada', t)
                if m:
                    salida.append(m)
            if a['estado'] != ABIERTA:
                continue
            if t - a['evidence_t'] > self.cfg['ttl_s']:
                # la fuente callo: caduca por FALTA DE DATOS, no por mejoria
                if a['msgs'] > 0:
                    m = self._enviar(a, 'expirar', t, nivel_msg=INFO, fuerza=True)
                    if m:
                        salida.append(m)
                self._cerrar(a, EXPIRADA)
                continue
            if a['ack'] is not None:
                continue
            pasos = self.cfg['escalation'].get(a['nivel'], ())
            while pasos and a['prox_esc_t'] is not None and t >= a['prox_esc_t']:
                i = min(a['esc_paso'], len(pasos) - 1)
                paso = pasos[i]
                m = self._enviar(a, 'escalar', t, roles=list(paso['roles']), fuerza=True)
                if m:
                    salida.append(m)
                a['esc_paso'] += 1
                if a['esc_paso'] < len(pasos):
                    a['prox_esc_t'] = t + pasos[a['esc_paso']]['tras_s']
                elif 'repite_cada_s' in paso:
                    a['prox_esc_t'] = t + paso['repite_cada_s']
                else:
                    a['prox_esc_t'] = None
        return salida
