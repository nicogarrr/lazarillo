# Tarjeta de bus según horario (mejora F-GTFS)

Estado: [medido] implementada y probada el 10 dic 2026.

## Tiempo real: APARCADO

La primera versión de la mejora F traía llegadas en directo vía la Edge
Function `emtusa-bus` (`supabase/functions/emtusa-bus`), su cliente
`BusCore.java` y `FamilySyncClient.fetchBusArrivals`. Ese código SE CONSERVA
en el repositorio pero está APARCADO (orden del 10 dic 2026): no se usa en
la tarjeta, no se despliega y no se contacta con el Ayuntamiento para el
alta. Esta pantalla usa solo el horario oficial.

## Qué es

La tarjeta BUS del quiosco muestra los próximos buses de las paradas que la
familia guardó (migración 012), calculados en el propio móvil desde el
horario oficial. Funciona sin conexión: el dato viaja dentro de la app en
`apps/lazarilloos/res/raw/bus_horario.json`.

## Fuente y licencia

- GTFS oficial de EMTUSA (Ayuntamiento de Gijón), descargado del Punto de
  Acceso Nacional del Ministerio de Transportes (nap.transportes.gob.es),
  conjunto de datos 1746, fichero 2557; su ficha del portal decía
  "actualizado el 3 dic 2026" [leído el 10 dic 2026 en la web del NAP: no es
  un dato del propio GTFS, que no trae feed_info.txt].
- Vigencia del feed actual: 30 nov 2026 - 3 ene 2027.
- Licencia LDA del MITRAMS [verificada 10 dic 2026 en
  nap.transportes.gob.es/licencia-datos]: permite productos derivados
  manteniendo la atribución "Powered by MITRAMS" y el enlace al destino
  oficial verificado https://www.transportes.gob.es/, obliga a precisar si se
  reutilizan datos en bruto o explotados (aquí: datos explotados, un extracto
  derivado del GTFS oficial en bruto), a conservar los metadatos de fecha del
  origen, a no distorsionar el dato y a mantenerlo al día. La atribución va
  siempre visible al pie de la pantalla BUS y en el campo `fuente` del
  extracto. El campo `generado` es la fecha de GENERACIÓN del extracto (no
  una fecha oficial de actualización, que el feed no incluye); la ficha de
  atribución de la app la muestra como "Extracto del horario generado el
  3 dic 2026", sin hora ISO. La fecha OFICIAL de actualización anunciada en
  la ficha del conjunto en el portal del NAP ("actualizado el 3 dic 2026",
  leído el 10 dic 2026 en la web del NAP) viaja en un campo APARTE
  (`nap_actualizado`) y se muestra como tal ("El portal del NAP anuncia la
  fuente actualizada el 3 dic 2026"): nunca se usa la fecha de generación
  como sustituto de la oficial. El extractor la acepta con
  `--nap-fecha=AAAA-MM-DD`; si no se le pasa, el campo no se escribe.
- Enlace utilizable sin navegador y SIN abrir apps externas en el móvil del
  mayor: tocar el pie de la pantalla BUS abre una ficha INTERNA con la
  fuente, el enlace https://www.transportes.gob.es/ en texto legible y un
  código QR grande al mismo destino. La familia escanea el QR con SU móvil
  (o teclea la dirección) y abre allí el destino oficial; la ficha no lanza
  intents ni cambia el estado del quiosco [medido 10 dic: la ficha no tiene
  ningún OnClick que salga de la app; el QR se genera en el propio código,
  sin librerías ni red]. El QR se verifica decodificándolo con un lector QR
  real en las pruebas (ZXing solo como dependencia de test) y exigiendo la
  URL exacta. La ficha tampoco se cierra sola: el refresco periódico la deja
  abierta mientras se lee [medido 10 dic]. En superficies con navegador
  (demo File, app de la familia) el enlace es clicable directamente.
- Zona horaria: el "ahora" se calcula siempre en Europe/Madrid (los horarios
  son de Gijón), aunque el teléfono esté en otra zona.
- Fin de vigencia: el día siguiente al último día cubierto solo puede mostrar
  los arrastres reales de la víspera (búhos >24:00); pasado el último, la
  tarjeta dice "Horario no vigente para esta fecha", nunca ausencia de
  servicio.
- Descarga: exige cuenta gratuita del NAP y ApiKey (guardadas en la bóveda
  de credenciales). Sin tarjeta ni cuota.

## Cómo se renueva el feed

El Ministerio republica el fichero cuando cambia el horario (el actual cubre
hasta el 3 ene 2027). Para renovar:

1. Entrar en nap.transportes.gob.es con la cuenta del NAP (en la bóveda) y pedir el
   enlace de descarga del fichero 2557 del conjunto 1746 con la ApiKey:
   `GET /api/Fichero/downloadLink/2557` (devuelve una URL firmada temporal).
2. Comprobar en la ficha del conjunto 1746 del portal NAP la fecha de
   actualización oficial (campo del catálogo, no la fecha del extracto).
3. Descomprimir el GTFS y regenerar el extracto. Si la fecha oficial del
   NAP está indicada y verificada, pasarla con `--nap-fecha=AAAA-MM-DD`:
   `python3 -I apps/lazarilloos/tools/gtfs_extract.py <dir_gtfs> apps/lazarilloos/res/raw/bus_horario.json --nap-fecha=AAAA-MM-DD`
   (el flag va AL FINAL, como tercer argumento; antes de los directorios no
   lo reconoce y aborta [medido 10 dic con datos sintéticos])
   Si no está verificada, omitir el parámetro: el campo `nap_actualizado`
   no se escribe y la tarjeta no muestra esa línea (la fecha `generado`
   del extracto nunca se usa como sustituto de la oficial).
4. Probar: `apps/lazarilloos/tests/run.sh` (BusHorarioCoreTest + BusActivityUiTest).
5. Subir el JSON nuevo en un commit propio. La app no descarga nada sola:
   la renovación es un paso de desarrollo, nunca del móvil del mayor.

Si el feed vence sin renovar, la app NO muestra horas como si valieran: la
pantalla dice "Horario no vigente para esta fecha" y el rango que cubre
(estado FUERA_DE_VIGENCIA de BusHorarioCore, probado).

## Qué muestra la tarjeta en cada caso [medido con el feed real]

- Día con servicio: hasta 3 salidas próximas (ventana "pronto": 120 min)
  con línea, destino, hora y "en X min", siempre bajo la etiqueta
  "según horario". Si el siguiente bus está más lejos, se muestra su hora
  sin minutos: nunca "en 1035 min". Cada salida lleva su FECHA CIVIL
  (Europe/Madrid) hasta la vista: se marca "(mañana)", "(pasado mañana)" o
  la fecha ("13 dic") según el día real, y nunca se llama "mañana" a una
  salida de pasado mañana (los búhos del GTFS pasan de 24:00; regresión
  [medido 10 dic]: parada 623, 10 dic 23:50, el primer B3 es el 12 dic
  0:09 civil: se muestra "El primero de pasado mañana: 0:09 · B3 MONTEVIL").
- Último bus pasado: "No quedan buses programados hoy" + el primero del
  día civil que toque ("de mañana", "de pasado mañana" o "del 13 dic").
  No promete que no circulen: es lo que dice el horario.
- Día especial sin horario publicado (24, 25 y 31 dic y 1 ene en este feed:
  llegan con 0 viajes): "No hay horario publicado para este día". Nunca
  afirma que no hay buses.
- Fuera de vigencia: "Horario no vigente para esta fecha" + el rango cubierto.
- Parada que no está en el dato: "Esta parada no está en el horario oficial".

Segundos del GTFS truncados al minuto (13:37:20 -> 13:37), decisión de
diseño: el minuto es la precisión honesta de un horario planificado.

## Piezas

- `apps/lazarilloos/src/org/lazarillo/os/BusHorarioCore.java`: motor puro JVM
  (parseo del extracto, servicios por día, ventana de 26 h para búhos y
  primeros de mañana, fecha civil de cada salida, estados honestos).
- `apps/lazarilloos/src/org/lazarillo/os/QrCodeGen.java`: QR v3-M propio,
  sin librerías, para la ficha de atribución.
- `apps/lazarilloos/src/org/lazarillo/os/BusActivity.java`: pantalla del quiosco.
- `apps/lazarilloos/res/raw/bus_horario.json`: extracto (2,2 MB, 571 paradas
  con horarios, 11 calendarios de servicio).
- `apps/lazarilloos/tools/gtfs_extract.py`: extractor GTFS -> extracto (su
  salida sobre el GTFS real reproduce el JSON actual salvo la fecha de
  generación) [medido 10 dic 2026].
- Tests: BusHorarioCoreTest (17: incluye regresiones de fin de vigencia,
  búho de arrastre, fecha civil de cada salida y la regresión pasado-mañana
  de la parada 623 con el extracto real), BusActivityUiTest (17: estados con
  fixture sintético marcado, siguiente-lejano real sin minutos, día sin
  servicio con primero de mañana, ficha de atribución con enlace verificado,
  precisión bruto/explotado y QR presente, ficha que aguanta el refresco de
  60 s, pasado-mañana con el extracto real, zona horaria Europe/Madrid y
  capturas con el extracto real de res/raw, PNG en tests/out/) y
  QrCodeGenTest (2: el QR se decodifica con un lector real a la URL oficial
  exacta; se rechazan textos que no caben). ZXing se usa SOLO en pruebas;
  la app genera el QR con código propio, sin librerías ni red. BusCoreTest
  sigue verde y cubre el código de tiempo real aparcado.
