# Procedencia de esta copia (vendored) de rfetick/Kalman

- Upstream: https://github.com/rfetick/Kalman (licencia MIT, ver license.md;
  (c) 2019 Romain JL. Fetick).
- Base: commit `e70d4470da37c14f2d63496929afa332cafcf0df` (2024-08-15),
  HEAD de upstream en el momento de la revision (2026-10-31).
- La version 1.0.0 declarada significa "upstream e70d447 + parches locales".

## Por que una copia propia y no la libreria tal cual

Medido en sandbox (2026-10-31, host x86):

1. Upstream NO compila con la BasicLinearAlgebra actual: exige BLA 3.2
   exacta (la BLA moderna elimino `Array`/`Identity`) y arrastra
   `<Arduino.h>`, asi que tampoco compila en host sin shims.
2. Upstream deja F/H/B/Q/R sin inicializar en el constructor: basura de
   pila, en la practica patrones subnormales -> ~x100 de penalizacion por
   operacion float en x86 [medido: 6.9 us -> 0.74 us/paso] y resultados
   impredecibles.
3. Su propio README advierte del issue #10 de compilacion en ESP32.

## Parches locales (cada uno marcado "Lazarillo fix" en el codigo)

1. Sin dependencia de BasicLinearAlgebra: matrices propias estaticas
   (plantillas de tamano fijo, sin heap). Misma API: `KALMAN<Nstate,Nobs,
   Ncom>`, matrices publicas F,H,B,Q,R,P,x, `update(obs)`,
   `update(obs,com)`, `getxcopy()`, `status`.
2. Sin `<Arduino.h>`: compila igual en host (g++ -std=c++11/17) y en
   Arduino/ESP32. Log solo con `KALMAN_LAZARILLO_VERBOSE`+`ARDUINO`.
3. Constructor pone TODAS las matrices a cero (ver arriba).
4. Flush de subnormales en P tras cada update (valores <1e-30 -> 0): con
   ruido real las covarianzas fuera de diagonal decaen a rango subnormal;
   la RMSE queda identica (verificado en tests/).
5. Almacenamiento completo en vez de BLA::Symmetric para Q/R/P: mas RAM
   estatica por instancia (medido: 568 B para KALMAN<6,3>) a cambio de no
   depender de BLA y de codigo mas simple.

## Riesgo

Sin hardware no se valida en placa: verificado por compilacion (host g++ y
PlatformIO esp32dev) y por equivalencia numerica con upstream sobre el
mismo harness (RMSE 3D identica: 0.4848 m; -24% vs fixes crudos). No es un
filtro competidor del tag: es la libreria reutilizable que el contrato IMU
puede montar si decide Kalman.
