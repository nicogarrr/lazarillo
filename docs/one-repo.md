# Un repo Lazarillo, límites explícitos de componentes

Estado a `main` `22852e00` (2026-12-09). Los dos proyectos de origen ya están
importados en este repositorio; este documento fija la entrada única de
pruebas y el manifiesto, no una segunda copia de los productos.

- UWB activo: `Indoor-UWB/`.
- Selección CSI y fusión por restricción de rango: `Indoor-UWB/modules/csi`
  (origen MIT; `LICENSE` y `NOTICE` conservados).
- Laboratorio de escaneo/terreno/registro: `Indoor-UWB/tools/scan-room`.
- `RuView/` (árbol paralelo completo) se retiró tras probar la selección. El
  inventario, la licencia y los 10 gitlinks opcionales quedan registrados en
  `Indoor-UWB/modules/csi/provenance`; no hay `.gitmodules` ni submódulos.
  La historia original sigue en git y no se borraron repos remotos.

Ningún repositorio remoto se elimina ni se archiva; los historiales y
licencias originales permanecen. Tampoco se copia un workflow ajeno de
RuView para simular completitud de release. El origen de Indoor-UWB puede
seguir existiendo en remoto; archivarlo es una decisión separada del
propietario, no un requisito para construir Lazarillo.

## Entrada de pruebas y CI

`bash scripts/test_lazarillo.sh quick` ejecuta alertas, seguridad, captura,
contrato/fusión IMU, cir-quality, anchor-matrix, Kalman, vitals Rust,
scan-room, MQTT simulado, crate de fusión, build de `lazarillo_refine`,
servicio, tuning, product-ui, product, installer y consumidor de fusión.
`full` añade contratos, banco UWB host, `run_all.sh`, webui, navegador Chrome,
replay completo y núcleo CSI con `CJSON_DIR` fijado a 1.7.19. `esp32` solo
compila/enlaza tag y anchor. El contrato de entrega CSI sigue siendo un check
incompleto conocido, no un pase escondido. Compilar ESP32 no es prueba de
placa ni de integración viva [leído: `scripts/test_lazarillo.sh`].

Existen 4 workflows: `ci.yml`, `android-tests.yml`, `ios-build.yml` y
`supabase-tests.yml`. GitHub Actions está en `startup_failure` desde el
8-dic-2026, con 0 jobs y 0 check-runs en `22852e00`; el último run con éxito
es del 31-oct-2026. No existe `host-tests.yml` [medido: `gh run list` y
check-runs]. Por tanto, no hay "CI en cada PR" a esta fecha y ninguna
afirmación de CI remota verde es válida.

## Fronteras de sensores (diseño, no fusión viva)

Marco compartido: metros, planta x/y y altura z relativa al suelo declarado;
la fuente y la transformación deben viajar con las observaciones. El escaneo
es geometría estática. El registro manual de anclas no está verificado hasta
que se compruebe de forma independiente. UWB aporta posición/rangos con
timestamp, boot ID, tag ID, edad y calidad. CSI aporta evidencia de
actividad de habitación/nodo, no la posición de una persona con nombre ni un
motivo para suprimir una alarma. La asociación persona/nodo desconocida
sigue siendo desconocida.

Contrato actual, con sus límites:

| Sensor | Qué entrega hoy | Límite que no se debe ocultar |
|---|---|---|
| UWB | JSON `uwb/tag/<id>/status` con `position`, `sigma_m`, `fix_valid`, `fix_age_ms`, `z_clamped`, `seq` y `boot_id`; `timestamp_ms` es uptime y `utc_s`/`utc_ms` solo existen si el reloj está sincronizado [leído: `uwb_tag.ino`] | No hay edad/sigma por rango ni `frame_id` medido en el estado vivo; el epoch de captura no está verificado en el dispositivo |
| CSI | Paquete UDP edge-vitals de 32 bytes (magic `0xC5110002`) que consume `Product.ingest_udp`; el topic `lazarillo/csi/+/activity` es LEGACY/TEST-ONLY sin productor de firmware [leído: `modules/fusion/README.md`] | Sin boot ID en el cable, sin epoch de captura, sin autenticación; es advisory y nunca identifica ni suprime |
| Fusión Rust | `refine_associated` acepta observaciones UWB tipadas y un prior CSI explícitamente asociado, valida identidad/boot/marco/edad/valores y llama al solver extraído; si falla o todas las ramas se filtran, cae a multilateración UWB-only [leído: `src/lazarillo.rs`] | Pruebas sintéticas; sin transporte en vivo hacia el crate, sin asociación persona-CSI ni driver |
| Cross-tag | El firmware exige que el report del stage 3 venga del ancla medida (`getSenderID()`); hay regresión host/emu E7 [leído: `tests/README.md`] | No probado con RF real ni con anclas físicas |
| z | Emulador, CSV históricos y herramientas `z_bias_analysis.py`/`battery_z.py`; sin `z_true` en placa [leído: `tests/sim/`] | La altura sigue siendo el eje débil; no hay validación en hardware |
| Alertas | Motor Python y motor Java con la misma semántica; cola/etiquetas simuladas; el servicio tickea y persiste sesión/JSONL, y el móvil sube el log a `elder_alert_messages` (006) | No hay canal real, push, ack remoto ni resolución en la nube; teleasistencia y 112 son simbólicos |

IMU es OPTIONAL DESIGN ONLY: no se asume ni se compra un sensor nuevo. Una
muestra futura necesitaría `tag_id`, `boot_id`, timestamp monótono,
marco/orientación, unidades de aceleración y calibración. Ninguna muestra IMU
se sintetiza como evidencia física y ninguna integración por aceleración se
presenta como posición exacta. Un IMU ausente o viejo no puede convertirse en
evidencia de movimiento cero; gravedad, bias y deriva exigen comprobaciones.

Un futuro experimento de fusión explícita debería rechazar marco/identidad
incorrectos, entradas viejas o fuera de orden, preservar la ausencia de dato
y comparar UWB-only contra una línea base fusionada en datasets etiquetados.
Los usos de deporte indoor, zonas HA y cuidado de mayores comparten geometría
pero NO validez clínica. No se infieren caídas desde el escaneo o la
inmovilidad. Este prototipo no cambia valores por defecto ni integra
broker/cuentas reales.

## Integración actual

El módulo Rust `lazarillo` acepta observaciones UWB tipadas y un prior CSI
asociado explícitamente, valida identidad/boot/marco/edad/valores numéricos y
llama al solver extraído. Las pruebas cubren esa llamada y el fallback
UWB-only. No se reclama transporte en vivo, asociación persona-CSI,
certificación de geometría de anclas ni driver IMU. El servicio local existe,
pero solo en loopback/broker simulado, QoS0 y sin auth/TLS; el MQTT del tag es
anónimo. El producto offline y el panel loopback comparten la misma tubería y
mantienen los avisos en una cola simulada.
