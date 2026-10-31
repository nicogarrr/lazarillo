# Motor de politica de alertas a personas (brecha 6)

**SIMULADO / DISENO. Sin hardware, sin validacion clinica, sin envio real.
NO PROBADO en hardware. Coste 0 EUR (stdlib).**

Cierra la brecha 6 de `docs/PRODUCTO_ESTADO.md` ("alarm policy and human
handoff"): dado un evento de una capa de origen (eldercare, baseline UWB),
decide que merece mensaje a personas, con que nivel, texto y escalado, y lo
entrega a una **cola local SIMULADA**. Nada aqui abre sockets, publica MQTT,
toca Home Assistant ni contacta con nadie. Los destinatarios son etiquetas
simbolicas (`cuidador-1`); telefonos, emails o URLs reales se rechazan en
configuracion y en canal. El canal real (WhatsApp/HA/...) es otra decision
pendiente de Nico; este motor solo habla `sim_queue`.

## Contrato de interfaz

```python
import policy          # alerts/ en sys.path (modulos planos, estilo repo)
m = policy.MotorAlertas(config, canal=None)   # canal por defecto: ColaSimulada()
msgs = m.procesar(evento, t)   # traga un evento de origen; encola mensajes
m.ack(alerta_id, t, quien)     # acuse de recibo explicito (frena escalado)
msgs = m.tick(t)               # escalados sin acuse, diferidos y caducidad TTL
m.abiertas(); m.historial; m.contadores
```

**Eventos de entrada** (dict; `t` y `evidence_t` en segundos, reloj
monotono externo; el motor nunca lee el reloj del sistema):

- `{'source': 'eldercare', 'type': ..., 'tag': ..., 'evidence_t': ...}`
  con `type` en `vigilancia | aviso | resuelto | no_datos | datos_ok |
  tag_no_puesto_sospecha` (los eventos que emite `eldercare/rules.py`) y
  opcionales `zone`, `still_s`, `gap_s`, `csi` (hint), `label`.
  Contrato: `fall` debe ser `'NOT_INFERRED'` o no venir; cualquier otro
  valor se rechaza (el motor no infiere caidas).
- `{'source': 'baseline_uwb', 'state': ..., 'tag': ..., 'evidence_t': ...}`
  con `state` en `candidate | confirmed_down | normal` (los estados del
  baseline de `modules/imu/fusion_imu_uwb.py`).

**Salida**: mensajes en la cola simulada
`{alerta_id, canal: 'sim_queue', nivel, accion, destinatarios, texto, t,
certeza, prioridad_csi, fall, evidencia}`; `textos.validar_texto` garantiza
marca SIMULADO y ausencia de claims clinicos. Con `ColaSimulada(ruta)` se
vuelca ademas a JSONL local.

**Config** (todo con defectos [SUPUESTO], a calibrar con el protocolo de
capturas): `recipients` (rol -> etiquetas; OBLIGATORIO para encolar),
`personas` (tag -> alias; nunca se adivina identidad), `zone_names`,
`max_evidence_age_s` (30), `ttl_s` (3600), `cooldown_watch_s` (1800, solo
VIGILANCIA/INFO), `rate_limit` (3/clave/h y 20/global/h; nunca frena
AVISO/CRITICO), `escalation` (AVISO: reaviso a los 900 s al grupo;
CRITICO: 120 s y 300 s + repite cada 600 s hasta acuse).

## Invariantes (testeadas)

- **CSI prioriza, NUNCA suprime** [medido real lotes 37/43]: el hint solo
  cambia la frase de prioridad; no hay ruta de codigo que cierre o baje un
  aviso por CSI.
- **Candidato != observado**: `candidate` se anuncia "en verificacion
  automatica" (VIGILANCIA suave); `confirmed_down` sube la MISMA alerta a
  CRITICO como salida de algoritmo "SIN confirmacion humana"; `normal`
  la DESCARTA (candidato) o RESUELVE (confirmado).
- **AVISO/CRITICO nunca se enfrian ni se limitan**; cooldown y rate-limit
  solo acotan VIGILANCIA/INFO (anti tormenta). Un mensaje en cooldown se
  DIFIERE (el aviso existe y se ve en `abiertas()`), no se pierde.
- **Frescura**: evidencia mas vieja que `max_evidence_age_s` o del futuro
  se rechaza (contador `stale`). Silencio de la fuente > `ttl_s` cierra la
  alerta como EXPIRADA con mensaje de DISPOSITIVO ("NO resuelto; no asumas
  que la persona esta bien"), nunca como mejoria.
- **Escalado obligatorio y solo sin acuse**: `ack(id, t, quien)` con
  etiqueta simbolica lo frena; el escalado nunca baja el nivel.
- **Sin destinatarios configurados no sale nada** (error en voz alta), y
  un destinatario con pinta de telefono/email/URL rompe la configuracion.
- **Sin claims clinicos**: `textos.PROHIBIDAS` bloquea lenguaje medico o de
  certificacion en cualquier texto, incluidos los personalizados.
- **Identidad nunca adivinada**: sin alias, "persona sin identificar (tag X)".
- `no_datos`/`tag_no_puesto` son avisos de DISPOSITIVO/anotacion (INFO),
  nunca de persona; el tag no puesto no suprime nada (experimento IMU off).

## Limites conocidos

- Sin `tick(t)` periodico no hay escalado ni caducidad: el servicio vivo
  (otro carril) debe llamarlo; el replay offline lo hace por evento.
- Niveles/umbrales por defecto = hipotesis [SUPUESTO]; falsos
  positivos/negativos reales solo con capturas en vivienda.
- Un tag = una persona; sin identidad propia mas alla del alias configurado.
- La palabra "verificar en persona o por telefono" es toda la guia de
  actuacion permitida: nada de triaje medico ni llamadas automaticas.

## Tests

```
python3 Indoor-UWB/alerts/tests/test_alerts_policy.py
```

46 tests (rc != 0 si falla algo); escribe
`Indoor-UWB/alerts/tests/results/alertas_resumen.txt` (determinista).
Incluye integracion con `eldercare/rules.py`: dia normal = 0 mensajes;
40 min en el aseo = VIGILANCIA + AVISO(subida) + resuelto.
