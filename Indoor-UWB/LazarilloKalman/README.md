# LazarilloKalman

Filtro de Kalman lineal de tamano fijo, **sin dependencias** (ni
BasicLinearAlgebra ni Arduino.h), para el tag/anclas: posicion+velocidad 3D
sobre fixes UWB, prior de altura del barometro, o el filtro que decida el
contrato IMU. Derivado de [rfetick/Kalman](https://github.com/rfetick/Kalman)
(MIT, ver `license.md` y `PROVENANCE.md`), con la misma API.

```cpp
#include <LazarilloKalman.h>
KALMAN<6, 3> K;                  // estado pos+vel 3D, observacion xyz
K.F = {...}; K.H = {...};        // modelo y observacion
K.update(obs);                   // obs: lazarillo_kalman::Vec<3, float>
auto x = K.getxcopy();
```

Ejemplo completo: `examples/kalman_3d/`. Test host: `tests/test_host.cpp`
(`g++ -O2 -std=c++11 tests/test_host.cpp`).

## Medido [medido host x86 -O2 salvo que se diga; mismo harness para los dos]

| | rfetick/Kalman + BLA 3.2 | LazarilloKalman |
|---|---|---|
| compila host (g++ c++11/17) | solo con shim Arduino + BLA 3.2 exacta | SI, sin shims |
| compila esp32dev (PlatformIO, arduino-esp32) | issue #10 sin resolver | SI [medido pio 6.2.0] |
| RMSE 3D sobre fixes ruidosos (5000 pasos) | 0.4848 m | 0.4848 m (identica) |
| coste por update (mismo harness) | 1.1 us | 0.74 us |
| RAM estatica KALMAN<6,3> | ~similar (no medida aparte) | 568 B (`sizeof`), +576 B en sketch esp32dev [medido pio] |
| flash extra en sketch esp32dev | - | +7.4 KB vs sketch vacio [medido pio] |

RMSE cruda sin filtrar en ese harness: 0.6385 m -> el filtro mejora -24%,
igual que upstream. Hallazgos como insumo del contrato IMU; no es un filtro
competidor ya decidido.

## Mejoras sobre upstream (marcadas "Lazarillo fix")

1. Sin BasicLinearAlgebra: upstream exige BLA 3.2 exacta (la actual no
   compila) y `<Arduino.h>`.
2. Constructor pone TODAS las matrices a cero: upstream dejaba F/H/B/Q/R con
   basura de pila -> patrones subnormales, ~x100 de penalizacion x86
   [medido: 6.9 -> 0.74 us/paso] y resultados impredecibles.
3. Flush de subnormales en P tras cada update (defensivo; RMSE identica).
4. Compila limpio con `-Wall -Wextra`, c++11 y c++17.
