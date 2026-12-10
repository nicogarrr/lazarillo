#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extractor GTFS -> bus_horario.json (mejora F-GTFS).

Convierte el GTFS oficial de EMTUSA (descargado del Punto de Acceso Nacional
del Ministerio de Transportes, conjunto 1746) en el extracto compacto que
lleva la app en res/raw/bus_horario.json y que BusHorarioCore parsea.

Uso:
    python3 -I tools/gtfs_extract.py <dir_gtfs> <salida.json> [--nap-fecha=AAAA-MM-DD]

  --nap-fecha (opcional, AL FINAL): fecha oficial de actualización leída en la
      ficha del conjunto en el portal del NAP (el GTFS no la trae dentro). Si
      se pasa, el extracto la guarda en el campo "nap_actualizado"; si no, el
      campo no se escribe. NUNCA usar la fecha de generación como sustituto.

El GTFS se descarga con cuenta gratuita del NAP (ver BUS-HORARIOS.md, sección
renovación). Licencia LDA/MITRAMS: productos derivados permitidos manteniendo
la atribución "Powered by MITRAMS" y el enlace a transportes.gob.es; por eso
el campo "fuente" viaja dentro del propio extracto.

Formato de salida:
  fuente, generado (fecha de GENERACIÓN del extracto; el GTFS no trae
      feed_info.txt y el Ministerio no publica dentro del fichero una fecha
      oficial de actualización: no se afirma ninguna), desde, hasta
      (yyyymmdd, vigencia del feed)
  servicios: alias "s1".. -> {dias[7] (0=lunes), ini, fin, mas[], menos[], viajes}
  paradas: stop_code -> {nombre, lineas: [{linea, destino, servicio, min[]}]}
      min = minutos desde medianoche DEL DÍA DE SERVICIO (pueden pasar de
      24:00: los búhos de las 25:10 son la 1:10 del día siguiente), segundos
      truncados al minuto, ordenados y sin duplicados.

Los días especiales sin horario publicado (Nochebuena, Navidad...) llegan como
servicios con viajes=0: la app muestra "No hay horario publicado para este
día" y nunca afirma que no circulan buses.
"""
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone


def leer_csv(directorio, nombre):
    with open(f"{directorio}/{nombre}", newline="", encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def minutos(hora):
    h, m, _s = hora.split(":")  # los segundos se truncan: 13:37:20 -> 13:37
    return int(h) * 60 + int(m)


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    directorio, salida = sys.argv[1], sys.argv[2]
    # --nap-fecha AAAA-MM-DD: fecha oficial de actualización leída en la ficha
    # del conjunto en el portal del NAP (el GTFS no la trae dentro). Va en un
    # campo aparte: NUNCA se usa la fecha de generación como sustituto.
    nap_fecha = None
    if len(sys.argv) == 4:
        if not sys.argv[3].startswith("--nap-fecha"):
            sys.exit("argumento no reconocido: " + sys.argv[3])
        nap_fecha = sys.argv[3].split("=", 1)[-1].split(" ", 1)[-1].strip()

    rutas = {}
    for r in leer_csv(directorio, "routes.txt"):
        rid = r["route_id"]
        rutas[rid] = r.get("route_short_name") or r.get("route_long_name") or rid

    paradas_nombre = {}
    codigo_por_id = {}
    for s in leer_csv(directorio, "stops.txt"):
        codigo = s.get("stop_code") or s["stop_id"]
        paradas_nombre[s["stop_id"]] = s["stop_name"]
        codigo_por_id[s["stop_id"]] = codigo

    servicios = {}
    for c in leer_csv(directorio, "calendar.txt"):
        sid = c["service_id"]
        servicios[sid] = {
            "dias": [int(c[d]) for d in
                     ("monday", "tuesday", "wednesday", "thursday",
                      "friday", "saturday", "sunday")],
            "ini": int(c["start_date"]),
            "fin": int(c["end_date"]),
            "mas": [],
            "menos": [],
            "viajes": 0,
        }
    for e in leer_csv(directorio, "calendar_dates.txt"):
        sid = e["service_id"]
        if sid not in servicios:
            servicios[sid] = {"dias": [0] * 7, "ini": 99999999, "fin": 0,
                              "mas": [], "menos": [], "viajes": 0}
        fecha = int(e["date"])
        if e["exception_type"] == "1":
            servicios[sid]["mas"].append(fecha)
        else:
            servicios[sid]["menos"].append(fecha)
            servicios[sid]["ini"] = min(servicios[sid]["ini"], fecha)
            servicios[sid]["fin"] = max(servicios[sid]["fin"], fecha)

    viajes = {}  # trip_id -> (linea, destino, alias servicio)
    ids_ordenados = sorted(servicios)
    alias = {sid: f"s{i + 1}" for i, sid in enumerate(ids_ordenados)}
    for t in leer_csv(directorio, "trips.txt"):
        sid = t["service_id"]
        if sid not in servicios:
            continue
        servicios[sid]["viajes"] += 1
        viajes[t["trip_id"]] = (
            rutas.get(t["route_id"], t["route_id"]).strip(),
            t.get("trip_headsign", "").strip(),
            alias[sid],
        )

    # stop_code -> (linea, destino, servicio) -> conjunto de minutos
    paradas = defaultdict(dict)
    for st in leer_csv(directorio, "stop_times.txt"):
        viaje = viajes.get(st["trip_id"])
        if viaje is None:
            continue
        codigo = codigo_por_id.get(st["stop_id"])
        if codigo is None:
            continue
        linea, destino, serv = viaje
        clave = (linea, destino, serv)
        paradas[codigo].setdefault(clave, set()).add(minutos(st["arrival_time"]))

    out_paradas = {}
    for codigo, lineas in paradas.items():
        sid = next(i for i, c in codigo_por_id.items() if c == codigo)
        out_paradas[codigo] = {
            "nombre": paradas_nombre[sid],
            "lineas": [
                {"linea": l, "destino": d, "servicio": s, "min": sorted(ms)}
                for (l, d, s), ms in sorted(lineas.items())
            ],
        }

    desde = min(s["ini"] for s in servicios.values() if s["viajes"] > 0)
    hasta = max(s["fin"] for s in servicios.values() if s["viajes"] > 0)

    out = {
        "fuente": "EMTUSA (Ayuntamiento de Gijón) vía Punto de Acceso Nacional · Powered by MITRAMS",
        "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "nap_actualizado": nap_fecha,
        "desde": desde,
        "hasta": hasta,
        "servicios": {alias[sid]: {
            "dias": servicios[sid]["dias"],
            "ini": servicios[sid]["ini"], "fin": servicios[sid]["fin"],
            "mas": sorted(servicios[sid]["mas"]),
            "menos": sorted(servicios[sid]["menos"]),
            "viajes": servicios[sid]["viajes"],
        } for sid in ids_ordenados},
        "paradas": out_paradas,
    }
    if nap_fecha is None:
        del out["nap_actualizado"]
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"OK {salida}: {len(out_paradas)} paradas, "
          f"{len(out['servicios'])} servicios, vigencia {desde}-{hasta}")


if __name__ == "__main__":
    main()
