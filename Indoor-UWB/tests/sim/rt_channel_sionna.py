#!/usr/bin/env python3
"""rt_channel_sionna.py - trazado de rayos fisico opcional con sionna-rt.

Backend candidato a "canal fisico" del tunel de viento: escena rectangular
(escalable a la geometria escaneada de tools/scan-room cuando haya PLY),
materiales ITU, frecuencia UWB 6.5 GHz (canal 5 del DW3000).

Dependencia OPCIONAL (Apache-2.0, NVlabs/sionna):
  pip install sionna   # incluye sionna-rt, tensorflow CPU y mitsuba (LLVM)
Sin sionna instalado este modulo no se importa en los tests (importorskip).

Medido en sandbox CPU (31-oct-2026, venv limpio, sionna 1.2.2 / mitsuba 3.8.0
LLVM mono polarizado, sin GPU):
  - sala 5x5x2.6 m, itu_concrete, 1M muestras/fuente, max_depth=3: 0.5 s
  - 57 caminos; retardo LOS 19.162 ns vs 19.16 ns geometrico (error <0.01 ns)
  - amplitud LOS |a|=6.389e-4 vs espacio libre lambda/(4*pi*d)=6.4e-4
  - OJO: paths.cir() devuelve retardos de EXCESO (primer camino en 0);
    paths.tau tiene los retardos absolutos. Usar paths.tau.
"""
import numpy as np

C_M_S = 299792458.0

ROOM_XML = """<scene version="3.0.0">
  <bsdf type="twosided" id="mat-{material}"><bsdf type="diffuse"/></bsdf>
  <integrator type="path"/>
  <shape type="rectangle" id="floor">
    <transform name="to_world"><scale x="{hx}" y="{hy}" z="1"/><translate z="0"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
  <shape type="rectangle" id="ceiling">
    <transform name="to_world"><scale x="{hx}" y="{hy}" z="1"/><rotate x="1" angle="180"/><translate z="{h}"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
  <shape type="rectangle" id="wall_n">
    <transform name="to_world"><scale x="{hx}" y="{hz}" z="1"/><rotate x="1" angle="90"/><translate y="{hy}" z="{hz}"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
  <shape type="rectangle" id="wall_s">
    <transform name="to_world"><scale x="{hx}" y="{hz}" z="1"/><rotate x="1" angle="-90"/><translate y="-{hy}" z="{hz}"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
  <shape type="rectangle" id="wall_e">
    <transform name="to_world"><scale x="{hz}" y="{hy}" z="1"/><rotate y="1" angle="90"/><translate x="{hx}" z="{hz}"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
  <shape type="rectangle" id="wall_w">
    <transform name="to_world"><scale x="{hz}" y="{hy}" z="1"/><rotate y="1" angle="-90"/><translate x="-{hx}" z="{hz}"/></transform>
    <ref name="bsdf" id="mat-{material}"/>
  </shape>
</scene>
"""


def load_room(size_x=5.0, size_y=5.0, height=2.6, material="itu_concrete",
              frequency=6.5e9, variant="llvm_ad_mono_polarized"):
    """Escena sionna-rt de una sala rectangular centrada en el origen."""
    import mitsuba as mi
    mi.set_variant(variant)
    from sionna.rt import load_scene_from_string, PlanarArray
    xml = ROOM_XML.format(material=material, hx=size_x / 2, hy=size_y / 2,
                          hz=height / 2, h=height)
    scene = load_scene_from_string(xml)
    arr = dict(num_rows=1, num_cols=1, vertical_spacing=0.1,
               horizontal_spacing=0.1, pattern="iso", polarization="V")
    scene.tx_array = PlanarArray(**arr)
    scene.rx_array = PlanarArray(**arr)
    scene.frequency = frequency
    return scene


def trace_paths(scene, tx_pos, rx_pos, max_depth=3, samples=1_000_000):
    """Trazado entre un anchor (tx) y el tag (rx). Devuelve (tau_s, amps)."""
    from sionna.rt import Transmitter, Receiver, PathSolver
    for name in ("tx", "rx"):
        try:
            scene.remove(name)
        except Exception:
            pass
    scene.add(Transmitter(name="tx", position=list(tx_pos)))
    scene.add(Receiver(name="rx", position=list(rx_pos)))
    paths = PathSolver()(scene, max_depth=max_depth, los=True,
                         specular_reflection=True, samples_per_src=samples)
    tau = np.asarray(paths.tau).ravel()          # retardos ABSOLUTOS [s]
    a = np.asarray(paths.a)
    amp = np.abs(a).max(axis=tuple(range(a.ndim - 1))) if a.ndim > 1 else np.abs(a)
    return tau, np.asarray(amp).ravel()


def ranging_bias(scene, anchor_pos, tag_pos, **kw):
    """Sesgo de primer camino del enlace anchor-tag: (tau_min - d/c) en metros.
    Positivo = el multipath retrasa la deteccion (error tipico NLOS)."""
    tau, _ = trace_paths(scene, anchor_pos, tag_pos, **kw)
    d = float(np.linalg.norm(np.asarray(anchor_pos) - np.asarray(tag_pos)))
    return float((tau.min() - d / C_M_S) * C_M_S)


if __name__ == "__main__":
    scene = load_room()
    tau, amp = trace_paths(scene, (-2, -2, 2.2), (2, 2, 1.2))
    d = np.linalg.norm(np.array([-2, -2, 2.2]) - np.array([2, 2, 1.2]))
    order = np.argsort(tau)
    print(f"{len(tau)} caminos; LOS {tau.min()*1e9:.3f} ns vs geometrico {d/C_M_S*1e9:.3f} ns [simulado]")
    for i in order[:5]:
        print(f"  tau={tau[i]*1e9:8.3f} ns  |a|={amp[i]:.3e}")
    print(f"sesgo de ranging del enlace: {ranging_bias(scene, (-2,-2,2.2), (2,2,1.2))*100:.2f} cm [simulado]")
