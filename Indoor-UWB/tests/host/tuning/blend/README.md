# blend/ - mezcla de estimadores (pregunta de Nico: "podemos crear una mezcla?")

La comparativa de estimadores (../README.md, PR #181) termino [SIMULADO] sin
un ganador: el EKF afinado gana XY en pista pero pierde Z; el firmware
conserva Z; GTSAM offline es el mejor en pista a ~60x de coste y no es un
filtro online. Aqui se diseña y evalua una MEZCLA ONLINE por ciclo de las
salidas del firmware y del EKF, con protocolo honesto de
afinado/retenido. **TODO [SIMULADO]**: banco `scenario_bench` con semillas
fijas; nada de esto es evidencia en hardware (ver `docs/FIDELIDAD_TUNEL.md`)
y la mezcla NO se convierte en default: el firmware no cambia.

## Piezas

| Fichero | Qué es |
|---|---|
| `blend_estimator.py` | Modulo portable (solo stdlib): mezcla causal por ciclo de (fw x,y,z,fix) y (alt x,y,z,fix). Reglas: `axis`, `speed_gate`, `innov_weight`, `rms_weight`. Z siempre del firmware salvo fallback. |
| `evaluate_blend.py` | Driver del protocolo: afinado en el banco, evaluacion en retenido, informe `results/blend_compare.json`. Soporta corridas por etapas (`--compute ESC` cachea un escenario, `--aggregate` informa). |
| `test_blend.py` | Guarda: unitarios del modulo, reproducibilidad bit a bit, coherencia firmware vs baseline del banco, sanidad, semillas retenidas disjuntas. |
| `results/blend_compare.json` | Informe comprometido de la corrida documentada. |

## Protocolo (declarado antes de mirar el retenido)

- **Afinado**: los 5 escenarios del banco con sus semillas originales
  (101-105), las mismas donde PR #181 afino los EKF. Rejilla FIJA de 13
  candidatos (1 `axis`, 5 `speed_gate`, 4 `innov_weight`, 3 `rms_weight`),
  criterio fijo: min cep95_xy medio, desempate rmse_z medio. Los parametros
  EKF por escenario son los de `../results/tuning_compare.json`.
- **Retenido**: 6 variantes NO usadas para afinar: semillas 2101-2106
  (disjuntas del banco y del +7 del modelo de pared), fases de trayectoria
  desplazadas donde la metrica no depende del instante absoluto
  (casa_ancianos sin desplazar por la caida a los 200.6 s) y un escenario
  nuevo `pista_lenta_h` (3.2 m/s, cortes cada 2.6 s, otras direcciones,
  parametros EKF heredados de `pista`). La configuracion de la mezcla va
  CONGELADA desde el afinado.
- **Regla de victoria** (contra firmware, margen pre-declarado): mejora
  media de cep95_xy >= 5% Y ningun retenido empeora cep95_xy > 2% Y ningun
  retenido empeora rmse_z > 2%. Aunque ganara, el firmware seguiria siendo
  el default: adoptar nada exige la verdad-terreno de la brecha 4.

## Resultados [SIMULADO] (results/blend_compare.json, 2026-10-31)

Ganador del afinado: `innov_weight i0=2.0` (XY = w*EKF + (1-w)*firmware,
w = 1/(1+(innov/i0)^2); Z del firmware), cep95 medio 0.4511 vs 0.4596 de
`axis` y 0.4980 del firmware en el banco.

Retenido (cep95_xy / rmse_z):

| escenario | firmware | ekf | lkalman | mezcla |
|---|---|---|---|---|
| casa_ha_h | 0.534 / 0.290 | 0.503 / 0.253 | 0.503 / 0.253 | **0.500** / 0.290 |
| casa_nlos_h | 0.649 / 0.394 | 0.610 / 0.385 | 0.610 / 0.385 | **0.604** / 0.394 |
| casa_ancianos_h | 0.505 / 0.248 | 0.500 / 0.239 | 0.500 / 0.239 | **0.494** / 0.248 |
| pista_h | 0.501 / 0.171 | 0.266 / 0.356 | 0.266 / 0.356 | **0.255** / 0.253 |
| pista_nlos_h | 0.611 / 0.422 | 0.428 / 0.586 | 0.428 / 0.586 | **0.392** / 0.430 |
| pista_lenta_h | 0.381 / 0.124 | 0.242 / 0.269 | 0.242 / 0.269 | **0.218** / 0.142 |

**DECISION [SIMULADO]: la mezcla NO GANA en el retenido; el firmware queda
como default.** Cumple de sobra las dos condiciones de XY (mejora media de
cep95 del 23.9% contra firmware; mejor que EKF y LazarilloKalman en los 6
escenarios retenidos; en casa conserva la Z del firmware al milimetro y el
asentamiento tras caida, 0.04 s, identico) pero FALLA la condicion de Z:
rmse_z empeora >2% en pista_h (0.253 vs 0.171) y pista_lenta_h (0.142 vs
0.124).

La causa esta medida ciclo a ciclo: NO es la mezcla en si (donde el firmware
tiene fix, la Z es bit a bit la suya), sino el FALLBACK de mascara-union. En
~0.1% de ciclos el GN sobre rangos crudos da un fix que el firmware rechaza
con sus prefiltros; algunos son volcados de Z de la geometria de pista (anclas
a 5 m + 1 m: un fix de z=-9.5 m con RMS<1 m en pista_h, otro de z=3.3 m).
Tomar el EKF entero en esos ciclos importa outliers catastroficos de Z
(basta 1 ciclo de 10 m para mover el rmse_z de 0.171 a 0.253). La
ponderacion por innovacion no los ve porque la innovacion se mide contra la
prediccion del propio EKF inicializada en esos mismos fixes.

Lectura honesta: la idea "XY del EKF + Z del firmware" funciona en el
retenido en XY (y el amortiguado por innovacion mejora incluso al EKF a
solas en los 6), pero una mezcla adoptable necesitaria al menos un gate de
plausibilidad (de Z o de consistencia) en el fallback solo-EKF. Eso seria
re-diseno tras ver el retenido: NO se ha hecho, queda como hipotesis
documentada, y en cualquier caso sigue faltando la brecha 4 (verdad-terreno
fisica retenida) antes de adoptar nada.

## Comandos

```bash
# test (desde Indoor-UWB/tests/): ~20 s
python3 host/tuning/blend/test_blend.py

# evaluacion completa (~1 min + compiles; reproduce results/blend_compare.json)
python3 host/tuning/blend/evaluate_blend.py \
    --sketch ../firmware/tag/uwb_tag/uwb_tag.ino --workdir /tmp/blend \
    --out host/tuning/blend/results/blend_compare.json
# por etapas: --compute <escenario> ... y luego --aggregate
```

## Qué NO acredita

Sin hardware, sin SPI/radio, sin personas; los modelos de pared/cuerpo son
gruesos; el retenido son variantes sinteticas del mismo generador (semillas
y trayectorias nuevas, no datos fisicos); la mezcla evaluada usa salidas del
pipeline host del firmware, no un firmware modificado; nada de esto cambia
el estimador default ni habilita claims en vivienda o pista reales.
