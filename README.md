# RuView + Indoor UWB — Repositorio unificado

Este repo junta **literalmente** los dos proyectos en un mismo repositorio, cada uno en su propio directorio y con su historial de git intacto (merge de historiales, sin squash).

## Estructura

| Directorio | Proyecto | Origen | Commit importado | Licencia |
|---|---|---|---|---|
| `RuView/` | RuView (WiFi DensePose / sensing vía CSI) | github.com/ruvnet/RuView (público) | `3686bc77` (main) | MIT — ver `RuView/LICENSE` y `RuView/NOTICE` |
| `Indoor-UWB/` | Indoor UWB Tracking Platform (firmware + tools, TFG) | github.com/nicogarrr/Indoor-UWB-Tracking-Platform-Firmware-Tools- (privado) | `69aa3ffb` (main) | Ver aviso de licencias abajo |

## Licencias y atribución

- **RuView** es de **ruvnet** y se distribuye bajo licencia **MIT**. Su `LICENSE` y `NOTICE` originales se conservan dentro de `RuView/`. La atribución al autor original se mantiene.
- **Indoor-UWB** contiene la librería **DW3000** (`Indoor-UWB/DW3000/`), que está bajo **GPLv3** (de su autor original). Eso significa que cualquier obra derivada del firmware que la use queda sujeta a GPLv3. El resto del código propio del TFG no tiene licencia explícita: trátalo como "todos los derechos reservados" del autor.
- Al estar en directorios separados, cada subproyecto conserva sus propios términos; no se mezclan licencias.

## Alcance de la importación

- Se importó la rama `main` de cada repo. Las ramas extra que existen en cada origen (p. ej. `10-anclas`, `15-implementar-imu`… en Indoor-UWB; ramas `adr-*`… en RuView) **no** se copiaron; se pueden añadir después si hacen falta.
- RuView usa **submódulos git** (`RuView/vendor/*`, `RuView/v2/crates/*`): se conservan los punteros, pero el contenido de los submódulos no está clonado aquí. El mapeo de submódulos vive en el `.gitmodules` de la **raíz** (con rutas prefijadas `RuView/`; git solo lee el `.gitmodules` de la raíz del superproyecto). Para clonarlos, desde la raíz del repo: `git submodule update --init` (o `git submodule update --init RuView/vendor/midstream` para uno concreto). El `RuView/.gitmodules` original se conserva tal cual vino del upstream, pero no es el que usa git.
- No se ha compilado ni ejecutado nada: es una unión de contenido, no una integración funcional.

Creado: 2026-10-28.
