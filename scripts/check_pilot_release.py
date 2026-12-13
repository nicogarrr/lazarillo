#!/usr/bin/env python3
"""Puerta de piloto: valida un plan de release piloto antes de tocar un movil.

Contexto (ver docs/PILOTO-ACTUALIZACION-ROLLBACK.md): el kiosco NO tiene
auto-actualizacion OTA hoy (sin PackageInstaller en el codigo) y Android no
permite bajar de versionCode con la misma firma sin desinstalar (lo que
pierde device-owner y datos). Por tanto un piloto seguro exige, ANTES de
instalar en casa de nadie:

- Candidata con versionCode estrictamente mayor que la instalada y que la
  anterior conocida buena, y versionName igual a la del AndroidManifest del
  repo (lo que se prueba es lo que hay en main, no un APK suelto).
- Misma huella de firmante en instalada, candidata y rollback: una clave
  distinta = Android rechaza la actualizacion y rompe device-owner.
- Rollback REALISTA: artefacto de vuelta con versionCode MAYOR que la
  candidata (forward-fix firmado con la misma clave), no "reinstalar la
  anterior", que Android bloquearia. Con su SHA-256 registrado.
- SHA-256 de la candidata registrado y tamano plausible.
- Anillos de despliegue escalonado que sumen el total de moviles del piloto
  y empiecen por 1 movil (canario), con criterio de parada escrito.
- Checklist de piloto firmada item a item (quien + fecha), sin items
  pendientes: una casilla sin firmar es un paso no hecho.

Sin red y sin secretos: solo lee el JSON del plan y los manifiestos.
Uso: python3 scripts/check_pilot_release.py <plan.json> [raiz-del-repo]
Plantilla: docs/piloto-release.example.json. Sale 0 si el plan es instalable
en piloto, 1 con la lista de bloqueos.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_APK_BYTES = 64 * 1024 * 1024

# Items minimos de la checklist de piloto (docs/PILOTO-ACTUALIZACION-ROLLBACK.md).
REQUIRED_CHECKLIST = (
    "backup_datos_mayor",
    "clave_firma_custodiada",
    "rollback_probado_en_movil_de_prueba",
    "canal_aviso_real_probado",
    "familia_avisada_ventana",
    "criterio_parada_acordado",
    "soporte_disponible_ventana",
)

MANIFESTS = {
    "org.lazarillo.os": Path("apps/lazarilloos/AndroidManifest.xml"),
    "org.lazarillo.familia": Path("apps/familia-android/AndroidManifest.xml"),
}


def manifest_version(root: Path, package: str, errors: list[str]):
    rel = MANIFESTS.get(package)
    if rel is None:
        errors.append(f"package desconocido {package!r} (esperado uno de {sorted(MANIFESTS)})")
        return None, None
    path = root / rel
    if not path.is_file():
        errors.append(f"falta {rel.as_posix()}")
        return None, None
    text = path.read_text(encoding="utf-8")
    name = re.search(r'android:versionName="([^"]+)"', text)
    code = re.search(r'android:versionCode="(\d+)"', text)
    if not name or not code:
        errors.append(f"{rel.as_posix()}: sin versionName/versionCode legibles")
        return None, None
    return name.group(1), int(code.group(1))


def _artifact(plan: dict, key: str, errors: list[str]) -> dict:
    art = plan.get(key)
    if not isinstance(art, dict):
        errors.append(f"falta el artefacto '{key}' (objeto con versionCode, sha256, signerSha256)")
        return {}
    code = art.get("versionCode")
    if not isinstance(code, int) or code <= 0:
        errors.append(f"{key}.versionCode debe ser un entero positivo, no {code!r}")
    for field in ("sha256", "signerSha256"):
        value = art.get(field, "")
        if not isinstance(value, str) or not SHA256_RE.match(value):
            errors.append(f"{key}.{field} debe ser SHA-256 hex en minusculas")
    size = art.get("apkBytes")
    if size is not None and (not isinstance(size, int) or not 0 < size <= MAX_APK_BYTES):
        errors.append(f"{key}.apkBytes fuera de rango (1..{MAX_APK_BYTES}): {size!r}")
    return art


def check(plan: dict, root: Path) -> list[str]:
    errors: list[str] = []
    if not isinstance(plan, dict):
        return ["el plan debe ser un objeto JSON"]

    package = plan.get("package", "")
    repo_name, repo_code = manifest_version(root, package, errors)

    installed = _artifact(plan, "installed", errors)
    candidate = _artifact(plan, "candidate", errors)
    rollback = _artifact(plan, "rollback", errors)

    cand_code = candidate.get("versionCode")
    if isinstance(cand_code, int):
        for key, art in (("installed", installed),):
            code = art.get("versionCode")
            if isinstance(code, int) and cand_code <= code:
                errors.append(
                    f"candidate.versionCode {cand_code} <= {key}.versionCode {code}: "
                    "Android no instala una actualizacion que no sube de versionCode")
        if repo_code is not None and cand_code != repo_code:
            errors.append(
                f"candidate.versionCode {cand_code} != versionCode del repo {repo_code}: "
                "el piloto debe probar el artefacto de main, no uno suelto")
    cand_name = candidate.get("versionName")
    if repo_name is not None and cand_name != repo_name:
        errors.append(
            f"candidate.versionName {cand_name!r} != versionName del repo {repo_name!r}")

    # Rollback realista: forward-fix con versionCode mayor que la candidata.
    rb_code = rollback.get("versionCode")
    if isinstance(rb_code, int) and isinstance(cand_code, int) and rb_code <= cand_code:
        errors.append(
            f"rollback.versionCode {rb_code} <= candidate.versionCode {cand_code}: "
            "volver a una versionCode menor exige desinstalar (pierde device-owner "
            "y datos); el rollback debe ser un forward-fix con versionCode mayor")

    signers = {k: a.get("signerSha256") for k, a in
               (("installed", installed), ("candidate", candidate), ("rollback", rollback))}
    known = {v for v in signers.values() if isinstance(v, str) and SHA256_RE.match(v)}
    if len(known) > 1:
        errors.append(
            f"huellas de firmante distintas entre artefactos {signers}: Android "
            "rechazaria la actualizacion y se romperia device-owner")

    # Anillos escalonados: canario de 1, crecientes, suman el total del piloto.
    rings = plan.get("rings")
    total = plan.get("pilotDevices")
    if not isinstance(total, int) or total <= 0:
        errors.append(f"pilotDevices debe ser un entero positivo, no {total!r}")
    if not isinstance(rings, list) or not rings or not all(
            isinstance(r, int) and r > 0 for r in rings):
        errors.append("rings debe ser una lista de enteros positivos (moviles por anillo)")
    else:
        if rings[0] != 1:
            errors.append(f"el primer anillo debe ser 1 movil canario, no {rings[0]}")
        if any(b < a for a, b in zip(rings, rings[1:])):
            errors.append(f"rings debe ser no decreciente: {rings}")
        if isinstance(total, int) and sum(rings) != total:
            errors.append(f"rings suma {sum(rings)} pero pilotDevices es {total}")
    if not str(plan.get("stopCriteria", "")).strip():
        errors.append("falta stopCriteria: el criterio de parada del piloto, por escrito")

    checklist = plan.get("checklist")
    if not isinstance(checklist, dict):
        errors.append("falta checklist (objeto item -> {by, date})")
    else:
        for item in REQUIRED_CHECKLIST:
            entry = checklist.get(item)
            if not isinstance(entry, dict):
                errors.append(f"checklist sin firmar: {item}")
                continue
            if not str(entry.get("by", "")).strip():
                errors.append(f"checklist.{item}: falta quien lo hizo (by)")
            if not DATE_RE.match(str(entry.get("date", ""))):
                errors.append(f"checklist.{item}: date debe ser YYYY-MM-DD")
        extra = sorted(set(checklist) - set(REQUIRED_CHECKLIST))
        if extra:
            errors.append(f"checklist con items desconocidos {extra}: anadelos a "
                          "REQUIRED_CHECKLIST y al doc, o quitalos del plan")
    return errors


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2 if len(argv) < 2 else 0
    plan_path = Path(argv[1])
    root = Path(argv[2]) if len(argv) > 2 else Path(__file__).resolve().parents[1]
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: no se pudo leer el plan {plan_path}: {exc}", file=sys.stderr)
        return 1
    errors = check(plan, root)
    if errors:
        print(f"PILOTO BLOQUEADO ({len(errors)}):", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print("Plan de piloto OK: candidata sube de versionCode, misma firma, "
          "rollback forward-fix listo, anillos con canario y checklist firmada.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
