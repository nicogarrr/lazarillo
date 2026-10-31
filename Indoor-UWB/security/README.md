# security/ — auth, secretos, releases y SBOM (Brecha 3)

Módulo de seguridad del despliegue local de Lazarillo. Todo es stdlib de
Python 3, sin red, sin broker real, €0.

**Estado de evidencia por pieza:**

| Fichero | Qué es | Evidencia |
|---|---|---|
| `auth.py` | Tokens con hash SHA-256 en disco, roles y matriz de autorización del servicio; `require_loopback` | MEDIDO en tests host; DISEÑO hasta que el servicio vivo lo enchufe |
| `mqtt_acl.py` | ACL MQTT (deny-by-default, orden de reglas), política por defecto, exportadores Mosquitto | Evaluador MEDIDO en tests; textos de broker DISEÑO NO PROBADO contra Mosquitto real |
| `secretos.py` | Carga de secretos solo desde env o ficheros 0600 FUERA del repo; escáner anti-secretos | MEDIDO en tests host; el escáner es heurístico (un "sin hallazgos" NO prueba limpieza) |
| `sbom.py` | SBOM CycloneDX 1.5 desde manifiestos (requirements/pyproject/Cargo.toml) | GENERADO determinista; versiones DECLARADAS, no resueltas (SIMULADO) |
| `checksums.py` | SHA256SUMS de artefactos de release, formato `sha256sum -c` | MEDIDO en tests host (round-trip y manipulación) |
| `mosquitto/*.example` | Config de broker local: TLS + password_file + ACL, solo loopback | DISEÑO NO PROBADO; validar con `mosquitto -c` en la máquina destino |
| `sbom/lazarillo-snapshot.cdx.json` | SBOM del árbol en el commit indicado en su metadata | GENERADO; regenerar en cada release (ver docs/SEGURIDAD.md) |
| `tests/` | Banco propio: `bash Indoor-UWB/security/tests/run_tests.sh` | — |

## Contrato de interfaz (lo que consume `Indoor-UWB/service/`)

- **Arranque del servicio:** `auth.require_loopback(host)` antes de bindear.
  Cualquier host no loopback es `AuthError` (fail-closed).
- **Credenciales del servicio:** `auth.TokenStore(path)` con el fichero de
  tokens cargado vía `secretos.load_secret(...)` o ruta externa 0600; el
  operador crea principales con `auth.mint_token(path, principal, rol)` —
  el token en claro se muestra UNA vez y en disco solo queda su SHA-256.
- **Cada operación:** `store.authorize(token, accion)` → `(principal, ok)`.
  Acciones: `leer_estado`, `ver_salud`, `confirmar_evento`, `escribir_config`,
  `administrar_credenciales`, `publicar_telemetria`. Acción o rol desconocido
  → denegado. La autorización nunca toca la verdad clínica: ninguna acción
  confirma caídas (caída = NOT_INFERRED) ni silencia alarmas con CSI.
- **Cliente MQTT del servicio:** `mqtt_acl.default_policy(tag_ids=[...])` es
  la política que debe reflejar el broker; `check(rules, principal, op, topic)`
  para validar en tests; los exportadores generan `acl_file` y
  `mosquitto.conf` (rechazan reglas `deny`: Mosquitto no las expresa).
- **Secretos:** todo secreto entra por `secretos.load_secret(nombre, base_dir)`
  (env `LAZARILLO_<NOMBRE>` o fichero 0600 fuera del repo). Nunca un campo en
  un JSON del repo.
- **Release:** `sbom.py --out` para el SBOM, `checksums.py write/verify` para
  las sumas; la política y firma están en `docs/SEGURIDAD.md`.

## Tests

```bash
bash Indoor-UWB/security/tests/run_tests.sh
```

El runner además ejecuta el escáner anti-secretos sobre el propio módulo.

## Lo que NO está probado (pendiente de despliegue real autorizado)

- Mosquitto real con la config generada (TLS, ACL, LWT del puente).
- Rotación de tokens y de contraseñas de broker en la máquina destino.
- Firma de tags/artefactos con la clave real de Nico (política escrita,
  ceremonia no ensayada).
- Cualquier interacción con el broker/HA/cuentas reales de Nico: prohibida
  sin su autorización explícita.
