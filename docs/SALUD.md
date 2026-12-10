# Salud y bienestar: métricas, evidencia y límites

Estado: 2026-12-09, HEAD `22852e00`. Documento de **DISEÑO** y de alcance. No
hay validación clínica, no hay estudio con mayores y no hay producto sanitario.
La pastilla v2 es una propuesta: no está construida y **no lleva PPG ni ECG**.
Por tanto, no mide frecuencia cardiaca, ECG, SpO2, presión arterial ni apnea.

Etiquetas: **MEDIDO** (ejecución o campaña con alcance declarado), **SIMULADO**
(datos o sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente). Un resultado de
simulación no es un resultado clínico.

Documentos hermanos: [TUNEL_VIENTO.md](TUNEL_VIENTO.md) (cómo se mide),
[EMERGENCIAS-112.md](EMERGENCIAS-112.md) (emergencia y 112),
[MERCADO.md](MERCADO.md) (fuentes regulatorias y de mercado),
[ROADMAP.md](ROADMAP.md) (prioridades), [PRODUCTO_ESTADO.md](PRODUCTO_ESTADO.md)
(estado del producto) y [../hardware/](../hardware/) (hardware de referencia, sin prototipo construido).

## 1. Principios

1. **Bienestar primero, medicina después.** Caída, inactividad, ADL, sueño,
   baño, marcha y adherencia se tratan como bienestar y bajo riesgo mientras no
   haya una finalidad médica declarada y evidencia clínica.
2. **Lo que no hay, no se mide.** Sin sensor no hay signo vital. La pastilla v2
   no tiene PPG/ECG; el BMP390 mide presión/altitud y temperatura ambiente, no
   temperatura corporal.
3. **Laboratorio no es diagnóstico.** UWB/CSI para respiración o frecuencia
   cardiaca solo se contemplan en laboratorio y reposo; no son monitorización
   validada.
4. **La z no se arregla subiendo la tasa.** Exige anclas a dos alturas,
   geometría no coplanar y calibración. Sin `z_true`, la altura es una
   estimación, no una medida.
5. **Toda alerta a personas es SIMULADO** en este HEAD. No hay canal real, ni
   acuse, ni resolución. La salud no cambia esa regla.
6. **La intimidad es parte del requisito.** Baño, dormitorio y rutina son datos
   sensibles; se minimizan, se declaran y no se usan para diagnóstico sin base
   legal y consentimiento.

## 2. Tabla de métricas

| Métrica | Qué se mediría | Sensor / dato | Evidencia en el repo | Precisión / estado | Riesgo regulatorio | Prioridad |
|---|---|---|---|---|---|---|
| Caída | Impacto, caída de altura, posición tumbada, inmovilidad; pre-alarma con cancelación | IMU LSM6DSOX 50-100 Hz + UWB z; app con acelerómetro | `apps/lazarilloos/src/org/lazarillo/os/FallDetectorCore.java`; `Indoor-UWB/tests/sim/sensor_fusion_value.py`; `Indoor-UWB/tests/host/emu/emu_fall.cpp` | **SIMULADO**: emulador con firmware real 6/6 a 7,8 Hz en un escenario; modelo paramétrico 25/30 en caída lenta, con colas de hasta 23,31 s; sin caídas reales ni FPR clínico. La pastilla es **DISEÑO** | Bajo/medio como bienestar; MDR si se declara prevención/detección médica de caídas | P0/P1 |
| Inactividad | Tiempo sin movimiento o sin cambio de zona; anomalía de rutina | UWB/CSI de presencia + zonas; reglas eldercare | `Indoor-UWB/eldercare/`; `Indoor-UWB/tests/sim/scenario_bench.py` | **SIMULADO**; umbrales supuestos, sin mayores; 24 tests/día de rutina en el estado del producto | Bajo/medio; wellness si no se presenta como diagnóstico | P1 |
| ADL | Actividades básicas: levantarse, caminar, ir al baño, comer, dormir | UWB + zonas + IMU; reglas | `Indoor-UWB/eldercare/rules.py`; `Indoor-UWB/product/` | **SIMULADO**; sin etiquetas reales de ADL ni validación | Bajo/medio como bienestar; MDR si se presenta como monitorización médica | P1/P2 |
| Sueño | Presencia en cama, salidas nocturnas, duración; no estadios ni apnea | UWB/CSI de presencia, puerta, cama; no hay sensor de presión | `Indoor-UWB/modules/csi/examples/ha-blueprints/03-wake-routine-on-bed-exit.yaml` (ejemplo upstream); `04`/`06` | **DISEÑO**; el ejemplo de HA no está validado; no distingue sueño de quietud | Bajo/medio como bienestar; alto si se declara apnea o trastorno del sueño | P1/P2 |
| Baño | Ocupación, duración, salida, posible caída; sin cámara | Presencia UWB/CSI + sensor de puerta | `Indoor-UWB/modules/csi/examples/ha-blueprints/06-bathroom-fan-while-occupied.yaml` (ejemplo) | **DISEÑO**; privacidad y falsos positivos sin medir | Bajo/medio como bienestar; dato íntimo y de salud potencial | P1 |
| Marcha y riesgo de caída | Velocidad, zancada, cadencia, levantarse de silla, variabilidad | UWB xy/z + IMU; visión/mocap solo como verdad | `Indoor-UWB/tests/sim/tag_positions.py`; TFG 2025 solo midió posición 5/1 en futsal | **DISEÑO**; no hay marcha validada. El P95 27,6 cm es de futsal, no de vivienda ni de marcha | Bajo/medio como bienestar; MDR si se usa para prevenir caídas con claim médico | P2 |
| Adherencia | Uso de SOS, alarmas de medicina, check-in, contactos; no adherencia terapéutica demostrada | Eventos de la app y la nube | `apps/lazarilloos/` (alarmas de medicina, perfiles, SOS); app Familia (medicinas) | Implementada como app; **NO PROBADA** en móvil real; sin estudio de adherencia | Bajo/medio; no es resultado clínico | P1 |
| Frecuencia cardiaca | Pulso | No hay sensor en la pastilla v2; CSI solo laboratorio | `Indoor-UWB/modules/csi/README.md` (vitales DSP) | **SIMULADO**/laboratorio; en amplitud real 19-26 BPM en reposo sin ground truth; no diagnóstico | Alto; MDR si se monitoriza o alerta | P2, solo con sensor validado |
| HRV | Variabilidad del pulso | No hay sensor; CSI solo laboratorio | `Indoor-UWB/modules/csi/README.md` | **NO PROBADO**; no hay captura con verdad | Alto; MDR | No planificado |
| ECG | Ritmo eléctrico del corazón | No hay sensor ni electrodos | Ninguna | No se mide | Alto; MDR | No planificado |
| SpO2 | Saturación de oxígeno | No hay sensor | Ninguna | No se mide | Alto; MDR | No planificado |
| Respiración | Frecuencia respiratoria, pausas | CSI/UWB en laboratorio; no hay sensor de contacto | `Indoor-UWB/modules/csi/README.md`; `docs/PRODUCTO_ESTADO.md` | **SIMULADO**/laboratorio; 19-26 BPM en amplitud real sin verdad; no distingue apnea | Alto si se declara apnea o insuficiencia respiratoria | P2, solo laboratorio |
| Temperatura | Temperatura ambiente o corporal | BMP390 (ambiente/altitud); corporal exigiría otro sensor | `docs/ESTADO-2026-12.md` (BMP390 en la pastilla v2) | **DISEÑO**; no hay medida corporal; el BMP390 no es termómetro clínico | Bajo si es ambiente; alto si es corporal o fiebre | P2, solo ambiente |
| Presión arterial | PA | No hay sensor | Ninguna | No se mide | Alto; MDR | No planificado |
| Cognición | Memoria, orientación, deterioro | No hay sensor; solo proxies de uso o tests voluntarios | Ninguna validada | **NO PROBADO**; no se infiere cognición del uso del móvil | Alto; riesgo de diagnóstico y sesgo | No planificado |
| Soledad | Contacto social, uso de la app, llamadas | Proxies de interacción; no hay sensor de soledad | `MERCADO.md` (contexto de soledad); app de familia | **DISEÑO**; no mide soledad, solo actividad | Medio; dato sensible, GDPR | P2, solo proxy |

Notas de la tabla:

- "Riesgo regulatorio" es una estimación de producto, no un dictamen legal.
  Depende de la finalidad declarada, de la publicidad y de si el aviso se
  presenta como diagnóstico, prevención o monitorización.
- La caída tiene dos capas: el evento CANDIDATO de la app (acelerómetro) y la
  confirmación por UWB/IMU de la pastilla (DISEÑO). Ninguna está validada con
  caídas reales.
- La estancia, el baño y el sueño pueden medirse sin cámara; una cámara en el
  baño no es aceptable por privacidad y no forma parte del diseño.
- La "adherencia" de esta tabla es uso del sistema, no adherencia a un
  tratamiento prescrito. No se debe convertir en un resultado clínico.

## 3. Qué medir ahora y qué dejar para después

| Momento | Métricas | Condición |
|---|---|---|
| Ahora (P0/P1) | Caída candidata con pre-alarma; inactividad; estancia; baño; sueño como proxy; adherencia de uso | Etiqueta de bienestar, consentimiento, minimización, sin diagnóstico; datos de simulación/HIL separados |
| Después (P2) | Marcha y riesgo de caída; respiración/FC en laboratorio; temperatura ambiente | Protocolo con verdad, revisión clínica y sensor adecuado; no se activa en producto sin evidencia |
| No ahora | ECG, HRV, SpO2, presión arterial, apnea, temperatura corporal, cognición | No hay sensor o no hay validación; prometerlo sería MDR y publicidad engañosa |
| Nunca sin cambio de alcance | Diagnóstico, triaje, dosificación, emergencia automática | Requiere producto sanitario, ensayo clínico, acuerdo y certificación |

Orden recomendado: primero caída y estancia con evidencia de túnel/HIL; después
sueño/baño y marcha; los signos vitales solo si se añade hardware certificado y
se acepta el coste regulatorio. La tasa UWB de 1-5 Hz puede bastar para
posición/estancia; la IMU a 50-100 Hz es la vía principal para caída. La z
exige geometría vertical y calibración, no más Hz.

## 4. Evidencia disponible y huecos

| Evidencia | Qué demuestra | Qué no demuestra |
|---|---|---|
| TFG 2025: 5 anclas + 1 tag, futsal | UWB xy usable en ese montaje: P95 27,6 cm, 97 % disponibilidad, 13-18 Hz, 98 ms | Vivienda, z fiable, caída, salud, multi-tag ni CSI |
| HEAD 6 anclas/1 tag + firmware 2 tags | Código y banco host | Placa, radio, SPI, cadencia real ni instalación |
| Simulación de caída UWB/IMU | Ordena hipótesis y detecta degradaciones | FPR real, caídas reales, aceptación de mayores |
| Simulación de z | Muestra que el sesgo por ancla domina y que la geometría coplanar es mala | `z_true`, calibración real ni transferencia entre casas |
| CSI vitales | DSP recupera BPM en sintético y algo plausible en amplitud real | Diagnóstico, apnea, HRV, SpO2 ni monitorización |
| App del mayor | Alarmas, SOS, perfiles, medicinas, teleasistencia como etiqueta | Aviso real, caída validada, adherencia clínica |

Los huecos que bloquean cualquier claim de salud son: caídas reales con
consentimiento y verdad; `z_true` en vivienda; FPR/latencia con ADL; sensor
certificado si se quieren signos vitales; revisión clínica y DPIA. Sin eso, todo
lo demás es **SIMULADO** o **DISEÑO**.

## 5. Regulación: MDR, GDPR y AI Act

| Norma | Qué aplica | Consecuencia para Lazarillo | Estado |
|---|---|---|---|
| MDR (UE) 2017/745 | Producto sanitario si la finalidad declarada es diagnóstico, prevención, monitorización, tratamiento o alivio de enfermedad, lesión o discapacidad; el software puede ser producto sanitario | Detección de caída, monitorización fisiológica o claims de salud pueden exigir marcado CE médico, sistema de calidad, evaluación clínica y organismo notificado; la Regla 11 suele llevar a clase IIa, salvo excepciones | **DISEÑO**; sin certificación ni evaluación clínica |
| GDPR (UE) 2016/679 | Datos de salud son categoría especial (art. 9); también ubicación, rutina y vulnerabilidad | Base jurídica, consentimiento o interés vital, minimización, retención, derechos, contrato con encargados, seguridad y DPIA si procede; la nube actual y el móvil tratan datos de varias personas | **NO PROBADO**; borrado/exportación incompletos en el HEAD |
| AI Act (UE) 2024/1689 | Sistema de IA de alto riesgo si es componente de seguridad de un producto sanitario sujeto a evaluación por tercero | Si se usa IA para caída/salud y se califica como producto sanitario, se aplican MDR y AI Act; obligaciones de datos, transparencia, supervisión humana y vigilancia; verificar el calendario vigente | **DISEÑO**; no hay modelo clínico validado |
| RED / GPSR / CRA | Radio, seguridad de producto de consumo y ciberseguridad del hardware | Afectan a la pastilla, balizas y kit; marcado, evaluación de riesgos, documentación, vulnerabilidades y actualizaciones | **DISEÑO**; ver [EMERGENCIAS-112.md](EMERGENCIAS-112.md) |

Lectura práctica: mientras el producto se presente como **bienestar y
accesibilidad**, sin diagnóstico ni monitorización fisiológica, el riesgo
regulatorio baja, pero no desaparece: sigue habiendo datos sensibles y
publicidad que no puede insinuar funciones que no existen. Si se añade un claim
médico, el proyecto cambia de categoría y debe parar para hacer MDR.

## 6. Qué no prometer

- No prometer detección de todas las caídas ni ausencia de falsos positivos.
- No prometer diagnóstico, pronóstico, triaje ni consejo médico.
- No prometer FC, ECG, HRV, SpO2, presión arterial, apnea ni temperatura
  corporal con la pastilla v2.
- No prometer respiración o pulso por UWB/CSI fuera de laboratorio y reposo.
- No prometer sueño por estadios ni detección de apnea con presencia.
- No prometer cognición ni soledad medidas por el uso del móvil.
- No prometer teleasistencia 24 h, central, hospital ni sustituto del 112.
- No prometer mejor salud, menos caídas ni autonomía sin un estudio clínico.
- No presentar un resultado SIMULADO como evidencia clínica ni un test PASS como
  certificación.

## 7. Puertas de evidencia

| Puerta | Criterio | Si no se cumple |
|---|---|---|
| Bienestar | Lenguaje no diagnóstico, consentimiento, minimización, DPIA si procede, etiqueta visible | No se publica la métrica ni se usa en avisos |
| Caída | FPR/día y latencia medidos con ADL y caídas reales o HIL; umbrales congelados; revisión clínica | Se queda en CANDIDATO y pre-alarma, sin auto-112 |
| Signos vitales | Sensor certificado, protocolo con verdad, validación clínica y MDR | No se añaden al producto |
| Datos | Base legal, retención, borrado/exportación, contrato de encargado y seguridad | No se recogen datos de personas |
| Salud médica | Finalidad, evaluación clínica, sistema de calidad, marcado CE | No se comercializa como producto sanitario |

## 8. Enlaces

- [Túnel de viento](TUNEL_VIENTO.md): cómo se mide la caída, la estancia y la z.
- [Emergencias 112](EMERGENCIAS-112.md): qué pasa cuando la métrica se convierte
  en una emergencia.
- [Mercado](MERCADO.md): fuentes de MDR, GDPR, AI Act y contexto.
- [Roadmap](ROADMAP.md): workstream de salud y criterios de salida.
- [Hardware](../hardware/): CAD, BOM, montaje y certificación (diseño de referencia, sin prototipo construido).
- [CSI](../Indoor-UWB/modules/csi/README.md): estado real de los vitales.
- [Resumen de validación](../Indoor-UWB/docs/RESUMEN_VALIDACION.md): qué está
  medido y qué no.
