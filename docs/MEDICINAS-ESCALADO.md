# Escalado de medicinas sin confirmar

Estado: 2026-12-13. Cableado extremo a extremo **tras flag, apagado por
defecto** (migración 027). Nada de esto avisa a nadie hasta que un admin
de la familia lo enciende para un mayor concreto.

## El hueco que cierra

La política existía sin llamador: `MedEscalation` (kiosco) decidía
reaviso a los 30 min y aviso a la familia a los 60, y `MedConfirmPolicy`
(Familia) ofrecía ventanas de 30/60/120, pero nadie ejecutaba la
decisión: una toma sin confirmar no reavisaba ni llegaba a la familia
salvo que alguien abriera la app y mirara la pestaña Medicinas.

## Cómo funciona ahora

| Pieza | Dónde | Estado |
|---|---|---|
| Flag por mayor, apagado por defecto | `elders.med_escalation_enabled` (027), interruptor en Familia → Medicinas (Android e iOS) | nuevo |
| Ventana por toma 30/60/120 (defecto 60) | `elder_reminders.med_window_min` (027), selector en el editor de cada medicina (Android e iOS) | nuevo |
| Decisión pura | `MedEscalation.decide(min, confirmada, snooze, yaAvisada, ventana)` | existía, gana ventana |
| Ejecutor | `MedEscalationRunner.tick()` desde el tick de 30 s de `LazarilloCoreService` | nuevo |
| Reaviso a los 30 min | la pantalla de confirmación de siempre (`ReminderActivity`) | existía |
| Aviso a la familia | evento `medicina/sin_confirmar` en el `AlertEngine` de siempre (AVISO) → cola → `elder_alert_messages` → sondeo de Familia Android (60 s/5 min), refresco de Avisos en Familia iOS + webhook/ntfy si el aprovisionamiento lo configuró | vía existente, sin canal nuevo |
| Re-escalado si nadie acusa | escalado AVISO de siempre (+30 s pantalla, +15,5 min familia 1+2) y claim en BD de la 022/025 (+15 min) | existía |
| Confirmación tardía | cierra la misma alerta («ya confirmó su medicina») desde `ReminderActivity` y como respaldo en el tick | nuevo |
| Caducidad | pasadas 6 h sin confirmar, la alerta se cierra por antigüedad, nunca como si se la hubiera tomado; nunca se escala tarde | nuevo |

Reglas:

- Una toma = una fila `elder_reminders` (una hora). Cada toma confirma y
  escala por separado; la clave de ocurrencia es `id|fecha|hora`, la
  misma de `MedConfirmPolicy`, y la alerta se deduplica por regla
  `medicina:<clave>` en el motor y por etapa persistida en el móvil
  (reaviso/aviso/cierre): un reinicio no repite ni duplica.
- Con ventana de 30 no hay reaviso previo: a los 30 toca directamente el
  aviso a la familia. Con 60/120 el reaviso es a los 30.
- «Avísame en 15 minutos» suprime el reaviso, pero la ventana cuenta
  desde la hora de la toma: el snooze nunca retrasa a la familia.
- Alarmas de despertar y avisos de ayunas nunca escalan: no son tomas.
- Una toma de las 23:00 con ventana de 120 escala a la 01:00 (la
  ocurrencia es la más reciente vencida, también la de ayer).
- Nunca CRITICO, nunca 112 ni teleasistencia por una medicina sin
  confirmar: el texto dice «puede que se la haya tomado y no lo haya
  marcado; conviene llamarle», porque eso es lo que se sabe.
- El push real sigue tras `PUSH_REAL_CHANNEL` (apagado, ver
  `docs/CANAL-AVISO-REAL.md`): hoy el aviso llega por sondeo de Familia
  Android, al refrescar Avisos en Familia iOS y, si está configurado,
  webhook/ntfy. Ninguna de las dos apps recibe push real todavía.
- Paridad iOS (Familia): medicinas a varias horas con las mismas
  reglas que Android (`MedTimes.swift`, espejo de `MedTimes.java`:
  máximo 6 horas por medicina contando las filas que ya tenga, hueco
  de 120 min entre tomas, ayunas una sola hora, «Copiar a otra hora»
  y «También a las…»), ventana 30/60/120 por toma
  (`MedConfirmPolicy.swift`) e interruptor del flag en Medicinas,
  solo con la 027 en la nube y el mayor en vivo, como en Android. El
  estado de cada fila usa su ventana: dentro de ella «Pendiente de
  confirmar», pasada ella «Sin confirmar»; ayunas no lleva píldora.

## Seguridad (027)

- Solo un admin de la familia enciende el flag o cambia la ventana
  (políticas de la 004). El device lee el flag en su sync; no puede
  encendérselo ni apagárselo, y el guard de la 020 ya le impedía tocar
  columnas que no sean `confirmed_date` (la ventana incluida).
- Orden de despliegue: aplicar la 027 antes de actualizar las apps
  (los `select` explícitos de `elders` ya piden la columna del flag y
  los guardados de medicinas ya mandan la ventana; sin la 027, la nube
  rechaza esas lecturas/guardados y el escalado queda apagado).

## Qué sigue sin estar probado (honesto)

- Sin móvil real ni Supabase real: código + tests locales (SQL en
  Postgres local, cadena 001-027 y reaplicación; política espejada en
  local por falta de JDK, JUnit/Robolectric escritos para CI).
- iOS sin compilar ni ejecutar (sin macOS/Xcode aquí): verificación
  estática del proyecto y espejo de los vectores de Android en
  `MedTimesTests`/`MedConfirmPolicyTests`, escritos para CI/macOS.
  iPhone real contra Supabase con la 027 sigue sin probar.
- La entrega real depende del sondeo de Familia (batería/Doze) y de que
  el móvil del mayor esté encendido y con cobertura: si está apagado
  durante toda la ventana y más de 6 h, no se escala tarde.
- Encender el flag para la primera familia, y con qué ventana por
  defecto en su caso, es decisión de piloto de Nicolás/familia.
