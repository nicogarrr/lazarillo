# Carril HA + UI de operación (brecha 5 de `docs/PRODUCTO_ESTADO.md`)

Comisionado de Home Assistant revisable y panel de operación móvil-first.
Coste €0. Sin tocar el broker/HA real de Nico, sin red externa, sin
notificaciones a personas: la única publicación real permitida aquí es un
broker MQTT en **loopback** del sandbox.

## Piezas

| Pieza | Qué es | Evidencia |
|---|---|---|
| `ha/commissioning.py` | Valida una config de producto y genera el plan de comisionado HA (availability + discovery de zonas), reutilizando `mqtt/ha_discovery.py`. Por defecto REVISIÓN EN SECO; `--publish sim` (broker en proceso) o `--publish mqtt` (broker real SOLO loopback) | validación y sim [MEDIDO host]; loopback real [MEDIDO local sandbox]; HA real **NO PROBADO** |
| `ha/ha_sim.py` | Home Assistant SIMULADO: consumidor mínimo de MQTT discovery (config retained, `state_topic`, `value_template {{ value_json.K }}`, `payload_on/off`, availability, borrado con config vacía) | [SIMULADO]: no es HA; Jinja completo, registro de dispositivos y UI de HA NO PROBADOS |
| `ha/snapshot.py` | Contrato `lazarillo/operator-snapshot/1` entre backend y UI: tags con salud (FRESCO/VIEJO/SIN_DATOS), zonas, eldercare, procedencia | contrato [MEDIDO host]; umbrales de salud [SUPUESTO] |
| `ha/blueprint_lazarillo_zona_ocupada.yaml` | Blueprint HA de aviso informativo de zona ocupada. INERTE hasta que Nico lo importe; sin claims médicos; nunca suprime alarmas; destinatario lo elige quien instala | sintaxis YAML [MEDIDO host]; ejecución en HA **NO PROBADO** |
| `ui/` | Panel de operación móvil-first estático (sin dependencias ni CDN): banner de procedencia SIEMPRE visible, resumen, tags, zonas, avisos | chequeos estáticos + render en Chrome headless 390px [MEDIDO navegador local]; datos del fixture [SIMULADO] |
| `tools/make_demo_snapshot.py` | Regenera `ui/demo_snapshot.json` pasando un escenario sintético de verdad por Bridge + SimBroker + ElderMonitor | [SIMULADO]: no es la casa de Nico ni anclas medidas |

## Contratos de interfaz

- **Comisionado**: `python3 ha/commissioning.py --config CONFIG [--publish sim|mqtt --mqtt-host 127.0.0.1 --mqtt-port 1883]`.
  Config inválida → rechazo (exit != 0); nunca se anuncian entidades desde
  datos sin validar. Hosts no loopback → rechazo (guardia del carril).
- **Snapshot** (`lazarillo/operator-snapshot/1`): lo consume `ui/app.js`
  (`?src=` ruta relativa same-origin; por defecto `demo_snapshot.json`).
  Campos: `evidence` (SIMULADO|MEDIDO|MIXTO), `bridge.availability`,
  `tags[]` (id, zone, x/y/z, fix_valid, age_s, health), `zones[]`,
  `eldercare[]`, `notes[]`. La ocupación de zona se DERIVA de los tags y su
  frescura (nunca se confía en un `occupied` del llamador):
  `occupied` = true (confirmada con datos frescos) / false (sin tags) /
  null (UNKNOWN: última ocupación stale, sin confirmar; la UI la muestra
  como "ocupación sin confirmar" y NO la cuenta en el resumen), con
  `count` (tags frescos) y `stale_count` (tags ciegos). Un snapshot cuya
  ocupación declarada no coincide con la derivada se rechaza. El carril del
  servicio vivo (brecha 2) servirá este mismo contrato con datos reales;
  la UI no cambia.
- **HA real**: las entidades son las que ya emite `mqtt/bridge.py`; aquí no
  se añaden entidades de caída ni vitales (Lazarillo no las mide).

## Reglas heredadas que este carril mantiene

- Vacío de datos ≠ quietud: SIN_DATOS es problema de datos/dispositivo, nunca
  evidencia sobre la persona (igual que `eldercare/rules.py`).
- El marcador de procedencia (SIMULADO/MEDIDO/MIXTO) es obligatorio y la UI
  no contiene código que lo oculte (`test_ui_static.py` lo verifica).
- CSI nunca suprime avisos; IMU experimental off; caída NOT_INFERRED; sin
  claims clínicos; sin licencias dudosas (todo código propio sobre stdlib;
  paho/amqtt solo en el test opt-in de loopback, pip, sin copiar código).
- La UI #118 existente sigue cerrada: este panel es un prototipo separado y
  no la modifica ni la rediseña.

## Tests

```
bash Indoor-UWB/product-ui/tests/run_tests.sh                      # base (stdlib)
bash Indoor-UWB/product-ui/tests/run_tests.sh --with-live-broker   # + broker MQTT real en loopback (requiere: pip install amqtt paho-mqtt)
```

El runner nunca se salta nada en silencio: sin el flag o sin node/Chrome
lo dice explícitamente. Incluye `test_ui_browser.mjs` (Chrome headless real
a 390x844 por CDP, sin puppeteer: banner visible y sticky, sin scroll
horizontal, SIN_DATOS ≠ quietud, ocupación sin confirmar). Estado en
sandbox 2026-10-31: todos los bancos verdes.
