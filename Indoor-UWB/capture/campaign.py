#!/usr/bin/env python3
"""campaign.py - esqueleto de campaña de medidas para cuando haya placas ESP32.

  python3 campaign.py init CAMPAIGN_DIR [--anchors 6] [--tags 1]

Crea CAMPAIGN_DIR/sessions/<nombre>/ con session.json (session.py init) y un
PLAN.md por sesion con lo que hay que medir y por que. La lista de sesiones
cubre la brecha 4 de docs/PRODUCTO_ESTADO.md: xyz/anclas levantadas, verdad de
terreno, LOS/NLOS, personas y salas held-out, revision de chip, cobertura CSI
por nodo, metadatos de reloj/boot e inyeccion de fallos.

Las plantillas llevan TODO a proposito: session.py validate las rechaza hasta
que el operador las rellene con datos reales. Ninguna sesion de la campaña es
ejecutable sin hardware; todo lo generado es SUPUESTO/plantilla.
"""
import argparse, json, os, sys
from session import SESSION_TEMPLATE, FORMAT_VERSION

SESSIONS = [
    ("s01_estatica_los", "static", "los",
     "Tag en tripode, 3 poses medidas con cinta (z distinta), >=300 s por pose, "
     "2 dias distintos. Base de ruido estatico y deriva."),
    ("s02_estatica_nlos_cuerpo", "static", "nlos",
     "Mismas poses que s01 con persona entre tag y cada ancla (una por tanda). "
     "Mide el sesgo NLOS por ancla, no solo el global."),
    ("s03_estatica_nlos_mobiliario", "static", "nlos",
     "Mismas poses con obstaculo de mobiliario. Comparar con s02."),
    ("s04_movimiento_waypoints", "waypoints", "los",
     "Recorrido entre poses de cinta con pausas (plan dwell/move de annotate.py). "
     "La verdad en movimiento es la interpolacion entre poses: marcar su "
     "tolerancia como SUPUESTO conservador."),
    ("s05_movimiento_referencia_externa", "waypoints", "mixed",
     "Recorrido con referencia externa independiente (vision/mocap si se "
     "consigue; NUNCA la x/y del propio solver). Persona distinta a la de s04."),
    ("s06_ancla_tapada", "static", "nlos",
     "Una ancla tapada a proposito por tanda, rotando todas. Registra raw_m, "
     "rssi, fp y nlos por ancla para validar la decision NLOS."),
    ("s07_reloj_boot", "static", "los",
     "Misma pose, reinicios del tag entre tandas: seq, boot_id, t_device_ms y "
     "timestamp de host por muestra para caracterizar reloj y latencias."),
    ("s08_fallo", "static", "los",
     "Inyeccion de fallos: ancla apagada, broker caido, tag sin fix. El sistema "
     "debe declarar UNKNOWN/sin datos, nunca inventar posicion."),
    ("s09_sala_heldout", "free", "mixed",
     "Sala y persona NO usadas en s01-s08. Evaluacion ciega final: ningun "
     "parametro se ajusta con esta sesion."),
]

PLAN_HEADER = """# PLAN - {sid}

Objetivo: {obj}

Antes de capturar:
- [ ] Rellenar TODOS los TODO de session.json (verdad de terreno levantada con
      cinta/levantamiento; fuentes externas solamente).
- [ ] Anotar revision de chip y firmware_sha reales.
- [ ] Preparar la verdad con `annotate.py` (waypoints o events) si aplica.

Durante:
- [ ] Guardar samples.jsonl con telemetria completa (raw_m, rssi, fp, nlos,
      seq, boot_id, t_device_ms).

Despues:
- [ ] `python3 Indoor-UWB/capture/session.py validate .` -> rc 0.
- [ ] `python3 Indoor-UWB/capture/evaluate.py . --md eval.md` y archivar.
- [ ] Etiquetar resultados: MEDIDO (declarado) / SIMULADO / SUPUESTO / NO PROBADO.
"""


def cmd_init(a):
    root = a.dir
    sdir = os.path.join(root, "sessions")
    os.makedirs(sdir, exist_ok=True)
    created = []
    for sid, scenario, cond, obj in SESSIONS:
        d = os.path.join(sdir, sid)
        os.makedirs(d, exist_ok=True)
        meta = json.loads(json.dumps(SESSION_TEMPLATE))
        meta["session_id"] = sid
        meta["scenario"] = scenario
        meta["condition"] = cond
        meta["anchors"] = [{"id": str(i), "xyz_m": ["TODO", "TODO", "TODO"],
                            "source": "tape", "tolerance_m": 0.02}
                           for i in range(1, a.anchors + 1)]
        meta["tags"] = [{"id": str(i)} for i in range(1, a.tags + 1)]
        with open(os.path.join(d, "session.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2, ensure_ascii=False)
            f.write("\n")
        for name in ("samples.jsonl", "truth.jsonl"):
            open(os.path.join(d, name), "w", encoding="utf-8").close()
        with open(os.path.join(d, "PLAN.md"), "w", encoding="utf-8") as f:
            f.write(PLAN_HEADER.format(sid=sid, obj=obj))
        created.append(sid)
    with open(os.path.join(root, "CAMPAIGN.md"), "w", encoding="utf-8") as f:
        f.write("# Campaña de captura con verdad de terreno (plantilla)\n\n")
        f.write(f"Formato de sesion: {FORMAT_VERSION}. Generada con campaign.py; "
                "todo es plantilla SUPUESTA hasta rellenarla con datos reales.\n\n")
        for sid, _, _, obj in SESSIONS:
            f.write(f"- sessions/{sid}/ - {obj}\n")
        f.write("\nReglas: la verdad nunca sale del solver; held-out (s09) no se "
                "usa para ajustar; ninguna sesion sustituye a otra.\n")
    print(f"campaña en {root}: {len(created)} sesiones (plantillas con TODO)")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init", help="crea el esqueleto de la campaña")
    pi.add_argument("dir")
    pi.add_argument("--anchors", type=int, default=6)
    pi.add_argument("--tags", type=int, default=1)
    pi.set_defaults(f=cmd_init)
    a = p.parse_args(argv)
    if not (1 <= a.anchors <= 32 and 1 <= a.tags <= 16):
        raise SystemExit("--anchors 1..32, --tags 1..16")
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
