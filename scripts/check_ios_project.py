#!/usr/bin/env python3
"""Valida estaticamente el proyecto iOS de Familia sin macOS ni Xcode.

Comprueba apps/familia-ios/project.yml, que existan las fuentes, recursos y
tests referenciados, que target/esquema/bundle id sean los vigentes, que
Info.plist no se haya desincronizado y que no reaparezcan rutas o nombres
antiguos. No genera el .xcodeproj ni compila: eso exige macOS + Xcode.

Uso:
    python3 scripts/check_ios_project.py [raiz-del-repo]

Sale 0 si todo cuadra y 1 si hay cualquier incoherencia.
"""
from __future__ import annotations

import plistlib
import sys
from pathlib import Path

APP = "LazarilloOSFamilia"
APP_DIR = Path("apps") / "familia-ios"
BUNDLE_ID = "org.lazarillo.familia"
TESTS = "FamiliaTests"
TESTS_BUNDLE_ID = "org.lazarillo.familia.tests"
DEPLOYMENT_TARGET = "17.0"
TEST_HOST = "$(BUILT_PRODUCTS_DIR)/LazarilloOSFamilia.app/LazarilloOSFamilia"
# Se construye en tiempo de ejecucion para que este guardia no contenga el
# nombre anterior (scripts/check_branding.py tambien lo prohibe).
OLD_NAME = "ab" + "uel"
BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".apk",
    ".jks", ".keystore", ".zip", ".gz", ".bin", ".o", ".a", ".so",
    ".dll", ".exe", ".woff", ".woff2", ".ttf", ".mp3", ".mp4", ".wav",
    ".ogg",
}
SKIP_DIRS = {".git", "DerivedData", "build", "xcuserdata", "__pycache__"}


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _as_list(value):
    return value if isinstance(value, list) else []


def _base_settings(spec, target):
    merged = {}
    merged.update(_as_dict(_as_dict(spec.get("settings")).get("base")))
    merged.update(_as_dict(_as_dict(_as_dict(target).get("settings")).get("base")))
    return merged


def _entries(entries):
    return entries if isinstance(entries, list) else []


def _entry_paths(entries):
    paths = []
    for entry in _entries(entries):
        if isinstance(entry, str):
            paths.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("path"), str):
            paths.append(entry["path"])
    return paths


def _load_spec(path, errors):
    try:
        import yaml
    except ImportError:
        errors.append(
            "falta PyYAML: instala con 'python3 -m pip install pyyaml' "
            "(solo para validacion estatica)"
        )
        return None
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{path}: no se puede leer como UTF-8: {exc}")
        return None
    try:
        spec = yaml.safe_load(text)
    except Exception as exc:  # yaml.YAMLError sin depender de PyYAML aqui
        errors.append(f"{path}: YAML invalido: {exc}")
        return None
    if not isinstance(spec, dict):
        errors.append(f"{path}: la raiz debe ser un mapa YAML")
        return None
    return spec


def _is_inside(base, candidate):
    try:
        candidate.relative_to(base)
    except ValueError:
        return False
    return True


def _check_sources(ios, target_name, target, errors):
    sources = _entries(_as_dict(target).get("sources"))
    paths = _entry_paths(sources)
    if not paths:
        errors.append(f"target {target_name}: sources no declara ninguna ruta")
        return
    for rel in paths:
        if Path(rel).is_absolute():
            errors.append(f"target {target_name}: la ruta '{rel}' es absoluta")
            continue
        resolved = (ios / rel).resolve()
        if not _is_inside(ios.resolve(), resolved):
            errors.append(f"target {target_name}: la ruta '{rel}' sale de apps/familia-ios")
            continue
        if not resolved.exists():
            errors.append(f"target {target_name}: no existe la ruta '{rel}'")


def _check_app_target(ios, spec, errors):
    target = _as_dict(_as_dict(spec.get("targets")).get(APP))
    if not target:
        errors.append(f"project.yml: falta el target '{APP}'")
        return
    if target.get("type") != "application":
        errors.append(f"target {APP}: type debe ser 'application'")
    if target.get("platform") != "iOS":
        errors.append(f"target {APP}: platform debe ser 'iOS'")

    settings = _base_settings(spec, target)
    if settings.get("PRODUCT_NAME") != APP:
        errors.append(f"target {APP}: PRODUCT_NAME debe ser '{APP}'")
    if settings.get("PRODUCT_BUNDLE_IDENTIFIER") != BUNDLE_ID:
        errors.append(
            f"target {APP}: PRODUCT_BUNDLE_IDENTIFIER debe ser '{BUNDLE_ID}' "
            f"(visto: {settings.get('PRODUCT_BUNDLE_IDENTIFIER')!r})"
        )

    sources = _entries(target.get("sources"))
    paths = _entry_paths(sources)
    if "Sources" not in paths:
        errors.append(f"target {APP}: falta la fuente 'Sources'")
    if not (ios / "Sources" / "LazarilloOSFamiliaApp.swift").is_file():
        errors.append(f"target {APP}: falta Sources/LazarilloOSFamiliaApp.swift")

    resource_entries = [
        entry for entry in sources
        if isinstance(entry, dict)
        and entry.get("path") in ("Resources", "Resources/LazarilloArt")
    ]
    if not resource_entries:
        errors.append(f"target {APP}: falta el recurso 'Resources' (LazarilloArt)")
    elif not any(entry.get("buildPhase") == "resources" for entry in resource_entries):
        errors.append(f"target {APP}: el recurso 'Resources' debe declarar buildPhase: resources")

    art = ios / "Resources" / "LazarilloArt"
    if not art.is_dir():
        errors.append(f"target {APP}: no existe Resources/LazarilloArt")
    elif not any(path.is_file() for path in art.iterdir()):
        errors.append(f"target {APP}: Resources/LazarilloArt esta vacio")

    info = _as_dict(target.get("info"))
    if not info:
        errors.append(f"target {APP}: falta info.path (Info.plist)")
    elif info.get("path") != "Info.plist":
        errors.append(f"target {APP}: info.path debe ser 'Info.plist'")
    if not (ios / "Info.plist").is_file():
        errors.append(f"target {APP}: falta Info.plist")

    _check_sources(ios, APP, target, errors)


def _check_tests_target(ios, spec, errors):
    target = _as_dict(_as_dict(spec.get("targets")).get(TESTS))
    if not target:
        errors.append(f"project.yml: falta el target '{TESTS}'")
        return
    if target.get("type") != "bundle.unit-test":
        errors.append(f"target {TESTS}: type debe ser 'bundle.unit-test'")
    if target.get("platform") != "iOS":
        errors.append(f"target {TESTS}: platform debe ser 'iOS'")

    paths = _entry_paths(_entries(target.get("sources")))
    if "Tests" not in paths:
        errors.append(f"target {TESTS}: falta la fuente 'Tests'")
    if not (ios / "Tests" / "FamilyLinkTextTests.swift").is_file():
        errors.append(f"target {TESTS}: falta Tests/FamilyLinkTextTests.swift")

    dependencies = [
        dependency.get("target")
        for dependency in _entries(target.get("dependencies"))
        if isinstance(dependency, dict)
    ]
    if APP not in dependencies:
        errors.append(f"target {TESTS}: debe depender del target '{APP}'")

    settings = _base_settings(spec, target)
    if settings.get("PRODUCT_BUNDLE_IDENTIFIER") != TESTS_BUNDLE_ID:
        errors.append(
            f"target {TESTS}: PRODUCT_BUNDLE_IDENTIFIER debe ser '{TESTS_BUNDLE_ID}' "
            f"(visto: {settings.get('PRODUCT_BUNDLE_IDENTIFIER')!r})"
        )
    if settings.get("TEST_HOST") != TEST_HOST:
        errors.append(
            f"target {TESTS}: TEST_HOST debe ser '{TEST_HOST}' "
            f"(visto: {settings.get('TEST_HOST')!r})"
        )
    if settings.get("BUNDLE_LOADER") != "$(TEST_HOST)":
        errors.append(f"target {TESTS}: BUNDLE_LOADER debe ser '$(TEST_HOST)'")

    _check_sources(ios, TESTS, target, errors)


def _check_scheme(spec, errors):
    scheme = _as_dict(_as_dict(spec.get("schemes")).get(APP))
    if not scheme:
        errors.append(f"project.yml: falta el esquema '{APP}'")
        return

    build_targets = _as_dict(_as_dict(scheme.get("build")).get("targets"))
    for name in (APP, TESTS):
        if name not in build_targets:
            errors.append(f"esquema {APP}: build.targets debe incluir '{name}'")

    test = _as_dict(scheme.get("test"))
    if test.get("config") != "Debug":
        errors.append(f"esquema {APP}: test.config debe ser 'Debug'")
    if TESTS not in _as_list(test.get("targets")):
        errors.append(f"esquema {APP}: test.targets debe incluir '{TESTS}'")


def _check_info_plist(ios, spec, errors):
    path = ios / "Info.plist"
    if not path.is_file():
        return
    try:
        data = plistlib.loads(path.read_bytes())
    except Exception as exc:
        errors.append(f"Info.plist: no es un plist valido: {exc}")
        return

    expected = {
        "CFBundleDisplayName": "LazarilloOS Familia",
        "CFBundleDevelopmentRegion": "es",
    }
    for key, want in expected.items():
        if data.get(key) != want:
            errors.append(f"Info.plist: {key} debe ser {want!r} (visto: {data.get(key)!r})")

    for key in (
        "NSMicrophoneUsageDescription",
        "NSPhotoLibraryUsageDescription",
        "NSCameraUsageDescription",
    ):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"Info.plist: {key} falta o esta vacio")

    # Version: una sola fuente (project.yml). El plist debe usar el
    # placeholder o el mismo valor; un valor duro divergente gana en
    # silencio al compilar (paso real: plist 1.0 vs MARKETING_VERSION 2.0).
    settings = _base_settings(spec, _as_dict(_as_dict(spec.get("targets")).get(APP)))
    for key, setting, placeholder in (
        ("CFBundleShortVersionString", "MARKETING_VERSION", "$(MARKETING_VERSION)"),
        ("CFBundleVersion", "CURRENT_PROJECT_VERSION", "$(CURRENT_PROJECT_VERSION)"),
    ):
        want = settings.get(setting)
        seen = data.get(key)
        if seen not in (placeholder, want, str(want) if want is not None else None):
            errors.append(
                f"Info.plist: {key}={seen!r} diverge de {setting}={want!r} "
                f"en project.yml; usa {placeholder}"
            )

    target = _as_dict(_as_dict(spec.get("targets")).get(APP))
    properties = _as_dict(_as_dict(target.get("info")).get("properties"))
    for key, want in properties.items():
        if key not in data:
            errors.append(f"Info.plist: falta {key} declarado en project.yml")
        elif data[key] != want:
            errors.append(
                f"Info.plist: {key} no coincide con project.yml "
                f"(project.yml={want!r}, Info.plist={data[key]!r})"
            )


def _check_old_names(ios, errors):
    for path in sorted(ios.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(ios).parts):
            continue
        rel = path.relative_to(ios).as_posix()
        if OLD_NAME in rel.lower():
            errors.append(f"ruta con nombre anterior: {rel}")
            continue
        if not path.is_file() or path.suffix.lower() in BINARY_EXT:
            continue
        try:
            if path.stat().st_size > 2_000_000:
                continue
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if OLD_NAME in line.lower():
                errors.append(f"{rel}:{number}: nombre anterior: {line.strip()[:120]}")


def check(root: Path) -> list[str]:
    errors: list[str] = []
    ios = root / APP_DIR
    if not ios.is_dir():
        return [f"falta el directorio {APP_DIR.as_posix()}"]

    spec_path = ios / "project.yml"
    if not spec_path.is_file():
        return [f"falta {APP_DIR.as_posix()}/project.yml"]

    spec = _load_spec(spec_path, errors)
    if spec is None:
        return errors

    if spec.get("name") != APP:
        errors.append(f"project.yml: name debe ser '{APP}' (visto: {spec.get('name')!r})")

    options = _as_dict(spec.get("options"))
    if options.get("bundleIdPrefix") != "org.lazarillo":
        errors.append("project.yml: options.bundleIdPrefix debe ser 'org.lazarillo'")
    deployment = _as_dict(options.get("deploymentTarget")).get("iOS")
    if str(deployment) != DEPLOYMENT_TARGET:
        errors.append(
            f"project.yml: options.deploymentTarget.iOS debe ser '{DEPLOYMENT_TARGET}' "
            f"(visto: {deployment!r})"
        )

    _check_app_target(ios, spec, errors)
    _check_tests_target(ios, spec, errors)
    _check_scheme(spec, errors)
    _check_info_plist(ios, spec, errors)
    _check_old_names(ios, errors)
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parents[1]
    errors = check(root)
    if errors:
        print("FALLO: proyecto iOS incoherente (validacion estatica, no compilacion):", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        print(
            "Corrige apps/familia-ios/project.yml o los ficheros que referencia; "
            "esto no sustituye a xcodebuild.",
            file=sys.stderr,
        )
        return 1
    print("iOS estatico OK: target, esquema, bundle id, fuentes, recursos, tests e Info.plist.")
    print("Esto NO demuestra que la app compile: hace falta macOS + Xcode (ver docs/IOS-BUILD.md).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
