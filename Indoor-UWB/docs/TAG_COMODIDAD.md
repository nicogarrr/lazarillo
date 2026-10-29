# Tag comodo: diseno para que una persona quiera llevarlo (lote 33)

Sin compras ni cambios de hardware: investigacion de modulos reales +
medida en sim de cada ahorro. Marcas: [medido sim] = simulacion calibrada
lote 32/33; [calculado] = aritmetica sobre corrientes; [leido] = datasheet/
fuente; [hipotesis] = sin medida directa.

## 1. BOM fisico real (todo verificado en datasheet)

| componente | tamano | consumo clave | fuente |
|---|---|---|---|
| UWB DWM3000 (DW3110 + antena) | 23.0 x 13.0 x 2.9 mm | TX 14 mA / RX 16 mA, deep-sleep ~1 uA | [leido qorvo.com; datasheet DW3000 via lote 26] |
| MCU ESP32-C3-MINI-1 | 13.2 x 16.6 x 2.4 mm | modem-sleep 15 mA, light-sleep 130 uA, deep 5 uA | [leido espressif] |
| IMU LSM6DSOX | 2.5 x 3 mm (LGA-14) | combo alta perf. 0.55 mA; accel low-power ~25 uA | [leido st.com] |
| Barometro BMP390 (opc.) | 2.0 x 2.0 mm | ~3 uA | [leido datasheet, lote 32] |
| bateria CR2032 | 20 x 3.2 mm, ~3 g, 240 mAh | descarga estandar 0.2 mA (!) | [leido FDK] |
| bateria LiPo 502030 | 5 x 20 x 30 mm, ~5 g, 250 mAh | sin problema de pico | [leido Cellevia] |

Conjunto electronica+bateria 250 mAh: ~35 x 25 x 6 mm, ~8-12 g antes de
carcasa [calculado]. Comparable a una moneda grande; llevable.

## 2. Formas de llevarlo (trade-off comodidad / senal)

| forma | comodidad | firma de caida z | IMU impacto | notas |
|---|---|---|---|---|
| colgante (pecho) | media (se mueve, pesa con el tiempo) | FUERTE: z 1.2->0.2 m | fuerte | la que usan los demos UWB; antenna lejos del cuerpo si cuelga |
| clip cinturon/cintura | alta (discreto, estable) | fuerte | OPTIMO segun literatura IMU [leido] | recomendada casa |
| pulsera | muy alta (la gente ya lleva reloj) | DEBIL: la muneca no baja 1 m en toda caida [hipotesis] | buena (literatura caidas muneca [leido]) | exige reglas IMU, no solo z |
| parche adhesivo piel | muy alta | fuerte si en torso | fuerte | antena UWB se desintoniza pegada al cuerpo: requiere antena disenada para on-body [leido RF]; riesgo tecnico |
| camiseta deportiva / chaleco espalda alta | alta (los futbolistas ya lo llevan: chalecos GPS STATSports/Catapult [leido]) | fuerte | fuerte | recomendada deporte |
| espinillera | muy alta | z bajo (~0.3 m): la regla z-fall NO vale tal cual [medido sim: umbral 0.35 m] | impacto fuerte en pierna | solo deporte; requiere perfil de reglas propio |
| zapatilla | alta | z~0.15 m: z-fall no vale | impacto muy fuerte | util para pasos/gait, no para z |

## 3. Autonomia medida/calculada (tests/sim/tag_comfort.py)

Aire UWB [medido emu lote 26]: ciclo TWR 6 ms activo, blink TDoA 120 us.
Corrientes [leido datasheet]. Baterias reales arriba.

| config | I media | 250 mAh | 1000 mAh |
|---|---|---|---|
| A actual (modem-sleep, TWR 15 Hz) | 16.4 mA | 15 h | 2.5 dias |
| B light-sleep C3 + TWR 15 Hz | 3.5 mA | 3.0 dias | 12 dias |
| C B + IMU-wake (radio ON solo 30% del dia) | 1.2 mA | 9 dias | 36 dias |
| D deporte (B a 31 Hz) | 5.9 mA | 42 h | 7 dias |
| E TDoA blink sin WiFi | 0.06 mA | 6 meses | 24 meses |

CR2032 NO vale para A-D: 0.2 mA de descarga estandar [leido FDK]; los
picos de 15 mA la hunden. CR2032 solo con config E (blink) + supercap.
Config E exige infra de anclas TDoA sincronizadas (cambio de sistema).

## 4. Efecto de bajar la tasa UWB [medido sim, cadena calibrada lote 32]

| Hz UWB | latencia caida | sensibilidad | RMSE z | FP diarios |
|---|---|---|---|---|
| 15 | 1.06 s | 8/8 | 0.136 | 0 |
| 8 | 1.12 s | 2/8 (!) | 0.138 | 0 |
| 5 | 1.25 s | 4/8 | 0.171 | 0 |
| 2 | 1.25 s | 2/8 | 0.207 | 0 |

CONCLUSION CLAVE [medido sim]: la ventana vz de 1 s necesita ~15 Hz;
bajar la tasa DESTRUYE sensibilidad (8 Hz -> 2/8). El ahorro NO puede
venir de bajar Hz en reposo. La alternativa correcta:

**Tasa adaptativa por IMU**: IMU always-on (~25 uA) vigila; UWB a 15 Hz
SOLO cuando hay movimiento significativo o sospecha (free-fall -> burst).
En reposo/nocturno UWB a 1-2 Hz (presencia) o blink. Asi la deteccion de
caida la abre el IMU (0.55 s [medido sim lote 32]) y UWB confirma posicion
sin perder sensibilidad. Es la config C con burst: ~9 dias con 250 mAh.

## 5. Carga

- Base Qi nocturna junto a la cama (receptor Qi pequeno suma ~3-5 g
  [leido, modulo generico]): con config C (9 dias/250 mAh) sobra; la
  rutina "dejarlo en la base al dormir" ademas NO deja sin proteccion:
  de noche el tag esta en la base, pero de noche la caida tipica es al
  levantarse -> opcion: base en la mesilla + recordatorio, o segundo
  modo nocturno a 2 Hz. [hipotesis de uso]
- Alternativa sin rutina: config E (blink, 6 meses CR2032) si se monta
  TDoA en anclas. [calculado]

## 6. Recomendacion concreta

1. Casa: clip de cintura (o colgante corto), LiPo 250-500 mAh, config C
   (light-sleep + IMU-wake) = 9-18 dias, carga Qi semanal. ~10-15 g.
2. Deporte: chaleco espalda alta (como los GPS que ya usan), config D
   durante el partido (42 h de juego con 250 mAh), IMU-wake fuera de
   partido. Espinillera solo si se reescribe la regla de caida.
3. NUNCA bajar de 15 Hz el canal UWB de caidas; ahorrar con IMU-wake,
   light-sleep y blink, no con tasa. [medido sim]
4. Parche on-body: aplazar (problema de antena real).
