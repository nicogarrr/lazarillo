# IDEAS.md — ideas de RuView descartadas que merecen reimplementarse bien

Para cada una: qué prometía, por qué se tiró (medido), cómo rehacerla de verdad
y cómo medir que la nueva versión funciona. Ninguna va en la v1 de ruview-lite.

## 1. Presencia por fase → presencia por amplitud + subportadoras válidas
- **Prometía**: presencia autocalibrada en el propio nodo sin modelo.
- **Por qué se tiró**: medido (RESULTADOS.md): la fase es incoherente paquete a
  paquete en capturas ESP32 reales; la varianza de fase no separa vacío/ocupado.
- **Rehacer**: mismo bucle de autocalibración (1200 frames, media+3σ, histéresis
  0.5×, debounce 5) pero sobre energía de movimiento por amplitud: varianza de
  amplitud en ventana 1-2 s sobre subportadoras válidas (media>0.5, mapeo del
  dataset como referencia). En nuestro control separa: vacío 2.85 / quieto 0.68 /
  movimiento 28.9 (mediana ventana 2 s). Atención: quieto < vacío (el cuerpo
  estabiliza el canal) → la regla no puede ser "más varianza = persona"; usar
  distancia a la distribución calibrada en vacío, no umbral unilateral.
- **Cómo medirla**: LOSO sobre las 8 sesiones del dataset Zenodo 20359063 +
  capturas propias con el ESP32 de Nico (protocolo F3 del plan): precisión,
  recall, falsas alarmas/hora en vacío, retardo de detección tras calibrar.
  Puerta: F1>0.9 con habitación vacía como negativo y FA<1/hora.

## 2. Caídas por aceleración de fase → caídas por caída de varianza de amplitud
- **Prometía**: alerta de caída en <200 ms.
- **Por qué se tiró**: umbral 15.0 nunca salta; 2.0 tormenta de ~680/hora.
- **Rehacer**: detector de 2 etapas sobre amplitud: (a) pico de varianza
  (impacto, ventana 0.5 s), (b) caída de varianza sostenida 3-5 s después
  (inmovilidad, patrón "quieto tras movimiento brusco"). Confirmación con tag
  UWB si está disponible (acelerómetro implícito vía dinámica de rangos).
- **Cómo medirla**: caídas simuladas sobre colchón con ground truth por cámara
  (solo para etiquetar) + sesiones de actividad normal (sentarse, tumbarse,
  agacharse) como negativos duros. KPI: sensibilidad ≥90% con <2 FA/día; latencia
  p50/p95 desde el impacto. Sin esos números, no se anuncia.

## 3. Head de presencia pretrained → head entrenado con datos propios
- **Prometía**: modelo descargable que detecta presencia out-of-the-box.
- **Por qué se tiró**: p=1.000 en todo (entrenado con una sola clase).
- **Rehacer**: el encoder 8→64→128 es barato y su métrica honesta (82.3%
  temporal-triplet) es razonable como inicialización; entrenar el head con el
  dataset UWB→CSI etiquetado automáticamente de la fase F3 del plan (esa es la
  tesis: UWB como etiquetador). Mantener el patrón de métrica honesta:
  leave-one-session-out, nunca split aleatorio.
- **Cómo medirla**: F1 por sesión dejada fuera; curva vs tamaño de dataset;
  comparación contra la regla calibrada de la idea 1 (si no la supera, no se
  usa). Publicar pesos + hash como hace RuView (eso sí está bien hecho).

## 4. Vitales por fase en el nodo → vitales por residuals de amplitud en servidor
- **Prometía**: respiración y pulso contactless en el ESP32.
- **Por qué se tiró (la mitad)**: el DSP del crate vitals es bueno (medido), pero
  en el nodo se alimenta de fase incoherente. En servidor con residuals de
  amplitud ya da valores plausibles en datos reales.
- **Rehacer**: mover la extracción al servidor (o al nodo con residuals de
  amplitud si la CPU da: 2-5 µs/frame medidos en x86; en Xtensa será ~100× más,
  aún viable a 30 Hz). Empezar solo por respiración, 1 persona quieta.
- **Cómo medirla**: ground truth con banda torácica/pulsioxímetro (o vídeo del
  pecho) en sesiones de 10 min; MAE de BPM, % tiempo con estado Valid, retardo
  de primera estimación. Puerta: MAE ≤2 BPM sostenido 5 min.

## 5. "Pose WiFi 17 keypoints" → zonas + trayectoria (honesto)
- **Prometía**: esqueleto de 17 puntos desde un ESP32 de 9 $.
- **Por qué se tiró**: PCK@20=3.0% admitido; físicamente inviable con 56
  subportadoras SISO (issue #509 del propio repo).
- **Rehacer**: bajar la ambición a lo que la física permite: localización por
  zonas (rejilla 2×2/3×3) y trayectoria gruesa, usando el UWB como autoridad y
  el CSI solo cuando no hay tag. El benchmark MM-Fi (82.69% torso-PCK) usa
  hardware de 5 GHz con arrays — no aplica a ESP32; citarlo como contexto, no
  como capacidad.
- **Cómo medirla**: accuracy por celda contra ground truth UWB (objetivo
  realista: error 0.5-1.5 m, rango bibliográfico MDPI 0.15-2.94 m); matriz de
  confusión de zonas; nunca vender "pose".

## 6. Conteo de personas "adaptativo" → conteo acotado y verificado
- **Prometía**: conteo multi-persona autocalibrado.
- **Por qué se tiró**: sin validación on-air pública; EDGE_MAX_PERSONS=4 fijo en
  código; la separación por "canales del alma" está medida por ellos mismos como
  no-separable (#1021).
- **Rehacer**: no contar personas con un nodo. Contar como mucho "1 vs >1" por
  habitación y dejar el conteo real a los tags UWB (cada persona con tag = un
  tag_id en ADR-144). El CSI solo marca "actividad no etiquetada" (alguien sin
  tag).
- **Cómo medirla**: sesiones con 0/1/2 personas con y sin tags; precisión de la
  clase "1 vs >1" y tasa de "persona sin tag detectada" vs falsos positivos.

## 7. Re-identificación ("Soul Signature") → no rehacer
- Medida por ellos mismos: no separa personas. Sin vía física clara con este
  hardware. La identidad la da el tag UWB/BLE, no el CSI. Se deja constancia
  para no volver a intentarlo.
