# Relevo de anclas en movimiento

Desde la raíz, en Linux con g++ (C++17), Python 3, NumPy ≥1.22 y ArduinoJson 6:

```sh
ARDUINOJSON_SRC=/ruta/a/ArduinoJson/src bash Indoor-UWB/tests/host/handover/run.sh
```

El comando compila el **sketch completo del tag** dos veces, tal cual y con
`-DUWB_HANDOVER_PROBE=1`. Usa los dobles de `tests/host/mock`, no dispositivos
ni credenciales locales. Emite una línea JSON por caso y falla ante regresiones.
`--phases 1` da una comprobación rápida; por defecto son 32 fases por sentido.

## Qué prueba

- Piso sintético CC0 `es_t2_65.json`. Trayecto a 1 m/s por las puertas d1 y d2
  y el pasillo, en ambos sentidos, a z=1,2 m. Visibilidad **impuesta**, no
  simulada a partir de las paredes: de A1/A2/A4/A6 a A2/A3/A4/A5 o al revés.
  Son seis IDs ya configurados, no un alta dinámica de nuevas anclas.
- Se varía la espera inicial para recorrer fases del reintento. Se puntúan
  137 barridos por cruce, de −68 a +68. El instante cero es la pérdida del
  grupo anterior, no la recuperación de cobertura. El porcentaje incluye
  el tramo anterior, también en `lost`. Sin recuperación se indica `null`.
- El tag 1 ejecuta `TaskUWB` con su ciclo de 2 × 33 ms. No hay un segundo
  emisor. El reloj virtual avanza 1 ms por espera de radio: 2 ms por éxito
  y timeout del sketch de 3 ms por ausencia. Distancias ideales truncadas a
  centímetros. Se cuenta el paquete entregado a la cola sólo si hay fix nuevo
  sin z retenida. La demora incluye la parte consumida del slot. El p95 estable
  exige tres fixes consecutivos con error xy ≤0,50 m y vertical ≤0,30 m
  (criterio de este ensayo). Errores calculados sólo en fixes válidos, respecto
  a la posición al inicio del barrido. Los percentiles de tiempo usan `higher`.
- Control independiente: `wind_tunnel.run_seed` + mínimos cuadrados sin ruido,
  reintentos ni cuantización. Se calcula una vez por sentido: sólo cambia la
  fase del reintento del tag, no el recorrido.
- La opción sólo intenta **una** ancla omitida al final del barrido: requiere
  fix reciente (<2 s), 1–3 enlaces útiles, 250 ms de espera por ancla y al
  menos 10 ms restantes de slot. Un fallo preserva la fecha del reintento
  ordinario. La prueba comprueba orden, duplicados, espera mínima, guardas,
  recuperación, ausencia de distancias fantasma y coste de pérdidas largas.

## Referencia sintética (64 recorridos por caso, fábrica → opción)

| Transición | Fix 3D fresco | p50/p95 primer fix (ms) | p95 estable (ms) |
|---|---:|---:|---:|
| Seis continuas | 100 → 100 % | 12/12 → 12/12 | 144 → 144 |
| Solape 2112 ms | 100 → 100 % | 14/14 → 14/14 | 140 → 140 |
| Solape 528 ms | 93,96 → 99,48 % | 536/1394 → 80/80 | 1526 → 206 |
| Cambio directo | 89,12 → 99,16 % | 998/1928 → 80/206 | 2054 → 344 |
| Sólo dos durante 528 ms | 83,46 → 92,60 % | 1526/2450 → 668/800 | 2582 → 932 |
| Ninguna durante 528 ms | 83,10 → 90,00 % | 1526/2450 → 932/932 | 2582 → 1130 |

Sin cuatro anclas de geometría suficiente no cabe exigir una solución 3D.
Con sólo dos desde el cambio, 0/64 recuperaciones en ambas opciones. Al
mantener dos durante 66 s, la opción suma 22 sondeos a los 2138 ordinarios,
todos al principio. Sin ninguna, suma 0 sobre 210. En cambio directo pasa
de 3,902 a 4,110 sondeos por ciclo, también porque antes vuelve a medir cuatro.

**No son resultados de campo**: no se miden tiempos reales de SPI, reinicios,
deriva, colisiones, multitrayecto, consumo, IMU ni precisión en una casa real.
La opción queda desactivada. Antes de plantear activarla, repetir las transiciones
con dos tags simultáneos en placas, registrar pérdidas y duración hasta el final
de cada intercambio, comprobar que no invade otro slot y medir consumo.

## Barrido opcional de geometrías

Añade `--quartets` a `run.sh` para probar también los 15 grupos de cuatro
anclas, sin seleccionar sólo los que funcionan. Son 210 cambios dirigidos ×
8 fases fijas (0, 4, …, 28), siempre en el trayecto de ida. La referencia de
geometría es el rango de las diferencias entre coordenadas: las combinaciones
1/2/3/4, 1/2/5/6 y 3/4/5/6 son coplanares en **este** plano.

A diferencia de la tabla anterior, aquí se evalúan sólo los **69 barridos
posteriores** al cambio, incluido el primero. Entre dos cuartetos aptos hay
1056 cruces: 58608 → 72192 fixes frescos de 72864 (80,43 → 99,08 %), p95
del primer fix 1793 → 80 ms. En 924 se recupera antes y en 132 hay empate;
los sondeos totales pasan de 281232 a 301548. Si se parte de cuatro coplanares
no hay fix previo que active este mecanismo y no se obtiene esa mejora.
Si se acaba en cuatro coplanares no se obtiene fix 3D con ninguno de los
dos perfiles. No extrapolar estas cifras a otras ubicaciones ni a RF.
