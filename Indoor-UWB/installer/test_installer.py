"""Tests del instalador (brecha 1). Datos 100% SINTÉTICOS: ningún pase aquí es
evidencia de precisión en hardware ni en una instalación real; solo prueban el
contrato aceptar/rechazar del instalador."""
import json
import math
import tempfile
import unittest
from pathlib import Path

import installer

PLAN = {'version': 1, 'units': 'm', 'label': 'plano sintético de test',
        'zones': [{'id': 'salon', 'name': 'Salon', 'kind': 'room',
                   'polygon': [[0, 0], [5, 0], [5, 4], [0, 4]]}]}
# 6 anclas sintéticas: ni colineales ni coplanares, pares >= 0.3 m.
ANCHORS = {'1': [0, 0, 2.2], '2': [5, 0, 2.2], '3': [0, 4, 2.2],
           '4': [5, 4, 1.0], '5': [2.5, 0, 1.0], '6': [2.5, 4, 2.2]}


def controls_for(anchors, kind='3d'):
    out = []
    for a, b in (('1', '2'), ('3', '6')):
        pa, pb = anchors[a], anchors[b]
        d = math.hypot(pa[0] - pb[0], pa[1] - pb[1]) if kind == 'horizontal' else math.dist(pa, pb)
        out.append({'pair': [a, b], 'measured_m': round(d, 3)})
    return out


def make_config(**over):
    cfg = {'schema': installer.SCHEMA, 'evidence': installer.EVIDENCE_MEASURED,
           'frame_id': 'test-frame', 'units': 'm', 'plan': json.loads(json.dumps(PLAN)),
           'anchors_m': json.loads(json.dumps(ANCHORS)), 'zone_nodes': {'1': 'salon'},
           'udp_sources': {'1': '127.0.0.1'}, 'max_age_ms': 500, 'imu_enabled': False,
           'network': 'DISABLED', 'solver': 'solver-bin',
           'provenance': {'installer': installer.INSTALLER_ID,
                          'created_utc': '2026-10-31T00:00:00+00:00',
                          'source': 'measured-build', 'distance_kind': '3d',
                          'controls': [{'pair': ['1', '2'], 'measured_m': 5.0,
                                        'geometry_m': 5.0, 'residual_m': 0.0}],
                          'control_tolerance_m': 0.05}}
    cfg.update(over)
    return cfg


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / 'solver-bin').write_text('fake solver para test')
        self.addCleanup(self.tmp.cleanup)

    def validate(self, cfg):
        return installer.validate_config(cfg, self.dir)


class TestValidate(Base):
    def test_valid_config_accepted(self):
        ok, reasons, warnings, _ = self.validate(make_config())
        self.assertTrue(ok, reasons)
        self.assertEqual(warnings, [])

    def test_reject_header_contract(self):
        for key, bad in [('schema', 'otro'), ('units', 'cm'), ('network', 'ENABLED'),
                         ('imu_enabled', True), ('evidence', 'INSTALLED_AND_WORKING'),
                         ('frame_id', ''), ('max_age_ms', 0),
                         ('csi_max_age_ms', 0), ('solver_timeout_s', 0)]:
            ok, reasons, _, _ = self.validate(make_config(**{key: bad}))
            self.assertFalse(ok, key)
            self.assertTrue(any(key in r for r in reasons), (key, reasons))

    def test_optional_csi_and_solver_timeout_defaults(self):
        # Ausentes = defaults (CSI 2000 ms, solver 2 s); no rompen configs viejas.
        cfg = make_config()
        cfg.pop('csi_max_age_ms', None)
        cfg.pop('solver_timeout_s', None)
        ok, reasons, _, _ = self.validate(cfg)
        self.assertTrue(ok, reasons)
        self.assertTrue(self.validate(make_config(csi_max_age_ms=1500))[0])
        self.assertTrue(self.validate(make_config(solver_timeout_s=0.5))[0])

    def test_reject_unknown_key(self):
        cfg = make_config(anchor_m={})  # errata típica
        ok, reasons, _, _ = self.validate(cfg)
        self.assertFalse(ok)
        self.assertTrue(any('desconocidas' in r for r in reasons))

    def test_reject_anchor_count_and_values(self):
        few = {k: ANCHORS[k] for k in ('1', '2', '3')}
        ok, reasons, _, _ = self.validate(make_config(anchors_m=few))
        self.assertFalse(ok)
        bad = dict(ANCHORS, **{'7': [0, 0, float('nan')]})
        ok, reasons, _, _ = self.validate(make_config(anchors_m=bad))
        self.assertFalse(ok)
        high = dict(ANCHORS, **{'7': [1, 1, 12.0]})
        ok, reasons, _, _ = self.validate(make_config(anchors_m=high))
        self.assertFalse(ok)

    def test_reject_geometry(self):
        close = dict(ANCHORS, **{'2': [0.1, 0, 2.2]})
        ok, reasons, _, _ = self.validate(make_config(anchors_m=close))
        self.assertFalse(ok)
        self.assertTrue(any('coincidentes' in r for r in reasons))
        collinear = {str(i): [i, 0, 2.0 + (i % 2)] for i in range(1, 7)}
        ok, reasons, _, _ = self.validate(make_config(anchors_m=collinear))
        self.assertFalse(ok)
        self.assertTrue(any('colineal' in r for r in reasons))
        coplanar = {k: [v[0], v[1], 2.0] for k, v in ANCHORS.items()}
        ok, reasons, _, _ = self.validate(make_config(anchors_m=coplanar))
        self.assertFalse(ok)
        self.assertTrue(any('coplanares' in r for r in reasons))

    def test_plan_delegated_to_shared_validator(self):
        plan = json.loads(json.dumps(PLAN))
        plan['zones'][0]['polygon'] = [[0, 0], [5, 4], [5, 0], [0, 4]]  # auto-intersecta
        ok, reasons, _, _ = self.validate(make_config(plan=plan))
        self.assertFalse(ok)
        self.assertTrue(any(r.startswith('plan:') for r in reasons))

    def test_reject_nodes_and_sources(self):
        ok, reasons, _, _ = self.validate(make_config(zone_nodes={'1': 'noexiste'}))
        self.assertFalse(ok)
        ok, reasons, _, _ = self.validate(make_config(udp_sources={'9': '127.0.0.1'}))
        self.assertFalse(ok)
        ok, reasons, _, _ = self.validate(make_config(udp_sources={'1': '192.168.1.50'}))
        self.assertFalse(ok)
        self.assertTrue(any('loopback' in r for r in reasons))

    def test_reject_solver(self):
        ok, reasons, _, _ = self.validate(make_config(solver='no-existe'))
        self.assertFalse(ok)
        ok, reasons, _, _ = self.validate(make_config(solver='/abs/path'))
        self.assertFalse(ok)


class TestTiltedPlane(Base):
    def test_tilted_coplanar_plane_rejected(self):
        # Plano inclinado z = 0.2x + 0.2y: span z grande (1.8 m) y triángulo XY
        # grande pasan los chequeos antiguos, pero las anclas son coplanares.
        tilted = {'1': [0, 0, 0.0], '2': [5, 0, 1.0], '3': [0, 4, 0.8],
                  '4': [5, 4, 1.8], '5': [2.5, 0, 0.5], '6': [2.5, 4, 1.3]}
        cfg = make_config(anchors_m=tilted, evidence=installer.EVIDENCE_SIM)
        del cfg['provenance']  # aísla el chequeo geométrico
        ok, reasons, _, report = self.validate(cfg)
        self.assertFalse(ok)
        self.assertTrue(any('tetraedro' in r for r in reasons), reasons)
        self.assertLess(report['geometry']['max_tetra_volume_m3'], 0.01)

    def test_real_3d_layout_accepted(self):
        # Misma planta pero con un ancla fuera del plano: volumen suficiente.
        layout = {'1': [0, 0, 0.0], '2': [5, 0, 1.0], '3': [0, 4, 0.8],
                  '4': [5, 4, 1.8], '5': [2.5, 0, 0.5], '6': [2.5, 4, 2.6]}
        cfg = make_config(anchors_m=layout, evidence=installer.EVIDENCE_SIM)
        del cfg['provenance']
        ok, reasons, _, _ = self.validate(cfg)
        self.assertTrue(ok, reasons)


class TestProvenanceContract(Base):
    def _prov(self, **over):
        prov = {'installer': installer.INSTALLER_ID, 'created_utc': '2026-10-31T00:00:00+00:00',
                'source': 'measured-build', 'distance_kind': '3d',
                'controls': [{'pair': ['1', '2'], 'measured_m': 5.0, 'geometry_m': 5.0, 'residual_m': 0.0}],
                'control_tolerance_m': 0.05}
        prov.update(over)
        return prov

    def test_measured_evidence_requires_provenance(self):
        ok, reasons, _, _ = self.validate(make_config(provenance=None))
        # provenance=None es clave presente con valor None: sigue siendo ausencia
        self.assertFalse(ok)
        self.assertTrue(any('provenance' in r for r in reasons))
        cfg = make_config()
        del cfg['provenance']
        ok, reasons, _, _ = self.validate(cfg)
        self.assertFalse(ok)
        self.assertTrue(any('provenance' in r for r in reasons))

    def test_simulated_evidence_does_not_require_provenance(self):
        cfg = make_config(evidence=installer.EVIDENCE_SIM)
        del cfg['provenance']
        ok, reasons, _, _ = self.validate(cfg)
        self.assertTrue(ok, reasons)

    def test_provenance_control_errors_not_swallowed(self):
        # Ancla desconocida en un control: antes pasaba en silencio.
        prov = self._prov(controls=[{'pair': ['1', '9'], 'measured_m': 5.0}])
        ok, reasons, _, _ = self.validate(make_config(provenance=prov))
        self.assertFalse(ok)
        self.assertTrue(any('ancla desconocida' in r for r in reasons))
        # Residuo fuera de tolerancia ya en la provenance registrada.
        prov = self._prov(controls=[{'pair': ['1', '2'], 'measured_m': 5.4, 'residual_m': 0.4}])
        ok, reasons, _, _ = self.validate(make_config(provenance=prov))
        self.assertFalse(ok)
        self.assertTrue(any('residuo' in r for r in reasons))
        # Par con el mismo ID (1:1): mal formado, no excepción.
        prov = self._prov(controls=[{'pair': ['1', '1'], 'measured_m': 5.0}])
        ok, reasons, _, _ = self.validate(make_config(provenance=prov))
        self.assertFalse(ok)
        self.assertTrue(any('provenance' in r for r in reasons))
        # Lista de controles vacía.
        prov = self._prov(controls=[])
        ok, reasons, _, _ = self.validate(make_config(provenance=prov))
        self.assertFalse(ok)

    def test_provenance_valid_accepted(self):
        ok, reasons, _, _ = self.validate(make_config(provenance=self._prov()))
        self.assertTrue(ok, reasons)


class TestControls(Base):
    def test_residual_within_and_beyond_tolerance(self):
        controls = controls_for(ANCHORS)
        reasons, records = installer._check_controls(ANCHORS, controls, 0.05)
        self.assertEqual(reasons, [])
        self.assertEqual(len(records), 2)
        controls[0]['measured_m'] += 0.20
        reasons, _ = installer._check_controls(ANCHORS, controls, 0.05)
        self.assertTrue(any('residuo' in r for r in reasons))


class TestBuild(Base):
    def _write(self, name, obj):
        p = self.dir / name
        p.write_text(json.dumps(obj))
        return str(p)

    def test_build_writes_valid_config(self):
        out = str(self.dir / 'config.json')
        rc = installer.main(['build', '--anchors', self._write('a.json', ANCHORS),
                             '--plan', self._write('p.json', PLAN),
                             '--controls', self._write('c.json', controls_for(ANCHORS)),
                             '--frame-id', 'casa-test', '--solver', 'solver-bin', '--out', out])
        self.assertEqual(rc, 0)
        cfg = json.loads(Path(out).read_text())
        self.assertEqual(cfg['evidence'], installer.EVIDENCE_MEASURED)
        self.assertEqual(cfg['network'], 'DISABLED')
        self.assertFalse(cfg['imu_enabled'])
        self.assertEqual(cfg['provenance']['installer'], installer.INSTALLER_ID)
        ok, reasons, _, _ = self.validate(cfg)
        self.assertTrue(ok, reasons)

    def test_build_rejects_bad_control(self):
        bad = controls_for(ANCHORS)
        bad[0]['measured_m'] += 0.30
        rc = installer.main(['build', '--anchors', self._write('a.json', ANCHORS),
                             '--plan', self._write('p.json', PLAN),
                             '--controls', self._write('c.json', bad),
                             '--frame-id', 'casa-test', '--solver', 'solver-bin',
                             '--out', str(self.dir / 'config.json')])
        self.assertEqual(rc, 2)
        self.assertFalse((self.dir / 'config.json').exists())

    def test_stale_provenance_rejected(self):
        out = self.dir / 'config.json'
        rc = installer.main(['build', '--anchors', self._write('a.json', ANCHORS),
                             '--plan', self._write('p.json', PLAN),
                             '--controls', self._write('c.json', controls_for(ANCHORS)),
                             '--frame-id', 'casa-test', '--solver', 'solver-bin', '--out', str(out)])
        self.assertEqual(rc, 0)
        cfg = json.loads(out.read_text())
        cfg['anchors_m']['1'] = [0.5, 0, 2.2]  # edición manual posterior
        ok, reasons, _, _ = self.validate(cfg)
        self.assertFalse(ok)
        self.assertTrue(any('provenance' in r for r in reasons))


SCAN_REVIEW = {'version': 1, 'units': 'm', 'label': 'MANUAL REGISTRATION, NOT SURVEYED',
               'source': {'file': 'scan.ply'}, 'transform': {'scale': 1},
               'anchors': [dict(id=i + 1, x=v[0] / 2, y=v[1] / 2, z=v[2], evidence='MANUAL_INPUT_UNVERIFIED')
                           for i, v in enumerate(ANCHORS.values())],  # escaneo a mitad de escala
               'review_only_anchorsPos': [[v[0] / 2, v[1] / 2, v[2]] for v in ANCHORS.values()]}


class TestImportScan(Base):
    def _write(self, name, obj):
        p = self.dir / name
        p.write_text(json.dumps(obj))
        return str(p)

    def _baseline(self):
        pa, pb = ANCHORS['1'], ANCHORS['2']
        return f"1:2:{math.hypot(pa[0] - pb[0], pa[1] - pb[1]):.3f}"

    def _control(self):
        pa, pb = ANCHORS['3'], ANCHORS['6']
        return f"3:6:{math.hypot(pa[0] - pb[0], pa[1] - pb[1]):.3f}"

    def _run(self, extra):
        out = self.dir / 'config.json'
        argv = ['import-scan', self._write('scan.json', SCAN_REVIEW),
                '--plan', self._write('p.json', PLAN),
                '--frame-id', 'casa-scan', '--solver', 'solver-bin', '--out', str(out)] + extra
        return installer.main(argv), out

    def test_scale_applied_xy_only_and_controls_verified(self):
        rc, out = self._run(['--baseline', self._baseline(), '--control', self._control()])
        self.assertEqual(rc, 0)
        cfg = json.loads(out.read_text())
        self.assertAlmostEqual(cfg['provenance']['scale_from_baseline']['scale'], 2.0, places=3)
        # x,y reescalados a metros reales; z (altura medida de antena) intacta.
        self.assertEqual(cfg['anchors_m']['1'], [0.0, 0.0, 2.2])
        self.assertAlmostEqual(cfg['anchors_m']['2'][0], 5.0, places=3)
        self.assertEqual(cfg['anchors_m']['2'][2], 2.2)
        ok, reasons, _, _ = self.validate(cfg)
        self.assertTrue(ok, reasons)

    def test_reject_control_equal_baseline_pair(self):
        rc, out = self._run(['--baseline', self._baseline(), '--control', self._baseline()])
        self.assertEqual(rc, 2)
        self.assertFalse(out.exists())

    def test_reject_scale_out_of_range(self):
        rc, _ = self._run(['--baseline', '1:2:100', '--control', self._control()])
        self.assertEqual(rc, 2)

    def test_reject_control_residual(self):
        pa, pb = ANCHORS['3'], ANCHORS['6']
        bad = math.hypot(pa[0] - pb[0], pa[1] - pb[1]) + 0.5
        rc, _ = self._run(['--baseline', self._baseline(), '--control', f'3:6:{bad:.3f}'])
        self.assertEqual(rc, 2)

    def test_reject_review_without_anchors(self):
        empty = {'version': 1, 'kind': 'scan-room-review', 'anchors': 'PENDIENTE: sin anclas registradas'}
        out = self.dir / 'config.json'
        p = self.dir / 'scan.json'
        p.write_text(json.dumps(empty))
        rc = installer.main(['import-scan', str(p), '--plan', self._write('p.json', PLAN),
                             '--baseline', self._baseline(), '--control', self._control(),
                             '--frame-id', 'casa-scan', '--solver', 'solver-bin', '--out', str(out)])
        self.assertEqual(rc, 2)


if __name__ == '__main__':
    unittest.main()
