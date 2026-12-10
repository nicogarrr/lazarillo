#!/usr/bin/env python3
"""Replay de paquetes CSI edge-vitals (32 B) por el MISMO camino que el vivo.

Formato de entrada (JSONL o CSV), documentado y sin agregadores inventados:

JSONL (una linea por paquete):
  {"received_s": 12.5, "source_ip": "127.0.0.1", "packet_hex": "02...."}
  {"received_s": 12.6, "source_ip": "127.0.0.1", "packet_b64": "AhEAA..."}

CSV (cabecera obligatoria):
  received_s,source_ip,packet_hex
  12.5,127.0.0.1,02....

- `received_s`: reloj de RECEPCION (s), finito y no decreciente en el fichero.
  Es el mismo reloj que usa Consumer.ingest_udp para la frescura CSI; no es
  una marca de captura del dispositivo.
- `source_ip`: debe coincidir con `udp_sources[node]` de la config.
- `packet_hex` (64 hex) o `packet_b64`: exactamente 32 bytes del
  `edge_vitals_pkt_t` real (magic 0xC5110002). `ts_ms` interno es uptime del
  nodo y debe crecer por nodo (reorden/wrap se rechaza, como en vivo).

El replay llama a `Product.ingest_udp`, la MISMA ruta que
`ServiceCore.handle_udp`: guarda la observacion y actualiza el hint de
estancia vacia de los ElderMonitor de esa zona. CSI solo prioriza alarmas.
No se fabrican paquetes ni se simula un agregador RuView inexistente.
"""
import argparse
import base64
import binascii
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / 'product', ROOT / 'modules' / 'fusion', ROOT / 'mqtt',
           ROOT / 'modules', ROOT / 'eldercare', ROOT / 'installer',
           ROOT / 'alerts', ROOT / 'product-ui' / 'ha'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def decode_packet(event):
    """Devuelve los 32 bytes de un evento de replay (hex o base64)."""
    if 'packet_hex' in event:
        raw = event['packet_hex']
        if not isinstance(raw, str):
            raise ValueError('packet_hex debe ser texto')
        try:
            packet = binascii.unhexlify(raw.strip())
        except (binascii.Error, ValueError) as e:
            raise ValueError('packet_hex invalido: %s' % e)
    elif 'packet_b64' in event:
        raw = event['packet_b64']
        if not isinstance(raw, str):
            raise ValueError('packet_b64 debe ser texto')
        try:
            packet = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ValueError('packet_b64 invalido: %s' % e)
    else:
        raise ValueError('se requiere packet_hex o packet_b64')
    if len(packet) != 32:
        raise ValueError('paquete CSI de 32 bytes requerido, recibidos %d' % len(packet))
    return packet


def _events_from_jsonl(path):
    with open(path) as f:
        for line_no, raw in enumerate(f, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError as e:
                raise ValueError('linea %d: JSON invalido: %s' % (line_no, e))
            yield line_no, obj


def _events_from_csv(path):
    with open(path, newline='') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or 'received_s' not in reader.fieldnames \
                or 'source_ip' not in reader.fieldnames:
            raise ValueError('CSV: cabecera received_s,source_ip,packet_hex|packet_b64')
        for line_no, row in enumerate(reader, 2):
            yield line_no, dict(row)


def read_events(path):
    """Itera (linea, evento) de un JSONL/CSV; el formato se elige por extension."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == '.csv':
        return _events_from_csv(path)
    if suffix in ('.jsonl', '.ndjson', '.json', ''):
        return _events_from_jsonl(path)
    raise ValueError('extension no soportada: %s (usa .jsonl o .csv)' % suffix)


def replay(product, path):
    """Inyecta cada paquete en Product.ingest_udp. Devuelve aceptados/rechazados.

    Un paquete malo se rechaza y se cuenta; el replay continua (mismo
    fail-soft que el servicio vivo), nunca inventa observaciones.
    """
    accepted, rejected = [], []
    last_received = None
    for line_no, event in read_events(path):
        try:
            if not isinstance(event, dict):
                raise ValueError('evento debe ser un objeto')
            received = event.get('received_s')
            if isinstance(received, str):
                received = float(received)
            if type(received) not in (int, float) or not math.isfinite(received) \
                    or received < 0:
                raise ValueError('received_s finito >= 0 requerido')
            if last_received is not None and received < last_received:
                raise ValueError('received_s no decreciente requerido')
            source_ip = event.get('source_ip')
            if not isinstance(source_ip, str) or not source_ip:
                raise ValueError('source_ip requerido')
            packet = decode_packet(event)
            obs = product.ingest_udp(packet, source_ip, float(received))
        except (ValueError, KeyError, TypeError, OSError) as e:
            rejected.append({'line': line_no, 'reason': str(e)})
            continue
        last_received = float(received)
        accepted.append({'line': line_no, 'received_s': float(received),
                         'node_id': obs['node_id'], 'room_id': obs['room_id'],
                         'presence': obs['presence'],
                         'csi_room_empty': not obs['presence']})
    return {'accepted': accepted, 'rejected': rejected}


def main(argv=None):
    from lazarillo import Product
    ap = argparse.ArgumentParser(description='Replay CSI edge-vitals UDP (offline)')
    ap.add_argument('--config', required=True, help='config de producto validada')
    ap.add_argument('--input', required=True, help='JSONL o CSV de paquetes de 32 B')
    args = ap.parse_args(argv)
    cfg_path = Path(args.config)
    product = Product(json.loads(cfg_path.read_text()), cfg_path.resolve().parent)
    report = replay(product, args.input)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not report['rejected'] else 1


if __name__ == '__main__':
    sys.exit(main())
