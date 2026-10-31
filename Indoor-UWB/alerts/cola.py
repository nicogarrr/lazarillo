#!/usr/bin/env python3
"""Canal de envio SIMULADO: cola local en memoria + volcado JSONL opcional.

NUNCA envia nada a nadie: sin sockets, sin MQTT, sin Home Assistant, sin
telefonos ni cuentas de Nico. Es el unico canal que acepta el motor de
alertas (brecha 6: canal aprobado = cola local hasta que Nico autorice uno
real). Los destinatarios son etiquetas simbolicas ('cuidador-1'); se
rechaza cualquier cosa que parezca un telefono, email o URL real.
"""
import importlib.util
import json
import re
from pathlib import Path

_p = Path(__file__).resolve().parent / 'textos.py'
_spec = importlib.util.spec_from_file_location('lazarillo_alertas_textos', _p)
textos = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(textos)

ETIQUETA = textos.ETIQUETA

# Etiqueta simbolica estricta: slug minusculas (letras, digitos, guion).
# Rechaza de raiz telefonos (+34...), emails (@), URLs, IPs y espacios.
_SIMBOLICO = re.compile(r'^[a-z][a-z0-9-]{0,63}$')


class ErrorCanal(ValueError):
    """Violacion del contrato del canal simulado."""


def es_simbolico(rid):
    return isinstance(rid, str) and bool(_SIMBOLICO.match(rid))


class ColaSimulada:
    """Cola local de mensajes 'enviados'. Sin red, sin reloj propio."""

    def __init__(self, ruta_jsonl=None):
        self.mensajes = []
        self.ruta = Path(ruta_jsonl) if ruta_jsonl else None

    def encolar(self, msg):
        if not isinstance(msg, dict):
            raise ErrorCanal('mensaje no es un dict')
        if msg.get('canal') != 'sim_queue':
            raise ErrorCanal('canal no permitido: %r (solo sim_queue)' % (msg.get('canal'),))
        dests = msg.get('destinatarios')
        if not dests or not isinstance(dests, (list, tuple)):
            raise ErrorCanal('sin destinatarios simbolicos')
        for d in dests:
            if not es_simbolico(d):
                raise ErrorCanal('destinatario no simbolico: %r' % (d,))
        textos.validar_texto(msg.get('texto'))
        reg = dict(msg)
        reg['evidencia'] = ETIQUETA
        self.mensajes.append(reg)
        if self.ruta is not None:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with self.ruta.open('a', encoding='utf-8') as f:
                f.write(json.dumps(reg, ensure_ascii=False, allow_nan=False) + '\n')
        return reg

    def __len__(self):
        return len(self.mensajes)
