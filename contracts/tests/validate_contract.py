#!/usr/bin/env python3
"""Validador del contrato unico de datos UWB+CSI (contracts/).

Tres clases de pruebas de contrato:

1. Productor real UWB: los bytes que el firmware del tag publica de verdad
   (volcados por emit_uwb_messages.cpp compilando el sketch contra los mocks
   del banco host) deben validar contra los schemas uwb/tag_status y
   uwb/tag_ws. Si el firmware cambia su mensaje, esto salta.
2. Ejemplos dorados: contracts/examples/valid/*.json deben validar contra su
   schema; contracts/examples/invalid/*.json deben ser RECHAZADOS.
3. Contrato entre modulos: desde un uwb.tag.status real se comprueba que
   estan TODOS los campos fuente que el adaptador de fusion necesita para
   construir un RangeConstraint del crate Indoor-UWB/modules/csi/fusion/range-constraint
   (tag_id, ancla, distancia en m, calidad de enlace, sello temporal), y que
   los 4 mapas por ancla son consistentes entre si.

Uso: validate_contract.py <dir_con_mensajes_reales>
Codigo de salida 1 si algo falla (patron fail-closed del banco).
"""
import json
import os
import sys

try:
    import jsonschema
except ImportError:
    print("FAIL  falta el paquete 'jsonschema': python3 -m pip install jsonschema==4.26.0")
    sys.exit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMAS = os.path.join(ROOT, "schemas")
EX_VALID = os.path.join(ROOT, "examples", "valid")
EX_INVALID = os.path.join(ROOT, "examples", "invalid")

fails = []

def check(name, cond, extra=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        fails.append(name)

def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def load_schema(name):
    return load_json(os.path.join(SCHEMAS, name))

def validates(schema, msg):
    try:
        jsonschema.validate(msg, schema)
        return True
    except jsonschema.ValidationError:
        return False

# Mapa ejemplo -> schema para los dorados.
EXAMPLE_SCHEMA = {
    "uwb_tag_status": "uwb-tag-status.schema.json",
    "csi_observation": "csi-observation.schema.json",
    "fusion_fall_alert": "fusion-fall-alert.schema.json",
}

def schema_for_example(fname):
    for prefix, schema in EXAMPLE_SCHEMA.items():
        if fname.startswith(prefix):
            return schema
    return None

def main(real_dir):
    # Actual host UDP adapter producer, not only golden JSON.
    import struct
    sys.path.insert(0,os.path.join(os.path.dirname(ROOT),'Indoor-UWB','modules','fusion'))
    from consumer import Consumer
    c=Consumer({},'',{'1':'room'})
    c.ingest_udp(struct.pack('<IBBH IbB2sffII',0xC5110002,1,1,1200,700000,-50,1,b'\x00\x00',.1,3.,100,0),'127.0.0.1',{'1':'127.0.0.1'},90)
    check('actual CSI UDP adapter validates, unknown confirmation not fabricated',validates(load_schema('csi-observation.schema.json'),c.observations['1']) and c.observations['1']['presence_confirmed'] is None)
    status_schema = load_schema("uwb-tag-status.schema.json")
    ws_schema = load_schema("uwb-tag-ws.schema.json")

    # ---- 1. Productor real UWB ----
    status_path = os.path.join(real_dir, "uwb_tag_status.real.json")
    ws_path = os.path.join(real_dir, "uwb_tag_ws.real.json")
    real_status = real_ws = None
    if not os.path.isfile(status_path) or not os.path.isfile(ws_path):
        check("productor real UWB: mensajes emitidos presentes", False,
              "ejecuta antes emit_uwb_messages.cpp (run_contract_tests.sh)")
    else:
        real_status = load_json(status_path)
        real_ws = load_json(ws_path)
        check("productor real: uwb.tag.status valida contra su schema",
              validates(status_schema, real_status))
        check("productor real: uwb.tag.ws valida contra su schema",
              validates(ws_schema, real_ws))
        # Consistencia entre los 4 mapas por ancla: mismas anclas en todos.
        keys = {m: set(real_status[m].keys()) for m in
                ("anchor_distances", "anchor_nlos", "anchor_rssi", "anchor_fp")}
        check("productor real: los 4 mapas por ancla llevan las mismas anclas",
              len({tuple(sorted(v)) for v in keys.values()}) == 1,
              f"dist={sorted(keys['anchor_distances'])}")
        # Unidades declaradas.
        check("productor real: units == 'm' en MQTT", real_status["units"] == "m")
        if isinstance(real_ws, dict) and "units" in real_ws:
            check("productor real: /ws declara position=m y dist=cm",
                  real_ws["units"] == {"position": "m", "dist": "cm"})
        check("productor real: utc sincronizado en el harness (utc_s entero + utc_ms)",
              isinstance(real_status["utc_s"], int) and isinstance(real_status.get("utc_ms"), int))

    # ---- 2. Ejemplos dorados ----
    for fname in sorted(os.listdir(EX_VALID)):
        schema_name = schema_for_example(fname)
        if schema_name is None:
            check(f"dorado valid/{fname}: ejemplo con schema conocido", False,
                  "ningun prefijo de EXAMPLE_SCHEMA lo reclama")
            continue
        msg = load_json(os.path.join(EX_VALID, fname))
        check(f"dorado valid/{fname}: valida contra {schema_name}",
              validates(load_schema(schema_name), msg))
    for fname in sorted(os.listdir(EX_INVALID)):
        schema_name = schema_for_example(fname)
        if schema_name is None:
            check(f"dorado invalid/{fname}: ejemplo con schema conocido", False)
            continue
        msg = load_json(os.path.join(EX_INVALID, fname))
        check(f"dorado invalid/{fname}: RECHAZADO por {schema_name}",
              not validates(load_schema(schema_name), msg))

    # ---- 3. Contrato entre modulos: uwb.tag.status -> RangeConstraint ----
    # El crate de fusion (Indoor-UWB/modules/csi/fusion/range-constraint) necesita por
    # cada restriccion: tag_id, anchor_id, anchor_pos (replanteo, fuera del
    # mensaje), measured_range_m, uncertainty_m (calibracion, fuera del
    # mensaje), signal_quality y at_ns. El mensaje DEBE aportar: tag_id, la
    # ancla (clave del mapa), la distancia en m, los insumos de calidad
    # (rssi, fp, nlos) y un sello temporal (timestamp_ms + boot_id).
    if real_status is not None:
        src = real_status
        ok = True
        detalle = []
        for campo in ("tag_id", "timestamp_ms", "boot_id"):
            if campo not in src:
                ok = False
                detalle.append(f"falta {campo}")
        for aid, dist in src["anchor_distances"].items():
            for mapa in ("anchor_rssi", "anchor_fp", "anchor_nlos"):
                if aid not in src[mapa]:
                    ok = False
                    detalle.append(f"ancla {aid}: falta en {mapa}")
            if not isinstance(dist, (int, float)) or dist <= 0:
                ok = False
                detalle.append(f"ancla {aid}: distancia invalida {dist!r}")
        check("contrato UWB->RangeConstraint: el status real aporta tag_id, "
              "distancia(m), rssi, fp, nlos y sello temporal de paquete (NO edad por ancla)", ok,
              "; ".join(detalle[:3]))
        # La distancia MQTT esta en metros (units == 'm'): el crate trabaja
        # en metros; un error de unidades aqui romperia la fusion entera.
        check("contrato UWB->RangeConstraint: measured_range_m llega en metros",
              src.get("units") == "m")
        n_ranges = len(src["anchor_distances"])
        check("contrato UWB->RangeConstraint: llegan >=1 rangos por ciclo",
              n_ranges >= 1, f"{n_ranges} rangos")

    print()
    if fails:
        print(f"FAIL  {len(fails)} pruebas de contrato rotas")
        return 1
    print("PASS  contrato unico de datos: todas las pruebas verdes")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
