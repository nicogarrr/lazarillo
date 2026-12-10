#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_cwd_independent_paths.py - las rutas de imports NO dependen del cwd.

Antes, tres archivos insertaban en sys.path rutas relativas construidas con
``os.path.dirname(__file__)`` / ``HERE`` y ``".."``; con ``__file__`` relativo
eso cambia segun donde se lance el proceso. Ahora todos derivan de
``Path(__file__).resolve()`` con guardas explicitas.

Esta guarda es de solo stdlib (numpy no siempre esta instalado): lee el codigo
REAL de los tres archivos, extrae y ejecuta las asignaciones de rutas con
``__file__`` apuntando al archivo verdadero, y repite la medicion desde dos
cwd distintos (raiz del repo y un temporal) en subprocesos. Ademas ejecuta el
propio test_gtsam_smooth.py desde un cwd temporal.

Uso: python3 host/test_cwd_independent_paths.py  (desde cualquier cwd).
"""
import ast
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # Indoor-UWB/

# (archivo, nombres de las constantes de ruta a sondear)
PROBES = {
    "modules/fusion_gtsam/gtsam_smooth.py": ("ROOT_DIR", "SIM_PATH"),
    "modules/fusion_gtsam/test_gtsam_smooth.py": (
        "ROOT_DIR", "HERE_PATH", "SIM_PATH", "SKETCH_PATH"),
    "tests/host/tuning/compare_scenarios.py": (
        "HERE_PATH", "ROOT_DIR", "SIM_PATH", "LKALMAN_HDR_PATH", "GTSAM_MOD_PATH"),
}


def _probe():
    """Ejecuta SOLO las asignaciones de rutas de cada archivo, sin imports."""
    result = {}
    for rel, names in PROBES.items():
        path = ROOT / rel
        if not path.is_file():
            raise AssertionError("falta %s" % path)
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        picked = [node for node in tree.body
                  if isinstance(node, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id in names
                          for t in node.targets)]
        if len(picked) != len(names):
            raise AssertionError("rutas no encontradas en %s: %s" % (rel, names))
        ns = {"__file__": str(path), "Path": Path}
        exec(compile(ast.Module(body=picked, type_ignores=[]), str(path), "exec"), ns)
        for name in names:
            result["%s:%s" % (rel, name)] = str(ns[name])
    return result


def _probe_in_subprocess(cwd):
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--probe"],
                          cwd=str(cwd), capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError("probe fallo en cwd=%s: %s" % (cwd, proc.stderr))
    import json
    return json.loads(proc.stdout)


def _static_checks():
    for rel in PROBES:
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "Path(__file__).resolve()" in src, "falta resolve() en %s" % rel
        assert "os.path.join(os.path.dirname(__file__)" not in src, rel
        for node in ast.walk(ast.parse(src)):
            if (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "insert"):
                segment = ast.get_source_segment(src, node) or ""
                assert "os.path" not in segment and '".."' not in segment, (
                    "sys.path.insert dependiente del cwd en %s: %s" % (rel, segment))


def main():
    _static_checks()
    print("PASS  estatico: Path(__file__).resolve() + sin inserts relativos")

    from_root = _probe_in_subprocess(ROOT)
    with tempfile.TemporaryDirectory(prefix="cwd_paths.") as tmp:
        from_tmp = _probe_in_subprocess(tmp)
        assert from_root == from_tmp, "las rutas cambiaron con el cwd"
        # Ejecucion real del test del modulo desde un cwd ajeno al repo.
        proc = subprocess.run([sys.executable,
                               str(ROOT / "modules/fusion_gtsam/test_gtsam_smooth.py")],
                              cwd=tmp, capture_output=True, text=True)
    out = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, "test_gtsam_smooth.py fallo desde cwd temporal: %s" % out
    assert ("SKIP:" in out) or ("OK:" in out), out
    print("PASS  test_gtsam_smooth.py corre desde cwd temporal (%s)" %
          ("SKIP: dependencia opcional" if "SKIP:" in out else "OK"))

    expected = {
        "modules/fusion_gtsam/gtsam_smooth.py:ROOT_DIR": ROOT,
        "modules/fusion_gtsam/gtsam_smooth.py:SIM_PATH": ROOT / "tests/sim",
        "modules/fusion_gtsam/test_gtsam_smooth.py:ROOT_DIR": ROOT,
        "modules/fusion_gtsam/test_gtsam_smooth.py:HERE_PATH": ROOT / "modules/fusion_gtsam",
        "modules/fusion_gtsam/test_gtsam_smooth.py:SIM_PATH": ROOT / "tests/sim",
        "modules/fusion_gtsam/test_gtsam_smooth.py:SKETCH_PATH":
            ROOT / "firmware/tag/uwb_tag/uwb_tag.ino",
        "tests/host/tuning/compare_scenarios.py:HERE_PATH": ROOT / "tests/host/tuning",
        "tests/host/tuning/compare_scenarios.py:ROOT_DIR": ROOT,
        "tests/host/tuning/compare_scenarios.py:SIM_PATH": ROOT / "tests/sim",
        "tests/host/tuning/compare_scenarios.py:LKALMAN_HDR_PATH": ROOT / "LazarilloKalman/src",
        "tests/host/tuning/compare_scenarios.py:GTSAM_MOD_PATH": ROOT / "modules/fusion_gtsam",
    }
    for key, want in expected.items():
        assert from_root[key] == str(want), (key, from_root[key], str(want))
    print("PASS  %d rutas identicas desde repo/ y desde /tmp" % len(expected))
    print("CWD PATHS TEST: ALL PASS")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--probe":
        import json
        print(json.dumps(_probe(), sort_keys=True))
    else:
        main()
