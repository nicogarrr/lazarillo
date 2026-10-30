# Seguridad de Lazarillo: amenazas, auth, secretos y releases

Brecha 3 de `docs/PRODUCTO_ESTADO.md`. Código en `Indoor-UWB/security/`.
Todo lo de esta página es local, €0 y sin tocar sistemas reales de Nico.
Etiquetas: **MEDIDO** (tests host), **SIMULADO** (sin sistema real detrás),
**DISEÑO** (escrito, no ejecutado contra el sistema), **NO PROBADO**.

## Invariantes que la seguridad no puede romper

- La CSI nunca suprime ni silencia una alarma; es solo aviso (CSI_ADVISORY).
- La caída es NOT_INFERRED: ningún rol, token o configuración puede marcar
  una caída como confirmada o descartada.
- IMU experimental desactivado por defecto.
- Sin claims clínicos ni validación médica.
- Ninguna alerta sale hacia personas reales sin autorización de Nico; el
  producto offline no notifica a nadie.
- Sin egreso de red por defecto; servicio y broker solo loopback.
- Los secretos no viven en el repo. Nunca.

## Modelo de amenazas (corto)

| Componente | Amenaza | Impacto | Mitigación actual | Estado |
|---|---|---|---|---|
| Servicio local (futuro, Brecha 2) | Escucha en red expuesta a la LAN | Cualquiera en la wifi lee posiciones de una persona en su casa | `require_loopback` fail-closed; solo 127.0.0.1 | MEDIDO el guardarraíl; servicio NO EXISTE aún |
| Servicio local | Token robado o en claro en disco | Suplantación de operador | En disco solo SHA-256 del token; comparación en tiempo constante; fichero 0600 fuera del repo | MEDIDO en tests host |
| Servicio local | Acción destructiva por rol bajo | Cambio de config por un dispositivo o lector | Matriz rol→acción, deny-by-default, acción desconocida denegada | MEDIDO en tests host |
| Broker MQTT | Cliente anónimo publica telemetría falsa o lee zonas | Posiciones falsas → zonas falsas → reglas eldercare engañadas | `allow_anonymous false` + password_file + ACL por principal; tag solo escribe sus tópicos | DISEÑO NO PROBADO contra Mosquitto real |
| Broker MQTT | Tráfico espiado en LAN | Lectura de presencia/hábitos | TLS 1.3 obligatorio en el listener | DISEÑO NO PROBADO |
| UDP CSI (futuro) | Paquetes falsos inyectados | Avisos CSI inventados (nunca supresión de alarmas) | Restricción de confianza: aceptar solo de IPs de nodos conocidos; la CSI no tiene autoridad de alarma por diseño | DISEÑO; capture/auth de nodos pendiente (Brecha 4) |
| Repo / releases | Secreto comiteado (precedente real: password wifi en historial) | Compromiso de credenciales del hogar | Escáner `secretos.py` + política de secretos fuera del repo + rotación cuando hay hallazgo | MEDIDO el escáner (heurístico, no garantía) |
| Repo / releases | Artefacto de release manipulado o sin procedencia | Instalar algo que no es lo auditado | Tags firmados + SHA256SUMS firmados + SBOM por release (política abajo) | DISEÑO; ceremonia NO ENSAYADA |
| Dependencias | Vulnerabilidad en paho/numpy/crates | Riesgo heredado | SBOM por release para poder responder "¿qué lleva puesto?"; versiones declaradas, no resueltas | GENERADO (SBOM), análisis de CVEs NO HECHO (sin red) |

Fuera de alcance por ahora: seguridad física de tags/ánclas, hardening del SO
anfitrión, y cualquier cosa en la nube (no hay egreso por defecto).

## Auth del servicio y del broker

**Servicio (loopback):** tokens `lzr_<hex>` por principal con rol
(`admin`, `operador`, `lectura`, `dispositivo`). El operador recibe el token
una vez; en disco solo su SHA-256. Cada operación pasa por
`authorize(token, acción)`. Implementado en `Indoor-UWB/security/auth.py`
(MEDIDO en tests; consumo real pendiente del servicio vivo).

**Broker:** Mosquitto local con TLS + `password_file` + `acl_file`
(`Indoor-UWB/security/mosquitto/*.example`, generados por `mqtt_acl.py`).
Denegación por defecto; cada tag solo escribe `uwb/tag/<id>/{status,diag}`;
el puente lee telemetría y escribe `lazarillo/#` y `homeassistant/#`; HA solo
lee `lazarillo/#`. Las contraseñas del broker se generan con
`auth.mint_token` y se meten con `mosquitto_passwd` en la máquina destino
(herramienta externa, no ejecutada aquí). **NO PROBADO**: antes de darlo por
desplegado hay que validar la config contra el Mosquitto real
(`mosquitto -c mosquitto.conf -v`) con autorización de Nico.

## Política de secretos

1. Un secreto entra al sistema solo por variable de entorno `LAZARILLO_*` o
   por fichero 0600 en un directorio fuera del repo (p.ej. `/etc/lazarillo/`).
   `secretos.load_secret` rechaza cualquier ruta dentro del repo, symlinks y
   permisos más abiertos que 0600.
2. Ningún secreto se commitea. El escáner (`python3
   Indoor-UWB/security/secretos.py [ruta]`) busca claves privadas PEM,
   tokens GitHub/Slack/Google/AWS y asignaciones `password|secret|token|api_key
   = <literal>`. Es **heurístico**: un hallazgo exige rotar o documentar un
   falso positivo en `.lazarillo-secrets-allow` con motivo; "sin hallazgos"
   no prueba ausencia.
3. Si un secreto toca el repo: se considera comprometido → rotación, no
   solo borrado del commit (el historial lo conserva; ya pasó con la wifi
   del tag y se rotó).
4. Rotación: nuevo token con `mint_token`, retirar la línea vieja del store,
   reiniciar el servicio. Pendiente de ensayar en despliegue real.

## Política de releases y firmas

1. **Versionado:** semver `vX.Y.Z`. El código del producto aún es
   pre-1.0; los tags de release solo se crean cuando el piloto consolida.
2. **Tag firmado:** `git tag -s vX.Y.Z` (GPG o SSH de Nico). Los tags sin
   firma no son releases. Verificación: `git tag -v vX.Y.Z`.
3. **Artefactos:** cada release adjunta `SHA256SUMS` generado con
   `Indoor-UWB/security/checksums.py write` (formato `sha256sum -c`) y el
   fichero de sumas firmado (`gpg --detach-sign` o minisign de Nico).
4. **SBOM:** cada release adjunta el SBOM regenerado: `python3
   Indoor-UWB/security/sbom.py --revision vX.Y.Z --out lazarillo-sbom.cdx.json`.
   El snapshot del árbol vive en `Indoor-UWB/security/sbom/`; las versiones
   son DECLARADAS en manifiestos, no resueltas (SIMULADO).
5. **Procedencia de firmware:** ningún binario de firmware se copia de
   terceros sin licencia clara y build propia reproducible. La entrega CSI se
   pondrá verde construyendo el firmware del repo, no copiando binarios ni
   nombres de workflow ajenos (regla del proyecto).
6. **Rollback:** release anterior verificable por el mismo mecanismo (tag
   firmado + sumas). Sin imágenes rollback guardadas por defecto (regla de
   Nico para despliegues).

## Pendiente honesto

- Validar Mosquitto real, rotación real y ceremonia de firma real: todo
  requiere la máquina de Nico y su autorización.
- El escáner debería correr en CI cuando el piloto integre workflows (no se
  tocan en este carril).
- Análisis de CVEs sobre el SBOM: sin red aquí; hacerlo en la máquina con
  acceso cuando exista release.
