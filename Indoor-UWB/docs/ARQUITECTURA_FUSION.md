# Arquitectura de fusion UWB + CSI + sensores (lote 32)

Respuesta a: "como conectamos realmente UWB con CSI/WiFi y mas sensores si
aportan mucho valor". Sin cambios de hardware ni compras: **esto es diseno +
simulacion calibrada o datos reales ya descargados, no un despliegue fisico**.
Ninguna cifra de este documento se midio con el tag o las anclas montadas en
una vivienda; las etiquetas [sim]/[emu]/[leido]/[no probado] indican el origen.

## Estado 2026-12: qué se ha ejecutado de verdad

La **fusión real UWB+CSI no se ha ejecutado**. Este documento describe una
arquitectura propuesta y resultados de emulador/simulador, no un sistema
desplegado.

| Pieza | Estado | Detalle |
|---|---|---|
| Fusión Rust `range-constraint` | SIMULADO | El consumidor solo la invoca si el mensaje trae `experiment_ranges` y `evidence=SIMULATED`; el firmware actual no emite ninguno de los dos |
| Consumidor en vivo | SIMULADO / NO PROBADO | Sin esos campos el modo queda en `UWB_ONLY_CSI_ADVISORY`; el fix UWB no se refina |
| Fallback UWB-only del solver | Existe y tiene tests, no se ejercita en vivo | `multilaterate`/`refine_weak_prior` y la etiqueta `UWB_ONLY_CSI_ADVISORY_SOLVER_FAILED` cubren el caso, pero el solver no se llama en vivo |
| CSI | Advisory | Aporta presencia/actividad por nodo y habitación; no asocia persona-CSI, no identifica a la persona y no suprime alarmas |
| Asociación persona-CSI | NO EXISTE | No hay asociación entre la identidad del tag UWB y la observación CSI |
| Hardware, casa real, `z_true`, CSI real en la misma sala | NO PROBADO | No hay captura con verdad de altura ni despliegue físico |

En otras palabras: los resultados `[medido emu]` y `[sim]` de las secciones
siguientes son ensayos de la cadena y de la lógica, no una ejecución de la
fusión con rangos reales. El fallback UWB-only está implementado en el solver,
pero al no invocarse el solver en vivo tampoco se ejercita ese camino.

## Arquitectura propuesta (3 capas)

```
CAPA TAG (en la persona)
  DW3000 UWB  -> posicion 3D ~15 Hz de diseno/emulador, TDMA (primario, sin entrenar)
  IMU 100 Hz  -> impacto local: alarma candidata en ~0.5 s
  BMP390 baro -> altura relativa: prior de z en el Kalman (-35% RMSE z)
        |
        v
CAPA HABITACION (infraestructura)
  anclas UWB  -> z-fall candidato 0.71 s [medido emu lote 36], asigna persona -> habitacion
  CSI ESP32   -> presencia/respiracion en ESA habitacion:
                 FP "tag soltado": 6/6->0/6 en SIM [lote 25]; en real la confirmacion CSI es priorizadora (~78% vacia correcta [lote 43]); heuristico rapido UWB z_post<0.10 m: 6/6 sin esperar al CSI [emu, lote 37b]
  PIR / radar 60 GHz (opc.) -> gate habitacion vacia/ocupada (redundante si hay CSI;
                               radar solo fallback, NO por defecto, NO signos vitales)
        |
        v
CAPA CONFIRMACION LENTA (~200 paquetes; <= 30 s cota conservadora [medido real lote 37])
  CSI respiracion -> confirmacion lenta (priorizadora; NO definitiva en real)
```

Regla de decision:
1. Alarma candidata = IMU impacto (~0.5 s [sim lote 32]) OR candidato-z UWB
   (0.71 s [medido emu lote 36]).
2. Ni IMU ni UWB distinguen "tag soltado" de "persona caida" -> la
   confirmacion de respiracion CSI en la habitacion asignada elimina ese FP
   en SIM [lote 25], pero NO es filtro definitivo en real [medido real
   lote 43]: detecta vacia 78% / persona 70% -> usarla como PRIORIZADOR
   (confirmada / por verificar), nunca para suprimir alarmas.
3. Caida LENTA (arrastre/desmayo): regla z sostenida (8.2 s [medido emu
   lote 36b]). FP conocido: dormir en suelo/colchon bajo (6/6 [lote 36c])
   -> zonas inhibidas o alarma suave con escalado obligatorios.
4. Veredicto posterior CSI-ML de caida: necesita el evento casi completo
   (~400 paquetes; LOSO 55-85% segun submuestra/split [medido real lotes 39/46]); NO es alarma rapida.
5. Barometro NUNCA como detector independiente (FP 10/12 en agacharse y
   sofa [sim]); solo como prior de altura en el Kalman.

Linea temporal de DISENO (no medida en una caida real; cada hito es
simulacion/emulador y se etiqueta abajo):
  t=0       inicio de la caida
  t~0.5 s   IMU: alarma candidata [sim lote 32]
  t~0.7 s   UWB vz<-0.65: candidato + habitacion asignada [medido emu lote 36]
  t~0.7 s   heuristico z_post: si <0.10 m -> "probable tag suelto", baja prioridad
  t~2-20 s  CSI respiracion (~200 paquetes): PRIORIZA (confirmada/por
            verificar); no suprime [medido real lotes 37/43]
  t~evento  CSI-ML caida (~400 paquetes): veredicto posterior, LOSO 55-85%
  t~8.2 s   (si fue caida lenta) regla z sostenida: candidato

## Tabla de valor por sensor

| Sensor | Que aporta | Medida clave | Coste/consumo | Valor marginal | Evidencia |
|---|---|---|---|---|---|
| UWB DW3000 (tag+anclas) | posicion 3D, z, asigna persona->habitacion | en EMULADOR: caida TP 6/6 lat 0.71 s, 0 FP humanos | caida lenta 6/6 lat 8.2 s PERO FP dormir-en-suelo 6/6: requiere zonas inhibidas o alarma suave | codigo en repo; validado solo en emulador/banco host, **no desplegado ni medido en hardware**; autonomia calculada sobre datasheets (~46 h-4.8 dias), no medida | BASE: unico sin entrenar que funciona cross-usuario en emu | [medido emu firmware real lote 25; calibracion real CSV] |
| CSI ESP32 | presencia + respiracion, ML caidas | FP tag-soltado 6/6->0/6 (SIM); RF caídas LOSO 75.5% (WiFall) y 55-85% (CSI-Bench, segun usuarios/submuestra) | hardware ESP32 de banco/datasets; **no instalado en una vivienda** | ELIMINA el unico punto ciego de UWB en SIM; ML necesita entrenar in-situ (no generaliza a usuario nuevo: respiracion LOSO ~50%) | [medido emu+sim lote 25; medido real lotes 22,24,31] |
| IMU en tag (LSM6DS3) | impacto inmediato, funciona sin cobertura | latencia 0.55 s en simulacion parametrica (lote 32), no con IMU real; UWB 0.71 s en emulador (lote 36) | ~1-2 EUR, <1 mA | ALTO: alarma ~1.3x mas rapida + cobertura fuera de casa; NO distingue tag-soltado (FP 12/12 en sim) | [sim calibrado lote 32; literatura IMU cintura >95% [leido]; sin hardware IMU probado] |
| Barometro (BMP390) | altura relativa, prior de z | RMSE z 0.133->0.087 m (-35%); latencia UWB 1.03->0.80 s | ~1-2 EUR, ~3 uA | MEDIO: mejora z y latencia en toda la cadena; inutil solo (FP 10/12 sofa/agacharse) | [sim calibrado lote 32; sigma 0.06 m de datasheet [leido]] |
| PIR | bit habitacion ocupada | (no medido) | ~1 EUR, uA | BAJO: redundante con presencia-CSI si ya hay CSI; util solo sin CSI | [hipotesis] |
| mmWave / radar 60 GHz (IWR6843 o similar) | presencia/movimiento, caida sin wearable | literatura >90% deteccion caida | ~20-40 EUR/habitacion, ~1-2 W | DESCARTADO POR DEFECTO: solo fallback si UWB/CSI no cubren bano o dormitorio; nunca para apnea, sueno, SpO2 ni pulso | [leido; hipotesis de valor en nuestro caso] |

## Que esta medido donde

- [medido real] = datasets publicos descargados y evaluados aqui
  (WiFall, NTU-Fi_HAR, UT_HAR, HumanID, CSI-Bench fall/breathing).
- [medido emu] = emulador host con el firmware real del tag (lotes 25-26).
- [sim calibrado lote 32] = tests/sim/sensor_fusion_value.py: simulacion
  parametrica 1D cuya cadena UWB reproduce el baseline del lote 25
  (latencia ~1.0 s, 0 FP humanos, tag-soltado detectado = punto ciego);
  los deltas de baro/IMU se miden sobre ese baseline.
- [leido] = datasheet o literatura, no medido por nosotros.
- [hipotesis] = sin medida ni fuente directa.
- [no probado] = hardware, `z_true`, CSI real en la misma sala y fusión
  UWB+CSI real. Ninguno de los resultados de este documento cubre ese caso.

## Recomendacion concreta

1. Anadir IMU al tag: es el sensor con mejor ratio valor/coste (alarma 2x
   mas rapida, autonomo fuera de cobertura). [sim + leido]
2. Anadir barometro al tag SOLO como prior del Kalman de z. [sim]
3. CSI queda como observacion advisory de respiracion (su rol probado), no
   como detector primario de caidas ni como supresor de alarmas (ML no
   transfiere cross-usuario sin entrenar in-situ). [medido real]
4. PIR y radar 60 GHz: **por defecto NO**. El radar solo se contempla como
   fallback de presencia/movimiento si UWB y CSI no cubren bano o dormitorio;
   no se usa para apnea, fases de sueno, SpO2 ni pulso. Cualquier instalacion
   exige justificar el hueco de cobertura y documentarlo. [hipotesis]

## Radar 60 GHz: fallback opcional, no por defecto

La contradiccion de la propuesta v2 queda resuelta asi:

- El kit de casa **no incluye radar** en la configuracion base. La presencia se
  cubre con UWB (posicion/estancia) y CSI (presencia/actividad), y la cama y
  las puertas con sensores de contacto.
- El radar 60 GHz es un **fallback** para una habitacion critica (bano o
  dormitorio) que no quede cubierta por UWB/CSI. Se instala apagado, se
  justifica con una medida de cobertura y se documenta en el consentimiento.
- Aunque se instale, solo aporta presencia/movimiento. **No** mide respiracion,
  apnea, fases de sueno, SpO2 ni pulso fiable, y no cambia el nivel de alerta
  por si solo.
- Sin camara ni microfono en bano ni dormitorio; el radar no es una camara,
  pero sigue siendo un dato sensible que se procesa en local.

Detalle de colocacion, privacidad, reglas nocturnas y limites MDR/GDPR:
[`docs/KIT-CASA.md`](../../docs/KIT-CASA.md).
