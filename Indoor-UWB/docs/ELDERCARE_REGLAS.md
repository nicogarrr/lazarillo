# Reglas de aviso para el escenario "ancianos" (estancia / inmovilidad)

Estado: diseño + simulación (2026-10-31, carril eldercare). Sin hardware y
sin validación clínica. No es detección de caídas ni monitorización
médica. Módulo: `Indoor-UWB/eldercare/rules.py`, tests:
`Indoor-UWB/tests/host/eldercare/test_eldercare_rules.py`.

## Qué es y qué no es

La capa rápida (IMU impacto ~0,5 s [sim lote 32], candidato-z UWB 0,71 s
[medido emu lote 36]) cubre la caída brusca. Esta capa cubre lo que aquella
no ve: la persona que **no se mueve durante demasiado tiempo en un sitio
donde no toca** (aseo 40 min, pasillo 20 min, fuera de cama de noche), y la
rutina por estancias (dónde está y cuánto lleva). No infiere caídas:
`fall: NOT_INFERRED` en cada salida.

## Decisiones de diseño y su motivo (anti falsos positivos)

1. **Dos niveles por estancia y franja.** VIGILANCIA (suave) y AVISO
   (alto); la ventana entre ambos actúa de confirmación. Umbrales por
   defecto [supuesto, sin validación]: aseo 15/25 min, pasillo 10/15 min,
   dormitorio 2 h/3 h de día y sin aviso por inmovilidad de noche
   (22:00-08:00, dormir es lo esperado), salón 90 min/3 h, cocina 1 h/2 h,
   `_unknown` 20/45 min. Se calibran por vivienda y persona; son
   constructor de `ElderMonitor`, no constantes del firmware.
2. **Quietud = tiempo con evidencia.** Solo suman los fixes válidos
   (`fix_valid`, `age_ms <= max_age_ms`, x/y finitos). El default es 500 ms
   (mismo criterio legacy que `tools/scan-room/zones.py`); Product pasa el
   `max_age_ms` validado del config para que Consumer y ElderMonitor acepten
   exactamente la misma frescura. Sin desplazamiento > 0,25 m. Un hueco de
   datos **pausa** la quietud (no la reinicia): una caída de MQTT de 5 min
   no borra 20 min de inmovilidad en el aseo. Decisión tomada y su coste:
   si la persona se cae DURANTE el hueco, el aviso tarda el hueco de más;
   la alternativa (sumar el hueco) convertiría cada corte de datos en un
   falso aviso de persona.
3. **NO_DATOS es aviso de dispositivo, no de persona.** Hueco >
   `no_data_s` (15 min por defecto) → evento `no_datos` y `datos_ok` al
   recuperar. Salir de casa con el tag puesto (fuera de cobertura UWB)
   produce esto, no un "persona inmóvil".
4. **UNKNOWN con fix válido no se ignora.** En el plano v1 un borde entre
   estancias es UNKNOWN a propósito; una persona inmóvil en un marco de
   puerta es exactamente un caso que interesa. La quietud sigue sumando y
   se evalúa con el perfil `_unknown`. El coste aceptado: umbrales más
   largos en `_unknown` para no avisar por alguien de pie en un pasillo no
   cubierto por el plano.
5. **Histeresis de zona** (`zone_confirm_s`, 10 s): una muestra aislada en
   otra estancia (salto del filtro) no cambia la zona confirmada ni su
   `dwell_s`. La primera adquisición confirma en el acto (no hay
   transición que filtrar).
6. **El hint CSI prioriza, nunca suprime** [medido real lote 43: ~78 %
   vacía / ~70 % persona]. `csi_room_empty=True` marca el aviso
   `POR_VERIFICAR`; `False`, `CONFIRMADA_PRESENCIA`. El AVISO sale igual.
7. **`tag_worn` (contrato IMU) es experimento separado, desactivado por
   defecto y NO ruta de alarmas** (decisión del piloto, 2026-10-31): con
   `tag_worn_suppresses=False` (defecto) un `tag_worn=False` jamás suprime
   el baseline UWB — los avisos salen igual y solo se anota
   `TAG_NO_PUESTO_SOSPECHA` (un tag olvidado en el cargador sigue siendo
   información para el cuidador, no una persona inmóvil, pero mientras el
   IMU no esté auditado no puede callar al UWB). La supresión
   (`TAG_NO_PUESTO`, resuelve avisos de persona) es opt-in experimental
   hasta que el IMU tenga evidencia propia.
8. **Cooldown solo de VIGILANCIA** (`cooldown_watch_s`, 0 = desactivado
   por defecto): evita tormentas de VIGILANCIA en casos frontera tras
   resolverse una. El AVISO nunca se enfría: si la quietud alcanza el
   umbral alto, sale aunque haya cooldown.
9. **Reloj**: muestras no crecientes o no finitas se rechazan y cuentan
   (`rejected`), sin romper el flujo. NaN = muestra inválida.

## Casos límite cubiertos por los tests (23 + día tipo)

Rutina de 24 h sin avisos; sueño nocturno; siesta de 100 min (VIGILANCIA
que se resuelve); inmovilidad en aseo/pasillo/dormitorio-de-día;
inmovilidad en marco de puerta; flapping de puertas; tag no puesto en
ambos modos (anota sin suprimir por defecto / suprime solo opt-in);
huecos (pausan, no reinician; `no_datos`); hint CSI en ambos sentidos;
reloj no creciente; NaN; histeresis; cooldown con AVISO no enfriado.
Escenario "día tipo" 48 h determinista en
`tests/results/eldercare_dia_tipo.txt`: día normal = 0 avisos, día con
40 min en el aseo = 1 VIGILANCIA + 1 AVISO + resolución. [Todo SIMULADO]

## Modo noche del Kit Casa (`night.py`)

`Indoor-UWB/eldercare/night.py` es una capa aparte para el **descanso
nocturno**, no una segunda copia de estas reglas. No calcula inmovilidad ni
caídas: reutiliza los eventos `vigilancia`/`aviso` de `ElderMonitor` y los
clasifica por zona. Añade lo que esta capa no puede ver sin sensores de cama y
puertas:

- `cama_sin_retorno` a los 20 min fuera de la cama (VIGILANCIA).
- `no_vuelve_cama` a los 45 min o al amanecer sin volver (AVISO).
- `bano_prolongado` a los 20 min de visita con reed/presencia de baño.
- `caida_candidata` solo si una fuente externa la declara; `fall:
  NOT_INFERRED` en el resto.

Anti falsos positivos: gracia de 60 min al amanecer, el baño prolongado no se
duplica como aviso de cama, los huecos pausan acumulados y la confianza del
resumen es de datos, no clínica. Tests:
`tests/host/eldercare/test_eldercare_night.py`. Documento de producto:
[`docs/KIT-CASA.md`](../../docs/KIT-CASA.md).

## Límites conocidos

- **Un tag = una persona.** Con 2+ personas y un tag no se distingue quién
  es quién; con visitas, la rutina medida es la del portador. El escenario
  de partida de Nico es "persona mayor que vive sola".
- Solo posición 2D: la z del UWB no es fiable hoy (objetivo central del
  TFM), así que "tumbado vs de pie" NO entra en estas reglas.
- Sin verdad-terreno: los umbrales son hipótesis; falsos positivos/negativos
  reales solo se medirán con capturas en la vivienda (protocolo pendiente,
  `docs/PROTOCOLO_CAPTURAS.md`).
- Noche = ventana horaria fija con `utc_offset_min` constante (sin DST ni
  horario propio de la persona). Simplificación deliberada [supuesto].
- No publica MQTT ni llama a nadie: `ha_mqtt_preview` es solo vista
  previa del topic. La entrega real encaja con el blueprint HA
  `modules/csi/examples/ha-blueprints/04-alert-elderly-inactivity-anomaly.yaml`
  (binary_sensor + notificación y escalado); cablearlo es otro carril.
