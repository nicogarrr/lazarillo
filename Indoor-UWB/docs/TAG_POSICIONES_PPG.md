# Posicion del tag por escenario + pulsera con PPG (lote 34)

Integra: evaluacion de pulsera con sensor PPG y tabla posicion x escenario.
Marcas: [medido sim] (tests/sim/tag_positions.py, calibrado con lote 32),
[calculado], [leido] (datasheet/papers con fuente), [hipotesis].
AVISO: pulso/SpO2 aqui NO son datos medicos; esto no es un dispositivo
medico ni vale para diagnostico (ni con PPG ni con CSI).

## 1. Pulsera con PPG (lo que llevan los relojes)

Hardware real [leido analog.com]:
- MAX30102: modulo optico 5.6 x 3.3 x 1.55 mm, LEDs rojo+IR integrados,
  shutdown 0.7 uA; consumo activo ~0.6-1.5 mA segun tasa/LED [leido datasheet].
- MAX86141: AFE optico para LED externos, similar consumo.
- Encaje fisico: trivial en una pulsera (+5.6 mm de huella).

Valor real del PPG en muneca [leido]:
- Pulso EN REPOSO: fiable (asi funcionan los relojes).
- Pulso EN MOVIMIENTO: artefactos de movimiento "notoriously difficult"
  (EMBC 2018, doi 10.1109/embc.2018.8513584); precision de relojes
  deportivos cae andando/corriendo (BMJ SEM 2015, doi 10.1136/bmjsem-2015-000106).
- SpO2 en muneca: menos fiable que en dedo; sensible a luz ambiente y ajuste.

Valor PARA NOSOTROS [hipotesis sobre medidas propias]:
- Confirmacion de caida: persona en el suelo + pulso presente -> redundante
  con la respiracion CSI (lote 25), que NO requiere llevar nada. El PPG
  solo aporta donde no hay cobertura CSI (fuera de casa, habitacion sin ESP32).
- Ritmo/reposo nocturno, deteccion de "llevas el tag puesto" (on-wrist):
  util y barato: si no hay pulso, el tag no esta puesto -> aviso de adherencia.
  Esto SI es valor nuevo: resuelve "se lo ha quitado y no lo sabemos".
- Conclusion PPG: OPCIONAL. On-wrist detection y pulso de reposo si;
  SpO2 y pulso en movimiento no los compres como fiables.

## 2. Coste de la muneca para UWB y caidas [medido sim + leido]

Sim geometrico (4000 poses, 6 anclas, torso cilindro r=0.18 m); deteccion con
el SISTEMA vigente (rapida vz<-0.65 + lenta z sostenida, lotes 36/36b):
| posicion | anclas LOS | err z (m) | deteccion caida por z |
|---|---|---|---|
| cintura (clip) | 63% | 0.205 | 100% |
| muneca (pulsera) | 86% | 0.077 | 16% (!) |
| pecho (arnes) | 63% | 0.205 | 100% |
| espalda alta (chaleco) | 63% | 0.205 | 100% |
| tobillo/espinillera | 100% | 0.000 | 0% (z no baja; regla lenta INVALIDA: z normal 0.15<0.35 = FP permanente) |
| cuello (colgante) | 77% | 0.129 | 100% |
| bolsillo (muslo) | 70% | 0.167 | 100% |

- La muneca tiene MEJOR radio (el brazo se aleja del torso) pero la regla
  z de caida MUERE ahi: la muneca de pie esta a ~0.75 m y en la caida puede
  quedar a cualquier altura (brazo arriba/abajo) -> 16% deteccion con el
  sistema rapida+lenta (era 3% con solo la rapida) [medido sim lote 44].
  Sigue siendo inaceptable: en pulsera la deteccion debe venir del IMU.
- La regla lenta (z sostenida) exige tag en torso: en tobillo la z NORMAL
  ya es <0.35 m y seria FP permanente -> inhibirla segun posicion.
- Tobillo: radio perfecto (sin sombra) pero z no baja en la caida -> 0%.
- Cintura/pecho/espalda/cuello/bolsillo: regla z intacta (100%).
- Sombra de cuerpo real en UWB [leido: LAWP 2017 doi 10.1109/lawp.2017.2656246;
  WPI PIMRC wrist NLOS]: atenuaciones dinamicas de decenas de dB al cruzar
  el torso -> las posiciones con 63% LOS pagan con mas saltos NLOS.

IMU en muneca [medido sim parametrico]: agitar el brazo fuerte cruza el
umbral de impacto -> 12/12 FP en mi sim de juguete; apoyarse al sentarse
0/12; caidas 12/12. La literatura confirma: la muneca es la posicion con
MAS falsos positivos por los 6 grados de libertad del brazo [leido: MDPI
Sensors 2016 16(6)800 - peor que belt/knee/ankle, FP en vida real;
TIIS 2011 - peor que otras posiciones; EMBC 2017 - wrist accel + BAROMETRO
para reducir FP]. Conclusion: pulsera = deteccion por IMU+ML (no umbrales),
con barometro como ayuda, y aun asi peor que cintura.

## 3. Tabla por escenario

| escenario | posicion recomendada | por que | alternativa |
|---|---|---|---|
| casa mayores (caidas) | CINTURA (clip) | z-caida 100%, IMU optimo literatura, discreto, sin FP de brazo | colgante (cuello) si la cintura molesta durmiendo |
| casa mayores si rechaza clip | PULSERA+PPG | comodidad maxima; aceptar: sin regla z, IMU-ML con mas FP, PPG da on-wrist + pulso reposo | - |
| futsal/futbol | CHALECO ESPALDA ALTA | es el estandar real (STATSports/Catapult) [leido]; IFAB permite EPTS en chaleco [leido, verificar competicion]; z-OK, radio como cintura | espinillera para gait/pasos (sin caidas) |
| baloncesto | CHALECO bajo camiseta | muneca PROHIBIDA en juego oficial (reglas de accesorios FIBA) [leido, verificar]; contacto alto -> clip cintura peligroso | - |
| balonmano | CHALECO bajo camiseta | mismo razonamiento (IHF accesorios) [leido, verificar]; mucho contacto | - |
| deporte sala generico | espalda alta; tobillo solo para metricas de zancada | | |
| natacion/piscina | NINGUNA (UWB no atraviesa agua bien [leido RF]) | | |

## 4. Recomendacion final

1. Caidas en casa: clip cintura. Es la unica posicion que mantiene TODAS
   las reglas medidas (z, IMU, UWB) y la literatura la respalda.
2. Si la adherencia manda (se quita el clip): pulsera con IMU + PPG
   (MAX30102), aceptando ML-IMU con FP reducibles por barometro [leido
   EMBC 2017] y perdiendo la regla z; el PPG da on-wrist (adherencia) y
   pulso en reposo, no SpO2 fiable. No-medico.
3. Deporte: chaleco espalda alta (estandar de la industria); la regla de
   caida z funciona y cumple normativa.
