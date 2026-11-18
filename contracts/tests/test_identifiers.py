#!/usr/bin/env python3
"""Pruebas stdlib de los identificadores canonicos del contrato (contracts/).

Cubre:
(a) constantes unicas, bien formadas y coherentes con los `$id` de los schemas;
(b) `examples/service.sim.json` pasa `validate_service_config` y sus valores
    efectivos son los esperados (reconnect/keepalive dentro de `mqtt`,
    `no_data_s=10` alineado con `product/config.sim.json`);
(c) los modulos migrados (installer/product/service) exponen LA MISMA constant
    (identidad `is`) y ya no repiten el literal en su codigo.

Solo stdlib (unittest, json, ast, tokenize, pathlib). NO necesita el binario
Rust `lazarillo_refine`, ArduinoJson, jsonschema ni red: no instancia Product,
solo importa modulos y valida configs. Ejecutar con:

    python3 -m unittest discover -s contracts/tests -p 'test_identifiers.py' -v
"""
import ast
import json
import sys
import tokenize
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE.parent
REPO = CONTRACTS.parent
INDOOR = REPO / 'Indoor-UWB'

for _p in (CONTRACTS, INDOOR / 'installer', INDOOR / 'product',
           INDOOR / 'service', INDOOR / 'mqtt', INDOOR / 'modules' / 'fusion',
           INDOOR / 'modules', INDOOR / 'eldercare', INDOOR / 'security',
           INDOOR / 'alerts', INDOOR / 'product-ui' / 'ha'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import identifiers as ids  # noqa: E402
import installer  # noqa: E402
import lazarillo  # noqa: E402
import operator_http  # noqa: E402  (importado para comprobar su evidencia)
import service  # noqa: E402


def _load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _schema_literals_in_source(path):
    """Devuelve (linea, valor) de los literales de texto iguales a un $id."""
    found = []
    with tokenize.open(str(path)) as fh:
        for tok in tokenize.generate_tokens(fh.readline):
            if tok.type != tokenize.STRING:
                continue
            try:
                value = ast.literal_eval(tok.string)
            except (ValueError, SyntaxError):
                continue
            if isinstance(value, str) and value in ids.SCHEMA_IDS:
                found.append((tok.start[0], value))
    return found


class IdentifiersTest(unittest.TestCase):
    def test_required_constants_have_exact_canonical_values(self):
        expected = {
            'SCHEMA_PRODUCT': 'lazarillo/product/1',
            'SCHEMA_SERVICE': 'lazarillo/service/1',
            'SCHEMA_SNAPSHOT': 'lazarillo/operator-snapshot/1',
            'SCHEMA_CSI_OBSERVATION': 'lazarillo/csi/observation/1',
            'SCHEMA_UWB_STATUS': 'lazarillo/uwb/tag_status/1',
            'SCHEMA_FUSION_ALERT': 'lazarillo/fusion/fall_alert/1',
        }
        for name, value in expected.items():
            self.assertEqual(getattr(ids, name), value, name)

    def test_schema_ids_are_unique_well_formed_and_registered(self):
        self.assertEqual(len(ids.SCHEMA_IDS), len(set(ids.SCHEMA_IDS)))
        self.assertEqual(len(ids.SCHEMAS_BY_KIND), len(ids.SCHEMA_IDS))
        self.assertEqual(set(ids.SCHEMAS_BY_KIND.values()), set(ids.SCHEMA_IDS))
        for value in ids.SCHEMA_IDS:
            self.assertRegex(value, r'^lazarillo/(?:[a-z0-9_-]+/)+[0-9]+$')
            self.assertTrue(ids.validate_schema_id(value, value))

    def test_validate_schema_id_accepts_alias_and_rejects_divergence(self):
        self.assertTrue(ids.validate_schema_id(ids.SCHEMA_SERVICE, 'service'))
        for value, kind in ((ids.SCHEMA_PRODUCT, ids.SCHEMA_SERVICE),
                            ('lazarillo/product/2', 'product'),
                            ('otro/producto/1', 'product'),
                            (None, 'product')):
            with self.assertRaises(ValueError):
                ids.validate_schema_id(value, kind)
        with self.assertRaises(ValueError):
            ids.validate_schema_id(ids.SCHEMA_PRODUCT, 'kind_inexistente')

    def test_schema_ids_match_the_schema_files(self):
        mapping = {
            'uwb-tag-status.schema.json': ids.SCHEMA_UWB_STATUS,
            'uwb-tag-ws.schema.json': ids.SCHEMA_UWB_WS,
            'csi-observation.schema.json': ids.SCHEMA_CSI_OBSERVATION,
            'fusion-fall-alert.schema.json': ids.SCHEMA_FUSION_ALERT,
        }
        for fname, expected in mapping.items():
            schema = _load(CONTRACTS / 'schemas' / fname)
            self.assertEqual(schema['$id'], expected, fname)

    def test_evidence_labels_are_unique_coherent_and_honest(self):
        self.assertEqual(ids.EVIDENCE_BASE_LABELS,
                         ('SIMULADO', 'MEDIDO', 'MIXTO'))
        self.assertEqual(len(set(ids.EVIDENCE_BASE_LABELS)), 3)
        self.assertEqual(ids.EVIDENCE_LABELS, ids.EVIDENCE_BASE_LABELS)
        qualified = ids.EVIDENCE_QUALIFIED_LABELS
        self.assertEqual(len(qualified), len(set(qualified)))
        self.assertFalse(set(qualified) & set(ids.EVIDENCE_BASE_LABELS))
        self.assertEqual(set(ids.EVIDENCE_BASE_BY_QUALIFIED), set(qualified))
        for label, base in ids.EVIDENCE_BASE_BY_QUALIFIED.items():
            self.assertIn(base, ids.EVIDENCE_BASE_LABELS)
            self.assertEqual(ids.evidence_kind(label), base)
        for label in ids.EVIDENCE_BASE_LABELS:
            self.assertEqual(ids.evidence_kind(label), label)
        # Ninguna etiqueta cualificada puede «escalar» a una clase mas fuerte.
        self.assertTrue(all(ids.evidence_kind(q) in
                            (ids.EVIDENCE_SIMULADO, ids.EVIDENCE_MEDIDO)
                            for q in qualified))
        with self.assertRaises(ValueError):
            ids.evidence_kind('REAL')


class ExampleServiceConfigTest(unittest.TestCase):
    def setUp(self):
        self.raw = _load(INDOOR / 'service' / 'examples' / 'service.sim.json')
        self.product = _load(INDOOR / 'product' / 'config.sim.json')
        self.effective = service.validate_service_config(self.raw)

    def test_configs_use_the_canonical_schema_ids(self):
        self.assertEqual(self.raw['schema'], ids.SCHEMA_SERVICE)
        self.assertEqual(self.product['schema'], ids.SCHEMA_PRODUCT)
        self.assertEqual(self.product['service']['schema'], ids.SCHEMA_SERVICE)
        self.assertEqual(ids.evidence_kind(self.product['evidence']),
                         ids.EVIDENCE_SIMULADO)

    def test_example_passes_validator_with_expected_effective_values(self):
        self.assertEqual(self.effective['mqtt'], {
            'mode': 'sim',
            'reconnect': {'initial_s': 0.2, 'max_s': 5.0},
            'keepalive_s': 30,
        })
        self.assertEqual(self.effective['udp'], {
            'enabled': True, 'bind': '127.0.0.1', 'port': 50550})
        self.assertEqual(self.effective['transport'], {
            'capacity': 1024, 'drop_policy': 'oldest'})
        self.assertEqual(self.effective['timers'], {
            'tick_ms': 100, 'no_data_s': 10, 'csi_expiry_ms': None})
        self.assertEqual(self.effective['history'], {
            'max_results': 10000, 'max_events': 10000})

    def test_reconnect_and_keepalive_live_inside_mqtt(self):
        self.assertNotIn('reconnect', self.raw)
        self.assertNotIn('keepalive_s', self.raw)
        self.assertIn('reconnect', self.raw['mqtt'])
        self.assertIn('keepalive_s', self.raw['mqtt'])
        self.assertNotIn('keepalive_s', self.raw['mqtt']['reconnect'])

    def test_no_data_s_matches_the_embedded_product_service_config(self):
        self.assertEqual(self.effective['timers']['no_data_s'],
                         self.product['service']['timers']['no_data_s'])


class MigratedModulesTest(unittest.TestCase):
    def test_modules_expose_the_same_constant_objects(self):
        self.assertIs(installer.SCHEMA, ids.SCHEMA_PRODUCT)
        self.assertIs(installer.INSTALLER_ID, ids.SCHEMA_INSTALLER)
        self.assertIs(installer.EVIDENCE_SIM, ids.EVIDENCE_SIMULATED_CONFIG)
        self.assertIs(installer.EVIDENCE_MEASURED,
                      ids.EVIDENCE_MEASURED_GEOMETRY)
        self.assertIs(lazarillo.SCHEMA_PRODUCT, ids.SCHEMA_PRODUCT)
        self.assertIs(lazarillo.SCHEMA_SERVICE, ids.SCHEMA_SERVICE)
        self.assertIs(lazarillo.EVIDENCE_SIMULADO, ids.EVIDENCE_SIMULADO)
        self.assertIs(lazarillo.EVIDENCE_OFFLINE_REPLAY,
                      ids.EVIDENCE_OFFLINE_REPLAY)
        self.assertIs(service.SERVICE_SCHEMA, ids.SCHEMA_SERVICE)
        self.assertIs(service.EVIDENCE, ids.EVIDENCE_SIMULATED_SERVICE)

    def test_migrated_sources_do_not_repeat_schema_literals(self):
        files = (
            INDOOR / 'installer' / 'installer.py',
            INDOOR / 'product' / 'lazarillo.py',
            INDOOR / 'product' / 'operator_http.py',
            INDOOR / 'product' / 'test_runtime.py',
            INDOOR / 'service' / 'service.py',
        )
        for path in files:
            self.assertEqual(_schema_literals_in_source(path), [],
                             'literal duplicado en %s' % path.relative_to(REPO))


if __name__ == '__main__':
    unittest.main(verbosity=2)
