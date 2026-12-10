# Roadmap de Lazarillo

Hoja de ruta a 2026-12-09, sin fechas inventadas. El estado que justifica cada
prioridad está en [ESTADO-2026-12.md](ESTADO-2026-12.md). El mercado y el
posicionamiento están en [MERCADO.md](MERCADO.md); este documento no duplica
cifras de mercado.

## Reglas

- **P0**: bloquea un piloto real, puede causar daño o impide verificar los
  cambios. Se resuelve antes de presentar LazarilloOS como algo más que un
  prototipo.
- **P1**: necesario para un piloto creíble; el piloto puede avanzar con
  controles manuales y límites declarados.
- **P2**: calidad, calibración, documentación y mejoras que no bloquean.
- **Esfuerzo**: S (días), M (semanas), L (varias semanas o más). Es una
  estimación cualitativa, no un compromiso de plazo.
- **Impacto**: Alto (sin ello no hay producto o hay riesgo), Medio (mejora
  sustancial), Bajo (calidad).
- Cada criterio de salida exige **evidencia ejecutada**, no una promesa de
  código. Un test PASS local no es validación clínica ni de hardware.
- Hasta que exista canal real autorizado, todo aviso a personas sigue
  etiquetado **SIMULADO** y ninguna pantalla puede decir que avisa.
- LazarilloOS no se posiciona como teleasistencia: es una capa de
  accesibilidad y conexión familiar sobre Android barato. El TFM UWB/CSI es el
  foso técnico a largo plazo.

## A. Producto LazarilloOS

### A.1 P0: bloquean el piloto real

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| A-P0-1 | Canal real de aviso con acuse y resolución | L | Alto | Un adulto que haya consentido recibe un aviso real por un canal autorizado (push, SMS o llamada, con decisión legal y de coste); queda registro de entrega; la app Familia puede acusar y resolver; el evento es idempotente y hay interruptor de apagado. Sin la etiqueta SIMULADO en ese flujo |
| A-P0-2 | PIN y provisionado sin nube | M | Alto | Un móvil limpio, sin Supabase, puede fijar el PIN por un broadcast local o por la propia app; el panel técnico queda protegido; el flujo tiene test y no depende de `url/key/elder_id/elder_name` |
| A-P0-3 | Rol SMS garantizado o degradado visible | M | Alto | El provisionado verifica `ROLE_SMS`; si no se concede, la app lo muestra y no afirma filtrar SMS; probado en un móvil real. Si se concede, el escudo recibe SMS reales |
| A-P0-4 | SOS que sobrevive a salir de pantalla | M | Alto | La cuenta atrás corre en un servicio/alarma de Android; salir de la pantalla, apagar la pantalla o reiniciar no pierde el aviso; cancelar sigue funcionando; probado con tests y en móvil real |
| A-P0-5 | Restaurar CI y checks obligatorios | M | Alto | Los 4 workflows ejecutan jobs en el mismo HEAD; Android, iOS, Rust y Supabase tienen un check requerido; un fallo bloquea el merge; el escáner de secretos corre en CI |
| A-P0-6 | Invitaciones, seed y device sin exposición | M | Alto | `invite_code` deja de devolverse a viewer/device; el seed `LAZARILLO01` caduca o se retira; `elders.device_user_id` es único y con FK; un device no puede quedar en varias familias; los tokens APNs no son legibles por cualquier miembro; tests SQL cubren cada caso |
| A-P0-7 | Borrado de cuenta y GDPR | M | Alto | Un usuario puede exportar y borrar su cuenta y sus datos desde un flujo autorizado (Edge Function o `service_role`); el cascade no deja huérfanos; hay retención documentada; probado en local y en un proyecto real de prueba |

### A.2 P1: antes de producción

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| A-P1-1 | Estrategia de sync y batería | M | Medio | El refresco de 10 s y la nube cada 3 min se sustituyen por push/backoff o por una política medida; Doze, consumo y duplicados medidos en móvil real; sin pérdida de avisos |
| A-P1-2 | Concurrencia y persistencia del AlertEngine | M | Alto | El motor se ejecuta en un único hilo o con lock explícito; la instantánea es consistente; pruebas de carrera SOS/escudo/geocerca y de reinicio no pierden ni duplican alertas |
| A-P1-3 | Kiosk: paquetes instalados y ADB | M | Alto | La lista del kiosk se filtra por paquetes realmente instalados; el provisionado desactiva ADB o lo declara como riesgo; probado en al menos un OEM real; las puertas de escape están documentadas |
| A-P1-4 | BUS y fotos contra servicios reales | M | Medio | Una foto se sube desde Familia y se descarga en el kiosk desde Supabase Storage real; EMTUSA devuelve llegadas reales o el modo SIMULADO es explícito y visible; limpieza de objetos huérfanos |
| A-P1-5 | iOS compilable y con tests | M | Medio | `xcodegen` + `xcodebuild test` pasan en un Mac/simulador; Keychain cubre credenciales; el flujo de vinculación se prueba; el workflow de iOS ejecuta jobs |
| A-P1-6 | BLE/pulsera: hardware o retirada de la promesa | L | Medio | O existe una pulsera real con protocolo y firmware probados, o la app deja de insinuar pulsera y el modo simulado queda solo para tests |
| A-P1-7 | Rate limit y cuotas sin carreras | S/M | Medio | Los intentos fallidos también se cuentan (transacción autónoma o Edge Function); las cuotas y la salvaguarda del último admin se prueban con concurrencia; no hay ventana silenciosa |
| A-P1-8 | Contraseñas y datos en pantalla | S | Medio | No se precarga la contraseña en los formularios; los campos sensibles se limpian al cerrar; revisión de capturas y accesibilidad |
| A-P1-9 | FKs y CHECKs sobre datos reales | S/M | Medio | Se ensaya el `VALIDATE` de 012 con datos sucios o se documenta el plan; las FKs a `auth.users` quedan verificadas en un proyecto real de prueba |

### A.3 P2: calidad y operación

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| A-P2-1 | Mantener la documentación sincronizada | S | Bajo | `MAPA_MODULOS`, `PROCEDENCIA_Y_LICENCIAS` y el resto de documentos se actualizan con el estado vigente; sin rutas retiradas ni cifras viejas |
| A-P2-2 | Release, firma y observabilidad | M | Medio | Paquete instalable, SBOM, checksums, rollback y métricas mínimas de campo; ceremonia de firma ensayada |
| A-P2-3 | Geocerca en tiempo real y flag por zona | M | Medio | La salida no depende de la última posición de ~10 min; el flag `alarma` por zona existe y se prueba |
| A-P2-4 | Consumo y Doze del kiosk | M | Medio | Medición en móvil real con pantalla apagada, batería y reinicios; presupuesto de batería documentado |
| A-P2-5 | UI/UX y accesibilidad | M | Medio | Revisión con personas mayores y TalkBack; sin promesas de aviso; textos y tamaños validados |

## B. TFM UWB/CSI

Nota de prioridad: el resultado central del TFM son **E1/E3c/E4/E5** (línea base
UWB, `z` con verdad, CSI solo y fusión UWB+CSI). E2, E3a, E3b, E3d y E6 son
apoyo u opcionales y no bloquean ese resultado. Sin verdad externa no se declara
`z` fiable.

### B.1 P0: sin esto no hay resultado defendible

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| B-P0-1 | Campaña E1/E3c con hardware y verdad externa (E2 como apoyo de robustez) | L | Alto | Anclas a dos alturas, geometría levantada, verdad externa (cinta/láser/mocap), LOS/NLOS y personas/salas held-out; informe de error xy, `z`, GDOP y calibración. Sin este dato no se afirma `z` fiable |
| B-P0-2 | Fusión UWB+CSI real (E4/E5) | L | Alto | CSI y UWB capturados en la misma sala y ventana; comparación UWB-only vs fusión; CSI solo prioriza, nunca suprime alarmas; personas y salas held-out |
| B-P0-3 | Timeout y aislamiento del solver | S | Alto | El solver tiene timeout configurable; una llamada colgada no bloquea el consumidor; el producto sigue en `UWB_ONLY_CSI_ADVISORY` y registra el fallo |
| B-P0-4 | Protocolo de captura y metadatos | M | Alto | Cada captura lleva frame, unidades, anclas, versión/hash de firmware, verdad independiente, revisión de chip y permisos; el verificador rechaza metadatos incompletos |

### B.2 P1: evidencia y robustez

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| B-P1-1 | `z_clamped`: conservar `x/y` | S | Alto | Un fix con `z_clamped=true` mantiene `x/y` y marca solo la altura; tests de consumidor y producto; no se descarta la posición entera |
| B-P1-2 | Alinear CSI 1 Hz con la ventana de 500 ms | M | Alto | El paquete CSI lleva identidad de sesión/`boot_id` y marca de tiempo; la ventana y la caducidad son coherentes; una observación vieja no se usa como presencia |
| B-P1-3 | Unificar los dos validadores de zonas | M | Medio | `zones_plan.py` y `scan-room/zones.py` comparten semántica de prioridad, frescura, solape y `z_min/z_max`; tests cruzados demuestran la misma decisión |
| B-P1-4 | Conectar calibración con firmware | M | Alto | `ANCHOR_BIAS_M` se genera con tamaño e índices correctos y se aplica de forma reproducible; el retardo de antena se fija con una campaña, no a mano |
| B-P1-5 | MQTT con auth/TLS reales | M | Alto | Mosquitto real valida `password_file`, ACL por principal y TLS; el tag no es anónimo; el despliegue queda documentado y probado |
| B-P1-6 | Edad e incertidumbre por rango | M | Alto | El estado UWB lleva edad y sigma por rango, o el solver no pondera; tests de rangos viejos y de frame incorrecto |
| B-P1-7 | TDMA/SNTP robusto | M | Medio | Sin SNTP el sistema no presenta 15 Hz como garantía; las fases y el slot se validan en placa; se documenta la cadencia real |

### B.3 P2: líneas opcionales

| ID | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|
| B-P2-1 | Warmup de baseline con tiempo absoluto | S | Medio | El baseline no usa datos de warmup si la sesión no empieza en 0; test de sesión desplazada |
| B-P2-2 | `Product` muta estado antes de alertas | S | Medio | Un fallo del motor no deja estado ya actualizado; test de fallo inyectado |
| B-P2-3 | Ejemplo de producto con solver compilado | S | Bajo | El checkout limpio compila el solver o el ejemplo falla con un mensaje claro, no a medias |
| B-P2-4 | IMU/CIR/GTSAM con verdad held-out | L | Medio | Solo si aportan ganancia medida frente a UWB+CSI; no se convierten en defaults sin datos |

## C. Orden recomendado y dependencias

Sin fechas. El orden reduce riesgo y evita construir sobre supuestos no
validados.

| Paso | Trabajo | Depende de |
|---|---|---|
| 1 | Restaurar CI y checks (A-P0-5) | Nada; es el habilitador de todo lo demás |
| 2 | Cerrar P0 de seguridad y mayor: PIN, SOS, invitaciones/seed/device, APNs, GDPR (A-P0-2, A-P0-4, A-P0-6, A-P0-7) | CI para verificar |
| 3 | Canal real con consentimiento y verificación legal (A-P0-1) | P0 de seguridad y decisión de Nico |
| 4 | Rol SMS y kiosk en móvil real (A-P0-3, A-P1-3) | Móvil de prueba y OEM |
| 5 | Supabase/Storage/EMTUSA reales, iOS y sync (A-P1-1, A-P1-4, A-P1-5) | Proyecto real de prueba y Mac |
| 6 | Campaña TFM E1/E3c (E2 como apoyo) y fusión real (B-P0-1, B-P0-2, B-P0-4) | Hardware, verdad externa y permisos |
| 7 | Robustez TFM: timeout, `z_clamped`, CSI, validadores, calibración, MQTT (B-P0-3, B-P1) | Campaña y banco |

## D. Fases de producto (propuesta v2)

La propuesta del 8-dic-2026 ordena el producto en las fases 0-5. No son fechas
ni un compromiso: cada fase exige evidencia ejecutada. Esta sección no sustituye
las prioridades A/B; las referencia para no duplicar trabajo. El TFM mantiene la
prioridad **E1/E3c/E4/E5** de la sección B. El coste de materiales del prototipo
(~96 € mínimo / ~499 € recomendado / ~609 € completo, no precio de venta) está
en [ESTADO-2026-12.md](ESTADO-2026-12.md).

| Fase | Objetivo | Criterio de salida | Se apoya en |
|---|---|---|---|
| 0 | Medir la placa actual (6 anclas/1 tag + firmware 2 tags) | Radio, SPI, temporización y cadencia real medidos en placa; se documenta si el TDMA de 33 ms cumple el ~15 Hz/tag de diseño; sin este dato no se presenta como validado | B-P0-1, B-P0-4 |
| 1 | Alcance UWB en vivienda | Cobertura medida con 3-5 balizas en una vivienda real, LOS/NLOS, error y outliers; mapa de cobertura y límites declarados | B-P0-1 |
| 2 | Posición 3D + barómetro | Error xy y `z` con verdad externa y anclas a dos alturas; BMP390 como prior de altura; no se declara `z` fiable sin ese error | B-P0-1, B-P1-1, B-P1-4, B-P1-6 |
| 3 | Pastilla y fiabilidad | Prototipo construido con SOS, LSM6DSOX, BMP390, DW3000, vibración/pitido y carga; caída por impacto + caída de altura >60 cm + posición tumbada; pre-alarma de 25 s; falsos positivos/negativos, autonomía y carga medidos. Sin validación clínica | Trabajo nuevo; no hay P0/P1 actual para la pastilla |
| 4 | Piloto familiar | Una familia real con consentimiento; instalación, usabilidad, avisos por canal autorizado, privacidad e incidentes registrados. No se afirma nada con mayores antes de esta fase | A-P0-1 a A-P0-7, A-P1 |
| 5 | Exterior y 112 | Uso exterior medido; 112 automático solo con verificación legal y canal autorizado; sin central 24 h ni promesa de producto sanitario | A-P0-1, verificación legal |

Alcance: las fases 0-2 son TFM y hardware; las fases 3-5 son producto y
dependen de hardware que hoy no existe. La fase 3 no está cubierta por los P0/P1
actuales y no debe presentarse como parte del TFG medido. La fase 4 no empieza
sin resolver A-P0-1 (canal real con acuse y resolución) y A-P0-7 (GDPR). El 112
sigue apagado por defecto hasta la fase 5.

## E. Guardarraíles de posicionamiento

- **No vender teleasistencia.** LazarilloOS es accesibilidad y familia sobre
  Android; la teleasistencia española es un mercado regulado y con actores
  establecidos. Cifras y matices en [MERCADO.md](MERCADO.md).
- **El TFM es el foso técnico**, no una promesa comercial: hasta tener `z_true`
  y fusión real no se afirma precisión en vivienda ni detección clínica. El P95
  de 27,6 cm del TFG 2025 es de futsal, 5 anclas/1 tag y sin `z`.
- **Marca:** existe una app “Lazarillo” de Lazarillo LLC y riesgo de confusión;
  no se ha verificado un registro de marca en fuentes abiertas, lo que no
  prueba que no exista. La decisión está en [MARCA.md](MARCA.md). Cualquier
  cambio de nombre debe tocar las fuentes únicas de marca y, si se renombra, también los
  identificadores internos de forma coordinada.
- **Ninguna métrica de este roadmap sustituye** una captura real, un aviso real
  autorizado o una revisión legal/clínica.

## F. Workstreams de túnel, hardware, salud y 112

Estos workstreams conectan el trabajo existente con el producto físico. No
sustituyen A/B: el túnel prepara y verifica B-P0-1/B-P0-2; el hardware y la
salud dependen de A-P0-1 (canal real con acuse) y A-P0-7 (GDPR); el 112 depende
de revisión legal y de un acuerdo externo. El detalle está en
[TUNEL_VIENTO.md](TUNEL_VIENTO.md), [SALUD.md](SALUD.md) y
[EMERGENCIAS-112.md](EMERGENCIAS-112.md); aquí solo se fijan prioridades y
criterios de salida. Los artefactos están en
[hardware/](../hardware/) y
[houses/](../Indoor-UWB/tests/sim/houses/); este roadmap no los duplica.

### F.1 Túnel de viento y casas sintéticas

| ID | P | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|---|
| T-P0-1 | P0 | Contrato del túnel y baseline reproducible | M | Alto | Una orden ejecuta el baseline con semilla fija, firmware y configuración hasheados, y escribe un informe que separa MEDIDO, SIMULADO y NO PROBADO; sin verdad o hash, el informe falla o se marca NO PROBADO |
| T-P0-2 | P0 | Casas sintéticas v1 (3 pisos CC0, schema y validador) | M | Alto | El validador acepta las 3 casas; el importador del túnel las consume sin duplicar datos; hay smoke test de geometría, anclas y trayectorias; no se mezclan con datos reales |
| T-P0-3 | P0 | HIL mínimo: placas, serie, calibración y dos alturas | L | Alto | 7 placas inventariadas y flasheadas; registro serie y rangos crudos; al menos un tag y tres anclas con antenna delay medido; una z estática con dos alturas y verdad externa se compara con los umbrales propuestos de `PROTOCOLO_Z.md` y se etiqueta MEDIDO-HIL o NO PROBADO |
| T-P1-1 | P1 | Matriz z, tasa, colocación, LOS/NLOS | L | Alto | TE-01 a TE-05 y TE-09/TE-10 tienen informe con n, dispersión o IC, semilla y límite; la tasa recomendada sale de la matriz, no de una suposición; una casa/persona held-out queda fuera de la calibración |
| T-P1-2 | P1 | Caída: FPR, latencia y ADL | M | Alto | TE-06 con caída, sentarse, agacharse, sofá y tag soltado; thresholds congelados antes del held-out; sin claims clínicos; si el FPR no es aceptable, no se activa auto-112 |
| T-P1-3 | P1 | Estancia, inactividad, baño y sueño | M | Medio | TE-07 con exactitud de zona, error de tiempo, latencia y UNKNOWN; baño y dormitorio sin cámara; límites de privacidad documentados |
| T-P1-4 | P1 | Multi-tag, cadencia, reloj y fallos | M | Alto | TE-08/TE-14: 2 tags del HEAD y 6-12 en emulador/HIL; cadencia, colisiones, starvation y recuperación medidos; los fallos inyectados se documentan |
| T-P2-1 | P2 | Sionna RT y modelos de pared/cuerpo calibrados | M | Medio | La RT se compara con una captura real de la misma sala; si no mejora la predicción, se queda como análisis opcional |
| T-P2-2 | P2 | Campaña de vivienda real | L | Alto | TE-15 con consentimiento, verdad externa, instalación repetible y mapa de cobertura; datos personales fuera del repo público |

### F.2 Hardware 3D y kit

| ID | P | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|---|
| H-P0-1 | P0 | CAD paramétrico, BOM y guía de montaje | L | Alto | CAD imprimible y versionado para tag/anclas; BOM completa con alternativas; guía de montaje y pruebas; nada se declara IP67 ni certificado |
| H-P0-2 | P0 | Antena, orientación y soporte | M | Alto | El montaje define orientación y altura; el túnel mide su efecto; un cambio de soporte invalida la calibración anterior y se repite |
| H-P1-1 | P1 | Prototipo construido y ajuste | L | Alto | Un prototipo ensamblado se prueba en banco: dimensiones, peso, confort, carga, vibración/pitido y sujeción; fotos y medidas, sin promesa de producto |
| H-P1-2 | P1 | IP67, limpieza y resistencia | M | Medio | Protocolo de ensayo y resultados de pre-ensayo; la IP67 solo se declara con informe de laboratorio |
| H-P1-3 | P1 | BOM, coste y suministro | S/M | Medio | Coste de materiales con fecha y proveedor; alternativas y riesgo de suministro; no es precio de venta |
| H-P2-1 | P2 | Pre-certificación RED/EMC/seguridad | L | Alto | Gap analysis RED/GPSR/CRA y pre-ensayo en laboratorio; certificación solo con organismo |
| H-P2-2 | P2 | Fabricación, trazabilidad y soporte | M | Medio | Números de serie, lotes, instrucciones, garantía, reparación y retirada; procedimiento de incidentes |

### F.3 Salud

| ID | P | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|---|
| S-P0-1 | P0 | Finalidad, claims y frontera MDR | M | Alto | Uso previsto escrito: bienestar/accesibilidad, sin diagnóstico ni signos vitales; revisión legal/clínica; ningún texto de producto promete salud |
| S-P0-2 | P0 | Especificación de métricas, datos y DPIA | M | Alto | Tabla de [SALUD.md](SALUD.md) con sensor, evidencia y riesgo; base legal, minimización, retención y DPIA si procede; borrado/exportación |
| S-P1-1 | P1 | Caída y pre-alarma con evidencia | L | Alto | FPR/día y latencia medidos con ADL y caídas reales o HIL; pre-alarma cancelable; sin auto-112; revisión clínica de los umbrales |
| S-P1-2 | P1 | Inactividad, estancia, baño y sueño como bienestar | M | Medio | Métricas con verdad y límites; baño sin cámara; sueño como proxy, no estadios; textos no diagnósticos |
| S-P1-3 | P1 | Adherencia de uso | S | Medio | Eventos de SOS, medicina y check-in medidos en móvil real; se llama uso, no adherencia terapéutica |
| S-P2-1 | P2 | Marcha y riesgo de caída | L | Medio | Protocolo con verdad, población y revisión clínica; solo si aporta una ganancia medida; si no, se retira la promesa |
| S-P2-2 | P2 | Signos vitales | L | Alto | Solo con sensor certificado, protocolo con verdad y MDR; FC/HRV/SpO2/PA/apnea no se añaden con la pastilla v2 |

### F.4 Emergencias 112

| ID | P | Trabajo | Esfuerzo | Impacto | Criterio de salida |
|---|---|---|---|---|---|
| E-P0-1 | P0 | Botón 112 solo con `ACTION_DIAL` | S/M | Alto | Inspección y test demuestran que el 112 abre el marcador y no inicia la llamada; se corrige el camino actual de `TelecomHelper`; el 112 sigue apagado por defecto y etiquetado SIMULADO |
| E-P0-2 | P0 | Cascada, acuse, timeout y guion | M | Alto | Cascada familiar escrita con canal, timeout, acuse y fallback; guion en pantalla; la persona siempre puede llamar antes; sin promesa de respuesta |
| E-P0-3 | P0 | Revisión legal y regulatoria | M | Alto | Dictamen MDR/RED/GPSR/CRA/GDPR; sin afiliación al 112; riesgos, seguro y responsabilidad identificados; auto-112 prohibido en esta fase |
| E-P1-1 | P1 | Móvil real y simulacro | M | Alto | En un móvil real el botón abre el marcador; la cascada real entrega, acusa y resuelve; simulacro con consentimiento sin llamar al 112; incidentes y tiempos registrados |
| E-P1-2 | P1 | Teleasistencia de partner (opcional) | L | Medio | Acuerdo con central, protocolo, formación, garantía y soporte; el 112 manual sigue siendo el único camino público |
| E-P2-1 | P2 | Auto-112 Fase 6 | L | Alto | Todas las puertas de [EMERGENCIAS-112.md](EMERGENCIAS-112.md): legal, acuerdo, sistema/OEM, seguro, FPR, DPIA, control y operación; si falta una, no se activa |

### F.5 Relación con las fases D

La tabla de fases de la sección D se mantiene: la Fase 5 cubre exterior y
**112 manual**. El auto-112 se separa como **Fase 6** y no se activa en la Fase
5. La frase de la sección D "el 112 sigue apagado por defecto hasta la fase 5"
se interpreta como 112 manual; el auto-112 no se activa en la Fase 5. Esta
precisión no reescribe la tabla D; solo elimina la ambigüedad entre "112
manual" y "auto-112". El orden recomendado es: T-P0 y H-P0 antes de cualquier
claim de hardware; S-P0 y E-P0 antes de un piloto; T-P1 y H-P1 antes de una
vivienda real; Fase 6 solo después de E-P2-1.

## G. Estado de cierre 2026-12-09

Tabla de seguimiento de lo tocado el 9-dic. Un ítem solo se marca RESUELTO
cuando su criterio de salida se ha ejecutado; el código escrito o un test sin
ejecutar no bastan.

| ID | Trabajo | Estado | Qué falta |
|---|---|---|---|
| A-P0-2 | PIN y provisionado sin nube | **CORREGIDO EN CÓDIGO** | Acepta PIN sin nube, panel técnico bloqueado sin PIN y test host; falta móvil real |
| A-P0-3 | Rol SMS | **CORREGIDO EN CÓDIGO** | `SmsRoleStatus` verifica el rol y el provisionado lo solicita; falta móvil real |
| A-P0-4 | SOS en segundo plano | **CORREGIDO EN CÓDIGO** | `SosScheduler`/`SosAlarmReceiver` mantienen la cuenta atrás; test host; falta móvil real |
| A-P0-5 | Restaurar CI y checks | **PARCIAL** | Workflows con triggers/permissions/paths, actionlint 1.7.7 sin errores y `scripts/ci_local.sh`; sigue el `startup_failure`/0 jobs por billing externo y no hay checks obligatorios |
| A-P0-6 | Invitaciones, seed y device | **PARCIAL** | 015 rota el seed, oculta `invite_code` a viewer/device y hace único el device; quedan tokens APNs y pruebas en Supabase real |
| A-P0-7 | Borrado de cuenta y GDPR | **PARCIAL** | Export/delete de datos y borrado de familia en 015; borrar el usuario Auth sigue exigiendo `service_role` |
| A-P1-1 | Sync y batería | **PARCIAL** | Eliminado el refresco de 10 s; Doze/consumo siguen sin medir en móvil real |
| A-P1-2 | Concurrencia AlertEngine | **PARCIAL** | Lock explícito y test de concurrencia; sin dispositivo real |
| A-P1-3 | Kiosk y ADB | **PARCIAL** | Filtrado de paquetes y ADB desactivado en provisionado; sin OEM real |
| A-P1-5 | iOS compilable y con tests | **PARCIAL** | `ios-build.yml` genera proyecto, comprueba esquema, elige simulador y usa `CODE_SIGNING_ALLOWED=NO`; **NO COMPILADO** aquí (sin Xcode/Mac) |
| E-P0-1 | Botón 112 solo con `ACTION_DIAL` | **RESUELTO EN CÓDIGO** | `SosActivity` usa `TelecomHelper.dialOnly(..., "112")`; test `TelecomHelperTest` escrito y **NO EJECUTADO**; falta móvil real y revisión legal |
| H-P0-1 | CAD paramétrico, BOM y guía | **PARCIAL** | Añadidos cupón de ajuste y `TEST_LOG.csv`; **NO IMPRESO NI PROBADO**, sin IP67/antena/rango medidos |
| H-P1-1 | Prototipo construido y ajuste | **PENDIENTE** | No hay unidad física, ni fotos, ni medidas de banco |
| T-P0-1..T-P0-3 | Túnel, casas y HIL | **PENDIENTE** | Sin captura real ni HIL en esta fecha; los artefactos siguen SIMULADO/DISEÑO |

En el working tree del 9-dic-2026, PIN, SMS, SOS, invitaciones/device, GDPR,
sync, concurrencia y kiosk tienen corrección en código y tests host. Siguen sin
probar en móvil real/OEM, Supabase real, iOS compilado o hardware; la CI
externa sigue rota. El canal real de aviso (A-P0-1) sigue pendiente.

## H. Norte de diseño (visión dictada por Nico, 10-dic-2026)

Dirección de producto dictada por Nico en notas de voz (10-dic-2026). Es
norte de diseño, no compromiso de plazo ni de implementación: cada punto
aterriza en los P0/P1 y fases ya existentes, y ninguno cambia el estado de
evidencia del repo. Mientras no haya evidencia ejecutada, todo lo que aquí se
describe sigue siendo DISEÑO o SIMULADO según corresponda.

- **Tag como pastilla intercambiable.** La misma electrónica (IMU y resto de
  sensores) cabe en pulsera o en colgante y la persona cambia de formato sin
  herramientas. Aterriza en la Fase 3, en H-P0/H-P1 (CAD, BOM, ajuste) y en
  los formatos de `Indoor-UWB/docs/TAG_COMODIDAD.md`; la elección de formato
  condiciona la detección de caídas (la z de pulsera no vale igual que la de
  colgante) y debe quedar medida, no supuesta.
- **LazarilloOS: claridad total, llamadas primero.** Capado anti-estafas
  (bloqueos durante llamadas, SMS con enlaces), visor de fotos y 3 niveles de
  uso según la autonomía del mayor (los perfiles Esencial/Medio/Avanzado ya
  existen en código): cuanta menos autonomía, más tapado queda el móvil.
- **App Familia: ver sin invadir.** Ubicación por habitación, alarmas y
  avisos casi en tiempo real, gestión de contactos y fotos del mayor; SIN
  acceso al contenido del móvil del mayor. La privacidad del mayor es un
  requisito de diseño, no una opción.
- **Casa abierta y montable sin conocimientos.** Anclas de instalación
  sencilla, todo open source y sin cámaras. El aviso va en cadena: primero la
  familia y después el 112 (fases 4-6 y sección F.4; el auto-112 sigue
  apagado hasta la Fase 6).
- **Rutinas de hábitos.** Horas por habitación y horas sin ir al baño como
  señales de bienestar que avisan a la familia. Aterriza en T-P1-3 (estancia,
  inactividad, baño y sueño) y S-P1-2 (bienestar, sin cámaras, textos no
  diagnósticos); no se presenta como vigilancia médica.

## I. Gaps de producto acordados (decisiones de Nico, 10-dic-2026)

Cuatro huecos de producto detectados al repasar el estado real del repo,
con la decisión tomada para cada uno. Como en la sección H, esto registra
dirección y criterio de aceptación, no plazos: mientras no haya evidencia
ejecutada, cada punto sigue siendo DISEÑO.

- **Falsos positivos de caída: el túnel de viento es el banco obligatorio.**
  Ninguna alarma de caída se activa en producción sin haber pasado por el
  rig de pruebas (túnel de viento) con sus caídas grabadas y sus no-caídas
  de control. La aceptación no es una sola métrica: falsos positivos al
  mínimo, Y sensibilidad (caídas omitidas) y latencia, todo medido en el
  banco (un detector que nunca avisa no vale). Aterriza en T-P1-2 (caída:
  FPR, latencia y ADL) y S-P1-1 (caída y pre-alarma con evidencia); el
  túnel no sustituye las validaciones ya previstas en esas tareas
  (held-out, HIL, revisión clínica de umbrales), las antecede. Mientras no
  haya cifras del rig, la detección actual sigue siendo SIMULADO.
- **Batería del tag: una semana, dock sencillo, peso mínimo.**
  Objetivo de autonomía ≥ 1 semana por carga, base de carga sencilla tipo
  dock (nada de conectores pequeños para el mayor) y peso mínimo: ni la
  muñeca ni el cuello cargados. La batería baja avisa a la familia (la app
  Familia ya muestra la batería de la pulsera con umbral al 20 %; el aviso
  activo queda por aterrizar en Fase 4). La autonomía ya la cubre el diseño
  actual sobre papel: la config C (light-sleep + IMU-wake) da ~9-18 días con
  250-500 mAh [calculado en TAG_COMODIDAD.md]; lo que falta es el dock de
  carga, confirmar el peso en formato y medir la autonomía real del rig.
- **Cascada de emergencia: confirmación en cada aviso, 112 al final.**
  Cada aviso lleva confirmación de entrega y de lectura (los acuses y
  resoluciones de la 015 son la base). La vía por defecto sigue siendo el
  aviso a familiares autorizados primero y, si nadie responde, 112. La
  idea de escalar directo con confianza alta multi-sensor (caída IMU +
  ritmo cardíaco anómalo + inmovilidad) queda registrada como HIPÓTESIS
  pendiente de validar: no hay umbral ni disparador aprobado, el auto-112
  permanece apagado por defecto y condicionado a todas las puertas de
  E-P2-1 y F.4. Pendiente de investigar: envío de la ubicación al 112
  cuando el mayor no puede hablar (mensaje automatizado o voz con LLM).
  El ritmo cardíaco no existe aún en el tag (es hardware futuro,
  sección H).
- **Legal: consentimiento explícito del mayor como requisito de diseño.**
  El mayor consiente de forma explícita el sistema y lo que comparte; es un
  requisito de diseño, no un texto legal a posteriori (complementa el ack
  GDPR de la 015), y no sustituye la revisión y el cumplimiento legal
  aplicables. Si el proyecto se comercializa, la certificación (CE /
  dispositivo de seguridad) queda como tema pendiente declarado; no bloquea
  el desarrollo open source.
