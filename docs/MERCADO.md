# Estudio de mercado: LazarilloOS

**Fecha del estudio:** 2026-12-09
**Ámbito:** España y Europa. Mercado de teleasistencia, competencia, regulación y posicionamiento.
**Uso:** documento de trabajo interno. No es una encuesta propia, no es asesoría legal y no sustituye una validación comercial.

> **Tesis en una frase:** LazarilloOS **no** es teleasistencia; es una capa de accesibilidad y coordinación familiar sobre Android barato. Su foso potencial es el trabajo técnico del TFM (Trabajo Fin de Máster: UWB + CSI de Wi-Fi local), no la app por sí sola. La propuesta v2 (8-dic-2026) añade hardware por fases, pero no cambia esta tesis ni el estado actual. La marca Lazarillo LLC es un riesgo que debe resolverse antes de invertir en marca.

## 0. Cómo leer este documento

| Etiqueta | Significado |
|---|---|
| **Hecho** | Dato publicado por la fuente citada. |
| **Estimación** | Cálculo propio u orientación a partir de datos publicados. No es una medición. |
| **Inferencia** | Hipótesis de trabajo. No está validada con clientes ni con una encuesta propia. |

Las cifras de mercado son las del informe de mercado de 2026-12-09. Además de esas cifras, se incluyen datos de contexto y precios de competidores tomados de fuentes públicas, siempre citados; no sustituyen las cifras del informe. Cuando se añade un cálculo o una lectura propia, se marca como estimación. Las fuentes están numeradas al final (S1, S2, etc.).

## 1. Resumen ejecutivo

### 1.1 Qué es y qué no es LazarilloOS

| Sí es | No es |
|---|---|
| Una capa de accesibilidad para el móvil del mayor: fichas grandes, perfiles Esencial/Medio/Avanzado, avisos y SOS a la familia. | Una central de teleasistencia 24/7 con operadores, protocolos y certificaciones. |
| Una app de familia para coordinar varios mayores, contactos, avisos y ajustes. | Un dispositivo médico ni un sistema de detección de caídas validado. |
| Un producto software que funciona sobre un Android barato; en la versión actual, sin hardware propio. | Un sustituto del 112 ni un servicio de emergencias. |
| Una nube de sincronización familia-mayor (Supabase) con avisos todavía simulados. | Un producto con hardware propio desplegado (pulsera, balizas, radar): la propuesta v2 lo plantea por fases, pero hoy no existe (ver §7). |
| La base de un futuro sensing local (UWB + CSI) si el TFM se valida. | Una capacidad ya desplegada en viviendas reales. |

Evidencia interna: [README](../README.md), [PRODUCTO_ESTADO.md](PRODUCTO_ESTADO.md), [PERFILES-SIMPLIFICACION.md](PERFILES-SIMPLIFICACION.md) y [TFM-PLAN.md](TFM-PLAN.md). Todo aviso a personas sigue siendo simulado; no hay hardware probado ni validación clínica.

### 1.2 Tesis

1. **El mercado de teleasistencia es grande en usuarios y pequeño en valor por usuario.** En España, la teleasistencia concentra el 66% de los usuarios del sector pero solo el 9% del valor facturado (S1). Es un negocio de contrato público, volumen y ticket bajo, no un mercado libre de alto margen.
2. **El 92% de los usuarios del sector es público y el 8% privado** (S2). El espacio privado es minoritario, pero tiene precios más altos (20-40 €/mes) y margen para propuestas de pago (S7). La mayor parte del mercado no se gana con una app: se gana con licitaciones, central y marca.
3. **El hueco no es "otra teleasistencia".** Es la capa que falta entre la teleasistencia pública, la familia y el móvil: menos fricción, varios mayores, perfiles, avisos, privacidad y un Android que ya está en casa. LazarilloOS debe complementar, no sustituir.
4. **El TFM es el foso técnico potencial.** UWB + CSI de Wi-Fi local puede dar presencia, actividad y localización sin nube y sin wearable; eso sería difícil de copiar por una app. Pero hoy es investigación: una sala, un tag, sin validación en vivienda ni clínica. El foso está en construcción, no construido.
5. **La marca es un riesgo actual.** Lazarillo LLC opera comercialmente una app "Lazarillo" de navegación accesible, con más de 100.000 descargas en Google Play (S25). No se ha verificado un registro de marca en fuentes abiertas; eso no prueba que no exista. Antes de invertir en marca hay que hacer clearance o renombrar.
6. **Recomendación:** lanzar ahora el posicionamiento A (familia + accesibilidad sin central) y el C (sensing local B2B2C en piloto); B (teleasistencia aumentada con central) solo con un partner que aporte central, certificaciones, soporte y seguro.

### 1.3 Cifras clave

| Indicador | Valor | Tipo | Fuente |
|---|---:|---|---|
| Mercado español de teleasistencia, 2025 | 260 M€ | Hecho | S1 |
| Crecimiento de la teleasistencia, 2025 | +8,3% | Hecho | S1 |
| Usuarios de teleasistencia en España, 2025 | 1.365.000 | Hecho | S1 |
| Usuarios totales del sector (teleasistencia + ayuda a domicilio) | 2.060.000 | Hecho | S1 |
| Peso público / privado del total del sector | 92% / 8% | Hecho | S2 |
| Usuarios de teleasistencia en Europa, 2025 | 9,7 millones | Hecho | S3 |
| Valor del mercado europeo de teleasistencia, 2025 | 3.900 M€ | Hecho | S3 |
| Población española de 65 años o más, 1-1-2025 | 20,7% (10,18 M) | Hecho | S4 |
| Soledad no deseada, 65-74 años / 75 y más | 14,5% / 20,0% | Hecho | S5, S6 |
| Aportación pública típica de teleasistencia | 0-12 €/mes | Hecho orientativo | S8 |
| Teleasistencia privada | 20-40 €/mes | Hecho orientativo | S7 |
| Disposición a pagar sin central | 5-10 €/mes | Inferencia | Este documento |
| Disposición a pagar con central | 15-25 €/mes | Inferencia | Este documento |

Nota: el 92%/8% se refiere al conjunto de usuarios de teleasistencia y ayuda a domicilio, no solo a teleasistencia. Es la lectura que hace la fuente del sector (S2).

## 2. Mercado España y Europa

### 2.1 España: muchos usuarios, poco valor por usuario

El Observatorio Sectorial DBK de INFORMA publicó en septiembre de 2026 los datos de 2025: el sector de servicios asistenciales a domicilio facturó 2.850 M€, de los cuales 2.590 M€ fueron ayuda a domicilio y 260 M€ teleasistencia. La teleasistencia creció un 8,3%, por encima del sector (7,5%), y reunió 1.365.000 usuarios de los 2.060.000 totales (S1).

| Dato 2025 | Valor | Lectura |
|---|---:|---|
| Valor del sector | 2.850 M€ | Incluye ayuda a domicilio y teleasistencia. |
| Valor de teleasistencia | 260 M€ (9%) | La teleasistencia es el 9% del valor. |
| Usuarios de teleasistencia | 1.365.000 (66%) | La teleasistencia es el 66% de los usuarios. |
| Usuarios totales | 2.060.000 | Primer año por encima de 2 millones. |
| Crecimiento del sector | +7,5% | Once ejercicios consecutivos de crecimiento. |
| Crecimiento de teleasistencia | +8,3% | Más dinámico que el sector. |
| Concentración | Top 5: 51,1%; Top 10: 62,3% | Mercado concentrado en grandes operadores. |
| Público / privado | 92% / 8% | El sistema público atiende a cerca de 1,9 M de personas. |

**Lectura:** la teleasistencia española es un servicio de volumen y contrato público. El valor medio por usuario es bajo: 260 M€ entre 1.365.000 usuarios equivalen a unos 190 €/usuario/año, o unos 16 €/mes de media (estimación propia a partir de S1). Esa media mezcla copagos públicos bajos con precios privados altos; no debe usarse como precio de venta.

**Precios.** La aportación del usuario al servicio público depende de la comunidad autónoma, la renta y el grado de dependencia; las referencias públicas habituales son 0-12 €/mes, con muchos casos gratuitos (S8). La teleasistencia privada se mueve en torno a 20-40 €/mes (S7). Los comparadores consultados manejan rangos algo distintos (18-50 €/mes) según dispositivo, GPS, detección de caídas y permanencia; son precios orientativos, no una tarifa única (S7, S8, S9).

**Implicación para LazarilloOS:** no se puede competir con el servicio público en precio. Tampoco se debe intentar sustituirlo. La oportunidad está en las familias que ya tienen teleasistencia pública pero quieren más información y coordinación, en las que esperan plaza, en las que no cumplen requisitos y en las que tienen varios mayores. Es una propuesta complementaria, no un sustituto.

### 2.2 Europa: más valor, mismos incumbents

Berg Insight estima que a finales de 2025 había 9,7 millones de usuarios de teleasistencia en Europa y que el mercado valía 3.900 M€. La consultora proyecta 14,1 millones de usuarios y 5.600 M€ en 2030, con crecimientos anuales del 7,8% en usuarios y 7,6% en valor (S3). Los proveedores líderes citados son Tunstall, Legrand, TeleAlarm (Assa Abloy), Careium y Chubb; Careium destaca en los países nórdicos y Reino Unido, y hay una lista larga de fabricantes de equipos y software (S3).

La cifra europea no es directamente comparable con la española: Berg Insight incluye sistemas domiciliarios y móviles, y su definición de Europa no coincide con la del informe español. Aun así, marca la dirección: el mercado europeo es mucho mayor, está consolidado y lo dominan operadores con central, hardware y contratos públicos. Para un producto pequeño, entrar en Europa de golpe no es realista; España primero, y después países con idioma y canal accesibles.

### 2.3 Envejecimiento y soledad

El INE sitúa la población de 65 años o más en el 20,7% a 1 de enero de 2025: 10.178.625 personas (S4). Es la primera vez que se superan los 10 millones. Las proyecciones del INE recogidas por el CSIC llevan esa proporción al 29,6% en 2046 (S34), pero son proyecciones, no una realidad actual.

La soledad no deseada afecta al 14,5% de las personas de 65-74 años y al 20,0% de las de 75 y más, según el Barómetro de SoledadES (S5, S6). En las grandes ciudades, la prevalencia entre personas de 65 y más llega al 25,1%, frente al 12,7% en municipios pequeños (S5). La soledad no es lo mismo que vivir solo, y no todo mayor necesita teleasistencia; pero sí hay una demanda de compañía, coordinación familiar y facilidad de uso que no se resuelve con un botón.

**Lectura:** el envejecimiento y la soledad sostienen la demanda, pero no justifican por sí solos un producto. La propuesta tiene que ser útil para la familia y para el mayor en el día a día, no solo en la emergencia. Y no debe prometer resultados de salud que no puede demostrar.

### 2.4 Dónde está el hueco

| Segmento | Necesidad | Encaje de LazarilloOS | Tipo |
|---|---|---|---|
| Familia con teleasistencia pública | Saber más, coordinar avisos, ajustar el móvil | Alto: capa complementaria, no sustituye la central | Estimación |
| Familia en lista de espera o sin derecho a teleasistencia | Protección inmediata y tranquilidad | Alto: app y familia, sin central; precio bajo | Estimación |
| Varios mayores en la misma familia | Una sola app para todos | Alto: multi-mayor ya diseñado | Hecho interno |
| Mayor que rechaza el colgante | Seguridad sin wearable | Medio: el móvil es el dispositivo en la versión actual; la propuesta v2 añade pastilla/colgante, no construida ni validada | Estimación |
| Familia preocupada por privacidad | Datos en casa, mínimo cloud | Medio: dirección local-first del TFM; la app actual usa Supabase. En v2 la privacidad es minimización y control familiar, no autonomía del mayor (§7.6) | Estimación |
| Residencia o ayuda a domicilio | Sensing local, personal y caídas | Medio: piloto B2B2C con UWB/CSI; no hay producto | Estimación |

## 3. Competencia

### 3.1 Cómo leer la tabla

La tabla mezcla competidores directos (teleasistencia), adyacentes (relojes, altavoces, launchers) y proveedores B2B (UWB industrial). No todos compiten por el mismo presupuesto. Los precios son los publicados o estimados a 2026-12-09; "n.d." significa no publicado. Cuando el precio es de otro país, se indica. Ningún precio de esta tabla debe tomarse como tarifa cerrada.

### 3.2 Tabla de competidores

| Competidor | Propuesta | Precio público | Fortalezas / debilidades | Solape |
|---|---|---|---|---|
| **Lazarillo LLC** | App "Lazarillo" de GPS accesible y mapas indoor/outdoor para personas ciegas y baja visión; mapas para empresas e instituciones. | Gratis para el usuario; B2B n.d. | Fortalezas: 100.000+ descargas Android, comunidad internacional, marca reconocida en accesibilidad, contratos con ciudades y espacios. Debilidades: no es teleasistencia ni una capa familia multi-mayor; no consta que tenga central 24/7; por enfoque, su público principal no es el mayor general. | **Bajo en producto; alto en nombre y territorio de accesibilidad.** Riesgo de confusión de marca. |
| **Cruz Roja** | Teleasistencia pública y privada, domiciliaria y móvil, con central 24/7, voluntariado y acompañamiento. | Público: 0-12 €/mes (copago); privado: 25-30 €/mes; app móvil: 10-15,50 €/mes. | Fortalezas: confianza, cobertura nacional, contratos públicos, red social, marca. Debilidades: dispositivo básico, listas de espera en la vía pública, poca personalización familiar, precio privado medio-alto. | **Alto** en seguridad y teleasistencia; bajo en accesibilidad de interfaz. |
| **Tunstall Televida** | Teleasistencia 24/7 con terminal, pulsador, sensores y centros de atención; marca española de Tunstall. | 20-50 €/mes estimado en privado; público por contrato. No publica tarifa única. | Fortalezas: 320.000 usuarios, 24% de la teleasistencia española, 1.000 profesionales, 5 comunidades autónomas, sensores y procesos certificados. Debilidades: foco B2B y público, hardware, app familiar menos diferencial, precio. | **Alto** en teleasistencia; medio en capa familia. |
| **Careium** | Teleasistencia, alarmas domiciliares y móviles, sensores y monitorización 24/7; fuerte en Suecia, Noruega, Países Bajos y Reino Unido. | n.d.; B2B y contratos públicos. Catálogo de servicios 2026. | Fortalezas: más de 400.000 usuarios conectados, cuatro centros 24/7, app i-care, hardware digital, escala europea. Debilidades: no consta marca de consumo en España, foco B2B, hardware y contratos. | **Medio** en Europa; bajo en España hoy. |
| **Vivago** | Reloj de bienestar y seguridad: actividad, sueño, ritmo circadiano, alarmas automáticas y control de deambulación. | n.d. en España; ejemplo público en Reino Unido: 30 £/mes. | Fortalezas: sensing pasivo, alarmas automáticas, 100.000 usuarios, software con aprobación de producto sanitario, alta adherencia declarada. Debilidades: B2B, reloj, poca marca de consumo, precio y disponibilidad no públicos en España. | **Medio**: wearable y analítica; alto con la visión de sensing del TFM. |
| **Nobi** | Lámpara de techo con sensores e IA para detectar caídas y prevenir riesgos, sin wearable; voz bidireccional y datos para cuidadores. | n.d. oficial; distribuidor en EE. UU.: 240 $/mes el primer año por 1 lámpara, 65 $/mes después. | Fortalezas: sin wearable, cobertura por habitación, prevención, privacidad con imágenes difuminadas, integración con sistemas de residencias. Debilidades: caro, instalación profesional, cobertura limitada a habitaciones con lámpara, foco B2B; disponibilidad en España no verificada. | **Medio**: detección ambiental; alto con sensing local sin wearable. |
| **Apple Watch** | Reloj con detección de caídas, detección de accidentes, SOS de emergencia y salud; requiere iPhone. | 259 € (SE 3) a 469 € (Series 11) en España; sin central 24/7. | Fortalezas: marca, sensores, SOS automático, ecosistema, gran base. Debilidades: requiere iPhone, batería diaria, no detecta todas las caídas, no es teleasistencia ni capa familia, precio de entrada alto. | **Medio-alto** para familias con iPhone y mayor tecnológico; bajo para el resto. |
| **Samsung / Google** | Galaxy Watch y Pixel Watch con detección de caídas y SOS; integración Android. | n.d.; hardware según modelo y promoción; sin central 24/7. | Fortalezas: Android, amplia gama, SOS y detección de caídas, integración con el móvil. Debilidades: no es teleasistencia, no detecta todas las caídas, configuración y batería, sin capa familia multi-mayor. | **Medio** en seguridad de consumo; bajo en teleasistencia. |
| **Amazon** | Alexa Emergency Assist: respuesta urgente 24/7 por voz, alertas de humo/CO y contactos; Alexa Together ya no está disponible (actualización oficial de 21-05-2025). | 5,99 $/mes o 59 $/año (EE. UU., Prime); solo EE. UU. | Fortalezas: precio bajo, voz, base de Echo, agente 24/7. Debilidades: solo EE. UU., no anuncia detección de caídas, depende de corriente e internet, alcance de voz, privacidad, no es teleasistencia completa. | **Bajo hoy en España; alto si Amazon lo lanzara aquí.** |
| **Pozyx / Sewio / Ubudu** | RTLS UWB industrial para localizar personas y activos; anclas, tags y software; algunos casos en residencias. | Pozyx: kit de evaluación 5.935 $ y kit de producción 7.995 $; Sewio/Ubudu: a medida, B2B. | Fortalezas: precisión de 10-30 cm, escalabilidad, APIs, integración industrial, casos de cuidado. Debilidades: coste, instalación, tags, foco B2B, no es teleasistencia ni app familiar. | **Medio con el TFM**; bajo con la app actual. |
| **Durcal** | Reloj GPS con botón SOS, detección de caídas y central 24/7 de Movistar Prosegur; app familiar. | 19,92-24,90 €/mes; contrato de 12 meses; reloj incluido. | Fortalezas: producto integrado, central real, GPS, marca española, app, 20.000+ familias declaradas. Debilidades: suscripción, reloj, no es capa de accesibilidad, dependencia de central y permanencia. | **Alto** en teleasistencia privada; medio en app familia. |
| **BIG Launcher / BaldPhone** | Launchers Android para mayores y baja visión: botones grandes, SOS, recordatorios, teclado y ayuda remota. | BIG: 3,49 $/mes, 13,99 $/año o 40,99 $ único; suite 5,99 $/mes, 28,99 $/año o 79,99 $ único (precio mostrado para EE. UU.). BaldPhone: gratis. | Fortalezas: baratos, funcionan en móviles viejos, accesibilidad real, SOS, ayuda remota en BIG. Debilidades: no tienen central 24/7 ni nube familiar multi-mayor; BaldPhone es open source y su última versión en F-Droid es de 2020, puede estar desactualizado. | **Alto** en accesibilidad; bajo en seguridad y teleasistencia. |

### 3.3 Mapa competitivo

Mapa cualitativo, no una matriz estadística. Los ejes son "central 24/7" y "accesibilidad + capa familia".

| | Central 24/7 alta | Central 24/7 baja |
|---|---|---|
| **Accesibilidad + familia alta** | Hueco: nadie ofrece hoy una capa fuerte de accesibilidad/familia integrada con una central. | LazarilloOS; BIG Launcher/BaldPhone; Lazarillo LLC (solo accesibilidad, no familia). |
| **Accesibilidad + familia baja** | Cruz Roja, Tunstall Televida, Careium, Durcal. | Apple Watch, Samsung/Google, Amazon; Pozyx/Sewio/Ubudu (B2B). |

**Lectura:** el espacio más defendible para LazarilloOS no es "mejor teleasistencia" ni "mejor launcher". Es la combinación de accesibilidad, familia y varios mayores, con una central externa cuando haga falta. Ese es el puente hacia B: no construir la central, integrarla.

### 3.4 Lectura competitiva

- **Los incumbents tienen confianza, central, contratos y marca.** No se les desplaza con una app más barata; se les complementa o se les compite en un nicho que no atienden.
- **Los launchers son baratos o gratis.** Competir solo por precio de accesibilidad es mal negocio; la diferencia debe ser la capa familia, la coordinación y el sensing.
- **Los relojes tienen hardware y marca, pero no central ni familia multi-mayor.** Su punto débil es la configuración, la batería y la dependencia del ecosistema.
- **El UWB industrial es caro y B2B.** No es competencia directa hoy, pero sí referencia tecnológica y posible socio para C.
- **Lazarillo LLC no es competidor de producto, pero sí de nombre.** La coincidencia en accesibilidad agrava el riesgo de marca.

## 4. Regulación y tendencias

### 4.1 Tabla de regulación

| Tema | Qué es | Tipo | Implicación para LazarilloOS |
|---|---|---|---|
| **112** | Número único europeo de emergencias, gratuito, disponible en toda la UE; no es un servicio de información ni sustituye a los servicios de emergencia. | Hecho (S26) | La app no debe presentarse como servicio de emergencia ni prometer atención 24/7. Cualquier botón 112 debe llevar a una llamada del sistema o a un protocolo revisado; hoy está apagado por defecto y simulado. La propuesta v2 mantiene el 112 automático apagado hasta la Fase 6 (posterior a las fases 0-5) y solo lo contempla si las falsas alarmas son bajas y hay integración de OEM/sistema. |
| **MDR** | Reglamento (UE) 2017/745 de productos sanitarios. El software puede ser producto sanitario si su finalidad declarada es diagnóstico, prevención, monitorización, tratamiento o alivio de una enfermedad, lesión o discapacidad. | Hecho (S28) | Si se añade monitorización fisiológica (FC, SpO2, PA, ECG, apnea) o claims de salud, la calificación como producto sanitario es probable; el software de monitorización suele caer al menos en clase IIa (Regla 11) y requiere organismo notificado. La detección de caídas, inactividad, sueño, baño, marcha o adherencia se puede tratar como bienestar de bajo riesgo si no se presenta como diagnóstico, prevención o tratamiento; la finalidad declarada manda. Es una estimación legal, no una certificación. |
| **EU AI Act** | Reglamento (UE) 2024/1689, basado en riesgo. Los sistemas de IA de alto riesgo incluyen los productos sanitarios que requieren evaluación de conformidad con tercero; el calendario de alto riesgo para productos del Anexo I se desplazó a 2028 con el Digital Omnibus de 2026. | Hecho (S29) | Si LazarilloOS incorpora IA para caídas o salud y se califica como producto sanitario, se aplican MDR y AI Act en paralelo. Si se queda en accesibilidad y bienestar sin claims médicos, la carga es menor. Verificar el calendario vigente antes de invertir. |
| **GDPR** | Reglamento (UE) 2016/679: base jurídica, consentimiento, minimización, seguridad, derechos y notificación de brechas. Los datos de salud son categoría especial. | Hecho (S27) | La app trata datos de personas mayores y de familia; puede tratar datos de salud o vulnerabilidad. Hace falta base jurídica, información clara, DPIA si procede, contrato con Supabase, cifrado y minimización. La privacidad local reduce riesgo, pero hoy hay nube. |
| **EAA / Ley 11/2023** | Directiva (UE) 2019/882 de accesibilidad de productos y servicios, transpuesta por la Ley 11/2023; aplicable desde el 28 de junio de 2025 a determinados productos y servicios. | Hecho (S30) | No está claro que una app privada de cuidado quede automáticamente en su ámbito; el comercio electrónico y determinados servicios sí. En todo caso, la accesibilidad es requisito de compra pública y una ventaja de producto. Las microempresas de servicios tienen exenciones. |
| **Compra pública** | Ley 9/2017 de Contratos del Sector Público; incluye criterios sociales, innovación y el procedimiento de asociación para la innovación. | Hecho (S31) | Es un canal de alto valor pero lento: solvencia, pliegos, pilotos, certificaciones y tiempo. No debe ser el primer canal de una startup sin track record. |
| **Kit Digital** | Programa de bonos para digitalización de pymes; las últimas convocatorias cerraron el 31 de octubre de 2025 y a 2026-12-09 no consta una convocatoria abierta. | Hecho (S32) | No se debe construir el negocio sobre Kit Digital. Podría financiar digitalización de pequeñas residencias o clínicas si se reabriera, pero hoy no es una vía disponible. Hay anuncios de una fase futura, sin convocatoria publicada: no se deben tratar como confirmación. |
| **Tendencias** | Digitalización de la teleasistencia, sensores, analítica, IA, envejecimiento, presión de presupuestos públicos y más exigencia de privacidad. | Estimación | Favorece la capa de accesibilidad y el sensing local, pero también aumenta la competencia de grandes operadores y la exigencia de certificaciones. La ventaja debe ser concreta: coste, privacidad, facilidad o integración. |

### 4.2 Implicaciones regulatorias

1. **No hacer claims médicos ni de caídas hasta validar y, si hace falta, certificar.** El producto actual no infiere caídas; esa honestidad es una ventaja, no una limitación que haya que esconder.
2. **Presupuesto de compliance desde el principio:** privacidad, DPIA, contratos de encargado, seguridad, accesibilidad y revisión legal de textos.
3. **La accesibilidad es más que una obligación:** es un diferenciador en un mercado donde los mayores y las familias sufren interfaces hostiles.
4. **La central 24/7 no se inventa:** si se quiere vender como teleasistencia, hace falta un partner regulado, protocolos, seguro y soporte.
5. **No depender de una subvención:** Kit Digital está cerrado y la compra pública es lenta; el producto debe poder venderse sin ellas.

## 5. Posicionamiento

### 5.1 Dónde gana LazarilloOS

| Ventaja | Por qué importa | Estado |
|---|---|---|
| **Coste 0 de hardware (versión actual)** | Usa el Android que la familia ya tiene o un móvil barato; no hay que instalar un terminal ni comprar una pulsera. | Hecho: el producto actual es software; la propuesta v2 tiene coste de materiales, no precio de venta (§7.3). |
| **Android barato** | La base de móviles Android es amplia y hay terminales de gama baja disponibles. | Hecho: apps Android; no requiere gama alta. |
| **Multi-mayor** | Una familia puede gestionar varios mayores desde una app, no una cuenta por mayor. | Hecho interno: diseño multi-familia/multi-mayor. |
| **Privacidad local** | El TFM plantea procesamiento local de UWB/CSI, sin nube obligatoria. | Dirección: el TFM es local; la app actual sincroniza con Supabase. No es 100% local hoy. En v2, la privacidad es minimización y control familiar, no autonomía del mayor (§7.6). |
| **Honestidad** | El producto actual no infiere caídas, marca los avisos como simulados y no promete teleasistencia. | Hecho interno: README y PRODUCTO_ESTADO. La detección de caída de la pastilla v2 es una propuesta de Fase 3, no validada. |
| **Español y contexto** | Idioma, 112, dependencia, familias y residencias en España. | Hecho: producto y documentación en español. |
| **Perfiles** | Esencial/Medio/Avanzado adaptan la interfaz sin cambiar el motor de avisos. | Hecho interno: implementado (migración 007 y docs); tests presentes, ejecución completa no re-verificada. |
| **Anti-estafa** | Menos superficie de riesgo: sin tienda de apps, lista blanca de apps, interfaz cerrada. | Potencial: no es una feature dedicada; hay que medirlo. |

### 5.2 Dónde no gana LazarilloOS

| Carencia | Por qué importa | Consecuencia |
|---|---|---|
| **Central 24/7** | Es lo que compra la familia cuando hay una emergencia real. | Sin partner, no se puede vender como teleasistencia. |
| **Certificaciones** | MDR, ISO 27001, ENS, protocolos de central. | Vender a administración o residencias exige tiempo y dinero. |
| **Soporte** | El mayor y la familia necesitan ayuda humana, no solo una app. | Sin soporte, el churn y el riesgo reputacional suben. |
| **Hardware** | Un móvil puede fallar, quedarse sin batería o no llevarse encima. | La seguridad depende de un dispositivo que no controlamos; v2 añade hardware propio, aún no construido ni probado. |
| **Escala** | No hay despliegue real, ni dispositivo probado, ni base de clientes. | Los clientes grandes no compran pilots indefinidos. |
| **Marca** | Lazarillo LLC ya usa el nombre en accesibilidad. | Riesgo de confusión y de inversión perdida en marca. |
| **Venta pública** | Sin track record ni solvencia, la licitación es difícil. | No es el primer canal. |

### 5.3 Disposición a pagar (WTP)

La estimación de trabajo es:

- **5-10 €/mes sin central**, para una capa de accesibilidad, familia y avisos.
- **15-25 €/mes con central**, si se integra teleasistencia de un partner.

Es una **inferencia**, no una medición. Se apoya en que la teleasistencia privada cuesta 20-40 €/mes (S7) y en que el servicio público tiene copagos de 0-12 €/mes (S8). El precio de 5-10 €/mes solo es plausible si el valor percibido es "tranquilidad y coordinación familiar", no "teleasistencia". El de 15-25 €/mes solo es plausible con central, soporte y margen para el partner; no está validado.

**Cómo medirlo:** 15-20 entrevistas a familias, prueba de precio de Van Westendorp, una "fake door" con precio real y un piloto de 4 semanas. Medir pago, uso semanal, soporte por familia y abandono. No confundir intención declarada con compra.

## 6. Tres posicionamientos

### 6.1 Comparación

| | **A. Familia + accesibilidad sin central** | **B. Teleasistencia aumentada con central** | **C. Sensing local B2B2C** |
|---|---|---|---|
| **Cliente** | Familia con un mayor, varios mayores o mayor tecnológico. | Familia que quiere teleasistencia privada o híbrida. | Residencia, ayuda a domicilio o gestor de casos. |
| **Oferta** | App del mayor + app familia + perfiles + avisos + SOS a familia; 112 opt-in. | A + central 24/7 de un partner + protocolos + hardware si hace falta. | UWB/CSI local + instalación + panel para cuidadores; el sensing no depende de wearable, con la pastilla v2 como pieza aparte. |
| **Precio** | 5-10 €/mes o freemium. | 15-25 €/mes, con reparto para el partner. | Piloto y contrato B2B; precio a definir con el socio. |
| **Pros** | Encaja con lo construido; coste bajo; rápido de probar; no depende de certificaciones. | Mayor WTP, confianza, canal privado y posible canal público. | Foso técnico, privacidad, diferenciación, ticket B2B. |
| **Contras** | No resuelve la emergencia real; soporte; churn; competencia de launchers gratis. | Requiere partner, certificaciones, seguro, soporte y margen. | Hardware, instalación, venta lenta, riesgo técnico y regulatorio. |
| **Experimento mínimo** | 15 familias, 4 semanas, precio real. | 3 cartas de intención con centrales; 10 familias; prueba de precio. | 1 vivienda, 6 anclas UWB + 3 nodos CSI, 2-3 residentes, 2 semanas. |
| **Criterio de éxito** | 60% de uso semanal; 30% pagaría ≥5 €/mes; soporte <10 min/familia/semana. | Partner con integración clara; 50% de conversión a 15 €/mes; unit economics positivos. | Instalación <2 h; errores de zona/alertas medidos; aceptación del personal; sin claims médicos. |
| **Decisión** | **Ahora.** | **Solo con partner.** | **Ahora, en piloto.** |

### 6.2 A: Familia + accesibilidad sin central

**Qué se vende:** "El móvil de tu madre, más fácil; y tú, más tranquilo". La familia configura el perfil, ve avisos y coordina contactos; el mayor usa un móvil simplificado. No hay central; si hay emergencia, el mayor llama a la familia o al 112.

**Pros:** es lo que ya está construido; se puede probar con familias reales; no exige certificación médica; el precio bajo encaja con la disposición a pagar estimada; el multi-mayor es un diferenciador real.

**Contras:** no sustituye a la teleasistencia; la familia sigue siendo la que responde; el soporte puede comerse el margen; compite con launchers gratis y con la configuración gratuita de Android; el riesgo de "app que no se usa" es alto.

**Experimento mínimo:** reclutar 15 familias con un mayor que use Android y tenga al menos un familiar interesado. Cuatro semanas. Medir: instalación completada, uso semanal del mayor, uso semanal de la familia, avisos generados, tiempo de soporte, intención de pago y pago real con una "fake door" a 5, 8 y 10 €/mes. Éxito: 60% de uso semanal, 30% pagaría al menos 5 €/mes, soporte menor de 10 minutos por familia y semana, y ningún incidente crítico por prometer lo que no hace.

### 6.3 B: Teleasistencia aumentada con central

**Qué se vende:** "La teleasistencia de siempre, con una app familiar que sí entiende el móvil del mayor". LazarilloOS aporta la capa de accesibilidad, familia y datos; el partner aporta central 24/7, protocolos, certificaciones, hardware y seguro.

**Pros:** mayor disposición a pagar; la familia compra tranquilidad real; se puede vender a privado y, con el partner, a público; el partner aporta confianza y marca.

**Contras:** sin partner no existe; el margen se reparte; el partner puede imponer su app; la integración técnica y contractual es lenta; la responsabilidad legal y el seguro son serios; el precio de 15-25 €/mes puede quedarse corto si el partner cobra mucho.

**Experimento mínimo:** identificar 3 centrales o proveedores (Cruz Roja, Tunstall/Atenzia, Movistar Prosegur, Careium) y conseguir 3 cartas de intención no vinculantes. Definir integración: API de avisos, consentimiento, protocolo, datos, soporte y reparto. Probar con 10 familias y un precio de 15-25 €/mes. Éxito: integración clara en menos de 8 semanas, 50% de conversión al precio de prueba, margen positivo después de pagar al partner y soporte, y un protocolo de emergencia auditado.

### 6.4 C: Sensing local B2B2C

**Qué se vende:** "Presencia, actividad y localización dentro de casa, sin depender de wearable y sin mandar datos a la nube". UWB + CSI local, instalado en una vivienda o residencia, con un panel para cuidadores. La pastilla v2 es una pieza aparte; este posicionamiento no la exige. No es un producto médico ni una central.

**Pros:** es la vía al foso técnico del TFM; la privacidad local es un argumento fuerte; no depende de que el mayor lleve un reloj; puede venderse a residencias, ayuda a domicilio o seguros; el ticket B2B es mayor.

**Contras:** hardware, instalación y calibración; una vivienda no es un laboratorio; la venta B2B es lenta; el riesgo regulatorio si se hacen claims de caídas o salud; la competencia de Nobi, Vivago, Pozyx y grandes operadores; el TFM aún no está validado.

**Experimento mínimo:** una vivienda real con 6 anclas UWB y 3 nodos CSI, 2-3 residentes, 2 semanas. Medir: tiempo de instalación, cobertura por zona, errores de posición, falsos positivos/negativos de presencia, aceptación del personal, consentimiento y privacidad. Éxito: instalación en menos de 2 horas, mapa de zonas estable, alertas explicables, aceptación del personal y ningún claim médico. Si no se cumple, el TFM sigue siendo investigación, no producto.

### 6.5 Recomendación

**A + C ahora. B solo con partner.**

- **0-3 meses:** piloto A con 15 familias; piloto C en una vivienda; clearance de marca; revisión legal de textos y privacidad; medir WTP real.
- **3-6 meses:** decidir si A escala o se queda en nicho; buscar socio para C; abrir conversaciones B con 3 centrales; no construir central propia.
- **6-12 meses:** si B tiene partner, integración y unit economics, lanzar B; si no, mantener A+C y no prometer teleasistencia.
- **Condición de parada:** si A no alcanza uso semanal o WTP, no invertir en growth; si C no instala en menos de 2 horas o no es estable, no venderlo como producto; si no hay partner para B, no lanzarlo.

**Propuesta v2.** La propuesta Lazarillo + LazarilloOS v2 (8-dic-2026) no sustituye a A/B/C: es una ruta de I+D con hardware propio (móvil kiosco, pastilla y casa) que se detalla en §7. Hasta la Fase 4 no hay nada instalable en casa con un mayor. El discurso comercial no cambia: A sigue siendo lo construido; A y C son lo pilotable; B sigue exigiendo partner; el 112 automático y los avisos reales siguen apagados o simulados.

## 7. Propuesta Lazarillo + LazarilloOS v2 (8-dic-2026)

**Qué es.** Propuesta de producto de tres piezas fechada el 8-dic-2026 para pasar de la capa software actual a un sistema domiciliario con hardware propio. Es un plan de I+D por fases, no un producto disponible: **hasta la Fase 4 no hay nada instalable en casa con un mayor**. El repo a 9-dic-2026 sigue siendo LazarilloOS (software; avisos simulados; sin hardware nuevo). La propuesta usa los nombres "Lazarillo" y "LazarilloOS"; el estado actual usa "LazarilloOS". La relación entre ambos nombres está en [MARCA.md](MARCA.md).

**Snapshot y estado actual.** La propuesta de 8-dic-2026 decía 61/61 tests y perfiles "en diseño"; el repo a 9-dic-2026 tiene 274 `@Test` Java (228 app del mayor + 46 Familia Android, conteo estático) y los perfiles implementados. El detalle está en §7.7.

**Etiquetas de esta sección.** **Hecho** = la propuesta v2 lo afirma o el repo lo evidencia, con el alcance indicado; no implica validación externa. **Estimación** = coste, cálculo u orientación. **Inferencia** = hipótesis de trabajo.

### 7.1 Las tres piezas

| Pieza | Qué incluye | Estado a 9-dic-2026 | Etiqueta |
|---|---|---|---|
| **1. Móvil Android kiosco LazarilloOS** | Perfiles Esencial/Medio/Avanzado, botón AYUDA y app Familia. | Perfiles implementados en el repo (migración 007, docs y tests); kiosco no probado en móvil real; avisos simulados. | Hecho |
| **2. Pastilla wearable/colgante** | SOS; IMU LSM6DSOX; barómetro BMP390; UWB DW3000; vibración y pitido; carga magnética; detección de caída por impacto + pérdida de altura >60 cm + posición tumbada; pre-alarma de 25 s cancelable. | Diseño de la propuesta; sin hardware nuevo comprado ni probado; detección de caída no validada. | Hecho / Inferencia |
| **3. Casa** | 3-5 balizas UWB; sensores de puerta, cama y ambiente; tablet de 10" fija como hub; altavoz opcional; radar 60 GHz opcional solo como fallback, no por defecto. | Diseño de la propuesta; el TFM tiene UWB/CSI de laboratorio, no una vivienda real. | Hecho / Inferencia |

- **App Familia:** cascada de avisos y "Me encargo"; 112 automático apagado hasta la Fase 6. **Hecho (propuesta).**
- **Local-first:** detección, pre-alarma y cancelación en casa; las trazas UWB no suben a la nube, solo un resumen diario; sin analítica de uso. **Hecho (decisión de la propuesta).**

### 7.2 Fases y costes

| Fase | Objetivo | Criterio de la propuesta | Coste orientativo | Etiqueta |
|---|---|---|---|---|
| 0 | Medir placa y consumo | Placa y consumo medidos | No cifrado en la propuesta | Hecho (propuesta) |
| 1 | Alcance real y acierto de estancia | 95% de acierto de estancia | ~14-60 € | Estimación |
| 2 | Posición 3D con barómetro | Error <30 cm; escalón de 0,8 m con ruido <15 cm | ~60-100 € | Estimación |
| 3 | Pastilla y fiabilidad | Falsas alarmas, caídas en colchoneta/ducha y autonomía medidas | ~60-110 € | Estimación |
| 4 | Piloto familiar | Cascada, "Me encargo", aviso <25-30 s, apagón de 1-2 h, consentimiento | 0-280 € | Estimación |
| 5 | Exterior | <10 m; el 112 automático pasa a la Fase 6, con OEM/sistema y certificación | ~60-130 € | Estimación |

**Lectura:** los costes son de materiales/prototipo, no de producto terminado ni precio de venta; no incluyen instalación, soporte ni servicio. La Fase 0 no tiene cifra en la propuesta. La Fase 4 da un rango de 0-280 € sin desglose. La secuencia importa: sin Fase 1 no hay estancia fiable; sin Fase 2 no hay altura; sin Fase 3 no hay pastilla; sin Fase 4 no hay piloto familiar. **Inferencia.** **Hasta la Fase 4 no hay nada instalable en casa con un mayor.**

### 7.3 Costes de materiales del prototipo

| Configuración | Materiales | Con envío + IVA | Nota | Etiqueta |
|---|---:|---:|---|---|
| Mínima | ~96 € | ~130 € | Coste mínimo de materiales del prototipo. | Estimación |
| Recomendada | ~499 € | ~558 € | La propuesta cita ~399 € en materiales si la tablet se reutiliza. | Estimación |
| Completa | ~609 € | ~690 € | Configuración completa de la propuesta. | Estimación |

- **Tablet:** ~100 € nueva; si se reutiliza, la configuración recomendada baja a ~399 € en materiales. **Estimación.**
- **No incluye:** instalación, nodos de voz (~31-38 €/unidad) ni servidor de voz opcional (236-369 €). La SIM de respaldo cuesta 12 €/10 años. **Hecho (propuesta).**
- **No son precios de venta.** No incluyen margen, soporte, garantía, instalación, mantenimiento ni servicio; no se pueden comparar con una cuota mensual sin añadir esos costes.

### 7.4 Comparativa honesta con teleasistencia

La tabla de competidores y sus precios está en [§3.2](#32-tabla-de-competidores); no se duplica aquí. Esta tabla solo compara referencias de coste y cobertura.

| Referencia | Coste | Lo que paga el usuario | Lectura | Etiqueta |
|---|---:|---:|---|---|
| Teleasistencia pública en Asturias | 196,56 €/año de servicio | 21,71 €/año de media | Servicio muy subvencionado; no comparable con el coste de materiales. | Hecho (propuesta) |
| Durcal | 24,90 €/mes | 24,90 €/mes; ~298,80 €/año | Teleasistencia privada con reloj y central (S22). | Hecho; Estimación (anualización) |
| SICOR | 1.434 €/5 años | 1.434 €/5 años; ~286,80 €/año | Referencia privada a 5 años. | Hecho; Estimación (anualización) |
| Cobertura pública en Asturias | 95,3% de los mayores de 65 no figura como usuario | — | Calculado; no mide demanda ni intención de compra. | Estimación |

**Lectura honesta:**

- El usuario de la pública paga de media 21,71 €/año, muy por debajo de cualquier alternativa privada o de un prototipo con hardware. **No hay ahorro frente a la pública**; no es un argumento de venta.
- Durcal (~299 €/año) y SICOR (~287 €/año) marcan el orden de una alternativa privada con central y servicio. El prototipo v2 no incluye central ni servicio.
- El 95,3% que no figura como usuario no es un mercado disponible: puede reflejar falta de derecho, lista de espera, rechazo o desconocimiento. Es una señal para investigar, no una cifra de demanda. **Inferencia.**
- Los costes de materiales (96-690 €) no son comparables con cuotas anuales sin añadir instalación, soporte, mantenimiento, garantía y servicio.

Las cifras de Asturias, Durcal y SICOR provienen de la propuesta v2 (8-dic-2026). A diferencia de las de §2, no se han contrastado aquí con una fuente publicada; se marcan como Hecho de la propuesta y no como dato verificado por este documento.

### 7.5 Lo que no prometemos

| No prometemos | Consecuencia |
|---|---|
| Producto sanitario ni servicio médico | No hay diagnóstico, tratamiento ni monitorización clínica. |
| Central 24 h | Nadie atiende una emergencia desde Lazarillo; responden la familia o el 112. |
| Sustituir al 112 | El 112 sigue siendo el canal de emergencia. |
| Ahorro frente a la teleasistencia pública | La pública está subvencionada; no se compite por precio con ella. |
| Autonomía concreta | La batería de la pastilla no está medida; no se promete duración. |
| Detectar todas las caídas | La detección propuesta se basa en impacto, altura y posición, y no está validada. |
| Llamada automática al 112 antes de la Fase 6 | Hasta la Fase 6, el 112 automático está apagado; la app normal solo abre el marcador. |
| Uso en demencia sin supervisión | No es un producto para sustituir cuidadores. |
| Disponibilidad comercial | Es una propuesta de I+D; no hay producto instalable. |
| Precio de venta | Los costes son de materiales, no una tarifa. |
| Haberlo probado con mayores | No hay piloto con personas mayores. |

### 7.6 Privacidad decidida

La propuesta v2 decide un modelo de privacidad que conviene decir sin ambigüedad. No es una privacidad que proteja la autonomía del mayor; es minimización de datos y control de la familia. **Inferencia.**

| Decisión | Efecto | Etiqueta |
|---|---|---|
| El mayor no controla lo que se comparte. | La familia decide qué se comparte; el mayor no tiene panel de permisos. | Hecho (decisión) |
| No hay zonas privadas. | El sensing puede cubrir baño y dormitorio; no se puede excluir una zona. | Hecho (decisión) |
| No puede pausar ni apagar el seguimiento. | No hay botón de pausa ni modo privado. | Hecho (decisión) |
| No hay pantalla ni registro de quién consulta su posición. | El mayor no ve accesos ni historial de consultas. | Hecho (decisión) |
| Si no quiere que la familia sepa dónde está, la única salida es no usar el sistema. | No hay opt-out parcial; el consentimiento es la puerta. | Hecho (decisión) |
| Consentimiento solo en el alta, guardando quién, cuándo y versión; se repite si cambia lo compartido. | No hay reconsentimiento continuo. | Hecho (decisión) |
| Local-first: detección, pre-alarma y cancelación en casa; trazas UWB no suben; solo resumen diario. | Menos datos en la nube; no elimina el control familiar. | Hecho (decisión) |
| Sin analítica de uso. | No se mide el uso del mayor para producto. | Hecho (decisión) |

**Consecuencia:** este modelo debe explicarse en el consentimiento y en el material comercial, y revisarse con criterio legal (GDPR; ver §4.1). **Inferencia.**

### 7.7 Relación con el estado actual y el posicionamiento

| Elemento | Propuesta v2 (8-dic-2026) | Repo actual (9-dic-2026) | Etiqueta |
|---|---|---|---|
| Tests | La propuesta decía 61/61 tests | 274 `@Test` Java (228 app del mayor + 46 Familia Android); conteo estático; ejecución completa no re-verificada | Hecho |
| Perfiles | "En diseño" | Implementados (migración 007, docs y tests) | Hecho interno |
| Hardware | Tres piezas propuestas | Sin hardware nuevo comprado ni probado; coste €0 | Hecho |
| 112 | Apagado automático hasta la Fase 6 | Apagado y simulado; la app normal solo abre el marcador | Hecho |
| Marca | Lazarillo + LazarilloOS | LazarilloOS | Hecho |

**Lectura:**

- La propuesta v2 es un snapshot de 8-dic-2026; no describe el repo actual. El repo tiene más tests y los perfiles implementados, pero sigue sin hardware ni avisos reales.
- A sigue siendo lo construido; A y C son lo que se puede pilotar; v2 es I+D. Hasta la Fase 4 no hay nada instalable en casa con un mayor.
- No cambiar el discurso comercial: sin central, sin producto sanitario y con el 112 apagado hasta la Fase 6.
- La marca sigue pendiente de clearance; ver [MARCA.md](MARCA.md).

## 8. Kit 3D, producto montado y certificación (2026-12)

**Qué es.** La propuesta v2 (móvil kiosco, pastilla wearable y casa con
anclas, puertas, tablet/hub y altavoz; radar opcional solo fallback) puede llegar al mercado como kit
imprimible o como producto montado. Hoy solo existen como código el móvil, las
apps y la nube; la pastilla y la casa son diseño. No son lo mismo: el kit traslada al
comprador el montaje y parte del riesgo, pero no elimina las obligaciones de
quien vende electrónica o radio; el producto montado asume las de un
fabricante. Esta sección es una orientación de trabajo, no asesoría legal ni
una cotización. El detalle técnico (CAD 3D paramétrico, BOM, impresión,
montaje, pruebas, antena, IP67 y certificación) vive en
[hardware/](../hardware/) y no se duplica aquí. El mercado, la competencia y
la propuesta v2 siguen en §2, §3 y §7.

### 8.1 Kit imprimible frente a producto montado

| Dimensión | Kit imprimible | Producto montado |
|---|---|---|
| Qué recibe el cliente | Piezas 3D, BOM, guía de montaje y firmware; compra e instala la electrónica | Unidad montada, probada y con soporte |
| Quién monta | El cliente o un taller local | El fabricante o un contratista |
| Quién es fabricante | Quien pone el producto en el mercado con su nombre o marca; el kit no lo evita si incluye electrónica o radio | Quien lo pone en el mercado; asume diseño, producción, conformidad y postventa |
| Conformidad | No se puede presentar como producto terminado; si incluye radio, sigue aplicando RED | CE, RED/EMC, seguridad eléctrica, batería, GPSR, CRA y documentación |
| Responsabilidad | Mayor riesgo de montaje incorrecto, antena mal colocada, IP67 no logrado y batería insegura | Responsabilidad de producto, garantía, trazabilidad, retirada y seguro |
| Coste y margen | Menor coste y precio; menos soporte | Mayor precio; más coste de certificación, garantía y logística |
| Etiqueta | Estimación | Estimación |

**Lectura:** el kit no es una vía para evitar la certificación si se vende
electrónica o radio. Reduce el coste de montaje y traslada al comprador una
parte del trabajo y del riesgo; la conformidad y la responsabilidad de
producto siguen en quien comercializa. **Inferencia.**

### 8.2 BOM y costes orientativos

Costes de materiales (BOM) y de producto montado, orientativos y sin IVA ni
envío. No son cotizaciones ni precios de venta: no incluyen certificación,
garantía, soporte, instalación ni margen. No confundir con los costes de
materiales del prototipo de §7.3, que son otra cosa. El desglose de piezas y
el BOM viven en [hardware/](../hardware/).

| Configuración | BOM orientativo | Producto montado orientativo | Alcance orientativo | Etiqueta |
|---|---:|---:|---|---|
| Mínima | 125-220 € | 250-400 € | Móvil kiosco y lo imprescindible para probar; sin casa completa | Estimación |
| Recomendada | 180-320 € | 350-600 € | Móvil kiosco, pastilla y casa básica | Estimación |
| Completa | 260-450 € | 550-900 € | Móvil, pastilla, anclas, puertas, tablet/hub y altavoz; radar opcional | Estimación |

| Concepto | Coste orientativo | Nota | Etiqueta |
|---|---:|---|---|
| Certificación RED | 5-15 k€ | Ensayos de radio; varía por módulo, antena y laboratorio | Estimación |
| Certificación MDR | 60-150 k€+ | Solo si se declara producto sanitario; incluye organismo notificado y seguimiento | Estimación |
| CE/EMC, seguridad, batería, GPSR y CRA | No cifrado aquí | Coste y tiempo adicionales; no incluidos en las cifras anteriores | Estimación |

**Lectura:** el kit mínimo no es un producto completo; el montado añade
montaje, pruebas, garantía y responsabilidad. Las cifras son de la propuesta
de trabajo de 2026-12, no una cotización. **Inferencia.**

### 8.3 Quién es fabricante

| Rol | Quién es | Obligación principal |
|---|---|---|
| Fabricante | Quien diseña, fabrica o pone el producto en el mercado bajo su nombre o marca, aunque subcontrate la producción | Conformidad CE, expediente técnico, declaración UE, trazabilidad, instrucciones, garantía y vigilancia |
| Importador | Quien introduce en la UE un producto de un fabricante de fuera | Verificar conformidad, etiqueta, documentación y responsabilidades del fabricante |
| Distribuidor | Quien vende sin modificar el producto | No alterar el producto; conservar trazabilidad y colaborar en la vigilancia |
| Montador o taller | Quien monta un kit para un tercero | Puede asumir responsabilidad si el montaje afecta a seguridad, radio, batería o IP67; contrato y seguro |

**Lectura:** vender un kit con electrónica o radio no libera a quien lo vende.
Si se monta y se vende como producto, el fabricante es quien lo pone en el
mercado con su marca. **Inferencia.**

### 8.4 CE/RED/EMC, batería, GPSR, CRA, MDR, garantía y seguro

No se ha verificado cada obligación con una fuente publicada en este
documento; es una orientación de trabajo y requiere revisión legal.

| Requisito | Aplica a | Qué exige, en breve | Implicación para LazarilloOS | Etiqueta |
|---|---|---|---|---|
| CE / EMC | Producto eléctrico o electrónico | Conformidad con las directivas aplicables, expediente técnico, declaración UE y marcado | Necesario para vender el producto montado; el kit no lo evita si incluye electrónica | Hecho |
| RED | Equipo radioeléctrico (UWB, BLE, Wi-Fi, radar) | Ensayos de radio, potencia, espectro, antena y compatibilidad; declaración UE | 5-15 k€ orientativos; el módulo y la antena condicionan el alcance | Hecho / Estimación |
| Seguridad eléctrica y batería | Producto con batería recargable | Protección frente a sobrecarga, sobretemperatura, fuego, transporte y marcado | La pastilla v2 no tiene batería construida ni probada; no hay autonomía ni seguridad medidas | Hecho / Estimación |
| GPSR | Producto de consumo vendido en la UE | Seguridad, trazabilidad, información al consumidor, persona responsable en la UE y gestión de retiradas | Aplica a kit y montado; hay que identificar fabricante o importador y responsable | Hecho |
| CRA | Producto con elementos digitales | Ciberseguridad, actualizaciones, gestión de vulnerabilidades y soporte durante el ciclo de vida | Aplica al software y al producto conectado; obliga a proceso de parches y fin de soporte | Hecho |
| MDR | Producto sanitario si hay finalidad médica | Clasificación, organismo notificado, expediente técnico, vigilancia y seguimiento clínico | 60-150 k€+ si se declara producto sanitario; no aplica si se queda en bienestar sin claims médicos. La pastilla v2 no lleva PPG/ECG; UWB/CSI de respiración o FC solo es laboratorio/reposo | Hecho / Estimación |
| Garantía | Venta a consumidor | 3 años de garantía legal y disponibilidad de repuestos según el producto (10 años en los supuestos previstos) | Compromiso de servicio y coste; el kit no elimina la garantía de los componentes que venda el fabricante | Hecho / Estimación |
| Seguro | Producto físico y teleasistencia | Responsabilidad civil de producto y, si hay servicio, responsabilidad profesional | Necesario antes de vender montado o servicio con central; el kit también puede generar responsabilidad | Estimación |

**Nota:** las obligaciones exactas dependen del producto, la finalidad
declarada, el canal y el país. Esta tabla no es un dictamen legal.
**Inferencia.**

**Criterio de trabajo sobre salud:** caídas, inactividad, ADL, sueño, baño,
marcha y adherencia se tratan como bienestar de bajo riesgo si no se presentan
como diagnóstico, prevención o tratamiento; FC, SpO2, PA, ECG y apnea se
tratan como MDR. La pastilla v2 no lleva PPG/ECG; UWB/CSI de respiración o FC
solo es laboratorio/reposo. La calificación final depende de la finalidad
declarada y requiere revisión legal. Detalle en [SALUD.md](SALUD.md).

### 8.5 Ventajas y riesgos del DIY

| Ventajas del kit | Riesgos del kit |
|---|---|
| Coste de entrada menor y aprendizaje del montaje | Montaje incorrecto, antena mal orientada, IP67 no logrado y batería insegura |
| Reparación y sustitución de piezas más fácil | Sin soporte ni garantía homogénea; responsabilidad difusa si lo monta un tercero |
| Comunidad y personalización | Documentación y firmware cambiantes; fallos de seguridad y actualizaciones |
| Permite pilotos y validación antes de certificar | No sirve para vender como producto sanitario ni como teleasistencia certificada |
| Etiqueta: Estimación | Etiqueta: Estimación |

**Lectura:** el DIY es razonable para investigación, pilotos y usuarios
técnicos; no es un atajo para vender un producto regulado. Si el kit se vende
con electrónica o radio, la responsabilidad sigue existiendo. **Inferencia.**

### 8.6 Modelo de negocio

| Modelo | Qué se vende | Ventajas | Riesgos | Etiqueta |
|---|---|---|---|---|
| Kit | Piezas 3D, BOM, firmware y guía; el cliente monta | Menor coste, comunidad y validación temprana | Responsabilidad por electrónica o radio, soporte, devoluciones y montaje incorrecto | Estimación |
| Producto montado | Unidad probada, con garantía y soporte | Precio y margen mayores; control de calidad y marca | CE/RED/EMC, batería, GPSR, CRA, garantía, seguro y logística | Estimación |
| Suscripción de servicio | App, nube, actualizaciones y soporte; con partner, teleasistencia | Ingreso recurrente y relación con la familia | Sin central propia no hay teleasistencia; el partner aporta central, protocolos y seguro | Estimación |
| Teleasistencia con partner | Servicio con central 24/7 y protocolos | Mayor disposición a pagar y confianza | Reparto de margen, integración, responsabilidad y certificaciones del partner | Estimación |

**Lectura:** la vía de menor riesgo para empezar es kit o producto montado para
pilotos, sin claims médicos ni teleasistencia, y una suscripción de software y
soporte. La teleasistencia se vende solo con un partner que aporte central,
protocolos, certificaciones y seguro. **Inferencia.**

### 8.7 Qué no se puede vender sin certificar

- Un producto montado con radio (UWB, BLE, Wi-Fi, radar) sin CE/RED/EMC y declaración UE. **Hecho.**
- Un producto sanitario o con claims médicos (FC, SpO2, PA, ECG, apnea, diagnóstico, tratamiento o monitorización clínica) sin MDR y organismo notificado. **Hecho.**
- Teleasistencia con central 24/7 sin partner regulado, protocolos, soporte y seguro. **Hecho.**
- Un kit con electrónica o radio presentado como producto terminado, seguro o certificado. **Inferencia.**
- Detección de caídas "fiable" o "médica" sin validación y, si se declara finalidad médica, sin MDR. **Inferencia.**
- Llamada automática al 112 desde una app normal: solo es posible con integración de OEM/sistema, certificación y habilitación; la app solo puede abrir el marcador. **Hecho.**

### 8.8 Enlaces

- [hardware/](../hardware/): CAD 3D paramétrico, BOM, impresión, montaje, pruebas, antena, IP67 y certificación.
- [TUNEL_VIENTO.md](TUNEL_VIENTO.md): túnel de viento y validación simulada.
- [SALUD.md](SALUD.md): frontera entre bienestar de bajo riesgo y MDR.
- [EMERGENCIAS-112.md](EMERGENCIAS-112.md): 112, límites de la app y Fase 6.
- [casas sintéticas](../Indoor-UWB/tests/sim/houses/): pisos españoles sintéticos CC0 para pruebas.
- [MERCADO.md](MERCADO.md): este documento; las tablas de mercado, competencia y propuesta v2 no se duplican.

## 9. Riesgos

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| **Marca / legal** | Alta | Media | Clearance en España/UE y EE. UU.; rename si el riesgo es alto; no invertir en marca antes. |
| **Regulatorio** | Media | Alta | No hacer claims médicos ni de caídas; revisión legal; MDR/AI Act si se añade IA de salud. |
| **Técnico** | Alta | Media | Validar TFM en vivienda; no vender sensing hasta tener datos; separar investigación de producto. |
| **Comercial** | Alta | Alta | Pilotos con pago real; medir WTP; no confundir interés con compra. |
| **Soporte / responsabilidad** | Media | Alta | Partner para central; seguro; protocolos; textos claros; no prometer lo que no se puede cumplir. |
| **Privacidad** | Media | Alta | DPIA; cifrado; minimización; contrato con Supabase; opción local-first. |
| **Dependencia de plataforma** | Media | Media | Portabilidad; no depender solo de Google/Apple/Supabase; plan B. |
| **Compra pública** | Alta | Media | No liderar con licitaciones; buscar piloto con partner o ayuntamiento pequeño. |
| **Competencia** | Alta | Media | Nicho, velocidad, honestidad, multi-mayor y privacidad; no competir de frente con centrales. |
| **Reputación** | Media | Alta | No sobreafirmar; marcar avisos simulados; transparencia sobre límites. |
| **Hardware v2** | Alta | Media | No comprar ni prometer hardware hasta pasar las fases; los costes son de materiales, no de producto; prototipo con verdad medida. |
| **Autonomía del mayor** | Media | Alta | Explicar la privacidad decidida en el consentimiento y en el material; revisión legal; no presentarla como privacidad del mayor. |

## 10. Limitaciones

- **Datos públicos, no encuesta propia.** No hay muestreo representativo ni entrevistas cuantitativas. Las conclusiones de WTP son inferencias.
- **Informes de pago.** DBK y Berg Insight se citan por sus notas de prensa y resúmenes públicos; no se ha accedido al informe completo.
- **Precios orientativos.** Los precios de competidores cambian por país, promoción, permanencia y dispositivo. Los comparadores pueden tener interés comercial; se usan como orden de magnitud.
- **Marca no verificada.** No se ha verificado un registro de marca de Lazarillo LLC en fuentes abiertas. La ausencia de verificación no prueba que no exista. No es asesoría legal.
- **Sin validación técnica ni clínica.** El TFM no está probado en vivienda real, no hay hardware desplegado y no hay validación de caídas. No se debe presentar como capacidad actual.
- **Propuesta v2 no validada.** Los costes de materiales, fases y cifras de Asturias/Durcal/SICOR provienen de la propuesta interna de 8-dic-2026; no hay prototipo de pastilla, balizas ni radar, ni piloto con personas mayores.
- **Fecha.** Datos de 2025 y 2026; el mercado y la regulación pueden cambiar. Revisar antes de una decisión de inversión.

## 11. Fuentes

Todas las URLs se consultaron el 2026-12-09. Se indica la fecha de publicación cuando la fuente la muestra. "Secundaria" significa que reproduce o interpreta datos de otro; "comercial" significa que puede tener interés en la recomendación.

### 11.1 Mercado, demografía y soledad

- **S1.** DBK Observatorio Sectorial de INFORMA. "Servicios Asistenciales a Domicilio. Nota de prensa 2026" (datos 2025), septiembre de 2026. https://www.dbk.es/es/detalle-nota/servicios-asistenciales-domicilio-2026
- **S2.** Dependencia.info. "La ayuda a domicilio y la teleasistencia superan los 2.850 millones de euros y los dos millones de usuarios", 29-09-2026. Secundaria; reproduce DBK. https://dependencia.info/noticia/9539/actualidad/la-ayuda-a-domicilio-y-la-teleasistencia-superan-los-2.850-millones-de-euros-y-los-dos-millones-de-usuarios.html
- **S3.** Berg Insight. "The number of telecare solution users in Europe and North America reached 16.2 million at the end of 2025", 27-02-2026. https://www.berginsight.com/the-number-of-telecare-solution-users-in-europe-and-north-america-reached-162-million-at-the-end-of-2025/
- **S4.** INE. "Censo Anual de Población. Primeros resultados 2025", 02-12-2025. https://ine.es/dyngs/Prensa/CensoVariables2025.htm
- **S5.** Fundación ONCE / SoledadES. "La soledad no deseada aumenta a partir de los 65 y alcanza al 20% de los mayores de 75 años", 29-09-2025. https://www.fundaciononce.es/es/comunicacion/noticias/la-soledad-no-deseada-aumenta-partir-de-los-65-y-alcanza-al-20-de-los-mayores
- **S6.** SoledadES. "Barómetro de la soledad no deseada en España 2024" (PDF), 2024. https://www.soledades.es/sites/default/files/contenidos/Informe_Barometro%20soledad-v2.pdf
- **S7.** MundoMayor. "Teleasistencia para mayores: precios y tipos", 25-05-2026. Secundaria. https://mundomayor.com/informacion/teleasistencia
- **S8.** PrioridadMayor. "Teleasistencia para mayores: qué es, cómo funciona y cuánto cuesta en 2026", 27-07-2026. Secundaria. https://prioridadmayor.com/teleasistencia/teleasistencia-mayores-que-es-precio
- **S9.** Selectra. "Precio teleasistencia Cruz Roja y opiniones", actualizado 16-06-2026. Secundaria/comercial. https://selectra.es/alarmas/teleasistencia
- **S34.** CSIC, Envejecimiento en Red. "Un perfil de las personas mayores en España, 2026" (PDF), 30-10-2026. https://envejecimientoenred.csic.es/wp-content/uploads/2026/10/enred-indicadoresbasicos2026.pdf

### 11.2 Competidores

- **S10.** Tunstall Televida. "Teleasistencia", 2026. https://www.tunstalltelevida.es/nuestras-soluciones/cuidados-conectados/teleasistencia
- **S11.** Fácil Para Todos. "Tunstall Televida: precios y cobertura de su teleasistencia", 09-09-2026. Secundaria; precios estimados. https://facilparatodos.es/teleasistencia-tunstall-televida-precios
- **S12.** Careium. "Telecare solutions" y "Why partner with Careium?", 2025-2026. https://www.careium.com/en/telecare-solutions ; https://www.careium.com/en/for-professionals/why-choose-careium/
- **S13.** Vivago. "Vivago CARE", s.f.; Careline (Reino Unido). "Vivago Care Watch", s.f. (ejemplo de precio UK). https://vivago.com/en/products/vivago-care ; https://www.care-line.co.uk/services/vivago-care-watch.aspx
- **S14.** Nobi. "Nobi Lights", 2026; Digital Bay Tech. "Nobi smart fall prevention and detection", s.f. (distribuidor EE. UU.; precios no oficiales en España). https://www.nobi.life/nobi-lights ; https://www.digitalbaytech.com/pages/nobi-smart-fall-prevention-and-detection-solutions
- **S15.** Apple. "Apple Watch Series 11", 2026; Apple Support. "Use Fall Detection with Apple Watch", 06-05-2026; MediaMarkt. Ficha de Apple Watch SE 3, 2026 (precio 259 €). https://www.apple.com/es/apple-watch-series-11/ ; https://support.apple.com/en-us/108896 ; https://www.mediamarkt.es/es/product/_apple-watch-se-3-2026-gps-40-mm-caja-de-aluminio-blanco-estrella-correa-deportiva-arena-talla-ml-siri-ai-1674567.html
- **S16.** Samsung. "Activate Hard Fall Detection on my Samsung Watch", 20-08-2026. https://www.samsung.com/au/support/mobile-devices/activate-hard-fall-detection
- **S17.** Google. "Recibir ayuda en caso de emergencia con las funciones de emergencia de Google Pixel Watch", s.f. https://support.google.com/googlepixelwatch/answer/12663810?hl=es
- **S18.** Amazon. "Alexa Emergency Assist" (producto, EE. UU.), 2026; About Amazon. "Alexa Together launches..." con actualización de 21-05-2025. https://www.amazon.com/Alexa-Emergency-Assist-Yearly-auto-renewal/dp/B0CC5VMFDW ; https://www.aboutamazon.com/news/devices/alexa-together-launches-to-help-customers-remotely-care-for-loved-ones
- **S19.** Pozyx. "Pozyx UWB RTLS" y "UWB RTLS Kit", 2026. https://www.pozyx.io/products/pozyx-uwb-rtls ; https://www.pozyx.io/store/pozyx-uwb-rtls-kit
- **S20.** HID Global / Sewio. "Sewio UWB-Based Real-Time Location System", s.f. https://www.hidglobal.com/products/sewio-uwb-based-real-time-location-system
- **S21.** Ubudu. "Hybrid RTLS" y "Improving aged care facilities with location-based solutions", 27-02-2023. https://www.ubudu.com/ ; https://ubudu.com/post/improving-aged-care-facilities-with-location-based-solutions
- **S22.** Durcal. "Reloj para personas mayores" y "Reloj de teleasistencia", 2026. https://www.durcal.com/reloj-para-personas-mayores ; https://www.durcal.com/
- **S23.** BIG Launcher. "Precios", 2026. Precio mostrado para EE. UU.; varía por país. https://biglauncher.com/pricing/es
- **S24.** BaldPhone. Repositorio GitHub y ficha F-Droid, 2020. https://github.com/UriahShaulMandel/BaldPhone ; https://f-droid.org/en/packages/com.bald.uriah.baldphone

### 11.3 Marca

- **S25.** Lazarillo. Sitio oficial, 2026; Google Play (desarrollador LAZARILLO LLC, 100.000+ descargas); App Store (vendedor Lazarillo LLC). https://lazarillo.app/ ; https://play.google.com/store/apps/details?id=com.lazarillo ; https://apps.apple.com/us/app/lazarillo-accessible-gps/id1139331874

### 11.4 Regulación

- **S26.** Comisión Europea. "112 - the EU's emergency phone number", s.f. https://digital-strategy.ec.europa.eu/en/policies/112
- **S27.** EUR-Lex. Reglamento (UE) 2016/679 (RGPD), 27-04-2016. https://eur-lex.europa.eu/eli/reg/2016/679
- **S28.** EUR-Lex. Reglamento (UE) 2017/745 (MDR), texto consolidado 09-11-2026. https://eur-lex.europa.eu/eli/reg/2017/745/2026-11-09
- **S29.** EUR-Lex. Reglamento (UE) 2024/1689 (AI Act), 2024; VDE. "AI-Based Medical Devices: Challenges Posed by the EU AI Act", 01-09-2026 (fechas tras el Digital Omnibus); Sequence. "EU AI Act and Medical Devices: A Year's Delay to 2028", 05-12-2026. https://eur-lex.europa.eu/eli/reg/2024/1689/oj ; https://www.vde.com/topics-en/health/consulting/challenges-ai-based-medical-devices ; https://sequencemedtech.com/news/eu-ai-act-medical-devices-2026
- **S30.** EUR-Lex. Directiva (UE) 2019/882 (EAA), 2019; BOE. Ley 11/2023, 09-05-2023. https://eur-lex.europa.eu/eli/dir/2019/0882 ; https://www.boe.es/buscar/act.php?id=BOE-A-2023-11022
- **S31.** BOE. Ley 9/2017, de Contratos del Sector Público, 08-11-2017. https://www.boe.es/buscar/act.php?id=BOE-A-2017-12902
- **S32.** Red.es. "Kit Digital", 2026; España Digital. "Programa Kit Digital", 2026 (cierre de solicitudes en octubre de 2025). https://www.kitdigital.red.es/ ; https://espanadigital.gob.es/lineas-de-actuacion/programa-kit-digital

### 11.5 Fiabilidad de fuentes

- **Alta:** S1, S3, S4, S5, S6, S10, S12, S13, S14, S15, S16, S17, S18, S19, S20, S21, S22, S23, S24, S25, S26, S27, S28, S29, S30, S31, S32, S34. Son fuentes oficiales, empresas o organismos. Las notas de prensa de DBK y Berg Insight son públicas, pero los informes completos son de pago.
- **Media:** S2, S7, S8, S11. Prensa sectorial o comparadores; reproducen datos y añaden interpretación. S9 es un comparador comercial: sus precios son orientativos y pueden estar incentivados.
- **Limitada:** los precios de S13 (Reino Unido) y S14 (EE. UU.) no son españoles y no deben trasladarse sin más. Los precios de S23 se muestran en dólares para EE. UU. y varían por país. La marca de S25 no tiene registro verificado en fuentes abiertas; no se afirma que no exista. La fase futura de Kit Digital (S32) está anunciada, pero no hay convocatoria publicada a 2026-12-09.

## 12. Enlaces internos

- [Marca y riesgo de marca](MARCA.md)
- [Estado del producto](PRODUCTO_ESTADO.md)
- [Perfiles de simplificación](PERFILES-SIMPLIFICACION.md)
- [Plan del TFM](TFM-PLAN.md)
- [Arquitectura](ARQUITECTURA.md)
