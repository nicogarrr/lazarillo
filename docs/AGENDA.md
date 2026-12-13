# Su agenda: contrato entre las apps de la familia, la nube y su móvil

Adaptado de AbueloOS v0.3.0 (`htsecurity/movil-abuelos`, MIT, commit
`0f4425b`, su `docs/AGENDA.md` y su migración `014_elder_events.sql`) al
modelo de LazarilloOs. Atribución en `NOTICE` y `LICENSES/AbueloOS-MIT.txt`.

Este documento manda para el móvil del mayor, las dos apps de la familia
(Android e iPhone) y la base de datos. Si algo no cuadra con el código, manda
este documento.

**Estado:** la migración `023_elder_events.sql` y su test
(`supabase/tests/test_023_elder_events.sql`) están en el repo. La pestaña
Agenda de familia Android ya existe (`AgendaScreen` + núcleo puro
`AgendaCore`: crear/cambiar/borrar con versión monótona y PATCH
condicionado, estado con acks/refusals, regla de texto §5 antes de
mandar) **con la cola offline de §4 cableada en Android e iOS** (`AgendaQueue`, núcleo
puro): sin red el cambio se guarda en el móvil de la familia, se enseña
como pendiente («aún no está en la nube y su móvil no la ve», nunca como
guardado) y se manda al volver la conexión con la misma condición de
`updated_at`; si choca, aviso que queda hasta leerlo y nunca se pisa;
rechazada por la nube sale de pendientes con el motivo; sin la 023 lo
pendiente se queda. Quedan como siguiente paso las borradas/refusals por
revisar de §4.
En su móvil la agenda ya existe tras **flag apagado por defecto**
(`agenda_enabled`, solo lo enciende la familia en el panel con PIN;
apagarlo borra las copias locales): descarga con la sesión `device`,
regla de texto §5 a 40 caracteres como la 023 y `AgendaCore` (el
quiosco admitía 80 en `AgendaRules` y se alineó a 40), tarjeta bajo el
reloj y pantalla AVISO con ENTENDIDO/REPÍTELO, avisos víspera/día con
voz, noche sin voz, reintentos +10/+30 con tope de 3 y acks/refusals
encolados sin cobertura. Con el flag apagado no se descarga, no sale
tarjeta, no se arma alarma y no se dice nada. Pendientes honestos: la
confirmación por voz «TOCA Y DI QUE SÍ» (regla cerrada probada en
`AgendaRules`, falta abrir el micrófono tras el toque con su permiso),
la validación en un móvil real Android 9-13 y en un iPhone (nada de
esto está probado en dispositivo). La pestaña Agenda de familia iOS
ya existe (`AgendaTab` + núcleo puro `AgendaCore`, espejo del de
Android: mismos vectores de id, regla §5, PATCH condicionado y
estado con acks/refusals; sin nube o sin 023 lo explica y no inventa
citas; con la cola offline de §4 espejo de Android: sin red o sin la
023 encola en el iPhone, se enseña pendiente y se manda al volver,
sin fingir guardado; escrita sin compilar, como el resto de iOS).
El volumen mínimo remoto es la migración `026` (nació como `022` y se renumeró: la `022` es el
escalado de avisos).

La familia apunta una cita, un cumpleaños o una visita. Su móvil le avisa la
víspera y el mismo día con una tarjeta bajo el reloj y en voz alta, y le
pide confirmación («ENTENDIDO» tocando o diciendo «sí» tras tocar el botón;
§7). Solo se enseñan, programan y dicen citas que la nube aceptó de un
**admin de su familia** (§2).

## 1. Piezas

| pieza | dónde |
|---|---|
| tablas, reglas y límites | `supabase/migrations/023_elder_events.sql` |
| prueba de las reglas y del RLS | `supabase/tests/test_023_elder_events.sql` (en `run_local_tests.sh`) |
| móvil: reglas, almacén, avisos, voz | `AgendaRules`/`AgendaStore`/`AgendaScheduler`/`AgendaActivity` tras flag apagado |
| familia Android: pestaña Agenda | `AgendaScreen`/`AgendaCore`/`AgendaQueue` (adaptado de AbueloOS) |
| familia iOS: pestaña Agenda | `AgendaTab`/`AgendaCore`/`AgendaQueue` (adaptado de AbueloOS) |

## 2. Autorización: Auth + RLS, nunca la clave anon

AbueloOS confiaba en la clave anon como contraseña de la familia y en una
firma HMAC con código de vinculación verificada solo en el móvil. **Eso no
se importa.** Lazarillo no tiene ese código compartido (su vinculación es el
device-claim de un solo uso, migraciones 010/012/015) y desde la 004 la
clave anon no lee ni escribe nada. La agenda sigue el modelo del resto de
tablas del mayor:

| quién | citas (`elder_events`) | acks y refusals |
|---|---|---|
| `admin` de la familia | lee, crea y cambia (borrar = tombstone) | solo lee |
| `viewer` de la familia | solo lee | solo lee |
| `device` (móvil asignado a ese mayor, 011) | solo lee las de su mayor | lee y escribe las de su mayor |
| otra familia / otro mayor | nada | nada |
| `anon` (clave del proyecto sin sesión) | nada: sin políticas ni privilegios | nada |

Consecuencias que las apps deben asumir:

- **Sin sesión de familia no hay agenda.** La app de familia escribe con la
  cuenta Auth de un admin; su móvil lee y sube acks con su cuenta `device`
  vinculada a ese mayor. Una cita que la nube no aceptó (RLS, regla de
  texto, tope) no existe para su móvil.
- **La familia no puede fingir estados.** Un ack o un refusal escrito por
  quien no es el móvil de ese mayor se salta en silencio en la base: «visto»
  y «confirmado» solo los puede decir su móvil.
- **No hay firma.** Sin código compartido no hay HMAC que verificar, y una
  firma inventada por la app no protegería nada. En su lugar, cada cita
  lleva una **versión monótona** (`version_at`, §3): una copia vieja no
  puede pisar la nueva ni resucitar una borrada. Si algún día se porta el
  código de vinculación, la firma puede añadirse como segunda capa en una
  migración posterior sin cambiar este contrato de lectura.
- Las citas pueden ser **datos de salud** (una especialidad en el título):
  solo las ven admin/viewer de la familia y el móvil de ese mayor. Entran en
  la exportación GDPR y se borran en cascada con el mayor/la familia (§9).

## 3. Tablas (023)

### `elder_events`: lo que apunta la familia

| columna | tipo | notas |
|---|---|---|
| id | uuid pk | lo genera la app: un UUID aleatorio atado a su mayor (abajo), en minúsculas |
| elder_id | text | su fila en `elders`; no cambia nunca |
| title | text | 1 a 40 caracteres (§5) |
| place | text | 0 a 40 caracteres, `''` si no hay (§5) |
| event_date | date | su fecha de pared, **sin zona** |
| event_time | time | `HH:MM` sin segundos, antes de `24:00`; `null` = todo el día. PostgREST lo devuelve como `10:00:00` |
| repeat | text | `none`, `weekly` o `yearly` (un 29 de febrero cae el 28 en los años sin él) |
| remind_day_before | bool | aviso la víspera (por defecto `true`) |
| remind_same_day | bool | aviso el mismo día (por defecto `true`) |
| lead_minutes | smallint | antelación del aviso del día: 15, 30, 60, 120 o 180 |
| version_at | bigint | epoch en ms de la versión; solo sube, como mucho 1 día por delante del reloj de la base |
| active | bool | borrar = `false` con una versión nueva; **no se puede volver a `true`**; una fila nueva nunca llega con `false` |
| schedule_changed_at | timestamptz | la pone la base al cambiar fecha, hora o repeat |
| created_at, updated_at | timestamptz | los pone la base |

Las horas son **su reloj de pared**, como en un calendario de papel: «el 17
a las 10:00» es a las 10:00 en la zona en la que esté su móvil ese día.

Guardas (valen para cualquier admin, también con RLS):

- `id`, `elder_id` y `created_at` no cambian (mover a otro mayor: `42501`).
- El `id` tiene que estar atado a su `elder_id` (abajo): si no, `23514`.
  Así ningún id de una cita de un mayor cabe bajo otro, ni siquiera después
  de que su fila se vaya.
- Una fila nueva con `active = false`: `22023`.
- **Todo cambio de contenido** (incluido borrar) necesita un `version_at`
  **estrictamente mayor** que el de la fila (`22023`: «una versión más
  vieja»). Mandar la fila igual que está (un eco) no cambia nada, ni
  siquiera `updated_at`, así que el `PATCH` condicionado de otra app de la
  familia sigue casando. Re-guardar sin cambios pero con versión nueva sí
  vale: es como se quita un refusal (§4).
- **Borrar** es un cambio más: `active = false` con versión nueva. La base
  conserva el contenido de la última versión activa en la fila borrada
  (nadie lo puede cambiar después) y deja `schedule_changed_at`, así que los
  acks se quedan. Una fila borrada **nunca vuelve** a activa (se ignora sin
  error). Volver a borrarla con versión nueva se acepta, con el contenido
  intacto, y reinicia sus 30 días. Pasados esos 30 días (o antes si hay 600
  borradas y se crea una nueva) la fila se va; desde entonces un admin
  podría volver a insertar una copia vieja con el mismo id: lo que la para
  en su móvil es su memoria de versiones (§6.3).
- `version_at` no puede ir más de **1 día por delante** del reloj de la base
  (`22023`, también al crear). Si es el reloj del móvil de la familia el que
  va adelantado, las apps lo dicen («la hora de este móvil va adelantada»);
  guardar otra vez no lo arregla hasta ponerlo en hora. Las apps no guardan
  el `version_at` de un guardado que la nube rechazó.
- Como mucho **300 activas** por mayor: `54000`. Un upsert de una que ya
  existe pasa aunque esté en el tope. Las borradas no bloquean: cuando hay
  600 o más tombstones, al crear una nueva se quitan las más viejas.
- Retención (§9): tombstones a los 30 días; citas de un solo día 60 días
  después de su fecha **y** de su último cambio de horario.

**Identificador de una cita.** Para un id `x` (UUID en minúsculas, 36
caracteres) y un mayor `e`: `rest` = los 17 últimos caracteres de `x`; `h`
= sha256 en hexadecimal de `e + "/" + rest`; el id atado es
`h[0:8]-h[8:12]-h[12:16]` seguido de los 18 últimos caracteres de `x`. Atar
dos veces da lo mismo. Cada cita nueva usa un UUID aleatorio atado a su
mayor; la 023 lo exige en cada escritura. Nada mira la versión del UUID.
En SQL: `public.agenda_event_id(elder_id, uuid)`.

| # | elder | id de partida | id atado |
|---|---|---|---|
| ID-1 | `demo` | `6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b` | `0cd7ffc5-0190-744d-8a7b-9c0d1e2f3a4b` |
| ID-2 | `casa_prueba` | `eeeeeeee-0000-4000-8000-000000000001` | `c18cbc37-c5da-5f7f-8000-000000000001` |
| ID-3 | `demo2` | `6f1d2c3b-4a5e-4f60-8a7b-9c0d1e2f3a4b` | `b62422c6-b00e-3c2c-8a7b-9c0d1e2f3a4b` |

### `elder_event_acks`: lo que hizo su móvil (solo lo escribe el móvil)

Una fila por cita y día (`event_id`, `occurrence_date`): `day_before_at`
(aviso de la víspera dado), `same_day_at` (aviso del día dado), `spoken_at`
(la voz terminó la frase), `seen_at` (abrió la tarjeta), `confirmed_at` +
`confirm_method` (`tap`/`voice`: dijo que lo ha entendido, §7),
`event_version` (el `schedule_changed_at` que vio el móvil) y `phone_zone`
(zona del móvil, p. ej. `Europe/Madrid`).

- `elder_id` lo copia la base de la cita. Las horas nunca van por delante
  del reloj de la base y, una vez escritas, no cambian (gana la primera,
  también la confirmación y su método). Una hora anterior a las 20:00 de la
  víspera (en la zona más adelantada, UTC+14) se tira. Una confirmación
  anterior al primer aviso conocido de ese día, o sin método, también se
  tira: nadie confirma un aviso antes de que se dé.
- Solo días que de verdad son de la cita, de hace 7 días a dentro de 2. Una
  fila de un horario antiguo, de una cita que no existe o de un día que no
  toca **se salta sin error** (el lote del móvil nunca falla por una fila
  vieja).
- Al cambiar fecha, hora o repeat, la base borra los acks de esa cita desde
  ayer (confirmación incluida: una cita movida no queda «confirmada»); el
  móvil vuelve a mandar los de los avisos que ya dio y siguen valiendo
  (§6.4).
- Acks de hace más de 400 días se podan (§9).

### `elder_event_refusals`: citas que su móvil no quiso enseñar

Una fila por cita: `version_at` (la versión rechazada), `reason` y
`refused_at`. **Solo cuenta mientras `refusal.version_at = event.version_at`**
(y no es 0): al guardar la cita otra vez (versión nueva) deja de contar sin
que nadie la borre. Si su móvil acepta después la misma versión que
rechazó, la limpia él: manda la misma fila con `version_at = 0`, que no
coincide con ninguna versión (§6.4).

| reason | qué pasó | texto en la app de la familia |
|---|---|---|
| `invalid` | datos que el móvil no sabe leer (texto, fecha, antelación) | «Su móvil no pudo leerla. Vuelve a guardarla.» |
| `older` | el móvil ya vio una versión más nueva de esa cita | «Su móvil ya vio una versión más nueva y no aceptó esta. Si esta es la buena, vuelve a guardarla; si no, bórrala.» |
| `deleted` | el móvil tiene un borrado de esa cita no más viejo que esta versión | «Su móvil no la aceptó porque ya la tenía borrada. Bórrala de aquí, o guárdala otra vez si quieres que se la recuerde.» |
| `deletion` | una fila borrada de una cita que el móvil tiene, cuyo borrado no es más nuevo que lo que tiene | «Su móvil no aceptó el borrado» |

Sin firma no hay motivos `signature` ni `unpaired` (los de AbueloOS): lo que
la nube aceptó de un admin, su móvil lo acepta si sabe leerlo y no es más
viejo que lo que ya vio.

## 4. Lo que hacen las apps de la familia

- **Solo un admin escribe.** Sin sesión de admin de esa familia, la pestaña
  «Agenda» es de solo lectura y lo explica. Un `viewer` ve las citas y su
  estado, pero no añade, cambia ni borra.
- **Crear**: `POST elder_events?on_conflict=id` con todas las columnas de
  §3 menos `active` y las que pone la base, y
  `Prefer: resolution=ignore-duplicates,return=representation`: si la cita
  ya existe (se mandó antes y la respuesta se perdió) la base no la pisa y
  devuelve `[]`; la app la da por guardada y vuelve a leer. `version_at` =
  ahora en ms.
- **Cambiar**: la fila completa ya fusionada con
  `version_at = max(ahora, anterior + 1)`, donde «anterior» es el mayor
  `version_at` conocido de esa cita (la versión de la nube, el cambio que
  espera sin red y la última que su móvil aceptó). Nunca cuenta el de un
  guardado que la nube rechazó.
  `PATCH elder_events?id=eq.<id>&updated_at=eq.<updated_at leído>` con
  `Prefer: return=representation`. **Cero filas = la fila de la nube cambió
  antes**: recargar, enseñar la versión de la nube y dejar que la persona
  decida; nunca pisarla sin mirar. Si la versión que hay es la misma que se
  mandó (mismo `version_at`), no es un conflicto: está guardada.
- **Borrar**: `PATCH elder_events?id=eq.<id>&updated_at=eq.<leído>` con
  `{"active":false,"version_at":t}`. Solo cuenta como llegado si vuelve
  exactamente una fila, borrada y con el `version_at` mandado. Sin red, el
  borrado se prepara al pulsar «Borrar» y se manda tal cual después.
- **Leer**: por cada mayor, una consulta de sus activas sin filtro de fecha
  (`elder_id=eq.<id>&active=is.true&order=event_date.asc,id.asc&limit=301`),
  una de sus refusals (`order=refused_at.desc&limit=1000`) y una de sus
  borradas (`active=is.false&order=updated_at.desc,id.asc&limit=1000`);
  después los acks. 301 activas, o 1000 refusals o borradas, es una
  respuesta incompleta: la app lo dice («La nube tiene más citas de las que
  esta app puede leer») y no decide nada por una ausencia. Si la lectura de
  un mayor falla, se queda con lo que tenía de él.
- **Estado de cada cita**: leer `elder_event_acks` y
  `elder_event_refusals` (solo si su `version_at` es el de la cita y no es
  0). La familia distingue «avisado», «dicho en voz alta», «visto»,
  «confirmado (tocando/por voz) a las HH:MM» y «sin respuesta tras los
  reintentos» (§7). Confirmar no es ver ni oír: jamás se infiere
  confirmación de que un aviso sonó o de que la tarjeta se abrió.
- **Sin red**: el cambio se guarda en el móvil de la familia y se manda al
  volver la red, con la misma condición de `updated_at`; si choca, como
  arriba. Rechazada por la nube (códigos `22…`, `23…`, `42501`, `54000`):
  sale de pendientes, se avisa con el motivo (`54000`: «su agenda está
  llena (300 cosas)») y no se reintenta sola. En Android e iOS la cola vive en
  `AgendaQueue`/`FamilyStore`: se apunta antes de intentar el envío (así
  un cambio con red y sin red sigue el mismo camino), persiste atada a la
  identidad de la nube (otra cuenta la descarta avisando; desconectar la
  deja guardada y oculta para la misma cuenta), se intenta al apuntar y en
  cada refresco parando al primer fallo de red, y se enseña en la pestaña
  como pendiente con enviar ahora/cambiar/descartar. Editar un pendiente
  que aún no se ha intentado lo fusiona con la misma condición; editar uno
  ya intentado (la respuesta pudo perderse) encadena un cambio nuevo que
  al enviar exige la versión esperada, y un PATCH con cero filas lee la
  fila para distinguir nuestra propia escritura de un conflicto ajeno.
  Tope: 100 cambios pendientes; al llegar se dice y no se encola más.
- **Sin la 023** (404 `PGRST205`): tarjeta «La agenda necesita la migración
  023 en la nube…»; lo pendiente se queda para cuando esté.
- Antes de mandar, aplicar la regla de texto de §5 y decirlo en pantalla;
  la base la vuelve a aplicar.
- **Confianza**: sin firma, una fila de la nube es de un admin de la familia
  o no está. La app no necesita clasificar filas «no firmadas»; sí debe
  enseñar los refusals de su móvil y las borradas que hay que revisar
  (borrado rechazado, versión anterior), sin decir quién cambió qué: la base
  no guarda autor.

## 5. Regla de texto

Una segunda capa bajo el RLS: aunque la escriba un admin, una cita no puede
llevar un enlace ni un teléfono que la voz le lea como instrucción. La
aplican la base (`agenda_text_ok`, `agenda_has_phone`), su móvil y las apps
antes de mandar:

- título de 1 a 40 caracteres (sin contar espacios de los extremos para el
  mínimo), lugar de 0 a 40;
- sin caracteres de control, invisibles ni dígitos que no sean 0-9 (de ancho
  completo, en círculo, volados…);
- sin enlaces: un esquema (`x://`), `www.` (también `www .x`), un dominio
  con ruta (`t.me/x`), un final conocido (`.es`, `.eu`, `.gd`, `.support`,
  `.help`…). Cuentan como punto también `。`, `．` y `｡`, y como espacio el
  normal, U+00A0 y U+202F:
  - pegado al punto (`bbva.es`) o con espacios antes del punto
    (`caixabank .es`) no pasa nunca;
  - con espacios después del punto, no pasa si es uno de los finales
    fuertes (`com`, `es`, `net`…: `bbva. es`) o si detrás no viene una
    palabra; así `Dra. Martín`, `Médico. Es a las 10` y `Sr. De la Fuente`
    pasan;
- sin números con forma de teléfono: 9 o más cifras unidas por cualquier
  cosa que no sea una letra, en el título y el lugar **juntos** (un número
  partido entre los dos también cuenta). Antes se quitan las **fechas**
  (`17/12`, `17.12.2026`, `2026-12-17`) y luego las **horas** (`10:30`,
  `9.30`, `10h30`); una fecha u hora con cifras a 1-3 caracteres por
  delante, o 3 cifras seguidas a 1-3 caracteres por detrás, no se quita.
  Cada carácter cuenta como uno (también un emoji), igual en todas las
  implementaciones.

Su móvil **no limpia**: si una cita no pasa la regla la rechaza (`invalid`)
y no la enseña.

Muestras compartidas (las mismas en el test SQL y en las reglas de las
apps):

| pasa | no pasa |
|---|---|
| `Médico de cabecera`, `Dra. Martín`, `Dra.Martín`, `Cumple 80 años`, `Misa 12:00` | `timo.com/x`, `Mira www.timo`, `HTTPS://x`, `correos.es`, `Fiesta.Es el día` |
| `Cita 2026-12-17`, `Cita 17/12`, `Ñandú & Cía.`, `Revisión ojos (planta 2)` | `Escriba a t.me/ayudabanco`, `Verifique en caixa-seguridad.eu`, `is.gd/abc123`, `caixabank. com` |
| `Cita 2026-12-17 10:00`, `ITV 17.12.2026 10.30`, `Análisis 9.30 h, sala 612` | `Banco 900 123 456`, `Llama 612345678`, `Llame al 612 - 345 - 678`, `612/345/678` |
| `Calle Mayor 12, 28001`, `Cumpleaños 🎂`, `Rehabilitación 9.30 10.30 12.00` | `612.12.11.78`, `Llame 12:30 612 34 56 78`, dígitos de ancho completo, U+202E, tabulador, U+0085, `①` |
| `Médico. Es a las 10`, `Sr. De la Fuente`, `Comida. Me recoge Paco`, `Revisión 12 345 678` | `bbva. es`, `caixabank .es`, `caixa-ayuda.support`, `santander.help`, `bbva。com`, `bbva．es`, `www .bbva` |
| `Calle Alcalá 125, 3.º 2.ª, 28009`, `Tarta 🎂 de 7 velas, 17/12/2026` | teléfonos con U+00A0, comas, paréntesis, raya, `·` o `_`; `Llame 612 345  10:30  678`; `Llame 612,12.11.78` |

## 6. Su móvil

### 6.1 Cuándo mira

Al arrancar, al actualizar la app, al cambiar la hora o la zona, al encender
la pantalla, cuando suena su alarma y en cada sincronización **antes de la
red** (un aviso depende del reloj, no de la conexión). Programa **una**
alarma exacta para el próximo aviso o la próxima voz.

### 6.2 Qué baja

En cada sincronización, con su sesión `device`, después de lo demás:

```
GET elder_events?select=id,title,place,event_date,event_time,repeat,remind_day_before,remind_same_day,
    lead_minutes,schedule_changed_at,version_at
    &elder_id=eq.<id>&active=is.true&order=event_date.asc,id.asc&limit=301
```

Sin filtro de fecha, para que la consulta no dependa de que la fecha del
móvil esté bien. La 023 deja como mucho 300 activas, así que la descarga no
crece sin límite. Si llegaran 301 filas, ninguna ausencia cuenta.

Después, por id (como mucho 2 consultas de 50 ids por sincronización), las
citas que tiene en uso y no vinieron en la descarga completa, con `active`
en el select: si la fila está borrada y su borrado es más nuevo que lo que
tiene, la quita (y sus tarjetas); si no, se la queda y manda un refusal
`deletion`. Si la fila **ya no está**, no es un borrado: se la queda y la
vuelve a subir (§6.4) — pero solo puede re-subirla si su sesión pudiera
escribir citas, y el `device` no puede (§2): en Lazarillo la re-subida la
hace la app de familia al verla ausente, y su móvil conserva la cita local
mientras tanto. Una nube sin la 023 (404 `PGRST205`): no vuelve a mirar en
1 h. Cualquier otro error: se queda con lo que tenía.

### 6.3 Qué acepta

Cada fila se comprueba entera: forma (UUID atado a su mayor, fecha, hora
sin segundos, repeat, antelación), regla de texto (§5) y el suelo de esa
cita: el mayor `version_at` entre lo que tiene y lo que recuerda (400 días,
como mucho 2000 citas; las que tiene en uso nunca se olvidan). Tras un
borrado visto hace falta un `version_at` **mayor** que el del borrado (si
no, `deleted`); si no, no menor que el suelo (si no, `older`). Si no pasa:
refusal (§3, una vez por cita y versión, otra vez cada día mientras siga
rechazada) y, si tenía una versión que sigue en uso, se queda con esa. Si
cambia el mayor del móvil, se borra todo lo de la agenda.

### 6.4 Lo que sube

- **Acks**: cada fila con todas las claves (nulls explícitos) y
  `phone_zone`, en un upsert (`on_conflict=event_id,occurrence_date`,
  `Prefer: resolution=merge-duplicates,return=minimal`). La confirmación
  sin cobertura se sube al volver la red, una sola vez, aunque la app se
  reinicie entre medias (clave de idempotencia: cita + día).
- **Refusals**: igual, `on_conflict=event_id`. Cuando acepta una cita que
  había rechazado, manda la misma fila con `version_at = 0`: la limpia para
  la familia. Tras cada descarga lee los refusals de su mayor y limpia
  cualquiera cuya versión sea la de una cita verificada en esa descarga.
- Si el lote falla con 400/409/422 se manda fila a fila. Una fila sale de la
  cola solo con 2xx, o con 400/409/422 cuando otra fila del mismo envío
  pasó. 401, 403, 404, 408, 429, 5xx y sin red: todo se queda para la
  próxima. Tabla que no existe: 1 h sin intentarlo. Se guardan como mucho
  200 acks; los de días de hace más de 7 se tiran (la base los saltaría).
- Si la nube trae un `schedule_changed_at` nuevo, los acks de avisos que ya
  dio y siguen valiendo para el nuevo horario se vuelven a mandar con la
  nueva versión; los demás se olvidan, confirmación incluida (§3).

## 7. Cuándo avisa, noche, voz y confirmación

Dos avisos por día de la cita, cada uno con su tarjeta (la del día
sustituye a la de la víspera):

| aviso | sale | la tarjeta dura hasta |
|---|---|---|
| víspera | 20:00 del día antes | 22:00 de ese día (o antes, si el aviso del día sale antes) |
| día, con hora | `lead_minutes` antes de la hora, contados en el reloj real | una hora después de la hora de la cita |
| día, todo el día | 10:00 | 13:00 |

- Una vez abierta, la tarjeta dura como mucho **30 min** más.
- **Noche (22:00 a 07:00)**: sin voz, salvo que el aviso mismo sea de noche
  (un taxi a las 05:00 avisa de noche, como mucho 1 h antes). El aviso del
  día de una cita diurna que caería de noche sale a las 07:00, o 5 min
  antes de la cita si eso es antes. Una voz pendiente de un aviso diurno se
  dice a las 07:00 encendiendo la pantalla.
- **Ocupada**: no habla durante una llamada, otra voz, un recordatorio de
  medicina en pantalla, la pantalla AVISO o el micrófono abierto. Lo vuelve
  a mirar cada 2 min y esas esperas no cuentan como intento. En silencio
  (timbre no normal): pantalla sin sonido, una vibración y reintento cada
  10 min.
- Dice **una sola frase para todos los avisos que tocan**, como mucho 3;
  el resto queda en las tarjetas y se dice en otra frase 3 min después.
  Fechas y grupos de cifras del título o el lugar se leen como fechas o con
  pausas, nunca como un número de teléfono.
- **Confirmación (mejora Lazarillo sobre AbueloOS)**: la tarjeta y el final
  de la frase ofrecen dos botones grandes, «ENTENDIDO» y «REPÍTELO», y un
  botón «TOCA Y DI QUE SÍ» que abre el micrófono **solo tras el toque**
  (sin escucha ambiental, indicador visible, se cierra al terminar la frase
  o a los 10 s) y acepta un conjunto cerrado de respuestas («sí», «vale»,
  «entendido», «de acuerdo», con normalización de acentos). Cualquier otra
  cosa oída no confirma: se repite la pregunta una vez y, si sigue sin
  entenderse, queda sin confirmar. Nunca se confirma por descarte ni por
  silencio. Confirmar deja `confirmed_at` + `confirm_method` (§3).
- **Reintento acotado si no hay respuesta**: si tras el aviso no hay
  confirmación ni apertura, se reintenta la voz con la pregunta a los
  **+10 min** y una última vez a los **+30 min**; máximo 3 locuciones por
  día de cita. No se reintenta de noche (22:00–07:00), ni durante
  llamada/medicina/otro aviso (se pospone 2 min y no cuenta como intento),
  ni después de que empiece la cita o caduque la tarjeta. «REPÍTELO» no
  consume reintentos automáticos ni los reinicia. Sin respuesta no dispara
  alarma ni escalado automático: queda como estado visible en la app de
  familia (el escalado activo se reserva a medicinas).
- Dos citas idénticas son **una** tarjeta, y los acks van a las dos.
  Cambiar hora o título con la tarjeta en pantalla la actualiza en
  silencio; borrarla la quita. Cambiar la zona del móvil no repite avisos.

## 8. Lo que ve y oye ella

- **Tarjeta** bajo el reloj: icono de calendario, «MAÑANA 10:00» / «HOY
  10:00» / «ESTA NOCHE 00:30» / «HOY», y el título. Al tocarla, la pantalla
  AVISO enseña cuándo, qué y dónde, sin botón de llamar, y la lee en voz
  alta, con ENTENDIDO / REPÍTELO / TOCA Y DI QUE SÍ (§7).
- **Tocar el reloj**: hora y fecha, y luego «Hoy tienes: … Mañana: …»
  (como mucho 3 por día; nada si no hay).
- Sin texto pequeño ni ruido interno en la tarjeta: lo que se decide se ve
  grande; el detalle, a un toque.

## 9. Privacidad y GDPR

- Los títulos y lugares pueden revelar salud (una especialidad, un
  tratamiento). Solo los leen admin/viewer de su familia y el móvil de ese
  mayor, con sesión Auth y RLS (§2). La clave anon del proyecto, sola, no
  lee nada. Si un título es delicado, que la familia escriba algo neutro
  («Cita de las 10») igualmente: cualquier miembro de la familia lo ve.
- También se leen, por la misma vía, los acks: **a qué hora abrió ella cada
  tarjeta**, cuándo se le dijo, cuándo confirmó y **la zona de su móvil**
  (`phone_zone`). Es el mínimo para que la familia sepa si le llegó el
  aviso; no se guarda contenido dictado ni audio de la confirmación por voz.
- Una fila borrada guarda su último título y lugar **30 días** (más si se
  vuelve a borrar con versión nueva), para que su móvil y las apps vean el
  borrado y no resucite.
- **Exportación**: `lazarillo_export_my_data()` incluye `events`,
  `event_acks` y `event_refusals` de las familias del usuario, sin tokens
  ni códigos (015 + 023). **Borrado**: `lazarillo_delete_my_data()` borra la
  familia y la agenda cae en cascada desde `elders`.
- **Retención**: tombstones 30 días, citas de un día 60 días tras su fecha
  y su último cambio de horario, acks 400 días. La poda corre al crear una
  cita de ese mayor y solo toca filas de ese mayor (nunca otra familia).
  Límite conocido: sin `pg_cron` en el proyecto, una familia que deja de
  crear citas no poda hasta la siguiente cita o el borrado GDPR; si se
  activa `pg_cron`, programar la misma poda diaria para todos los mayores.

## 10. Pruebas

```
bash supabase/tests/run_local_tests.sh   # cadena 001-026 + tests, incl. test_023_elder_events.sql
```

El test 023 cubre: anon sin acceso; admin crea y viewer/device/otra familia
no escriben citas; regla de texto (enlaces, teléfonos partidos, invisibles);
versión monótona, eco y tombstone que no revive; acks solo del device con
primera hora ganadora y confirmación inmutable que no precede al aviso;
refusals que cuentan solo con su versión y se limpian con 0; cambio de hora
que retira acks; exportación GDPR acotada a la familia; topes de 300 activas
y 600 tombstones; poda acotada al mayor. Las PRs de interfaz añaden sus
tests de reglas puras (texto, horas de aviso, reintentos +10/+30 con tope,
reconocimiento cerrado de confirmación) en el arnés de cada app.
