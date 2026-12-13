"""SBOM CycloneDX 1.5 de Lazarillo, generado desde los manifiestos del repo.

Estado de evidencia: GENERADO en host (SIMULADO en un sentido preciso: las
versiones son las DECLARADAS en requirements.txt / Cargo.toml / pyproject,
no las resueltas ni instaladas; no hay acceso a red ni a índices de paquetes).
MEDIDO: determinismo del generador en tests host.

Sin dependencias externas (stdlib, €0). Salida determinista para el mismo
árbol y revisión: un SBOM que cambia solo cuando cambian los manifiestos.
"""
import json
import re
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SBOM_NS = uuid.UUID("3f2f8f5a-9c4b-4e1a-8a2d-1c5b7e9d0a11")
SPEC_VERSION = "1.5"

_REQ_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*(.*)$")
_VER_RE = re.compile(r"(?:>=|==|~=|<=)\s*([A-Za-z0-9.*+-]+)")


def _pypi_purl(name, version):
    norm = re.sub(r"[-_.]+", "-", name).lower()
    return f"pkg:pypi/{norm}@{version}" if version else f"pkg:pypi/{norm}"


def _component(name, version, purl, fuente, scope="required", extra=None):
    props = [
        {"name": "lazarillo:evidence",
         "value": "SIMULADO: versión declarada en manifiesto, no resuelta ni instalada"},
        {"name": "lazarillo:fuente", "value": fuente},
    ]
    for k, v in (extra or {}).items():
        props.append({"name": f"lazarillo:{k}", "value": v})
    comp = {
        "type": "library",
        "bom-ref": purl,
        "name": name,
        "purl": purl,
        "scope": scope,
        "properties": props,
    }
    if version:
        comp["version"] = version
    return comp


def _parse_requirements(path, root):
    comps = []
    rel = path.relative_to(root).as_posix()
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = _REQ_RE.match(line)
        if not m:
            continue
        name, spec = m.group(1), m.group(2).strip()
        vm = _VER_RE.search(spec)
        version = vm.group(1) if vm else None
        comps.append(_component(name, version, _pypi_purl(name, version), rel,
                                extra={"spec": spec or "sin-version-declarada"}))
    return comps


def _parse_pyproject(path, root):
    rel = path.relative_to(root).as_posix()
    text = path.read_text()
    comps = []
    m = re.search(r"(?ms)^\[build-system\].*?^requires\s*=\s*\[(.*?)\]", text)
    if m:
        for dep in re.findall(r"\"([^\"]+)\"|\'([^\']+)\'", m.group(1)):
            dep = dep[0] or dep[1]
            dm = _REQ_RE.match(dep.strip())
            if not dm:
                continue
            name, spec = dm.group(1), dm.group(2).strip()
            vm = _VER_RE.search(spec)
            version = vm.group(1) if vm else None
            comps.append(_component(name, version, _pypi_purl(name, version), rel,
                                    extra={"ambito": "build", "spec": spec or "sin-version-declarada"}))
    return comps


def _parse_cargo(path, root):
    """Parser mínimo de Cargo.toml: [package] y dependencias con versión.

    No es un parser TOML completo (stdlib 3.10 no trae tomllib); cubre las
    formas `name = "ver"` y `name = { version = "ver", ... }` que usa el repo.
    """
    rel = path.relative_to(root).as_posix()
    comps = []
    section = None
    pkg_name = pkg_ver = None
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        sm = re.match(r"^\[+([A-Za-z0-9_.-]+)\]+\s*$", line)
        if sm:
            # [[bench]], [target.x], [dependencies]: solo la 1ª palabra importa
            section = sm.group(1).split(".")[0].strip()
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+)\s*=\s*(.+)$", line)
        if not kv:
            continue
        key, val = kv.group(1), kv.group(2).strip()
        if section == "package":
            if key == "name":
                pkg_name = val.strip('"')
            elif key == "version":
                pkg_ver = val.strip('"')
            continue
        if section not in ("dependencies", "dev-dependencies", "build-dependencies"):
            continue
        version = None
        optional = False
        if val.startswith('"'):
            version = val.strip('"')
        elif val.startswith("{"):
            vm = re.search(r'version\s*=\s*"([^"]+)"', val)
            version = vm.group(1) if vm else None
            optional = "optional = true" in val
        if section != "dependencies":
            optional = True
        purl = f"pkg:cargo/{key}@{version}" if version else f"pkg:cargo/{key}"
        comps.append(_component(key, version, purl, rel,
                                scope="optional" if optional else "required",
                                extra={"ambito": section, "crate-de": pkg_name or rel}))
    return comps


def gather_components(root=REPO_ROOT):
    root = Path(root)
    comps = []
    for path in sorted(root.rglob("*")):
        if any(p in (".git", "node_modules", "target", "__pycache__",
                     ".toolchain") for p in path.parts):  # SDKs de terceros
            continue
        if path.name == "requirements.txt":
            comps.extend(_parse_requirements(path, root))
        elif path.name == "pyproject.toml":
            comps.extend(_parse_pyproject(path, root))
        elif path.name == "Cargo.toml":
            comps.extend(_parse_cargo(path, root))
    seen = set()
    uniq = []
    for c in comps:
        if c["bom-ref"] in seen:
            continue
        seen.add(c["bom-ref"])
        uniq.append(c)
    return sorted(uniq, key=lambda c: c["bom-ref"])


def build_bom(root=REPO_ROOT, revision="desconocido"):
    comps = gather_components(root)
    serial = uuid.uuid5(SBOM_NS, f"lazarillo-sbom:{revision}:{len(comps)}")
    return {
        "bomFormat": "CycloneDX",
        "specVersion": SPEC_VERSION,
        "serialNumber": f"urn:uuid:{serial}",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "bom-ref": "pkg:generic/lazarillo",
                "name": "lazarillo",
                "version": revision,
            },
            "properties": [
                {"name": "lazarillo:evidence",
                 "value": "GENERADO desde manifiestos del árbol; versiones declaradas, no resueltas"},
                {"name": "lazarillo:regenerar",
                 "value": "python3 Indoor-UWB/security/sbom.py --out sbom/lazarillo-snapshot.cdx.json"},
            ],
        },
        "components": comps,
    }


def main(argv=None):
    import argparse
    import subprocess
    ap = argparse.ArgumentParser(description="Genera SBOM CycloneDX desde manifiestos del repo")
    ap.add_argument("--root", default=str(REPO_ROOT))
    ap.add_argument("--out", default=None, help="fichero de salida (por defecto stdout)")
    ap.add_argument("--revision", default=None, help="SHA/etiqueta; por defecto git rev-parse HEAD")
    args = ap.parse_args(argv)
    revision = args.revision
    if revision is None:
        try:
            revision = subprocess.run(["git", "-C", args.root, "rev-parse", "HEAD"],
                                      capture_output=True, text=True, check=True).stdout.strip()
        except Exception:
            revision = "desconocido"
    text = json.dumps(build_bom(args.root, revision), indent=2, sort_keys=False) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        print(f"SBOM escrito en {out} (revision {revision})")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
