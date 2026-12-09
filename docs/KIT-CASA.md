# Kit Casa y modo noche: bienestar, no medicina

Estado: 2026-12-09, **DISEÑO + SIMULACIÓN**. No hay kit construido, no hay
vivienda instrumentada y no hay validación clínica. Este documento describe
qué se quiere medir, con qué sensores, qué se muestra a la familia y qué no se
puede prometer. El kit no es un producto sanitario y no sustituye al 112 ni a
la teleasistencia.

Etiquetas: **MEDIDO** (ejecutado con un alcance declarado), **SIMULADO**
(datos o sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente).

Documentos hermanos: [hardware/](../hardware/) (CAD y BOM),
[hardware/docs/GUIDE.md](../hardware/docs/GUIDE.md) (montaje),
[Indoor-UWB/docs/ELDERCARE_REGLAS.md](../Indoor-UWB/docs/ELDERCARE_REGLAS.md)
(estancia e inmovilidad), [SALUD.md](SALUD.md) (frontera bienestar/MDR),
[SEGURIDAD.md](SEGURIDAD.md) (datos y secretos) y
[ARQUITECTURA-LAZARILLOOS.md](ARQUITECTURA-LAZARILLOOS.md) (piezas del
producto).

## 1. Qué incluye el kit

| Bloque | Contenido | Para qué | Límite |
|---|---|---|---|
| Posición | 3-5 anclas UWB DW3000 | Estancia y transiciones con un tag UWB | Sin tag no hay posición; la z no es fiable sin geometría y calibración |
| Puertas | 2 reed switches | Dormitorio y baño abiertos/cerrados | Solo contacto; no identifica a la persona |
| Cama | Sensor de presión/FSR (piezo opcional) | Ocupación de la cama y salidas nocturnas | No mide respiración, pulso, SpO2 ni fases de sueño |
| Ambiente | BME280 + SCD40 + BH1750 | Temperatura/humedad, CO2 y luz de contexto | Contexto, no diagnóstico ni signo vital |
| Hub | ESP32-S3 o mini PC local | Fusión local y resumen | Sin nube obligatoria; sin push real en este HEAD |
| Radar 60 GHz | **OPCIONAL, no incluido por defecto** | Fallback de presencia/movimiento si UWB/CSI no cubren baño o dormitorio | No es cámara, pero tampoco es un sensor médico; no mide apnea, sueño ni pulso |

BOM orientativo: [hardware/bom/kit_casa_bom.csv](../hardware/bom/kit_casa_bom.csv).
Coste de materiales **estimado** de 229,50 € sin radar y 249,50 € con radar,
sin IVA, instalación ni certificación. No es una cotización.

## 2. Colocación

- **Anclas UWB**: esquinas de techo o pared con línea de vista a las zonas que
  importan. Tres anclas como mínimo para un piso pequeño; cinco recomendadas
  para 70-90 m². Si se quiere altura (z), dos alturas y geometría no coplanar,
  además de calibración. Evitar metal, espejos, agua y electrodomésticos
  grandes entre ancla y tag.
- **Baño y dormitorio**: el objetivo es cubrir la puerta y el interior con
  UWB/CSI. Si no se puede, se puede añadir un ancla dedicada; el radar solo es
  el último recurso y va **apagado por defecto**.
- **Reed switches**: uno en la puerta del dormitorio y otro en la del baño.
  Contacto seco, pila o cableado, sin cámara ni micrófono. La puerta cerrada
  del baño se usa como señal de visita; no prueba quién está dentro.
- **Sensor de cama**: tira de presión/FSR bajo el colchón o sobre el somier,
  nunca como sensor de signos vitales. El piezo es opcional para
  micro-movimiento; no cuenta como respiración.
- **Ambiente**: BME280, SCD40 y BH1750 a 1,2-1,5 m, lejos de ventanas,
  radiadores y cocina. CO2 y luz son contexto de ventilación y día/noche; no
  son diagnóstico.
- **Hub**: punto central de la casa, alimentación estable y, si se puede,
  Ethernet. Procesa en local y publica un resumen; no sube trazas UWB crudas.
- **Radar 60 GHz (opcional)**: solo si UWB/CSI no cubren baño o dormitorio.
  Se monta de forma que no invada la intimidad y se documenta en el
  consentimiento. Por defecto **no va**.

## 3. Privacidad: sin cámara ni micrófono en baño y dormitorio

- **No hay cámara ni micrófono** en el baño ni en el dormitorio. Tampoco hay
  audio ambiente ni grabación de voz. El radar, si se instala, es presencia y
  movimiento, no imagen.
- **Local-first**: la posición, la cama, las puertas y el ambiente se procesan
  en la casa. La nube, si existe, recibe un resumen (por ejemplo, "anoche se
  levantó 3 veces"), no trazas UWB crudas ni vídeo.
- **Minimización**: se guarda lo necesario para el resumen y los avisos; no se
  guarda audio, imagen ni identificadores innecesarios.
- **Consentimiento y base legal**: la rutina nocturna y la ubicación son datos
  personales y pueden ser de salud. Antes de un piloto real hacen falta
  consentimiento informado, base jurídica, retención, acceso y, si procede,
  evaluación de impacto (DPIA). Ver [SALUD.md](SALUD.md) §5 y
  [SEGURIDAD.md](SEGURIDAD.md).
- **Baño y dormitorio son íntimos**: el sistema mide presencia, no contenido.
  La familia ve avisos y resúmenes, no una vigilancia continua.

## 4. Modo noche

Ventana por defecto: **22:00-08:00**, configurable por vivienda y persona
(`night_windows`, `utc_offset_min`; sin DST en esta versión). Las reglas puras
están en [Indoor-UWB/eldercare/night.py](../Indoor-UWB/eldercare/night.py) y
sus tests en
[test_eldercare_night.py](../Indoor-UWB/tests/host/eldercare/test_eldercare_night.py).
Todo es **SIMULADO**: los umbrales son hipótesis de partida.

| Regla | Señal | Umbral por defecto | Mensaje de familia |
|---|---|---|---|
| `salida_cama` | Sensor de cama | Cualquier salida nocturna | Informativo (no alarma) |
| `cama_sin_retorno` | Cama + tiempo | 20 min fuera sin volver | "No volvió a la cama en 20 min" |
| `no_vuelve_cama` | Cama + tiempo/amanecer | 45 min fuera o amanecer sin volver | "Sigue fuera de la cama" |
| `bano_prolongado` | Reed/presencia de baño | 20 min de visita | "Baño prolongado; conviene verificar" |
| `inmovilidad` | Evento de `eldercare/rules.py` | El de la estancia (baño 15/25 min) | "Posible inmovilidad en el baño" |
| `caida_candidata` | Evento externo (IMU, botón) | El de la fuente | "Posible caída (candidato, sin confirmar)" |

Decisiones anti falsos positivos:

- **No se duplican las reglas existentes**: `night.py` no calcula inmovilidad
  ni caídas. Reutiliza los eventos de estancia/inmovilidad de
  `eldercare/rules.py` y los clasifica por zona (dormitorio/baño). Una caída
  solo se reenvía si una fuente externa la declara candidata; este módulo
  mantiene `fall: NOT_INFERRED`.
- **Amanecer con gracia**: una salida en los últimos 60 min de la ventana
  nocturna no dispara "no vuelve a la cama"; levantarse por la mañana es
  normal.
- **Baño prolongado manda**: si ya se avisó de una visita larga al baño, no se
  duplica el mismo episodio con la regla de cama.
- **Huecos de datos**: un hueco mayor que `max_gap_s` (180 s) pausa los
  acumulados y baja la confianza; no se convierte en un aviso de persona.
- **Una persona y una cama**: no distingue visitas, mascotas ni multi-persona.
- **Confianza de datos**: el resumen incluye `confidence` (calidad de la
  señal simulada), no una probabilidad clínica.

`night_summary()` devuelve:

```text
bed_down / bed_up   acostarse / levantarse (epoch o reloj de test)
exits               salidas de cama
bathroom_visits     visitas al baño
minutes_out         minutos fuera de la cama con evidencia
events              salidas, retornos, avisos y eventos reutilizados
simulated           siempre True en este HEAD
confidence          calidad de datos, no clínica
fall                NOT_INFERRED (este módulo no infiere caídas)
```

## 5. Fusión y avisos

La fusión es deliberadamente sencilla y local:

1. **UWB** aporta posición/estancia y transiciones.
2. **Cama** aporta ocupación (presión/FSR; piezo opcional).
3. **Reed** aporta apertura/cierre de dormitorio y baño.
4. **Ambiente** aporta contexto (temperatura, humedad, CO2, luz), no salud.
5. **Eventos** de `ElderMonitor` aportan inmovilidad por estancia; `night.py`
   los reenvía clasificados y añade las reglas de cama/baño.

El radar 60 GHz solo entra como **fallback de presencia/movimiento** si UWB y
CSI no cubren baño o dormitorio. No se usa para apnea, fases de sueño, SpO2,
pulso fiable ni diagnóstico. Si se instala, se documenta y se apaga cuando la
cobertura UWB/CSI sea suficiente.

Ejemplos de mensajes para la app Familia (siempre como **descanso nocturno y
bienestar**, nunca como diagnóstico):

- "Anoche se levantó 3 veces." (resumen)
- "Baño a las 22:40." (informativo)
- "No volvió a la cama en 20 min." (VIGILANCIA)
- "Sigue fuera de la cama; han pasado 45 min." (AVISO)
- "Posible inmovilidad en el baño; conviene verificar." (AVISO reutilizado)
- "Posible caída en el dormitorio (candidato; sin confirmar)." (solo si una
  fuente externa lo declara)

No se envía "se ha caído", "tiene apnea", "duerme mal" ni "SpO2 bajo". El
sistema no lo sabe y no debe insinuarlo.

## 6. Perfiles Esencial, Medio y Avanzado

Los perfiles **solo cambian la UI y las apps** (simplificación, accesos,
textos y flujo de familia). El kit físico, los sensores y el modo noche son
**idénticos** en los tres perfiles: mismos umbrales, mismas reglas y mismos
límites. Ningún perfil desbloquea claims médicos ni hardware distinto.

## 7. Límites MDR, GDPR y validación

- **MDR**: si el producto se presenta como bienestar (presencia, rutina,
  descanso), el riesgo baja mientras no haya finalidad médica. Si se afirma
  diagnóstico, prevención o monitorización de una enfermedad, entra el MDR
  (evaluación clínica, sistema de calidad, marcado). Este kit **no** mide
  apnea, fases de sueño, SpO2 ni pulso fiable. Un PPG sería **opcional** y
  seguiría sin validación clínica; no forma parte de este kit.
- **GDPR**: ubicación, rutina y descanso son datos sensibles. Hacen falta base
  legal, consentimiento, minimización, retención, derechos y seguridad. La
  nube actual no tiene borrado/exportación completos; no se debe pilotar con
  personas reales sin cerrar eso.
- **Validación**: los tests actuales son sintéticos. Antes de afirmar nada
  hacen falta capturas en vivienda con consentimiento, verdad-terreno
  (cama/puertas/estancia), tasa de falsos positivos por noche, latencia,
  usabilidad y revisión de privacidad. No hay CE/RED, IP67 ni validación
  clínica. Ver [SALUD.md](SALUD.md) §7 y
  [Indoor-UWB/docs/ELDERCARE_REGLAS.md](../Indoor-UWB/docs/ELDERCARE_REGLAS.md).

## 8. Cómo probarlo hoy

```bash
python3 Indoor-UWB/tests/host/eldercare/test_eldercare_night.py
python3 Indoor-UWB/tests/host/eldercare/test_eldercare_rules.py
```

Los tests cubren noche normal, salida sin retorno, baño prolongado, no volver
al amanecer, gracia de mañana, eventos reutilizados de inmovilidad/caída
candidata, puerta reed, huecos y confianza. Todo es **SIMULADO**; que pasen no
es evidencia de funcionamiento en una casa ni de validez clínica.
