# Capturas para cerrar la brecha de fidelidad

Propuesta pendiente de hacer con placas. Ningún resultado del banco sustituye estas mediciones. Preparar una sesión de unos 30-40 minutos, ajustando la duración a los casos elegidos:

- Capturas estáticas de al menos 5 minutos con pose de antena medida con cinta, 2-3 poses y repetición en 2 días. Geometría de anclas y alturas conocidas.
- Rangos crudos antes de mediana/Kalman, junto con los filtrados. Hoy el status del firmware no contiene el rango crudo: falta implementar y presupuestar esa telemetría.
- RSSI total, first-path y decisión NLOS por ancla y muestra. Captura con cada ancla tapada a propósito, además de LOS.
- Timestamps crudos del DW3000 para caracterizar reloj/latencias, y timestamp de dispositivo, seq, boot_id, versión de firmware y de filtros.
- Movimiento con referencia externa independiente, no x/y del mismo solver como verdad-terreno.

`python3 Indoor-UWB/scripts/capture_session.py --help` permite preparar metadatos y revisar un CSV. El verificador comprueba formato y coherencia declarada por el operador, no certifica hardware, identidad del operador ni precisión. Sus tolerancias son supuestas y revisables. CSV antiguos sin telemetría no pasan el contrato de nuevas capturas, aunque siguen siendo datos históricos útiles para replay.

La documentación de resultados distingue CSV real, simulación, compilación y ejecución host. Los diagnósticos condicionados a la trayectoria de test no son predicción ciega. No hay evidencia de fidelidad global >=95%, sensibilidad clínica ni detección de caídas validada.
