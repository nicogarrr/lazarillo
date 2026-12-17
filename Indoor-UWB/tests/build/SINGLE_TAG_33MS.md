# Un único tag, turno de 33 ms (banco WROVER)

**Sólo para un grupo de radio aislado, con un único tag y `TAG_ID=1`.**
El perfil ocupa también el turno que en fábrica queda reservado al segundo
tag. No mezcles perfiles de uno y dos turnos ni lo uses si puede transmitir
otro tag en el mismo grupo RF. El compilador rechaza construir **este**
perfil con ID 2, pero no puede detectar otros emisores ya desplegados.

El cambio es de compilación. No hay selector en caliente, cambio de anclas,
de protocolo ni de umbrales de validez o detección. Las anclas mantienen
su firmware. No se propone reducir el turno: un máximo nominal de sondeos
no asegura más posiciones válidas ni menos huecos en la aplicación.

| Compilación del tag | Ciclo | Oportunidades por tag en 66 s |
|---|---:|---:|
| Sin opción (fábrica, dos turnos) | 2 × 33 ms | 1000 |
| `-DUWB_SINGLE_TAG_33MS=1` | 1 × 33 ms | 2000 |

Son techos de planificación (15,15 y 30,30 Hz), **no** tasas medidas en placa.
Se sigue permitiendo como máximo un barrido por ciclo.

## Reproducir sin hardware

Desde la raíz, el primer comando compila el sketch completo contra dobles
de host (Linux, g++ y ArduinoJson 6), comprueba el calendario,
ejecuta las pruebas del tag en ambos perfiles y exige que el perfil único
rechace el ID 2. Usa la configuración ficticia del banco, no la del dispositivo.

```bash
ARDUINOJSON_SRC=/ruta/a/ArduinoJson/src bash Indoor-UWB/tests/build/test_single_tag_33ms.sh
```

Para compilar y enlazar con el toolchain de ESP32 WROVER, con las dependencias
de [compile_esp32.sh](compile_esp32.sh) y sin subir nada por USB:

```bash
# A: fábrica
EXTRA_CXXFLAGS='' bash Indoor-UWB/tests/build/compile_esp32.sh
# B: un tag aislado
EXTRA_CXXFLAGS=-DUWB_SINGLE_TAG_33MS=1 bash Indoor-UWB/tests/build/compile_esp32.sh
```

El script de compilación prepara dependencias, usa valores de ejemplo y
borra su directorio temporal al salir. Sirve para comprobar que enlaza,
no para desplegar. El extractor de host de la configuración de fábrica
sigue representando **dos turnos**. El ensayo anterior compila también el
perfil alternativo directamente, sin suponer que el extractor lo activa.

## Antes de considerar una prueba en placas

1. Reservar un banco aislado, sin usuarios dependientes del sistema y sin
   otros tags transmitiendo en el grupo. Verificar primero cómo restaurar
   el firmware de fábrica del tag y conservar su imagen y configuración
   válida. Si no se puede aislar o restaurar, no empezar.
2. Comparar **A/B/A** con el mismo tag, posiciones, alturas e IDs de anclas,
   potencia, sincronía, alimentación, IMU, red y versión de LazarilloOS.
   Mantener seis anclas visibles en el control. Repetir el mismo recorrido
   de ida y vuelta entre habitaciones, con solape y pérdida temporal. Misma
   duración y calentamiento por pase; anotar las repeticiones.
3. Contar oportunidades, barridos y posiciones 3D frescas por separado
   (no contar coordenadas retenidas, z retenida ni paquetes repetidos).
   Registrar tasa útil, p50/p95/p99 y máximo de los huecos, periodos sin
   solución, tiempo de recuperación, error frente a referencias, resets,
   pérdidas y consumo. Conservar también los pases que no se recuperen.
4. Vincular cada secuencia del tag con su recepción y visualización en
   LazarilloOS. Medir demora de extremo a extremo y huecos en la aplicación.
   Para latencia, usar reloj común o sincronizado, anotar su incertidumbre;
   si falta sincronía, comparar intervalos dentro de cada reloj, no restar
   relojes distintos.
5. Terminar con **A**. Para volver a fábrica, recompilar la misma revisión
   sin `UWB_SINGLE_TAG_33MS` o restaurar la imagen original verificada por
   el procedimiento del banco. Confirmar ciclo de 66 ms antes de reintroducir
   cualquier otro tag. Ante pérdidas, falsos fixes o empeoramiento de huecos,
   conservar el perfil de fábrica y revisar las trazas.
