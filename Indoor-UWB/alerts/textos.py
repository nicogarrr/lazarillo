#!/usr/bin/env python3
"""Textos de los mensajes de alerta a personas + guarda anti claims clinicos.

SIMULADO / DISENO: sin hardware y sin validacion clinica. Ningun texto
afirma un hecho medico ni una caida como hecho consumado:
- un CANDIDATO se anuncia "en verificacion automatica", nunca como hecho;
- el estado del baseline UWB se cita como salida de un algoritmo
  NO PROBADO en hardware, nunca como "caida confirmada";
- todo aviso de estancia mantiene fall='NOT_INFERRED' (el motor no
  infiere caidas; la autoridad es el baseline UWB, que solo etiqueta
  candidate/confirmed_down como estados de algoritmo);
- CSI solo aporta la frase de prioridad (POR VERIFICAR / compatible con
  presencia); JAMAS una frase que cierre o reste nivel a un aviso.

Todo texto pasa por validar_texto(): lleva MARCA y ETIQUETA y se rechaza
si contiene lenguaje clinico/certificado (PROHIBIDAS).
"""

MARCA = '[Lazarillo SIMULADO]'
ETIQUETA = 'SIMULADO; sin validacion clinica; NO PROBADO en hardware'

# Niveles (mismo vocabulario que eldercare/rules.py + CRITICO del baseline)
INFO, VIGILANCIA, AVISO, CRITICO = 'INFO', 'VIGILANCIA', 'AVISO', 'CRITICO'

# Subcadenas (minusculas) que NUNCA pueden llegar a una persona: claims
# clinicos, certezas medicas o lenguaje de producto sanitario certificado.
PROHIBIDAS = (
    'diagnostico', 'diagnosis', 'emergencia medica', 'ha sufrido',
    'ha tenido un', 'infarto', 'ictus', 'parada cardiaca',
    'monitorizacion medica', 'dispositivo medico', 'salva vidas',
    'salvavidas', 'certificad', 'ambulancia en camino',
    'caida confirmada', 'se ha caido', 'deteccion de caidas fiable',
    'fiabilidad medica', 'paciente',
)


class ErrorTexto(ValueError):
    """Texto no apto para personas (claim clinico o sin marca SIMULADO)."""


def validar_texto(texto):
    """Falla en voz alta si un texto no es apto para personas."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErrorTexto('texto vacio o no textual')
    if MARCA not in texto:
        raise ErrorTexto('falta la marca SIMULADO en %r' % texto[:60])
    if ETIQUETA not in texto:
        raise ErrorTexto('falta la etiqueta de evidencia en %r' % texto[:60])
    low = texto.lower()
    for p in PROHIBIDAS:
        if p in low:
            raise ErrorTexto('lenguaje prohibido %r en %r' % (p, texto[:60]))
    return texto


def _dur(s):
    """Duracion legible corta: '5 min', '1.5 h'."""
    try:
        s = float(s)
    except (TypeError, ValueError):
        return 'tiempo desconocido'
    if s < 0 or s != s:  # negativo o NaN
        return 'tiempo desconocido'
    if s < 3600:
        return '%d min' % max(1, int(s // 60))
    return '%.1f h' % (s / 3600.0)


def _quien(ctx):
    """Identidad declarada, NUNCA adivinada."""
    alias = ctx.get('alias')
    if alias:
        return str(alias)
    tag = ctx.get('tag')
    return 'persona sin identificar (tag %s)' % (tag if tag is not None else 'desconocido')


def _zona(ctx):
    return str(ctx.get('zone_name') or ctx.get('zone') or 'zona desconocida')


def _prio(ctx):
    """Frase de prioridad CSI: prioriza, NUNCA suprime ni cierra."""
    csi = ctx.get('csi')
    if csi is True:
        return ('El sensor CSI marca la estancia como posiblemente vacia: '
                'aviso POR VERIFICAR (el CSI prioriza, nunca suprime).')
    if csi is False:
        return 'El sensor CSI es compatible con presencia en la estancia.'
    return 'Sin dato CSI para priorizar.'


def render(accion, nivel, ctx):
    """Compone el texto de un mensaje y lo valida antes de devolverlo.

    accion: 'abrir' | 'subir' | 'escalar' | 'resolver' | 'descartar' |
            'expirar' | 'silenciada'
    ctx: tag, alias, zone, zone_name, still_s, csi, gap_s, regla, certeza.
    """
    q, z = _quien(ctx), _zona(ctx)
    regla = ctx.get('regla')
    certeza = ctx.get('certeza')
    if regla in ('datos', 'datos_ok', 'tag'):
        # avisos de dispositivo: hablan del tag, no de la persona
        q = str(ctx.get('alias') or ctx.get('tag') or 'desconocido')

    if accion == 'resolver':
        cuerpo = ('Aviso resuelto: %s volvio a moverse (zona %s). '
                  'Cerrado por el sistema, sin intervencion medica.' % (q, z))
    elif accion == 'descartar':
        cuerpo = ('Candidato descartado por el propio algoritmo UWB: %s en %s. '
                  'No llego a ser un aviso confirmado.' % (q, z))
    elif accion == 'expirar':
        cuerpo = ('Aviso cerrado por FALTA DE DATOS de seguimiento (NO resuelto): '
                  'revisa el sistema; no asumas que %s esta bien.' % q)
    elif accion == 'silenciada':
        cuerpo = ('Vigilancia reactivada tras cooldown: %s sigue sin moverse en %s. %s'
                  % (q, z, _prio(ctx)))
    elif regla == 'datos':
        cuerpo = ('Aviso de DISPOSITIVO: sin datos del tag %s desde hace %s. '
                  'Es un problema de datos/dispositivo, no un aviso sobre la persona.'
                  % (q, _dur(ctx.get('gap_s'))))
    elif regla == 'datos_ok':
        cuerpo = 'Dispositivo OK: vuelven a llegar datos del tag %s.' % q
    elif regla == 'tag':
        cuerpo = ('Anotacion: el tag %s podria no estar puesto '
                  '(experimento IMU; no suprime ningun aviso).' % q)
    elif regla == 'caida':
        if accion == 'escalar':
            cuerpo = ('Reaviso (sin acuse de recibo): el algoritmo UWB sigue marcando '
                      'a %s en el suelo en %s. Verifica en persona cuanto antes. '
                      'No es un aviso medico.' % (q, z))
        elif certeza == 'CANDIDATO':
            cuerpo = ('Aviso suave: el algoritmo UWB ha marcado un CANDIDATO de '
                      'posible caida de %s en %s; esta en verificacion automatica. '
                      'No es un aviso medico.' % (q, z))
        else:
            cuerpo = ('Aviso alto: el algoritmo UWB marca a %s en el suelo en %s '
                      '(salida del algoritmo, SIN confirmacion humana). '
                      'Verifica en persona cuanto antes. No es un aviso medico.'
                      % (q, z))
    elif regla == 'inmovilidad':
        still = _dur(ctx.get('still_s'))
        if accion == 'escalar':
            cuerpo = ('Reaviso (sin acuse de recibo): %s sigue sin moverse en %s '
                      '(lleva %s). %s' % (q, z, still, _prio(ctx)))
        elif accion == 'subir' or nivel == AVISO:
            cuerpo = ('Aviso alto: %s lleva %s sin moverse en %s. %s '
                      'Conviene verificar en persona o por telefono.'
                      % (q, still, z, _prio(ctx)))
        else:
            cuerpo = ('Vigilancia: %s lleva %s sin moverse en %s. %s '
                      'No es una emergencia; conviene echar un ojo cuando se pueda.'
                      % (q, still, z, _prio(ctx)))
    else:
        raise ErrorTexto('accion/regla sin plantilla: %r/%r' % (accion, regla))

    return validar_texto('%s %s (%s)' % (MARCA, cuerpo, ETIQUETA))
