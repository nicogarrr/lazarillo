# Piloto, actualización del kiosco y rollback

Estado: 2026-12-13. Complementa `docs/DISTRIBUCION.md` (versiones, firma,
tiendas). Nada está publicado y ningún piloto ha empezado: esto es la puerta
que debe pasar un plan antes de tocar el móvil de una persona mayor real.
Guarda automática: `python3 scripts/check_pilot_release.py <plan.json>`
(plantilla en `docs/piloto-release.example.json`, tests en
`scripts/tests/test_check_pilot_release.py`).

## Actualización hoy: OTA en código, apagada y sin probar en hardware

El kiosco ya trae OTA con `PackageInstaller` (`OtaUpdater` + decisión pura
en `OtaUpdateCore`, tests en `OtaUpdateCoreTest`), pero tras un flag
**apagado por defecto**: sin encenderlo en el provisionado no se descarga
ni instala nada, y sigue sin estar probada en un móvil real. Las vías, por
orden de preferencia para el piloto:

1. **Instalación asistida** (web-installer / reprovisionado con
   `scripts/reprovision_android.sh`) en visita o con la familia delante.
   Es la única vía probada hoy; el web-installer solo instala si existe un
   `official-release.json` válido (sin él, no instala nada).
2. **OTA propia tras flag** (esta sección): implementada, no probada en
   hardware. No se promete instalación silenciosa hasta probarla en un
   móvil real siendo device-owner; sin device-owner o en Android < 12,
   Android pedirá confirmación en pantalla.
3. **Google Play**: descartada para el kiosco por permisos restringidos
   (ver DISTRIBUCION.md); Familia sí podría ir por tienda/TestFlight.

Consecuencia para el piloto: cada actualización sigue siendo una operación
asistida con ventana acordada, no un despliegue silencioso. El plan debe
decir quién está presente y qué pasa si la instalación falla a mitad (el
móvil del mayor no puede quedar sin launcher ni sin SOS).

### Cómo funciona la OTA (y qué exige el código)

Se enciende solo por USB en el provisionado (receptor protegido con DUMP,
como `CloudConfigReceiver`; ninguna app del móvil puede encenderla ni
apuntarla a otro servidor):

```bash
adb shell am broadcast -n org.lazarillo.os/.OtaConfigReceiver \
    -a org.lazarillo.os.SET_OTA --ez enabled true \
    --es manifest_url https://ejemplo.es/lazarillo/ota.json
adb shell am broadcast -n org.lazarillo.os/.OtaConfigReceiver \
    -a org.lazarillo.os.CHECK_OTA
```

El manifiesto JSON declara la oferta con los mismos nombres que
`piloto-release.example.json` más las URL: `kind` (`candidate` o
`forward_fix`), `package`, `versionCode`, `versionName`, `apkUrl` (HTTPS),
`apkBytes`, `sha256`, `signerSha256` y, para una candidata, `rollback`
{`versionCode`, `sha256`, `signerSha256`}. Antes de instalar, el código
exige (fail-closed, `OtaUpdateCore.decide`):

- flag encendido, mismo paquete, URL HTTPS y SHA-256 del APK;
- `versionCode` estrictamente mayor que el instalado (bajar no existe);
- misma huella de firmante que la instalada, leída de `PackageManager`,
  no del manifiesto;
- una candidata declara su rollback forward-fix con `versionCode` mayor,
  misma firma y hash, **antes** de instalarse (un `forward_fix` no exige
  otro rollback encima);
- una `versionCode` que ya falló al instalar no se reintenta: se espera un
  forward-fix mayor.

Tras descargar, el SHA-256 calculado debe coincidir con el declarado y el
archivo se re-verifica como paquete (nombre, `versionCode` y firmante)
antes de abrir la sesión `PackageInstaller`. Encender el flag exige antes
la checklist de abajo firmada y la OTA probada en el móvil canario.

## Rollback: bajar de versión no existe

Android no instala un APK con `versionCode` menor que el instalado con la
misma firma; la única forma de bajar es desinstalar, y desinstalar el kiosco
pierde device-owner, datos y configuración. Por tanto:

- El rollback del piloto es un **forward-fix**: un APK firmado con la misma
  clave, `versionCode` mayor que la candidata, que restaura el comportamiento
  anterior. Debe existir y estar probado en un móvil de prueba **antes** de
  instalar la candidata en casa de nadie.
- Misma huella de firmante en instalada, candidata y rollback. Una clave
  distinta hace que Android rechace la actualización (ver custodia de clave
  en DISTRIBUCION.md).
- Si ni el forward-fix funciona: reprovisionado completo asistido desde cero
  (último recurso, con la familia presente y copia de datos previa).

La guarda lo exige todo: candidata con `versionCode` mayor que la instalada
y que coincide con el manifiesto del repo, rollback con `versionCode` mayor
que la candidata, misma firma en los tres artefactos y SHA-256 registrados.

## Checklist de piloto (firmada ítem a ítem en el plan)

Antes de la ventana:

- [ ] `backup_datos_mayor` — copia de datos/configuración del mayor hecha y
      comprobada (no solo "hecha").
- [ ] `clave_firma_custodiada` — clave de release custodiada fuera del repo
      con copia de seguridad; el build no la regenera.
- [ ] `rollback_probado_en_movil_de_prueba` — forward-fix instalado encima de
      la candidata en un móvil de prueba y kiosco funcional tras él.
- [ ] `canal_aviso_real_probado` — aviso real (no simulado) recibido por la
      familia en ese móvil; si el canal sigue simulado, no hay piloto.
- [ ] `familia_avisada_ventana` — familia avisada de la ventana y de qué
      notará el mayor durante la actualización.
- [ ] `criterio_parada_acordado` — criterio de parada escrito en el plan
      (`stopCriteria`): p. ej. un aviso perdido o un SOS fallido para todo.
- [ ] `soporte_disponible_ventana` — persona disponible durante la ventana
      para reprovisionar si algo sale mal.

Despliegue escalonado (`rings` en el plan, la guarda lo valida):

- Anillo 1: **1 móvil canario** (el de prueba o el de la familia más cercana),
  mínimo 48 h sin incidencias antes de seguir.
- Anillos siguientes no decrecientes hasta cubrir `pilotDevices`; entre
  anillos, revisar avisos/SOS/recordatorios reales, no solo "no ha fallado".
- Si salta el criterio de parada: forward-fix a los ya actualizados y no se
  abre el siguiente anillo. Sin excepciones por prisa.

Después de cada anillo: registrar en el plan qué móviles llevan qué
`versionCode` y cualquier incidencia, aunque sea menor. Un piloto sin registro
no enseña nada y no justifica abrir el siguiente anillo.

## Bloqueos que esto no resuelve (de Nico / externos)

- Canal de aviso real (FCM/APNs + Supabase real) y prueba en móviles reales:
  sin eso la checklist no se puede firmar honestamente.
- Custodia de la clave de firma de release y cuentas de tienda si Familia va
  a Play/TestFlight (DISTRIBUCION.md).
- GitHub Actions: CI remota muerta desde 2026-12-08; el token actual no tiene
  scope `workflow` (ni lectura de Actions: la API devuelve 403), así que
  ningún workflow se puede crear ni corregir desde aquí. Hasta que Nico
  desbloquee billing/Actions y conceda ese scope, la evidencia es local
  (`scripts/ci_local.sh` y los tests de `scripts/tests`).
