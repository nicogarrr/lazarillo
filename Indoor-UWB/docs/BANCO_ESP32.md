# Checklist de banco ESP32/DW3000 — identidad coordinada (ronda 2)

Estado: verificado SOLO en host (tests con mock/extraccion verbatim).
Sin toolchain Arduino-ESP32 en la maquina de desarrollo y sin placa:
nada de esto esta validado en hardware ni en RF hasta pasar esta lista.

## Antes de flashear

- [ ] Compilar con el toolchain/board reales: `anchor.ino`, `uwb_tag.ino`
      y el driver `DW3000` compartido (los tres cambian juntos).
- [ ] `ID_PONG` unico 1..6 en cada ancla; `TAG_ID` unico 1..2 en cada tag.
- [ ] REFLASHEAR ANCLAS Y TAGS JUNTOS. La identidad en el aire es
      coordinada y fail-closed: ancla nueva + tag viejo (o al reves) no
      hace ranging. No dejar flota mezclada "a medias" en produccion.

## Identidad en el aire (nuevo)

Contrato: poll/final sender=TAG_ID (maint: 0xA0|ancla), dest=ancla;
respuesta sender=ancla, dest=TAG_ID; report byte1=ancla, byte2=TAG_ID.

- [ ] Un tag, 6 anclas: tasa de fix y distancias comparables a antes.
- [ ] Dos tags forzando solape de slots (p. ej. sin SNTP): ningun tag
      acepta la respuesta/report del otro; sin saltos de posicion.
- [ ] Sesion MAINT completa: pares a2a OK con la identidad 0xA0|ancla;
      un tag en el aire durante MAINT no contamina el dump.
- [ ] Confirmar en el manual que SYS_STATUS es write-1-to-clear por bit
      (lo asume la limpieza de TXFRS de la ronda 1).

## Timing / robustez (rondas 1+2)

- [ ] Sin caida periodica cada 10 s (stats solo en reposo).
- [ ] Matar un ancla: backoff 250->500->1000->2000 ms y recuperacion al
      volver, sin re-init completo; MAINT larga con un ancla apagada sin
      re-init a los 90 s.
- [ ] Inundacion serie breve durante ranging: el ancla sigue respondiendo.
- [ ] Broker MQTT caido 1 min: WS//data responden; log [STACK] con margen.
- [ ] POST /config fragmentado, version vieja -> 409, geometria plana -> 400.
- [ ] 10 min sin panic TWDT en tag ni ancla.

## Host (antes de cada PR de firmware)

    Indoor-UWB/tests/host/run_tests.sh        # anchor + tag + driver
    python3 -m unittest Indoor-UWB/tests/sim/test_wind_tunnel.py

Ojo: `test_tag_full`/`test_json_sizes` necesitan ArduinoJson
(`ARDUINOJSON_SRC`); sin el, run_tests.sh los omite con aviso.
