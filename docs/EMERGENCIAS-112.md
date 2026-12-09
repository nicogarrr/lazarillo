# Emergencias y 112: límites, flujo seguro y Fase 6

Estado: 2026-12-09, HEAD `22852e00`. Este documento es **DISEÑO** y contiene
una auditoría del flujo actual. No hay llamada automática al 112, no hay
acuerdo con el 112 ni con una central de teleasistencia y no hay validación
legal. En este HEAD el 112 es una etiqueta SIMULADA y está apagado por defecto.

Etiquetas: **MEDIDO** (ejecución o campaña con alcance declarado), **SIMULADO**
(datos o sistema simulado detrás), **DISEÑO** (escrito, no ejecutado contra el
sistema real), **NO PROBADO** (sin evidencia suficiente).

Documentos hermanos: [SALUD.md](SALUD.md) (qué se mide),
[TUNEL_VIENTO.md](TUNEL_VIENTO.md) (cómo se prueba),
[MERCADO.md](MERCADO.md) (fuentes y regulación), [ROADMAP.md](ROADMAP.md)
(workstream y fases) y [PRODUCTO_ESTADO.md](PRODUCTO_ESTADO.md) (estado del
producto).

## 1. Qué es el 112 y qué no es

El 112 es el número único europeo de emergencias. Es un servicio público,
gratuito, que atiende emergencias y moviliza a los servicios competentes
(sanitarios, policía, bomberos o protección civil según el caso). No es una
línea de información, no es teleasistencia y no es un centro de acompañamiento.

| Concepto | Qué es | Qué no es |
|---|---|---|
| 112 | Número público de emergencias; una persona llama y habla con un operador | Una app, un servicio de teleasistencia ni una central privada |
| Teleasistencia | Servicio con central, protocolos y contacto; público o privado | El 112; no moviliza por sí solo los recursos de emergencia |
| ES-Alert | Sistema de alertas públicas por cell broadcast del operador | Una app, una llamada ni un botón del móvil |
| App Lazarillo | Capa de accesibilidad, familia y sensores | Un servicio de emergencia ni un sustituto del 112 |

Consecuencias:

- La app no recibe la llamada ni el parte del 112. Solo puede abrir el marcador
  para que la persona llame.
- El 112 no sabe que la app detectó una caída si nadie llama. No se puede decir
  "el 112 ha sido avisado" si no hubo una llamada humana.
- Una teleasistencia contratada puede ser un canal complementario, pero no se
  confunde con el 112 ni se promete que el 112 esté conectado a la app.
- ES-Alert es cell broadcast: no se integra en una app normal ni se usa para
  pedir ayuda individual.

## 2. Límites de Android

Una app Android normal **no puede llamar automáticamente al 112**. Las llamadas
de emergencia están protegidas por la plataforma y el OEM; no basta con pedir
`CALL_PHONE` ni con ser una app instalada. El camino legítimo para una app
normal es abrir el marcador con `ACTION_DIAL` y que la persona pulse llamar.

| Mecanismo | Qué hace | ¿Vale para 112 en una app normal? | Uso en Lazarillo |
|---|---|---|---|
| `ACTION_DIAL` | Abre el marcador con el número escrito; la persona confirma | Sí, es el camino seguro | Botón manual "LLAMAR AL 112" |
| `ACTION_CALL` | Intenta iniciar la llamada; requiere permiso y puede ser bloqueado | No es una vía legítima ni garantizada para 112 | Solo para llamadas normales, nunca para 112 |
| `TelecomManager.placeCall` | Pide al sistema iniciar una llamada; depende del rol de dialer y del OEM | No para auto-112 sin integración de sistema | No se usa para el 112; el botón usa `dialOnly` |
| Rol de dialer / OEM / asistente | Integración de sistema con privilegios | Solo con certificación, acuerdo y control del fabricante | Fuera del alcance actual; Fase 6 |
| Llamada automática desde una app | No existe como vía estándar para terceros | No | Prohibida en el diseño actual |

Corregido en este cambio (2026-12-09): el botón `LLAMAR AL 112` de
`SosActivity` usa `TelecomHelper.dialOnly(..., "112")`
(`apps/lazarilloos/src/org/lazarillo/os/SosActivity.java`). Ese helper abre el
marcador con `ACTION_DIAL` y no intenta iniciar la llamada
(`apps/lazarilloos/src/org/lazarillo/os/TelecomHelper.java`).

Además hay una **guarda dura** en `TelecomHelper.placeDirectCall`: si el número
es de emergencia (112, 061, 062, 080, 085, 091 o 092), no usa
`TelecomManager.placeCall` ni `ACTION_CALL`; degrada a `dialOnly` y abre el
marcador. Un futuro camino que llame por error a `placeDirectCall("112")` no
puede iniciar la llamada. Esa guarda la comprueba
`scripts/check_112_guard.py` (estático, ejecutado en local: **verde**), que
falla si el 112 aparece junto a `ACTION_CALL`/`placeCall` o si
`SosActivity`/`TelecomHelper` pierden el camino `ACTION_DIAL`.

El test `TelecomHelperTest.placeDirectCallFor112DegradesToDialAndNeverActionCall`
está escrito (`apps/lazarilloos/tests/src/org/lazarillo/os/TelecomHelperTest.java`),
pero **NO SE HA EJECUTADO** aquí: no hay SDK de Android ni emulador en este
entorno. Queda probarlo en un móvil real; el 112 sigue siendo manual y
simulado.

Otras restricciones:

- Android puede restringir actividad en segundo plano, servicios y llamadas;
  una promesa de "siempre avisa" no es verificable sin probar el OEM concreto.
- El kiosk/Device Owner no convierte a la app en servicio de emergencia.
- Las políticas de Google Play y las buenas prácticas de accesibilidad deben
  revisarse antes de publicar una app que se presente como servicio de
  emergencia o que inicie llamadas sin confirmación.
- El 112 puede funcionar sin saldo o sin datos móviles, pero eso depende de la
  red, la SIM y el país; no se usa como argumento de diseño ni se promete.

## 3. Flujo seguro

El flujo objetivo separa **detección**, **aviso a la familia** y **llamada
manual al 112**. Ninguna etapa llama sola al 112.

```
detección candidata
   -> pre-alarma con cancelación (25 s de diseño)
   -> alarma local (sonido/vibración/pantalla)
   -> cascada familiar con acuse y timeout
   -> si no hay acuse o la persona lo pide: botón "LLAMAR AL 112"
   -> ACTION_DIAL con 112 escrito
   -> la persona pulsa llamar y habla
   -> registro del evento y revisión posterior
```

| Etapa | Qué hace | Qué no hace | Estado |
|---|---|---|---|
| Detección | Marca un evento CANDIDATO (caída, SOS, inmovilidad) | No diagnostica ni confirma una caída real | **SIMULADO** en app/emu; sin caídas reales |
| Pre-alarma | Da 25 s para cancelar antes de avisar | No llama al 112 ni promete atención | **DISEÑO**; temporizador del motor, sin calibrar |
| Alarma local | Avisa a la persona y a quien esté cerca | No sustituye una llamada | Implementada como app; **NO PROBADA** en móvil real |
| Cascada familiar | Avisa a familia 1/2/3 con acuse y timeout | No garantiza que alguien conteste | **SIMULADO**; sin canal real ni push |
| Teleasistencia | Último escalón si hay número guardado | No es el 112 ni una central propia | **DISEÑO**; etiqueta simbólica, ~600 s sin calibrar |
| Botón 112 | Abre el marcador con 112 | No inicia la llamada ni avisa solo | Implementado con `ACTION_DIAL`; test escrito y **NO EJECUTADO**; **NO PROBADO** en móvil real |
| Guion | Muestra qué decir al operador | No sustituye la conversación | **DISEÑO** |
| Registro | Guarda el evento y el resultado declarado | No certifica que el 112 atendió | **SIMULADO** |

### 3.1 Pre-alarma y cancelación

La pre-alarma existe para evitar avisos por falsos positivos y para dar control
a la persona. Debe ser visible, audible y cancelable con un gesto claro; si se
cancela, no se envía el aviso. Si no se cancela, se activa la cascada. El valor
de 25 s es una propuesta de diseño, no un resultado: se ajusta con FPR, latencia
y usabilidad, y no se usa para justificar auto-112.

La app actual tiene un flujo SOS con cuenta atrás y cancelación, pero el aviso
en segundo plano y la recreación no están probados en móvil real. El motor
`AlertEngine` tiene un perfil `simultaneo112` con pre-alarma de 25 s, inmovilidad
de 60 s y repetición de 600 s, pero **ningún escalado por defecto usa el rol
112** y todo es SIMULADO.

### 3.2 Cascada familiar

La cascada es una secuencia de contactos con canal, timeout y acuse. En este
HEAD los destinatarios son etiquetas simbólicas; la app Familia solo recibe
mientras está viva y no hay push/FCM. Por tanto, la cascada es **DISEÑO** hasta
que exista un canal real autorizado con acuse y resolución.

| Nivel | Destinatario | Canal previsto | Timeout / acuse | Si no hay acuse |
|---|---|---|---|---|
| 1 | Familia 1 | Push/canal real (no existe) | Diseño; medir | Pasa a familia 2 |
| 2 | Familia 2 | Push/canal real (no existe) | Diseño; medir | Pasa a familia 3 |
| 3 | Familia 3 | Push/canal real (no existe) | Diseño; medir | Muestra botón 112 manual |
| 4 | Teleasistencia | Llamada manual al número guardado | Diseño; ~600 s sin calibrar | La persona decide |
| 5 | 112 | Solo botón manual con `ACTION_DIAL` | La persona llama | No hay auto-112 |

Reglas:

- El acuse debe registrar quién, cuándo y desde qué dispositivo; sin acuse no
  se puede decir que la familia "ha recibido" el aviso.
- La cascada no debe bloquear el botón 112 manual; la persona siempre puede
  llamar antes.
- Los contactos deben consentir y poder darse de baja; no se comparten datos de
  salud más allá de lo necesario.
- Si la persona tiene teleasistencia pública o privada, se puede incluir como
  canal complementario, pero no se presenta como 112 ni como central propia.
- La cascada no sustituye al 112 ni garantiza respuesta; es coordinación
  familiar.

### 3.3 Botón y guion del 112

El botón debe ser grande, visible y con confirmación. Al pulsarlo se abre el
marcador con `112` escrito; la persona pulsa llamar. La app no llama sola.

Guion en pantalla (texto grande, sin diagnóstico):

| Campo | Ejemplo | Para qué |
|---|---|---|
| Quién soy | Nombre y apellidos | Identificación |
| Dónde estoy | Dirección completa, piso, puerta, referencia | Localización |
| Qué ha pasado | "Me he caído", "no puedo levantarme", "me falta el aire" | Motivo |
| Estado | "Estoy consciente", "respiro", "estoy solo/a" | Prioridad |
| Edad | Años | Contexto |
| Teléfono | Número de contacto | Retorno |
| Acceso | Portal, ascensor, llaves, persona que abre | Entrada de ayuda |
| Instrucción | "No cuelgue hasta que se lo digan" | Seguridad |

El guion no es consejo médico. No se debe indicar a la persona que tome o deje
medicación, ni que se mueva, salvo que el operador del 112 lo indique.

## 4. Auto-112: Fase 6, no ahora

El auto-112 es una capacidad de sistema/OEM o de una plataforma certificada,
con acuerdo y cobertura legal. No se activa en este HEAD ni en la Fase 5. La
Fase 5 cubre exterior y **112 manual**; el auto-112 se separa como **Fase 6** y
solo se abre si se cumplen todas las puertas.

| Puerta | Qué exige | Evidencia necesaria |
|---|---|---|
| Legal | Dictamen sobre llamada automática, consentimiento, responsabilidad y datos | Informe jurídico y decisión escrita |
| Acuerdo | Convenio con el servicio de emergencias o plataforma certificada | Contrato/acuerdo y protocolo operativo |
| Sistema | Integración OEM/sistema o certificación de plataforma | Documentación del fabricante y pruebas |
| Seguro | Cobertura para falsos positivos y daños | Póliza y límites |
| FPR | Tasa de falsos positivos y latencia aceptables con ADL y caídas | Campaña HIL/campo y revisión clínica |
| Privacidad | DPIA, base legal, retención y minimización | DPIA aprobada |
| Control | Botón de apagado, cancelación, auditoría y revisión post-incidente | Pruebas y registro |
| Operación | Turnos, escalado, formación y mantenimiento | Procedimiento y simulacros |

Sin estas puertas, el auto-112 no se diseña, no se promete y no se simula como
si existiera. El perfil `simultaneo112` del motor es una etiqueta SIMULADO, no
una llamada.

## 5. Regulación

| Norma | Qué aplica al 112 y al producto | Consecuencia |
|---|---|---|
| MDR (UE) 2017/745 | Si la detección de caída o el aviso se presenta como prevención o monitorización médica | Producto sanitario, evaluación clínica y marcado CE médico; el 112 no sustituye ese proceso |
| RED (UE) 2014/53/EU | Radio de la pastilla, balizas y kit | Evaluación de radio, marcado CE y documentación técnica |
| GPSR (UE) 2023/988 | Seguridad del producto de consumo | Evaluación de riesgos, trazabilidad, instrucciones, incidentes y retirada |
| CRA (UE) 2024/2847 | Ciberseguridad de productos con elementos digitales | Gestión de vulnerabilidades, actualizaciones y documentación; ver calendario |
| GDPR (UE) 2016/679 | Datos de salud, ubicación y contactos | Base legal, minimización, DPIA, derechos y seguridad |
| Normativa de emergencias | Uso del 112 y de los servicios públicos | No se presume afiliación ni acuerdo; cualquier integración exige convenio |

### 5.1 Kit frente a producto montado

Vender un kit de módulos no elimina las obligaciones de producto: el
fabricante/importador debe declarar uso previsto, seguridad, compatibilidad,
trazabilidad, instrucciones y evaluación de riesgos. Un producto montado añade
responsabilidad de ensamblaje, garantía y soporte. La frontera exacta depende de
quién comercializa, con qué marca y con qué promesa; requiere revisión legal.

Nada de esto convierte a Lazarillo en servicio de emergencia. La marca y la
publicidad no deben insinuar que el 112 está integrado, que la app "avisa al
112" o que hay una central 24 h.

## 6. Criterios de salida

| Fase | Trabajo | Criterio de salida |
|---|---|---|
| P0 | Corregir el botón 112 a `ACTION_DIAL`; guion; cascada diseñada; etiquetas; revisión legal inicial | Inspección de código y test escrito (no ejecutado aquí) demuestran que el 112 solo abre el marcador; ningún camino automático usa 112; el guion y la cascada están escritos; el 112 sigue apagado por defecto y etiquetado SIMULADO; revisión legal registrada |
| P1 | Probar en móvil real y con canal familiar autorizado; simulacro con consentimiento | En un móvil real, el botón abre el marcador con 112 y no llama solo; la cascada real entrega, acusa y resuelve; simulacro sin llamar al 112; DPIA, seguro y revisión legal; incidentes y tiempos registrados |
| P2 | Teleasistencia de partner y producto montado | Acuerdo con central, protocolo, formación, garantía y soporte; el 112 manual sigue siendo el único camino de emergencia pública; sin promesa de auto-112 |
| Fase 6 | Auto-112 | Todas las puertas de la sección 4 cumplidas y auditadas; si falta una, no se activa |

Reglas:

- Nunca se prueba llamando al 112 real. Se prueba que se abre el marcador y se
  simula la conversación.
- Un test de app no es una llamada real; un simulacro no es una emergencia.
- Si la persona no puede hablar, el botón 112 manual no basta: hace falta un
  canal de teleasistencia o un acuerdo, y eso es otro producto.
- Si no hay acuerdo legal, el 112 se queda en manual y la app no afirma lo
  contrario.

## 7. Qué no prometer

- No prometer llamada automática al 112.
- No prometer que el 112 recibe la ubicación, la caída o el estado de la app.
- No prometer central 24 h, operador propio ni teleasistencia.
- No prometer que el 112 siempre contesta, siempre llega o siempre entiende.
- No prometer que el botón funciona sin red, sin SIM o sin batería.
- No prometer que ES-Alert avisa a la familia.
- No prometer que un kit o una app sustituyen al 112 o a la teleasistencia.
- No usar el 112 como argumento comercial sin acuerdo y revisión legal.

## 8. Enlaces

- [Túnel de viento](TUNEL_VIENTO.md): cómo se prueba la detección y la cascada.
- [Salud](SALUD.md): qué métricas son bienestar y cuáles son MDR.
- [Mercado](MERCADO.md): fuentes de 112, MDR, GDPR y AI Act.
- [Roadmap](ROADMAP.md): workstream de 112 y Fase 6.
- [Estado del producto](PRODUCTO_ESTADO.md): estado de la app y del motor.
- [Hardware](../hardware/): pastilla, balizas y kit (diseño de referencia, sin prototipo construido).
