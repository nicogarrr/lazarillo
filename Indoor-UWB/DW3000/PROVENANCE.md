# Procedencia de esta copia (vendored) de la libreria DW3000

- Upstream: https://github.com/Fhilb/DW3000_Arduino (antes IxonTV/dw3000_arduino;
  el repo fue renombrado y la URL antigua redirige).
- Base: commit `cba0d0d` (2025-08-25), HEAD de upstream en el momento de la
  revision (2026-10-29). Sin tags/releases oficiales; los numeros "0.1"/"1.0"
  de library.properties/library.json originales eran metadatos sin mantener.
  La version 1.0.0 declarada ahora significa "upstream HEAD ago-2025 + parches
  locales".
- Copia identica a la base salvo finales de linea (CRLF -> LF) y los parches
  locales listados abajo. Verificado con `diff -w` fichero a fichero.

## Parches locales (en orden)

1. `ds_sendFrame` devuelve `bool` (false si el chip nunca reporto TX done).
2. `ds_sendRTInfo` devuelve `bool` con poll acotado de TX done.
3. `setRXAntennaDelay` (RXANTD 0x0E:0x00) + procedimiento de calibracion
   documentado en el sketch del tag.
4. Metadatos reales (este fichero, version y URL) y limpieza de variable
   muerta en `ds_processRTInfo` (este parche).

## Riesgo

Sin hardware no se puede validar el chip: todo cambio se verifica por
compilacion (ESP32-WROVER) y por los mocks del banco host, no por radio real.
La causa raiz del lockup TX (issue upstream #16) NO esta corregida; los
sketches la mitigan con deteccion (bool) y watchdog de re-init.
