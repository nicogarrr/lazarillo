"""SHA256SUMS de artefactos de release: generar y verificar.

Estado de evidencia: MEDIDO en tests host (round-trip y detección de
manipulación). Formato compatible con `sha256sum -c` del coreutils, para que
la verificación no dependa de este script.

La FIRMA de estos ficheros (tag firmado + minisign/gpg) es política
documentada en docs/SEGURIDAD.md; aquí solo está la mecánica de sumas.
"""
import hashlib
import re
from pathlib import Path

_LINE_RE = re.compile(r"^([0-9a-f]{64})  (.+)$")


class ChecksumError(ValueError):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sums_text(paths, base):
    """Texto SHA256SUMS: líneas '<hex>  <ruta_relativa>' ordenadas."""
    base = Path(base)
    lines = []
    for p in sorted((Path(p) for p in paths)):
        rel = p.relative_to(base).as_posix()
        # `as_posix()` ya normaliza separadores. La ruta es ambigua solo si
        # escapa de `base`, es absoluta o conserva un separador Windows: el
        # check antiguo ("/" not in rel and "\\" in str(p)) rechazaba CUALQUIER
        # ruta absoluta de Windows aunque estuviera correctamente acotada.
        if "\\" in rel or rel.startswith("/") or rel.startswith(".."):
            raise ChecksumError(f"ruta ambigua: {p}")
        lines.append(f"{sha256_file(p)}  {rel}")
    return "\n".join(lines) + "\n"


def verify_sums(text, base):
    """Devuelve lista de errores (vacía = todo verifica). Nunca lanza por contenido."""
    base = Path(base)
    errors = []
    seen = set()
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        m = _LINE_RE.match(line)
        if not m:
            errors.append(f"línea {n}: formato inválido")
            continue
        expected, rel = m.group(1), m.group(2)
        if rel in seen:
            errors.append(f"línea {n}: entrada duplicada {rel}")
            continue
        seen.add(rel)
        path = (base / rel).resolve()
        if base.resolve() not in path.parents and path != base.resolve():
            errors.append(f"línea {n}: ruta fuera del directorio base: {rel}")
            continue
        if not path.is_file():
            errors.append(f"línea {n}: falta el artefacto {rel}")
            continue
        actual = sha256_file(path)
        if actual.lower() != expected:
            errors.append(f"línea {n}: sha256 NO coincide en {rel}")
    return errors


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="SHA256SUMS de artefactos de release")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write", help="genera sumas de los ficheros dados")
    w.add_argument("--base", required=True)
    w.add_argument("files", nargs="+")
    v = sub.add_parser("verify", help="verifica un SHA256SUMS")
    v.add_argument("--base", required=True)
    v.add_argument("sums")
    args = ap.parse_args(argv)
    if args.cmd == "write":
        print(sums_text([Path(args.base) / f for f in args.files], args.base), end="")
        return 0
    errors = verify_sums(Path(args.sums).read_text(), args.base)
    for e in errors:
        print(e, file=sys.stderr)
    print("checksums: " + ("FALLO" if errors else "todo verifica"))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
