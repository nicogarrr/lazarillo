# Contrato IMU opcional para la fusion UWB + CSI (v1)

Estado: PROPUESTA (rama `imu-contract`). Todo lo implementado y probado aqui
es [CONTRATO] + [SIMULADO PARAMETRICO]: no hay IMU fisico en el tag todavia
y ningun numero de este documento es una medida de precision real. Los
umbrales de deteccion se toman del banco del repo y se citan en cada caso.

Modulo: `Indoor-UWB/modules/imu/` (stdlib only, stack 0 EUR; pensado para
poder portarse a MicroPython/C++ sin dependencias). Tests:
`Indoor-UWB/tests/imu/`.

## Por que un contrato y no "el IMU"

El IMU del tag es OPCIONAL. La arquitectura aprobada (docs/ARQUITECTURA_FUSION.md)
es UWB primario + IMU para alarma candidata rapida + CSI como confirmacion.
Eso solo funciona si la ausencia del IMU degrada limpio: **sin IMU el
sistema es exactamente el UWB-only de hoy**, sin errores ni alarmas
fantasma. El contrato fija el formato, la semantica de ausencia/perdida/
deriva y la capa de fusion, de modo que el firmware del tag pueda crecer
(anadir un LSM6DS3 u otro IMU) sin tocar a los consumidores.

## Topics y formato

Un topic nuevo por tag, al estilo del status UWB:

```
uwb/tag/<TAG_ID>/imu     QoS 0, JSON, UTF-8
```

Dos tipos de mensaje (`type`), ambos con la misma cabecera:

| Campo | Tipo | Obligatorio | Semantica |
|---|---|---|---|
| `v` | int | si | version del contrato; v1 = 1. Una `v` desconocida se rechaza entera |
| `tag_id` | int32 | si | como en el status UWB |
| `seq` | u32 | si | incrementa por mensaje; se reinicia en reboot |
| `boot_id` | u32 | si | aleatorio por boot (igual que el status): distingue reboot de perdida |
| `utc_s` / `utc_ms` | u32 | si | reloj SNTP; `utc_s=0` = no sincronizado (valido; el consumidor NUNCA usa utc para frescura, solo su reloj local de llegada) |
| `units` | obj | si | `{"acc":"m/s2","gyro":"rad/s"}`; cualquier otra cosa se rechaza (espejo del chequeo `units=='m'` del collector: cm escritos como m darian x100) |

### `imu_features` (latido, p.ej. 1 ventana/s @ 100 Hz)

| Campo | Tipo | Semantica |
|---|---|---|
| `fs_hz` | num > 0 | frecuencia de muestreo real de la ventana |
| `window_ms` | num (0, 60000] | duracion de la ventana |
| `samples` / `dropped` | u32 | muestras usadas / perdidas dentro de la ventana |
| `acc` | obj | `{mean_m, sd_m, max_m, min_m}` del modulo \|a\| en la ventana, finitos |
| `gyro` | obj o ausente | igual para \|w\|; el giroscopo es opcional (acelerometro solo vale) |
| `still` | bool | ventana quieta segun el firmware (sd bajo); el consumidor no recalcula |
| `free_fall_ms` | num [0, window_ms] | ms de caida libre detectados en la ventana |
| `impact_m_s2` | num o **null** | pico \|a\| del mayor impacto; null si no hubo (null legitimo, nunca 0 inventado) |
| `temp_c` | num o null | temperatura del IMU si la da (contexto para deriva) |

El tag publica FEATURES AGREGADAS, no el chorro crudo a 100 Hz: el ESP32 y
el broker MQTT no estan para 100 msg/s por tag [leido del repo: el /ws ya
tuvo ese problema de duplicados a 50 Hz], y la fusion solo necesita estas
estadisticas. El chorro crudo queda para depuracion por USB.

### `imu_event` (camino rapido, al detectar)

```json
{"type":"imu_event","v":1,"tag_id":1,"seq":57,"boot_id":42,"utc_s":0,"utc_ms":0,
 "units":{"acc":"m/s2","gyro":"rad/s"},
 "event":"impact_candidate","peak_m_s2":42.0,"free_fall_ms_before":180}
```

Se publica en el momento del impacto candidato; no espera al cierre de la
ventana de features. Es lo que permite la alarma candidata ~0.5 s del
diseno [sim lote 32]. `free_fall_ms_before` informa de la caida libre previa
que vio el firmware.

### Capacidad declarada en el status UWB

El status (`uwb/tag/<ID>/status`) gana un campo opcional:

```json
"sensors": {"imu": true, "baro": false}
```

`imu:false` = el tag no lleva IMU: el consumidor entra en `uwb_only` y no
espera mensajes. Si llegan mensajes IMU pese a todo, los mensajes son la
verdad de presencia (la capability solo acorta la espera del primer latido).

## Ausencia, perdida, reboot y deriva

El monitor (`imu_contract.ImuMonitor`) mantiene UN estado por tag:

| Modo | Significado | Comportamiento de fusion |
|---|---|---|
| `unknown` | sin capability ni mensajes aun | se decide solo por UWB |
| `uwb_only` | capability `imu:false` | baseline UWB-only, siempre |
| `imu_ok` | features frescas | candidatos IMU + confirmacion por quietud IMU |
| `imu_lost` | sin features durante > 2.5 x `window_ms` | degrada a puertas UWB (z baja + quietud xy del baseline) |
| `imu_bias_suspect` | features frescas pero deriva de bias | ver abajo |

- **Perdida**: huecos de `seq` dentro del mismo `boot_id` se cuentan
  (`lost_msgs`), como en el collector UWB. La frescura la mide el reloj del
  consumidor, nunca `utc_s` (puede ir a 0 sin SNTP).
- **Reboot**: cambio de `boot_id` = boot nuevo: `seq` reiniciado NO cuenta
  como perdida y la estimacion de bias se reinicia.
- **Deriva (bias)**: en ventanas quietas sin impacto, \|a\| medio debe
  rondar G=9.81 m/s2 [leido: fisica]. Una EMA (alfa 0.2) de ese medio, con
  \|EMA - G\| > 1.5 m/s2 sostenido 5 ventanas, marca `bias_suspect`;
  vuelve con \|EMA - G\| < 0.8 otras 5 ventanas (histeresis). Umbrales
  [hipotesis de diseno, pendientes de hardware]. En `bias_suspect`:
  - la **caida libre previa deja de usarse como puerta** (un bias de +b
    impide que \|a\| baje del umbral),
  - el **pico de impacto sigue valiendo** (un pico de 22+ m/s2 no lo tapa
    un bias de unos pocos m/s2),
  - la **quietud sigue valiendo** (un bias constante desplaza la media,
    no la varianza).
- **Basura**: JSON roto, tipos malos, NaN/Inf, units incorrectas o `v`
  desconocida se rechazan y cuentan (`invalid_payloads`); NUNCA cambian el
  estado ni se convierten en ceros. Igual que el collector UWB.

## Fusion con posicion UWB, inmovilidad y estancia

`fusion_imu_uwb.FusionIMUUWB` (una instancia por tag) come status UWB y el
monitor IMU, y produce una decision JSON-serializable:

```
state: normal | candidate | confirmed_down   (+ canceled interno)
mode:  uno de los modos del monitor
sources: ["uwb_vz"] y/o ["imu_impact"]
room_id / room_fix_age_s: estancia para la capa CSI
tag_suspect: heuristico tag suelto (prioriza, NUNCA suprime)
bias_suspect, imu_lost_msgs, imu_reboots
```

Reglas (umbrales del banco del repo, no inventados aqui):

1. **Candidato UWB** = la regla vigente de `tests/host/emu/fall_detect.py`:
   vz < -0.65 m/s en 1 s con caida en z > 0.55 m [medido emu lotes 36/48e].
2. **Candidato IMU** = `imu_event` con pico >= 22 m/s2 [sim lote 32, regla
   candidata de `imu_fall_rules_sim.py`]; en `bias_suspect` solo cuenta el
   pico. Cada evento se consume una vez (un impacto "reciente" no reabre
   candidatos tras una cancelacion).
3. **Confirmacion con IMU presente**: `still` sostenido 1.5 s tras el
   candidato [sim lote 32]. Movimiento (still=false) antes de confirmar
   CANCELA: deporte, se levanto, manipulan el tag.
4. **Confirmacion sin IMU** (uwb_only/imu_lost): las puertas UWB del
   baseline: z posterior mediana < 0.35 m y excursion xy < 0.30 m en
   1.5-5 s [medido emu]. El camino sin IMU es identico al detector actual.
5. **Heuristico tag suelto**: z_post < 0.10 m => `tag_suspect:true`
   (baja prioridad) [medido emu lote 37b]. Nunca suprime la alarma: la
   priorizacion final es del CSI de respiracion [medido real lotes 37/43].
6. **Estancia**: la decision lleva `room_id` (resolver inyectado
   (x,y,z)->habitacion) y la edad del fix usado, para que la capa CSI
   (modules/csi) sepa EN QUE habitacion confirmar respiracion y cuan fresca
   es esa asignacion. Si el fix es viejo, el CSI decide con esa incerteza.
7. **Salida de confirmed**: z recuperada (> 0.75 m) = la persona se levanto.

## Lo que esto NO afirma

- Ninguna sensibilidad/precision/latencia real de caidas: no hay IMU en
  hardware y las trayectorias de los tests son modelos [SIMULADO PARAMETRICO].
- Los umbrales citados vienen del banco del repo con su propia etiqueta
  ([medido emu] / [sim lote 32]); el banco emu no es una instalacion real
  (ver docs/FIDELIDAD_TUNEL.md).
- El firmware del tag aun no publica nada de esto: `sensors`, features y
  eventos son la parte firmware de esta propuesta, pendiente de placa.
- La regla de `still` la calcula el firmware; este contrato no fija su
  umbral interno (propuesta de partida: sd(\|a\|) < 2 m/s2 en 1 s [sim lote
  32]).

## Tests

`tests/imu/test_imu_contract.py` (22): validador (bien formado, units,
NaN/Inf, bool-no-es-int, null legitimo/ilegal, version, campos extra) y
monitor (ausencia, timeout, reboot, huecos de seq, basura, deriva con
marca/recuperacion, ventanas con movimiento no alimentan bias).

`tests/imu/test_imu_fusion.py` (10): caida con/sin IMU, equivalencia con el
baseline UWB-only, orden candidato-IMU <= candidato-UWB (misma semilla, NO
una cifra de latencia), tag soltado, sentarse no dispara, movimiento
cancela, IMU perdido a mitad degrada a UWB, deriva no mata el impacto,
basura nunca abre candidato, decision serializable.

```bash
python3 tests/imu/test_imu_contract.py
python3 tests/imu/test_imu_fusion.py
```

Stdlib only: no necesitan numpy ni paho. Salida de la ultima ejecucion en
`tests/results/imu_contrato_tests.txt`.

## Audit hold: experimental state machine, not runtime

This patch is NOT connected to the default consumer or alarm path. The
experimental fusion state machine can cancel a candidate on movement; that
must not suppress an independent UWB baseline. CSI room presence/breathing
confirmation is not implemented/validated by this IMU patch. Passing synthetic
tests does not resolve that design gap. Merge only after an explicit independent
baseline output/invariant test and removal of claims of current CSI confirmation.
No driver or physical IMU exists; no hardware purchase or new firmware default.
