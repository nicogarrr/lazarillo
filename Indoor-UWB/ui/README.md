# Interfaz local de Lazarillo

`index.html` es la fuente editable de la interfaz embebida del tag.

```sh
python3 Indoor-UWB/scripts/embed_ui.py
python3 Indoor-UWB/scripts/embed_ui.py --check
ARDUINOJSON_SRC=/ruta/ArduinoJson/src bash Indoor-UWB/tests/host/webui/run_webui_tests.sh
```

Las vistas Ahora, Casa y Ajustes muestran un solo tag. Los nombres y rectángulos de habitaciones se configuran localmente en ese navegador, no describen una instalación real por defecto. La geometría de anclas se obtiene de `/config`; el historial y los ajustes no se comparten con otros dispositivos.

"Señal actualizada" describe el dato recibido, no el bienestar de una persona. "Sin este tag" no significa que una habitación esté vacía. Los avisos se muestran en esta pantalla: no hay llamadas ni envío a servicios de emergencia.

El aviso de altura baja es experimental y no está validado en hardware ni clínicamente. Usa solo z del tag y puede confundir sentarse, tumbarse o quitarse el dispositivo con una caída. No sustituye a una alarma. El acumulador requiere muestras frescas y finitas continuas; se reinicia con señal inválida, z retenida, error, reinicio del tag o intervalo sin datos. Repetir el mismo boot_id/seq no renueva frescura ni acumula altura baja. El valor inicial de activación está pendiente de revisión del propietario antes de integrar este rediseño.

Los escenarios de Chrome usan WebSocket y datos simulados, sin sensores. Comprueban escritorio y móvil, navegación, historial, frescura, altura baja, reconocimiento del aviso, retención z, datos malformados y continuidad del temporizador. Las capturas de esos escenarios son demostraciones, no mediciones de una vivienda o persona.
