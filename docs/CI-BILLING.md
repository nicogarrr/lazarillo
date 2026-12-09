# CI: `startup_failure`, 0 jobs y billing

Estado: 2026-12-09. Este documento explica por que un workflow puede fallar
**antes de ejecutar ningun job** y como distinguir un problema de cuenta
(billing, limite, pago, Actions deshabilitado) de un YAML/definicion invalida.
No afirma que la CI remota este arreglada: si el bloqueo es de cuenta, se
resuelve en GitHub, fuera del repositorio.

Herramienta: `scripts/check_actions_health.sh`. Solo lee (`gh`); no cambia
billing, permisos ni workflows.

## 1. Que significa `startup_failure` con 0 jobs

GitHub crea el run, pero no llega a iniciar ningun job. `gh run view <id>`
muestra `conclusion=startup_failure` y `jobs: []`. Dos familias producen el
mismo sintoma:

| Familia | Causas tipicas | Donde se comprueba |
|---|---|---|
| Cuenta/org (externa) | Minutos agotados en repo privado, limite de gasto, pago rechazado, cuenta/organizacion bloqueada, politica que deshabilita Actions | Billing + Settings -> Actions + estado del owner |
| Definicion del workflow | YAML invalido, `uses` inexistente, clave no soportada, error de expresion, workflow deshabilitado | `actionlint`, `gh workflow list`, annotations del run |

Por eso **no** se puede escribir "es billing" solo porque haya 0 jobs. Hay que
mirar a la vez: estado de workflows, permisos de Actions, runs/jobs y sintaxis
local.

En este repo se observo un sintoma adicional: runs con `path=BuildFailed` y
`workflowName`/`name` vacios, todos `startup_failure` y 0 jobs, mientras los
cuatro workflows aparecian `active`. Ese patron es **compatible** con un
bloqueo de cuenta, no una prueba: un YAML roto tambien puede dar 0 jobs. La
clasificacion final la da el script junto con la validacion local y billing.

## 2. Diagnostico reproducible

Desde la raiz del repo:

```bash
bash scripts/check_actions_health.sh
# o contra otro repo:
bash scripts/check_actions_health.sh owner/repo
```

Requiere `gh` autenticado (`gh auth status`) y, para leer permisos/billing,
permisos de admin o scope `user`/org. El script:

1. Lee visibilidad y rama por defecto del repo.
2. Lista workflows con `gh workflow list --all` y marca estados distintos de
   `active` (p. ej. `disabled_manually`).
3. Lee `repos/<owner>/<repo>/actions/permissions` (`enabled`). Si da 403/404,
   lo marca **NO VERIFICABLE**, no "OK".
4. Para repos privados, intenta billing de usuario/org y muestra minutos
   incluidos/consumidos/pagados si el token lo permite.
5. Lista los ultimos runs y, para cada `startup_failure`, consulta
   `.../runs/<id>/jobs` y `.../runs/<id>` (`path`, nombre). Distingue 0 jobs de
   jobs reales.
6. Valida YAML local con `actionlint` (si esta) o PyYAML (solo sintaxis) y
   compara los ficheros de `.github/workflows/` con los que lista la API.
7. Emite un veredicto y codigo de salida.

Codigos:

| Codigo | Significado |
|---|---|
| 0 | Sin bloqueo de arranque detectado (o sin runs: sin evidencia) |
| 1 | Bloqueo detectado: Actions deshabilitado, workflow deshabilitado, YAML local invalido o `startup_failure`/0 jobs |
| 2 | No diagnosticable: falta `gh`, auth, permisos o API |

Si el veredicto es `STARTUP_FAILURE/0 JOBS compatibles con bloqueo EXTERNO`,
el siguiente paso **no** es tocar `.github/workflows/`: es revisar la cuenta.
Si es `... en un workflow concreto`, abre el run y sus annotations; ahi si
puede haber YAML/`uses`/permisos.

## 3. Pasos exactos: cuenta, billing y Actions

Hazlos en este orden y anota lo que veas. No hace falta pegar tokens en el chat
ni en el repo.

1. **Actions habilitado**
   - Repo: `https://github.com/<owner>/<repo>/settings/actions`
   - Settings -> Actions -> General: "Allow all actions and reusable
     workflows" (o la politica que corresponda) y que el workflow no este
     deshabilitado.
   - Organizacion: `https://github.com/organizations/<owner>/settings/actions`
     (politicas que pueden bloquear al repo aunque el repo diga `active`).
2. **Billing del owner**
   - Usuario: `https://github.com/settings/billing` -> Plans and usage ->
     Actions.
   - Organizacion: `https://github.com/organizations/<owner>/settings/billing`.
   - Revisa: metodo de pago valido, pagos rechazados, limite de gasto, minutos
     incluidos vs consumidos. En repo privado, un limite a 0 o un pago fallido
     puede impedir que arranquen workflows.
   - Si el repo es publico, los runners estandar no gastan minutos; el bloqueo
     por minutos es menos probable, pero una politica de org o cuenta sigue
     siendo posible.
3. **Estado del owner**
   - Revisa avisos de cuenta/organizacion (pago, verificacion, abuso). GitHub
     no expone todo por API; la UI es la fuente.
4. **API (si tienes permisos)**
   ```bash
   gh api repos/<owner>/<repo>/actions/permissions
   gh api users/<owner>/settings/billing/actions    # usuario; puede pedir scope user
   gh api orgs/<owner>/settings/billing/actions     # organizacion; admin
   ```
   Un 403/404 significa "no verificado con este token", **no** "sin problema".
   Para el scope de usuario: `gh auth refresh -h github.com -s user` (solo si
   aceptas ampliar el token).
5. **Reintentar y comprobar**
   ```bash
   gh workflow run ci.yml --repo <owner>/<repo> --ref main
   gh run list --repo <owner>/<repo> --limit 5
   gh run view <id> --repo <owner>/<repo> --json conclusion,jobs
   ```
   Si sigue `startup_failure`/0 jobs y el YAML local pasa, el bloqueo sigue
   siendo externo. No lo llames "CI arreglada".

## 4. Pasos exactos: YAML y definicion del workflow

Si el script marca YAML local o un workflow concreto:

1. Valida sintaxis, expresiones, matrices y `uses`:
   ```bash
   actionlint -no-color
   ```
   `actionlint` no valida billing ni que el runner tenga las herramientas.
2. Compara lo que hay en disco con lo que GitHub lista:
   ```bash
   ls .github/workflows
   gh workflow list --all --json name,path,state
   ```
   Un fichero que no aparece puede tener YAML invalido o una ruta/nombre no
   soportado.
3. Abre el run fallido y sus annotations:
   ```bash
   gh run view <id> --repo <owner>/<repo>
   gh api repos/<owner>/<repo>/actions/runs/<id>/jobs
   ```
   Si hay jobs, el fallo esta dentro del job: usa `gh run view <id>
   --log-failed`.
4. Si el run tiene `path=BuildFailed` y nombre vacio, no hay log de job que
   mirar: vuelve a la seccion de cuenta; no reescribas el YAML a ciegas.

## 5. Estado conocido del repo (no es una promesa)

- `docs/CI.md` documenta el bloqueo remoto desde 2026-12-08:
  `startup_failure`/0 jobs, ultimo exito conocido 2026-10-31.
- Los cuatro workflows (`ci`, `android-tests`, `ios-build`,
  `supabase-tests`) pasaron validacion estatica con actionlint 1.7.7 el
  2026-12-09 segun `docs/CI.md`; eso descarta errores de sintaxis conocidos,
  no billing.
- La comprobacion de esta sesion con `scripts/check_actions_health.sh` leyo
  `actions.permissions.enabled=true`, los cuatro workflows en `active` y runs
  `startup_failure` con 0 jobs y `path=BuildFailed`; billing no fue
  verificable con el token disponible (sin scope `user`). Por tanto el bloqueo
  **sigue abierto** y no se declara CI verde.

## 6. Falsos positivos y trampas

- **PR solo de docs:** `ci.yml` ignora `docs/**`, `hardware/**`, `**/*.md` y
  `LICENSE*`. Un PR de documentacion puede no generar checks; no es un fallo.
- **Workflow `skipped`/`cancelled`:** no son `startup_failure`. No los mezcles.
- **Run viejo:** mira la rama y el SHA; un rojo historico no describe el HEAD.
- **API 403/404:** permisos insuficientes, no ausencia de deuda.
- **Minutos:** un run que no arranca no demuestra consumo ni ausencia de
  consumo; no inventes facturas.

## 7. Que se puede arreglar desde el repo

| Sintoma | Se arregla en el repo | Se arregla en GitHub |
|---|---|---|
| YAML/expresion invalida | Si (`actionlint`, PR) | No |
| `uses` inexistente o version rota | Si | No |
| Workflow deshabilitado a mano | No (se puede reactivar con `gh workflow enable`) | Si, UI/accion |
| Actions deshabilitado por politica | No | Si |
| Minutos/limite/pago/cuenta | No | Si |

Hasta que la cuenta vuelva a ejecutar jobs, cualquier cambio en
`.github/workflows/` es necesario para mantener el YAML sano, pero no
demuestra que la CI remota pase. La validacion local (`scripts/ci_local.sh`,
tests) es la unica evidencia ejecutable en ese estado.
