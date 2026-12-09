# Matriz de pruebas OEM

Estado a 2026-12-10. **Todas las filas están PENDIENTES DE PROBAR**: en esta
máquina no hay ningún móvil Samsung, Xiaomi, Motorola ni de otro fabricante.
Esta matriz es una lista de trabajo, no un certificado de compatibilidad.

## 1. Cómo rellenarla

- Un móvil por fila, reseteado o de laboratorio.
- Anotar modelo exacto, build de Android, versión de la capa del fabricante y
  fecha de la prueba.
- Probar primero **modo simple** (sin Device Owner) y después **kiosco** en un
  móvil reseteado.
- Nunca probar el kiosco en el móvil personal de un mayor sin copia y sin
  ventana de mantenimiento.
- Un resultado "PASA" solo vale para ese modelo/build; no se extrapola al resto
  de la marca.

## 2. Estados

| Estado | Significado |
|---|---|
| PENDIENTE | Sin probar |
| PASA | Probado en ese build con evidencia fechada |
| FALLA | Probado y falla; anotar el error |
| PARCIAL | Funciona con límites; anotarlos |
| N/A | El fabricante no vende ese rol o no aplica |

## 3. Matriz

| Fabricante | Modelo / Android | Modo simple + launcher | Device Owner por ADB | QR provisioning | Rol HOME | Rol DIALER | Rol SMS | LockTask / barra | Arranque / Doze | Notas |
|---|---|---|---|---|---|---|---|---|---|---|
| Google Pixel | Android 14-16 | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Referencia AOSP; sigue sin probar aquí |
| Samsung Galaxy A/M | One UI | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar Knox, autoarranque y roles |
| Xiaomi Redmi/POCO | HyperOS/MIUI | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar restricciones de autoarranque y permisos del launcher |
| Motorola Moto G/E | My UX | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar avisos Moto y optimización de batería |
| Nokia / HMD | Android One | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Cercano a AOSP |
| OPPO / realme | ColorOS | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar congelado de apps en segundo plano |
| vivo | Funtouch/OriginOS | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar autoarranque y roles |
| OnePlus | OxygenOS | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Revisar gestión de batería |
| Honor / Huawei | MagicOS/EMUI | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Sin Google Play en algunos modelos; no asumir GMS |
| Fairphone | Android 13+ | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | PENDIENTE | Cercano a AOSP; revisar soporte de roles |

## 4. Qué probar en cada fila

### 4.1 Modo simple

1. Instalar el APK sin Device Owner.
2. Abrir: debe salir `SetupActivity` una vez.
3. Elegir LazarilloOS como pantalla de inicio.
4. Conceder permisos y comprobar que se puede volver a la app con Home.
5. Comprobar que el aviso `MODO SIMPLE` está visible y que **no** bloquea
   Ajustes ni otras apps.
6. Reiniciar y comprobar que el asistente no se repite y que el aviso sigue.

### 4.2 Kiosco por ADB

1. Resetear el móvil y saltar cuenta Google.
2. Activar depuración USB y ejecutar `scripts/provision_phone.sh`.
3. Comprobar `dumpsys device_policy`, launcher persistente, roles, permisos y
   `LockTask`.
4. Comprobar que Home, barra de estado, notificaciones, ajustes y Play Store
   están bloqueados.
5. Abrir la ventana de mantenimiento y comprobar que se puede salir y volver.

### 4.3 QR provisioning

1. APK en HTTPS con checksum y certificado correctos.
2. Escanear el QR en la pantalla de bienvenida de un móvil reseteado.
3. Comprobar descarga, instalación, Device Owner y launcher.
4. Si el fabricante no soporta QR o lo capa, anotar FALLA/PARCIAL y usar USB.

## 5. Fallos típicos a registrar

- Autoarranque o "inicio automático" que reactiva apps fuera del kiosco.
- Capa que ignora `ROLE_HOME` o `ROLE_DIALER`.
- SMS que solo llegan parcialmente sin `ROLE_SMS`.
- Doze que retrasa el servicio o las alarmas del motor de alertas.
- Avisos del fabricante que reaparecen encima del kiosco.
- Restricciones de cuenta Google/Play Integrity que rompen banca o WhatsApp.
- QR no disponible o asistente distinto en la capa del fabricante.

## 6. Evidencia mínima

Para cada PASA/FALLA/PARCIAL: modelo, build, Android, fecha, quién prueba,
comando/salida de `dumpsys device_policy`, captura o log y versión del APK con
su `versionCode`. Sin eso, la fila sigue PENDIENTE.
