# Contrato IMU opcional para la fusion UWB + CSI (v1)

Estado: PROPUESTA (PR #171, rama `instinct/imu-contract-audit`). Todo lo
implementado y probado aqui es [CONTRATO] + [SIMULADO PARAMETRICO]: no hay
IMU fisico en el tag todavia y ningun numero de este documento es una medida
de precision real. Los umbrales de deteccion se toman del banco del repo y
se citan en cada caso.

Modulo: `Indoor-UWB/modules/imu/` (stdlib only, stack 0 EUR; pensado para
poder portarse a MicroPython/C++ sin dependencias). Tests:
`Indoor-UWB/tests/imu/`.

## Arquitectura de la fusion: baseline UWB independiente + advisory IMU

INVARIANTE (auditado por tests): **el baseline UWB es independiente y NO
suprimible por el IMU.** Dos carriles con escritura unidireccional:

```
CARRIL BASELINE (siempre activo, autoridad de la decision)
  status UWB --> regla vigente del repo (fall_detect.py) --> state
  Ninguna entrada IMU (impacto, movimiento, perdida, basura, bias,
  enable_imu) escribe en este carril. Sin IMU el sistema es EXACTAMENTE
  este carril.

CARRIL IMU (experimental, DESACTIVADO por defecto: enable_imu=False)
  topic imu --> ImuMonitor --> advisory de prioridad (ningun veredicto)
  imu.fall == "NOT_INFERRED" en TODA decision. El movimiento IMU cancela
  SOLO su propio advisory; jamas un candidato del baseline. Con
  enable_imu=False el carril es inerte aunque lleguen mensajes IMU.
```

CSI: la presencia CSI es ADVISORY (priorizador: confirmada / por verificar;
NUNCA suprime alarmas [medido real lotes 37/43]). Este modulo no implementa
ni afirma "respiracion confirmada por habitacion": `room_id` es solo una
pista de estancia con la edad del fix, para que quien consuma decida con
esa incerteza.

## Por que un contrato y no "el IMU"

El IMU del tag es OPCIONAL y, en esta fase, EXPERIMENTAL. La arquitectura
aprobada (docs/ARQUITECTURA_FUSION.md) es UWB primario + IMU como pista de
alarma candidata rapida + CSI como priorizacion advisory. Eso solo funciona
si la ausencia del IMU degrada limpio: **sin IMU el sistema es exactamente
el UWB-only de hoy**, sin errores ni alarmas fantasma. El contrato fija el
formato, la semantica de ausencia/perdida/deriva y la capa de fusion, de
modo que el firmware del tag pueda crecer (anadir un LSM6DS3 u otro IMU)
sin tocar a los consumidores.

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
ventana de features. En la arquitectura aprobada es lo que daria la pista
temprana (~0.5 s [sim lote 32]) si algun dia se habilita el carril.

### Capacidad declarada en el status UWB

El status (`uwb/tag/<ID>/status`) ganaria un campo opcional:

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
| `unknown` | sin capability ni mensajes aun | solo baseline |
| `uwb_only` | capability `imu:false` (o enable_imu=False) | solo baseline, siempre |
| `imu_ok` | features frescas | advisory disponible (si enable_imu) |
| `imu_lost` | sin features durante > 2.5 x `window_ms` | baseline intocado; advisory sin datos |
| `imu_bias_suspect` | features frescas pero deriva de bias | ver abajo |

- **Perdida**: huecos de `seq` dentro del mismo `boot_id` se cuentan
  (`lost_msgs`), como en el collector UWB. La frescura la mide el reloj del
  consumidor, nunca `utc_s` (puede ir a 0 sin SNTP). La secuencia u32 es
  comun a eventos y ventanas de un tag. Se acepta el avance modular de 1
  a 2^31 - 1, incluido el paso por cero. Duplicados, mensajes tardios y el
  caso ambiguo de media vuelta se rechazan (`stale_payload`): no renuevan
  el latido, no abren avisos y no cambian la cuenta de perdidas. El monitor
  los cuenta en `stale_payloads`, separados de los payloads mal formados.
- **Reboot**: al cambiar de `boot_id`, la secuencia reiniciada NO cuenta
  como perdida. Se descartan la ventana, la estimacion de bias y los eventos
  anteriores. Un evento por si solo no trae de vuelta un latido. Se ignoran
  entregas de los ultimos ocho arranques retirados; un identificador anterior
  a ese historial acotado no se distingue de un arranque nuevo.
- **Deriva (bias)**: en ventanas quietas sin impacto, \|a\| medio debe
  rondar G=9.81 m/s2 [leido: fisica]. Una EMA (alfa 0.2) de ese medio, con
  \|EMA - G\| > 1.5 m/s2 sostenido 5 ventanas, marca `bias_suspect`;
  vuelve con \|EMA - G\| < 0.8 otras 5 ventanas (histeresis). Umbrales
  [hipotesis de diseno, pendientes de hardware]. En `bias_suspect`:
  - la **caida libre previa deja de usarse como puerta** (un bias de +b
    impide que \|a\| baje del umbral),
  - el **pico de impacto sigue valiendo** para el advisory (un pico de 22+
    m/s2 no lo tapa un bias de unos pocos m/s2),
  - la **quietud sigue valiendo** (un bias constante desplaza la media,
    no la varianza).
- **Basura**: JSON roto, tipos malos, NaN/Inf, units incorrectas o `v`
  desconocida se rechazan y cuentan (`invalid_payloads`); NUNCA cambian el
  estado ni se convierten en ceros. Igual que el collector UWB.

## Salida de la fusion

`fusion_imu_uwb.FusionIMUUWB` (una instancia por tag) produce una decision
JSON-serializable:

```
state:      autoridad = baseline (normal | candidate | confirmed_down)
baseline:   {state, t_open, tag_suspect}        # carril UWB independiente
room_id / room_fix_age_s: pista de estancia con edad del fix (hint; NO es
            confirmacion CSI de presencia ni respiracion)
tag_suspect: heuristico tag suelto (prioriza, NUNCA suprime)
imu:        {enabled, fall:"NOT_INFERRED", mode, advisory,
             advisory_t, bias_suspect, lost_msgs, reboots, invalid_payloads}
```

Reglas:

1. **Baseline** = la regla vigente de `tests/host/emu/fall_detect.py`:
   vz < -0.65 m/s en 1 s con caida en z > 0.55 m [medido emu lotes 36/48e],
   confirmacion por z posterior mediana < 0.35 m y excursion xy < 0.30 m en
   1.5-5 s [medido emu]. Sale de confirmed cuando z se recupera (> 0.75 m).
2. **Advisory IMU** (solo si enable_imu=True) = `imu_event` con pico >= 22
   m/s2 [sim lote 32]; en `bias_suspect` solo cuenta el pico. Cada evento
   se consume una vez (un impacto "reciente" no reabre advisories). El
   movimiento posterior cancela el ADVISORY; el baseline sigue su curso.
3. **Heuristico tag suelto**: z_post < 0.10 m => `tag_suspect:true`
   (baja prioridad) [medido emu lote 37b]. Nunca suprime: la priorizacion
   advisory final corresponderia al CSI de presencia [medido real lotes
   37/43], no a este modulo.
4. **Estancia**: `room_id` viene de un resolver inyectado
   (x,y,z)->habitacion y lleva la edad del fix usado. Es una PISTA para el
   consumidor; este contrato no valida presencia ni respiracion por
   habitacion.

## Lo que esto NO afirma

- Ninguna sensibilidad/precision/latencia real de caidas: no hay IMU en
  hardware y las trayectorias de los tests son modelos [SIMULADO PARAMETRICO].
- El carril IMU es EXPERIMENTAL y esta DESACTIVADO por defecto
  (enable_imu=False); `imu.fall` es NOT_INFERRED siempre: el advisory no
  infiere caidas.
- CSI: presencia advisory solamente; ninguna confirmacion de respiracion
  por habitacion esta implementada ni validada aqui.
- Los umbrales citados vienen del banco del repo con su propia etiqueta
  ([medido emu] / [sim lote 32]); el banco emu no es una instalacion real
  (ver docs/FIDELIDAD_TUNEL.md).
- El firmware del tag aun no publica nada de esto: `sensors`, features y
  eventos son la parte firmware de esta propuesta, pendiente de placa.
- La regla de `still` la calcularia el firmware; este contrato no fija su
  umbral interno (propuesta de partida: sd(\|a\|) < 2 m/s2 en 1 s [sim lote
  32]).

## Resolucion del audit hold (PR #171)

El bloqueo original pedia: (1) baseline independiente y no suprimible,
(2) tests de cancelacion que prueben que el IMU no elimina el baseline,
(3) quitar afirmaciones de confirmacion CSI. Resuelto asi:

- Dos carriles con escritura unidireccional: el advisory IMU no tiene
  ninguna ruta de escritura al estado del baseline (ver la clase
  `_UwbBaseline` autonoma en `modules/imu/fusion_imu_uwb.py`).
- Invariante testeado: con la misma entrada UWB y semilla, la trayectoria
  de estados del baseline es IDENTICA sin IMU, con IMU+impacto y con
  IMU+impacto+movimiento que cancela el advisory
  (`test_invariante_baseline_identico_con_y_sin_imu`,
  `test_cancelacion_advisory_no_toca_candidato_baseline`,
  `test_movimiento_imu_solo_no_abre_ni_cierra_baseline`,
  `test_desactivado_por_defecto_ignora_mensajes`,
  `test_imu_perdido_no_afecta_al_baseline`).
- Eliminadas las afirmaciones de "confirmacion CSI de respiracion por
  habitacion": la presencia CSI se describe solo como advisory y este
  modulo no la implementa.
- Sigue sin consumidor por defecto ni cableado de alarma: el carril IMU
  requiere `enable_imu=True` explicito.

## Tests

`tests/imu/test_imu_contract.py` (22): validador (bien formado, units,
NaN/Inf, bool-no-es-int, null legitimo/ilegal, version, campos extra) y
monitor (ausencia, timeout, reboot, huecos de seq, basura, deriva con
marca/recuperacion, ventanas con movimiento no alimentan bias).

`tests/imu/test_imu_fusion.py` (12): baseline sin IMU, tag suelto, sentarse
no dispara, invariante baseline-identico con/sin IMU, cancelacion advisory
no toca baseline, ruido IMU no abre baseline, advisory acompana sin
reemplazar, desactivado por defecto ignora mensajes, IMU perdido no afecta,
deriva no mata impacto ni toca baseline, basura, serializacion JSON.

```bash
python3 tests/imu/test_imu_contract.py
python3 tests/imu/test_imu_fusion.py
```

Stdlib only: no necesitan numpy ni paho. Salida de la ultima ejecucion en
`tests/results/imu_contrato_tests.txt`.
