# Contribuir a Lazarillo

Gracias por ayudar a que una persona mayor pueda vivir sola con más red y
menos miedo. Lazarillo toca seguridad, privacidad y salud: aquí una
afirmación sin evidencia puede hacer daño, así que el listón es claro.

## Antes de empezar

1. Lee el [README](README.md), el
   [estado fechado](docs/ESTADO-2026-12.md) y el documento del área que
   vas a tocar.
2. Comprueba la licencia de esa ruta en [LICENSE](LICENSE) y
   [NOTICE](NOTICE). El repo es público, pero no tiene una licencia global
   única; no mezcles código de terceros sin atribución y licencia
   compatible.
3. Para cambios grandes, abre primero un issue con el problema, la
   propuesta y cómo se va a verificar.

## Reglas que no se negocian

- **Sin cámaras** y sin escucha continua.
- **Evidencia etiquetada:** MEDIDO, SIMULADO o DISEÑO. Una simulación, un
  túnel de viento o una escena Blender no son precisión de campo.
- **Nada clínico sin validación:** no prometas detección de caídas,
  constantes vitales ni sustitución de teleasistencia/112.
- **CSI es advisory:** nunca suprime ni cierra una alarma.
- **Local-first y fail-closed:** sin red, el móvil sigue sirviendo y
  encola; ante duda de identidad o permiso, se niega.
- **Flags apagados por defecto** para canales reales, remoto, navegador y
  cualquier función que avise a personas o cambie el móvil del mayor.
- **Sin datos reales:** nada de nombres, direcciones, teléfonos, fotos,
  tokens, claves, capturas con datos personales ni dumps de producción en
  issues, PRs, tests o fixtures. Usa datos de ejemplo.
- **Accesibilidad primero:** botones grandes, texto legible, contraste,
  funcionamiento táctil y mensajes en lenguaje claro.

## Cómo preparar una PR

1. Una PR, un cambio coherente. Explica qué cambia para la persona mayor,
   la familia o quien instala.
2. Añade o actualiza tests del área tocada y di exactamente qué ejecutaste
   y qué no pudiste ejecutar (placa, móvil, iOS, Supabase real, CI).
3. Si cambias comportamiento visible, incluye captura con datos de ejemplo.
4. Si cambias firmware, protocolo, migraciones o permisos, documenta
   compatibilidad, rollback y qué pasa sin red.
5. Si importas código o ideas de otro proyecto, cita origen, versión/commit
   y licencia en el código, en [NOTICE](NOTICE) si aplica y en la PR.
6. Actualiza la documentación fechada si cambia el estado o la evidencia.

Comandos de banco local: ver «Inicio rápido» y «Tests y verificación» en
el [README](README.md). No ejecutes provisionado, despliegues ni scripts
contra cuentas reales para probar una PR.

## Seguridad

No abras un issue público con una vulnerabilidad explotable, un secreto o
datos de una familia. Sigue [SECURITY.md](SECURITY.md).

## Conducta

Participar implica aceptar el [código de conducta](CODE_OF_CONDUCT.md).
