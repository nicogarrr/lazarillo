"""Secretos FUERA del repo: carga controlada y escáner anti-filtrado.

Estado de evidencia: MEDIDO en tests host (SIMULADO, con ficheros temporales).
El escáner es una heurística defensiva, no una garantía: que no encuentre nada
NO prueba que el repo esté limpio (lo dice también docs/SEGURIDAD.md).

Política (completa en docs/SEGURIDAD.md):
- Un secreto llega al servicio por (1) variable de entorno LAZARILLO_* o
  (2) fichero 0600 en un directorio FUERA del repo. Nada más.
- Este módulo se niega a leer secretos dentro del árbol del repo, aunque el
  fichero exista: si está en el repo, acabará en git.
"""
import os
import re
import stat
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if REPO_ROOT.name == "Indoor-UWB": REPO_ROOT = REPO_ROOT.parent
ALLOW_FILE = ".lazarillo-secrets-allow"


class SecretoError(RuntimeError):
    pass


def _env_name(name, prefix):
    return prefix + re.sub(r"[^A-Za-z0-9]", "_", name).upper()


def load_secret(name, base_dir=None, env_prefix="LAZARILLO_"):
    """Carga un secreto: env primero, luego fichero 0600 fuera del repo.

    Nunca imprime ni registra el valor. Devuelve str.
    """
    env = _env_name(name, env_prefix)
    value = os.environ.get(env)
    if value:
        return value
    if base_dir is None:
        raise SecretoError(f"secreto {name!r} no está en ${env} y no se dio base_dir")
    raw = Path(base_dir) / name
    if raw.is_symlink():
        raise SecretoError(f"secreto {name!r}: symlink prohibido ({raw})")
    path = raw.resolve()
    repo = REPO_ROOT.resolve()
    if path == repo or repo in path.parents:
        raise SecretoError(f"secreto {name!r} dentro del repo: prohibido ({path})")
    if not path.is_file():
        raise SecretoError(f"secreto {name!r}: falta fichero regular en {path}")
    mode = stat.S_IMODE(path.stat().st_mode)
    # En Windows st_mode no refleja ACLs: no se puede exigir 0600 POSIX.
    if os.name != "nt" and mode & 0o077:
        raise SecretoError(f"secreto {name!r}: permisos {mode:o} demasiado abiertos; se exige 0600")
    value = path.read_text().rstrip("\n")
    if not value:
        raise SecretoError(f"secreto {name!r}: fichero vacío")
    return value


# ---------- Escáner anti-secretos ----------

_PATTERNS = [
    ("pem-clave-privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|github_pat_[A-Za-z0-9_]{22,}")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    # Supabase: token de gestion (sbp_) y claves JWT de proyecto (anon o
    # service_role: ninguna va al repo, la anon se configura en la app).
    ("supabase-token", re.compile(r"\bsbp_[0-9a-f]{40}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("stripe-live", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{16,}\b")),
    ("asignacion-secreta", re.compile(
        r"(?i)[\w-]*(?:password|passwd|secret|api[_-]?key|token)\s*[:=]\s*[\"']?([A-Za-z0-9/+_=-]{8,})[\"']?"
        r"|[\w-]*(?:PASSWORD|PASSWD|SECRET|API[_-]?KEY|TOKEN)\s+[\"']([A-Za-z0-9/+_=-]{8,})[\"']")),
]

_PLACEHOLDERS = {
    "changeme", "change-me", "example", "ejemplo", "dummy", "redacted", "none",
    "null", "true", "false", "password", "secret", "xxxxxxxx", "your-token",
}

# .toolchain: SDKs de terceros regenerables (bootstrap_toolchain.sh,
# gitignored); escanearlos da falsos positivos y tarda minutos.
_SKIP_DIRS = {".git", "node_modules", "target", "__pycache__", ".venv", "venv",
              ".toolchain"}
_SKIP_EXT = {".pyc", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2",
             ".ttf", ".pdf", ".zip", ".gz", ".ply", ".bin"}
_MAX_BYTES = 1_000_000


def _valor(match):
    return match.group(1) if match.group(1) is not None else match.group(2)


_FAKE_PREFIX_RE = re.compile(r"(?i)^(your|fake|dummy|test|sample|example|my)[-_]")
_ALLCAPS_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*(_PASSWORD|_PASS|_SECRET|_TOKEN|_KEY)$")
_DEMO_VALUE_RE = re.compile(r"(?i)^(password|passwd|secret|token|api[-_]?key)[-_]?[0-9]*$")


def _looks_placeholder(value):
    """Marcadores evidentes: no son secretos aunque la línea parezca asignación."""
    v = value.strip("\"'")
    low = v.lower()
    if low in _PLACEHOLDERS or len(set(low)) <= 2:
        return True
    if _FAKE_PREFIX_RE.match(v) or _ALLCAPS_NAME_RE.match(v) or _DEMO_VALUE_RE.match(v):
        return True
    return False


def _valor_creible(line, match):
    """Sin comillas exigimos pinta de secreto real (dígito o mezcla de caso):
    un identificador en minúsculas suele ser una variable, no una contraseña."""
    valor = _valor(match)
    g = 1 if match.group(1) is not None else 2
    antes, despues = line[:match.start(g)], line[match.end(g):]
    entre_comillas = (antes.rstrip().endswith(('"', "'")) and despues.lstrip().startswith(('"', "'")))
    if entre_comillas:
        return True
    return any(c.isdigit() for c in valor) or (valor.lower() != valor and valor.upper() != valor)


def load_allowlist(root):
    """Líneas ``ruta_relativa:regla  # motivo`` en .lazarillo-secrets-allow."""
    allow = set()
    f = Path(root) / ALLOW_FILE
    if f.is_file():
        for line in f.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if line and ":" in line:
                path, rule = line.split(":", 1)
                allow.add((path.strip(), rule.strip()))
    return allow


def scan_tree(root):
    """Recorre ``root`` y devuelve hallazgos (ruta_relativa, línea, regla).

    Heurística: un falso negativo no prueba limpieza; un hallazgo exige
    rotación o allowlist con motivo explícito.
    """
    root = Path(root)
    allow = load_allowlist(root)
    findings = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in _SKIP_DIRS for part in path.parts) or path.suffix.lower() in _SKIP_EXT:
            continue
        if path.name == ALLOW_FILE:
            continue
        try:
            if path.stat().st_size > _MAX_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:8192]:
            continue  # binario
        for lineno, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
            for name, rx in _PATTERNS:
                if (rel, name) in allow:
                    continue
                m = rx.search(line)
                if m:
                    if name == "asignacion-secreta":
                        if _looks_placeholder(_valor(m)):
                            continue
                        if line[m.end():].lstrip().startswith("("):
                            continue  # llamada a función, no un literal
                        if not _valor_creible(line, m):
                            continue  # identificador sin pinta de secreto
                    findings.append((rel, lineno, name))
    return findings


def main(argv=None):
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="Escáner anti-secretos (heurístico, no garantía)")
    ap.add_argument("root", nargs="?", default=str(REPO_ROOT))
    args = ap.parse_args(argv)
    findings = scan_tree(args.root)
    for rel, lineno, rule in findings:
        print(f"{rel}:{lineno}: posible secreto ({rule})")
    if findings:
        print(f"{len(findings)} hallazgos: rota el secreto o añade allowlist con motivo", file=sys.stderr)
        return 1
    print("escáner: sin hallazgos (heurístico; no prueba ausencia de secretos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
