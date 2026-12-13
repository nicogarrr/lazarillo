# Protocolo de validación: placa, móvil y Supabase

Estado: protocolo **escrito y listo para ejecutar**, 2026-12-13. Ninguna fase
de este documento se ha ejecutado todavía contra hardware, móvil ni Supabase
reales del HEAD actual. Un PASS en host, emulador, túnel de viento o
PostgreSQL local **no** cuenta como PASS de este protocolo: cada fase exige
su evidencia física o desplegada, registrada con la plantilla del final.

Objetivo: pasar de «prototipo probado en host» a «piloto familiar defendible»
sin inflar la evidencia. Las tres patas (placa UWB/CSI, móvil del mayor +
app Familia, Supabase real) se validan por separado y luego juntas; el
piloto con un mayor real exige las tres en verde **y** el canal de aviso
real con acuse. Hasta entonces todo aviso sigue etiquetado SIMULADO.

Reglas de oro:

- **Parada de seguridad inmediata** (cualquier fase): un aviso de ayuda que
  no llega, una fuga entre familias, el kiosco escapable por el mayor, o
  datos de salud inventados en pantalla. Se para, se registra y no se
  sigue «a ver si en la siguiente sale».
- Cada medida lleva: commit exacto, versión de firmware/APK, fecha, quién
  mide y datos crudos guardados (CSV/log/captura), no solo el resumen.
- Lo que no se mida se escribe NO PROBADO. No se extrapola del TFG 2025
  (5 anclas + 1 tag, futsal, P95 27,6 cm) al montaje actual.

## Fase A — Placa: UWB (y CSI si entra)

Montaje: 6 anclas + 1 tag DW3000 del HEAD, firmware identificado por hash,
sala real de vivienda (no pista), anclas a ≥2 alturas si se mide `z`.

| Prueba | Cómo | Pasa si | No pasa si |
|---|---|---|---|
| A1 Arranque y enlace | Encender las 7 placas 10 veces | 10/10 enlazan sin intervención, ≤60 s a primera posición | Alguna placa exige reflash/reset manual |
| A2 Rejilla de verdad-terreno (E1 TFM) | ≥20 puntos medidos con láser/cinta, 3 repeticiones, tag quieto 30 s/punto | RMSE xy ≤30 cm y P95 xy ≤50 cm; disponibilidad ≥95 % | P95 >50 cm o disponibilidad <95 % |
| A3 Altura `z` (E3c TFM) | Tag a 0,5 / 1,0 / 1,5 m en ≥6 puntos | Error z medio ≤40 cm sin sesgo sistemático >20 cm | z inusable: se declara 2D y `z` sale del producto |
| A4 NLOS (E2 TFM) | Persona y mueble bloqueando, puerta cerrada entre tag y 2 anclas | Degradación P95 ≤2× la de A2, sin posiciones «teletransportadas» >2 m | Saltos >2 m sin marca de baja confianza |
| A5 Pérdida de anclas | Apagar 1 y luego 2 anclas en marcha | Sigue posicionando con degradación declarada; al volver, recupera ≤30 s | Se congela en la última posición como si fuera actual |
| A6 Cadencia y latencia | 10 min caminando, log MQTT con timestamps | ≥10 Hz sostenidos por tag; latencia extremo a extremo P95 ≤500 ms | <10 Hz o P95 >500 ms |
| A7 Soak | 72 h encendido en la sala | Sin cuelgues; disponibilidad ≥95 %; deriva en punto fijo ≤20 cm | Reinicios, fuga de memoria o deriva creciente |
| A8 CSI (solo si se activa) | Presencia/movimiento en la misma sala, 20 entradas/salidas | F1 presencia ≥0,90 y latencia ≤5 s; nunca suprime una alarma UWB | F1 <0,90: CSI queda advisory apagado |

Evidencia: CSV crudos + script de análisis versionado + foto del montaje
con alturas de ancla. Sin CSV no hay A2/A3 aunque «se veía bien».

## Fase B — Móvil del mayor (kiosco) y app Familia

Dispositivos: el móvil Android barato objetivo (modelo y ROM anotados) como
Device Owner, y un Android de familia. iOS queda fuera hasta compilar y
probar en un iPhone real (hoy SIN COMPILAR aquí).

| Prueba | Cómo | Pasa si | No pasa si |
|---|---|---|---|
| B1 Provisionado | Instalación desde cero siguiendo la guía, cronometrado, sin ayuda del autor | ≤30 min y kiosco activo al primer arranque | Hace falta tocar SQL, ADB a mano o saber trucos no escritos |
| B2 Escape del kiosco | 15 min intentando salir: gestos, notificaciones, ajustes, llamadas entrantes, reinicio | Sin salida a ajustes/launcher; tras reinicio vuelve solo al kiosco | Cualquier escape reproducible |
| B3 AYUDA/SOS | Pulsar AYUDA 10 veces en contextos distintos (bloqueado, en llamada, sin cobertura) | 10/10 registran el aviso y la cuenta atrás/cancelación se entiende | Algún toque se pierde o la cancelación confunde |
| B4 Medicinas y agenda | 7 días de recordatorios reales con confirmación | ≥95 % a su hora ±2 min; confirmación/escalado llegan a Familia | Recordatorios perdidos sin aviso a la familia |
| B5 Accesibilidad mayor | Letra del sistema al máximo, TalkBack en Familia, brillo bajo, una mano | Texto legible sin recortes en home/AYUDA/medicinas; TalkBack nombra cada acción | Recortes que ocultan la acción principal |
| B6 Batería y calor | 48 h de uso normal con cargador nocturno | Llega a la noche con ≥20 %; sin apagados térmicos | Muere antes de la noche o se apaga solo |
| B7 Sin red | Modo avión 4 h y vuelta | El kiosco sigue útil (llamar local, medicinas); al volver sincroniza sin duplicar | Pantalla muerta, datos duplicados o avisos reenviados |
| B8 Onboarding familia | Persona nueva, sin explicación previa, desde la app recién instalada | Llega a «mayor dado de alta y móvil enlazado» siguiendo la tarjeta de primeros pasos | Necesita que le digan dónde está escondido cada paso |

Evidencia: vídeo o capturas por prueba, modelo/ROM, versión de APK y
commit. B2 y B3 son bloqueantes: un fallo ahí es no-paso del piloto
aunque el resto brille.

## Fase C — Supabase real desplegado

Proyecto Supabase real (no local), migraciones 001-024 aplicadas en orden
—ojo: hay dos `022` (escalado y volumen remoto); el orden de aplicación
debe quedar registrado—, Edge Functions desplegadas y secrets fuera del repo.

| Prueba | Cómo | Pasa si | No pasa si |
|---|---|---|---|
| C1 Migraciones | Aplicar 001-024 sobre proyecto vacío y repetir el banco SQL | Todas aplican; tests SQL en verde contra el proyecto real | Una migración exige retoques manuales no versionados |
| C2 Aislamiento RLS | Dos familias reales; cada una intenta leer/escribir datos de la otra (API, no SQL directo) | 0 filas ajenas visibles; escrituras ajenas rechazadas | Una sola fila ajena: parada de seguridad |
| C3 Device por mayor | Canjear código de device, reusarlo, caducarlo, revocar | Un solo device por mayor; código de un solo uso; revocación efectiva ≤5 min | Dos devices activos o código reutilizable |
| C4 Invitaciones | Invitar, unirse con código, rotar, expulsar | Viewer no ve `invite_code` ni tokens (024); expulsado pierde acceso ≤5 min | El código o tokens APNs se filtran por la API |
| C5 Fotos | Subir foto de contacto desde Familia y verla en el kiosco | Llega ≤5 min; bucket privado (URL sin firmar no abre) | Foto accesible sin auth o no llega |
| C6 Avisos extremo a extremo | AYUDA en el kiosco → fila → Familia confirma Voy/Llamo/No puedo | Visible en Familia ≤60 s con acuse registrado; sin duplicados al reintentar | Aviso perdido o duplicado |
| C7 Canal real (cuando exista) | Push/SMS real a un familiar con la app cerrada | Llega ≤60 s en ≥9/10 intentos y el acuse cierra el escalado | Sin canal real no hay piloto: sigue SIMULADO |
| C8 GDPR | Exportar y borrar una familia de prueba | Export completo; borrado sin filas huérfanas ni fotos en bucket | Quedan datos personales tras el borrado |
| C9 Coste y límites | 30 días de telemetría de un mayor | Dentro del plan elegido con margen ≥2× | El piloto quema el plan o toca rate limits |

Evidencia: proyecto y región anotados (sin claves), salida del banco SQL,
y peticiones API de C2/C4 guardadas como registro. Ninguna clave, token ni
`invite_code` real entra en el repo ni en el informe.

## Fase D — Piloto familiar (solo con A+B+C en verde)

- 1 mayor, 2 familiares, 14 días, con teleasistencia/teléfono de siempre
  en paralelo: Lazarillo **no** es el único canal durante el piloto.
- Métricas diarias: avisos generados/entregados/acusados, falsas alarmas,
  medicinas confirmadas, caídas de red/batería, y «¿lo ha usado hoy?».
- Pasa si: 0 avisos de ayuda perdidos, ≥90 % de medicinas confirmadas o
  escaladas, ≤1 falsa alarma/día de media y el mayor no pide que se lo
  quiten. No pasa si aparece cualquier parada de seguridad.
- Cierre: entrevista al mayor y a la familia registrada por escrito; lo
  que no guste se anota como requisito, no como anécdota.

## Plantilla de registro (una por prueba)

```text
Prueba: A2            Fecha: ____  Quién mide: ____
Commit: ____          Firmware/APK: ____  Dispositivo/sala: ____
Datos crudos: ruta o enlace al CSV/log/captura
Resultado: PASA / NO PASA   Métrica: ____  Umbral: ____
Notas y límites: qué no cubre esta medida
```

## Re-puntuación honesta (2026-12-13, sin hardware)

Escala 0-1 del frente producto/UX/docs/validación. La nota de piloto
(0,35) no sube por escribir este protocolo: sube cuando las fases se
ejecutan con evidencia.

| Dimensión | Nota | Por qué |
|---|---|---|
| Producto/UX kiosco+Familia | 0,62 | Flujos completos en host y accesibilidad mejorada (letra del sistema, TalkBack, onboarding guiado); sin móvil real ni mayor real |
| Docs | 0,70 | README y estado al día a 13-dic; quedan documentos históricos que contradicen y hay que podar |
| Validación ejecutada | 0,20 | Solo host/simulación/local; placa, móvil y Supabase reales sin ejecutar |
| **Frente (media ponderada)** | **0,60 → 0,63** | Sube por accesibilidad/onboarding/docs/protocolo, no por evidencia nueva |
| Piloto | **0,35 (sin cambio)** | Techo sin hardware: sin A+B+C ejecutadas no hay piloto defendible, por bueno que sea el código |

Techo sin hardware de este frente: ~0,65. Para pasar de ahí hacen falta,
en orden: B1-B3 en el móvil objetivo, C1-C6 en Supabase real y A1-A2 en
placa. Cada fase en verde mueve la nota de piloto; el papel, no.
