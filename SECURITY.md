# Seguridad

Lazarillo protege a personas mayores y a sus familias. Un fallo puede
exponer ubicación, rutinas, medicinas, fotos o contactos, o impedir que
una petición de ayuda llegue. Trátalo con esa seriedad.

## Cómo reportar una vulnerabilidad

No la publiques en un issue, PR, captura o red social.

Usa el reporte privado de vulnerabilidades de GitHub para este repositorio
(**Security → Report a vulnerability**) si está disponible. Incluye:

- componente y versión/commit afectados;
- impacto para la persona mayor o la familia;
- pasos mínimos de reproducción con datos de ejemplo;
- evidencia sin datos personales ni secretos;
- si conoces una mitigación temporal segura.

No accedas a datos de familias reales, no pruebes contra producción y no
extraigas información para demostrar el fallo. Con una prueba local o con
datos sintéticos basta.

## Alcance especialmente sensible

- Aislamiento entre familias (RLS), invitaciones y vinculación de móviles.
- SOS, escalado de avisos, confirmaciones y canales push.
- Ubicación indoor/exterior, rutinas, medicinas, agenda, fotos y contactos.
- Kiosco/Device Owner, escapes a ajustes o navegador y escudo anti-estafa.
- Firmware ESP32/UWB/CSI, identidad ancla↔tag, MQTT y OTA/firma.
- Secretos, tokens, claves de firma y copias de seguridad.

## Qué esperar

El proyecto está en validación de piloto y lo mantiene una persona, así
que no prometemos un SLA. Sí prometemos leer el reporte, priorizar por
impacto en personas, corregir o mitigar antes de divulgar detalles y dar
crédito a quien reporta si quiere aparecer.

## Emergencias

Este canal no es un servicio de emergencias ni de teleasistencia. Si una
persona está en peligro, llama al 112.
