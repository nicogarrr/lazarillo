# Arquitectura: LazarilloOS dentro de Lazarillo

Estado: DISEÑO + SIMULADO. Nada de lo aquí descrito avisa a personas reales
mientras el canal siga siendo la cola local simulada. [leído: contrato de
alerts/cola.py — el canal real solo cuando Nico lo autorice]

## Piezas

| Pieza | Dónde vive | Qué es |
| --- | --- | --- |
| `apps/abueloos/` | copia de `htsecurity/movil-abuelos` (MIT) + mejoras | App Android del móvil del mayor: botón AYUDA siempre visible, tele, radio, recordatorios, motor de alertas local |
| `apps/familia-android/` | ídem | App Android de la familia: estado, mapa, contactos, recordatorios |
| `apps/familia-ios/` | ídem | App iPhone de la familia (misma nube) |
| `supabase/migrations/` | ídem (`backend/supabase`) | Esquema multi-familia: 001 base, 002 piloto, 003 WhatsApp, 004 Auth+RLS, 005 pulsera + tele, 006 log de alertas |
| `Indoor-UWB/` | ya en Lazarillo | Pipeline UWB/CSI, MotorAlertas (policy.py), textos.py, cola.py, puente MQTT |

## Flujo de una alerta (hoy, simulado)

```
Pulsera UWB ──MQTT──► Indoor-UWB (MotorAlertas, policy.py)
                            │  certeza declarada por la fuente
Móvil del mayor (LazarilloOS) ◄┘  vía módulo pulsera (BLE/UWB) o botón AYUDA
    AlertEngine (Java, port de policy.py)
        │  mensajes con marca [Lazarillo SIMULADO] + etiqueta de evidencia
        ▼
    Cola local SIMULADA ──sync──► Supabase elder_alert_messages (006, append-only)
                                        │  RLS: cada familia solo lee lo suyo
                                        ▼
                                App Familia (estado y log de alertas)
```

- El motor de alertas vive **dos veces a propósito**: `MotorAlertas` (Python,
  en el servidor Lazarillo) y `AlertEngine` (Java, en el móvil del mayor).
  Misma semántica, mismo contrato de textos; el móvil funciona aunque el
  servidor caiga. Correspondencia: `docs/MAPEO-CONTRATOS-ALERTAS.md`.
- **Certezas**: el sistema nunca infiere caídas; solo registra lo que declara
  la fuente (NOT_INFERRED / CANDIDATO / OBSERVADO). `null` = ausencia de dato,
  nunca 0.
- **Destinatarios**: siempre etiquetas simbólicas (slug); nunca teléfonos,
  emails ni URLs. El aviso real a personas queda para cuando Nico autorice un
  canal.
- **112**: perfil simultáneo opcional (familia + emergencias a la vez, solo
  con certeza declarada y consentimiento + dirección guardados). Desactivado
  por defecto y SIMULADO. Verificación legal pendiente.

## Qué falta para producción [leído de docs/PRODUCTO_ESTADO.md]

1. Hardware real probado de punta a punta (tags UWB, anclas, pulsera).
2. Canal de aviso real autorizado por Nico (hoy: cola simulada).
3. Verificación legal del aviso al 112 en España/Asturias.
4. Validación clínica: NINGUNA hecha; las reglas son hipótesis de partida.
