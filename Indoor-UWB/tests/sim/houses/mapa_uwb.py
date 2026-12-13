"""Mapa de altura SIMULADO. Uso y límites en houses/README.md."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
import wind_tunnel as wt  # noqa: E402
from houses.escena_blender import validate_model  # noqa: E402
from houses.validate_house import validate  # noqa: E402

LAYOUTS = ("es_t2_65", "es_t2_78", "es_t3_88")
SEED, HZ, HEIGHT, SIGMA = 17, 5, 1.2, 0.10


def simulate(layout, offline=()):
    if isinstance(offline, (str, bytes)):
        raise ValueError("offline es una colección de IDs, no un solo ID")
    offline = tuple(offline)
    if layout not in LAYOUTS:
        raise ValueError("Solo se admiten los pisos sintéticos del repositorio")
    path = HERE / "layouts" / (layout + ".json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw["source"]["kind"] != "synthetic" or raw["id"] != layout or validate(path):
        raise ValueError("Piso sintético inválido")
    house = wt.load_house(path)
    ids = [a["id"] for a in raw["anchors"]]
    if set(offline) - set(ids) or len(set(offline)) != len(offline):
        raise ValueError("Anclas desconocidas o repetidas; disponibles: " + ", ".join(ids))
    dead = [i for i, name in enumerate(ids) if name in offline]

    def run(kind, seconds, point=None):
        track = wt.generate_trajectory(house, kind, seconds, HZ, static_position=point, z=HEIGHT)
        return wt.run_seed(house, track, seed=SEED, solver="robust", sigma_los=SIGMA,
                           dead=dead, collect_fixes=(kind == "walk"))

    x0, y0, x1, y1 = house["bounds"]
    nx, ny = math.ceil(x1 - x0), math.ceil(y1 - y0)
    if nx * ny > 150:
        raise ValueError("Se esperaba un piso sintético pequeño")
    dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
    cells = []
    for j in range(ny):
        for i in range(nx):
            x, y = x0 + (i + 0.5) * dx, y0 + (j + 0.5) * dy
            r = run("static", 8, (x, y))
            cells.append(dict(x=x, y=y, valid=r["n_valid"], total=r["n_samples"],
                              rmse_z_m=r["rmse_z_valid"]))
    # Nunca dibujar como solución el valor retenido tras un rechazo.
    walk = [dict(t=f["t_s"], truth=[f[k + "_true"] for k in "xyz"],
                 fix=[f[k + "_est"] for k in "xyz"] if f["fix_valid"] else None)
            for f in run("walk", 3)["fixes"]]
    # Mismo invariante para JSON y Blender: rmse solo con solución válida.
    return validate_model(dict(source="SIMULADO", layout=layout, seed=SEED, rate_hz=HZ, z_m=HEIGHT,
                sigma_los_m=SIGMA, solver="robust", bounds=house["bounds"],
                model="Sin efecto de paredes. Sin validación física ni clínica.",
                anchors=[dict(id=a["id"], pos=a["pos"], active=i not in dead)
                         for i, a in enumerate(raw["anchors"])],
                rooms=[zone["polygon"] for zone in raw["zones"]],
                cell_size_m=[dx, dy], cells=cells, walk=walk))


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout", choices=LAYOUTS, default=LAYOUTS[0])
    p.add_argument("--offline", nargs="+", default=[], metavar="A5")
    p.add_argument("--out", type=Path, required=True, help="Archivo nuevo .json o .blend")
    args = p.parse_args(argv)
    out = args.out.absolute()
    if out.suffix not in (".json", ".blend") or out.exists() or out.is_symlink() \
            or not out.parent.is_dir():
        p.error("Usa una ruta nueva .json o .blend en una carpeta existente")
    if out.suffix == ".blend":
        if "bpy" not in sys.modules:
            p.error("Para .blend ejecuta el script desde Blender (ver README)")
        from houses.escena_blender import save_scene
    try:
        model = simulate(args.layout, args.offline)
        if out.suffix == ".blend":
            save_scene(model, out)
        else:
            with out.open("x", encoding="utf-8") as f:
                json.dump(model, f, indent=2, allow_nan=False, ensure_ascii=False)
                f.write("\n")
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    cells = model["cells"]
    n = sum(c["valid"] for c in cells)
    print(f"SIMULADO · {args.layout} · {len(cells)} celdas · "
          f"{n}/{sum(c['total'] for c in cells)} soluciones estáticas · {out.name}")


if __name__ == "__main__":
    if "bpy" in sys.modules and "--" not in sys.argv:
        raise ValueError("En Blender separa los argumentos del script con --")
    main(sys.argv[sys.argv.index("--") + 1:] if "bpy" in sys.modules else sys.argv[1:])
