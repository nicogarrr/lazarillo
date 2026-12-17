# tests/imu — contrato IMU opcional, experimental (sin hardware)

Tests sinteticos del contrato IMU para la fusion UWB+CSI. Spec:
`../../docs/CONTRATO_IMU.md`. Codigo bajo prueba: `../../modules/imu/`.

Arquitectura bajo prueba: baseline UWB independiente y NO suprimible por el
IMU + carril advisory IMU experimental, DESACTIVADO por defecto
(`enable_imu=False`) y con `imu.fall == "NOT_INFERRED"` siempre.

```bash
python3 tests/imu/test_imu_contract.py   # validador + monitor (22 tests)
python3 tests/imu/test_imu_fusion.py     # fusion + invariante (12 tests)
```

Stdlib only (sin numpy ni paho), deterministico (semillas fijas), exit 0
solo si todo pasa. Todo [SIMULADO PARAMETRICO]: prueba la maquina de
estados del contrato y el invariante de no-supresion, no sensibilidad real
de caidas.

Nota de integracion: no se toca `tests/run_all.sh` (el runner lo posee el
piloto de la integracion); para engancharlo basta anadir:

```bash
python3 imu/test_imu_contract.py
python3 imu/test_imu_fusion.py
```

## Presupuesto UWB + IMU: banco sin hardware

El [tag](../../firmware/tag/uwb_tag/uwb_tag.ino) tiene **dos tareas**:
`TaskUWB` (núcleo 1) y `TaskComms` (núcleo 0). No hay driver de IMU en el
sketch ni una tasa de adquisición de IMU medida. La entrada de
[producto](../../product/lazarillo.py) exige `imu_enabled=false`. Los 100 Hz del contrato
son un ejemplo de agregación (una ventana por segundo), no una capacidad
probada. Esta prueba solo simula un futuro coste de CPU.

- `TDMA_SLOT_DURATION_MS=33`, `TDMA_NUM_TAGS=2`: como máximo un barrido
  por ciclo de 66 ms, **15,15 barridos/s por tag**. Apagar el segundo tag
  no elimina su turno. Con un turno serían **30,30/s**; el control de un
  turno no cambia la configuración ni transmite nada.
- El tag consulta **seis anclas en serie**, no seis radios en paralelo.
  Seis respuestas en cada ciclo equivalen a 90,91 o 181,82 distancias/s
  por tag, respectivamente. Ni una distancia ni un mensaje garantizan un
  nuevo fix 3D. Si falta tiempo, el orden rota y el barrido se puede cortar.
- En la cola de longitud uno, `xQueueOverwrite` sustituye al paquete en
  espera, no al que Comms ya está procesando. MQTT publica si hay conexión;
  WebSocket filtra por secuencia y por tiempo. El navegador no es un contador
  de adquisición.

### Ejecución sin red

Desde `Indoor-UWB/`, con Python 3 y sin dependencias externas:

```bash
python3 tests/imu/test_uwb_imu_load.py
for slots in 1 2; do
  python3 tests/imu/bench_uwb_imu_load.py --ideal-slots "$slots"
done
```

El control ideal genera seis respuestas y una posición válida por ciclo.
Para sustituirlo por una traza **del productor** en el emulador, pasa
`--csv paquetes.csv --start-us 6600000 --seconds 66` en lugar de
`--ideal-slots`. Columnas: `t_us,seq,fix_valid,z_clamped,fix_age_ms,n_resp,x,y,z,resp_mask`
y `tag_id` si hay varias etiquetas. Las columnas adicionales se ignoran.
Marcas crecientes en µs por tag; una fila por
barrido antes de Comms, secuencia u32 continua, flags 0/1 y máscara de
respuestas con el bit 0 para A1. No usar CSV de posiciones recibidas
para simular la cola una segunda vez.

Cada línea JSON es un perfil por tag: OFF → barrido de frecuencias → OFF.
Cada etiqueta tiene su propia cola y reserva. `tags_observed` cuenta solo
etiquetas con paquetes en la ventana, no las que no llegaron a emitir.
`--sample-us 500` reserva hipotéticamente 0,5 ms por muestra al principio
de cada periodo en el núcleo de comunicaciones, interrumpiendo su trabajo.
`--hz 50 100 200 400 800` y `--service-us 1000 25000 32000 50000 65000`
permiten sustituir los supuestos. Solo frecuencias con periodo entero en
µs y coste menor que el periodo. El servicio es *trabajo de CPU* por
status, no latencia de red ni duración de un bloqueo que cede la CPU.
La traza de radio queda fija. El banco alimenta la fusión Python con
ventanas sintéticas independientes de un segundo, sin cobrar red por
ellas, y comprueba su baseline frente al mismo tráfico sin IMU.
No simula I²C/SPI, FIFO, prioridades o interferencias reales.

`source = delivered + overwritten + pending`: al cierre de la ventana puede
haber un paquete en servicio y otro esperando. `fresh` exige fix válido,
z no retenida y edad más el retardo modelado ≤500 ms (umbral de
[config.sim.json](../../product/config.sim.json), no objetivo de latencia).
`six_fresh` exige además seis respuestas.
`p95_gap_ms` y `p99_gap_ms` miden huecos entre fixes frescos y
`max_silence_ms` incluye también los bordes. `p95_delivery_ms` y
`p99_delivery_ms` miden la demora modelada de todos los status entregados.
`modeled_samples_at_last_status` suma las muestras
**declaradas** en ventanas completas hasta el último status, no lecturas.

Ejemplo de límite **del modelo**: 100 Hz × 500 µs = 5 % de CPU.
Con un turno queda de media 31,35 ms/status y con dos, 62,7 ms/status
antes de saturar; hace falta margen para el jitter. Con 32 ms/status el
control ideal en 66 s sobrescribe 40 de 2.000 paquetes con un turno y
0 de 1.000 con dos. No demuestra el máximo físico ni certifica una alarma.

### Matriz reproducible con trazas de TaskUWB

Si se dispone también del emulador `tests/host/emu/capacity_task.py`, se
puede comparar un tag con uno o dos turnos y dos tags con dos turnos
ocupados. Desde `Indoor-UWB/`, en Bash:

```bash
set -e
out=$(mktemp -d)
for pair in 1:1 1:2 2:2 4:4 6:6 8:8 12:12 16:16; do
  tags=${pair%:*}; slots=${pair#*:}
  path="$out/33-$tags-$slots"
  (cd tests/host/emu && python3 capacity_task.py --trace --slot-ms 33 \
    --tags "$tags" --slots "$slots") > "$path.csv"
  python3 tests/imu/bench_uwb_imu_load.py --csv "$path.csv" > "$path.jsonl"
done
for n in 1 2; do
  path="$out/10-$n-$n"
  (cd tests/host/emu && python3 capacity_task.py --trace --slot-ms 10 \
    --tags "$n" --slots "$n") > "$path.csv"
  python3 tests/imu/bench_uwb_imu_load.py --csv "$path.csv" \
    --service-us 1000 5000 9500 10000 19000 20000 25000 > "$path.jsonl"
done
echo "$out"
```

El segundo bloque fuerza una frontera **optimista**. En 66 s, con seis
anclas emuladas, relojes alineados, sin pérdidas impuestas y 100 Hz ×
500 µs de reserva hipotética, la traza de un turno de 10 ms y 10 ms de
servicio da 6.600 entradas, 6.269 entregas, 329 sobrescrituras y 2 pendientes.
Con dos turnos ocupados hay 3.300 entradas por tag y cero sobrescrituras.
El coste extra de radio o la desalineación de relojes pueden invalidar la
propia traza de partida. No usar estos turnos en placas por este resultado.

### Cómo determinar el máximo en placas

1. Confirmar modelo de IMU, conexión, frecuencia real y FIFO. Antes de
   ejecutar el perfil ON hace falta integrar la adquisición en el firmware.
   Fijar versión, geometría, seis anclas, alimentación y condiciones de red.
2. Comparar un tag con un turno, uno con dos turnos y dos tags con dos
   turnos realmente ocupados. Medir por tag; no sumar como si fueran
   posiciones de una persona. Usar al menos tres repeticiones OFF → ON →
   OFF por frecuencia soportada, con igual recorrido y ventanas completas.
3. Contar muestras IMU adquiridas, descartes de FIFO, ventanas y huecos;
   barridos, intentos, respuestas por ancla, fixes 3D frescos, reinicios,
   ocupación y paquetes sobrescritos. Registrar también la recepción por
   secuencia y boot, no solo el Hz solicitado al sensor.
4. Informar p95, p99 y peor intervalo entre posiciones válidas, demora
   de publicación, proporción de barridos completos, consumo y error ante
   una referencia independiente. Elegir la mayor frecuencia que sostenga
   los requisitos definidos antes de la prueba sin deteriorar el perfil
   OFF. El [protocolo HIL](../../../docs/HIL-UWB.md) cubre el tramo UWB;
   los contadores de IMU requieren instrumentación adicional.
