"""Contrato BLE pulsera host + productor simulado tras flag (iter9).

Sin hardware: la trama es el diseno v1 de BleFrames.java y el unico
productor es simulado y etiquetado. Estos tests fijan que lo simulado no
puede disfrazarse de real y que con el flag apagado no entra nada.
"""
import unittest

from ble_band import (SCHEMA, SimulatedBleBandProducer, build_frame,
                      parse_frame, validate_observation)
from consumer import Consumer

BASE = 1765584000
# Vector dorado compartido con BleFrames.java (build): state, tag 7,
# dormitorio/ok, bateria 78, NOT_INFERRED, seq 41, occurred_at=BASE.
GOLDEN = bytes.fromhex("0100004e070001012900000080ac3c6900000000")


def sim_obs(**kw):
    obs = {"schema": SCHEMA, "kind": "state", "tag_id": 7,
           "room": "dormitorio", "zone_state": "ok", "band_battery": 78,
           "fall_certainty": "NOT_INFERRED", "seq": 41,
           "occurred_at_utc_s": BASE, "source": "bridge-sim",
           "evidence": "SIMULATED", "simulated": True}
    obs.update(kw)
    return obs


class TestFrameContract(unittest.TestCase):
    def test_golden_frame_mirror_of_java(self):
        obs = parse_frame(GOLDEN)
        self.assertEqual(obs["kind"], "state")
        self.assertEqual(obs["tag_id"], 7)
        self.assertEqual(obs["room"], "dormitorio")
        self.assertEqual(obs["zone_state"], "ok")
        self.assertEqual(obs["band_battery"], 78)
        self.assertEqual(obs["fall_certainty"], "NOT_INFERRED")
        self.assertEqual(obs["seq"], 41)
        self.assertEqual(obs["occurred_at_utc_s"], BASE)
        self.assertEqual(obs["source"], "bridge")
        self.assertFalse(obs["simulated"])
        self.assertEqual(build_frame(obs), GOLDEN)

    def test_absent_stays_none_never_zero(self):
        frame = build_frame(sim_obs(room=None, zone_state=None,
                                    band_battery=None, seq=None, tag_id=None))
        obs = parse_frame(frame)
        self.assertIsNone(obs["room"]); self.assertIsNone(obs["zone_state"])
        self.assertIsNone(obs["band_battery"]); self.assertIsNone(obs["seq"])
        self.assertIsNone(obs["tag_id"])

    def test_malformed_frames_fail_closed(self):
        for bad in (b"", GOLDEN[:-1], GOLDEN + b"\x00",
                    bytes([2]) + GOLDEN[1:],          # version
                    GOLDEN[:1] + bytes([9]) + GOLDEN[2:],   # kind
                    GOLDEN[:2] + bytes([9]) + GOLDEN[3:],   # certeza
                    GOLDEN[:3] + bytes([101]) + GOLDEN[4:],  # bateria
                    GOLDEN[:6] + bytes([9]) + GOLDEN[7:],   # habitacion
                    GOLDEN[:7] + bytes([9]) + GOLDEN[8:]):  # zone_state
            with self.assertRaises(ValueError):
                parse_frame(bad)

    def test_simulated_cannot_masquerade_as_real(self):
        for kw in ({"evidence": "UNVERIFIED_TRANSPORT"},
                   {"simulated": False},
                   {"source": "bridge"},  # bridge con evidence SIMULATED
                   {"source": "inventada"},
                   {"alarm_control": "SUPPRESS"},
                   {"person_association": "elder-1"},
                   {"band_battery": 101}, {"seq": -1}, {"kind": "sos"}):
            with self.assertRaises(ValueError):
                validate_observation(sim_obs(**kw))


class TestSimulatedProducer(unittest.TestCase):
    def test_flag_off_emits_nothing_loudly(self):
        producer = SimulatedBleBandProducer(
            SimulatedBleBandProducer.demo_morning(BASE))  # enabled=False
        with self.assertRaises(ValueError):
            producer.produce()

    def test_empty_script_is_loud_not_silence(self):
        with self.assertRaises(ValueError):
            SimulatedBleBandProducer([], enabled=True).produce()

    def test_demo_script_is_labelled_simulated(self):
        records = SimulatedBleBandProducer(
            SimulatedBleBandProducer.demo_morning(BASE), enabled=True).produce()
        self.assertEqual(len(records), 5)
        for topic, obs in records:
            self.assertEqual(topic, "lazarillo/band/7/event")
            self.assertEqual(obs["source"], "bridge-sim")
            self.assertEqual(obs["evidence"], "SIMULATED")
            self.assertTrue(obs["simulated"])
            self.assertEqual(obs["alarm_control"], "NONE")
            self.assertEqual(obs["person_association"], "UNKNOWN")
        self.assertIsNone(records[-1][1]["band_battery"])


class TestConsumerGate(unittest.TestCase):
    def _consumer(self, **kw):
        return Consumer({"0": [0, 0, 0]}, "unused-solver", {"n1": "room"}, **kw)

    def _uwb(self, seq=1):
        return dict(tag_id=7, boot_id=3, seq=seq, units="m", fix_valid=True,
                    fix_age_ms=20, z_clamped=False,
                    position=dict(x=2, y=2, z=1))

    def test_flag_off_by_default_rejects_band_topic(self):
        c = self._consumer()
        self.assertFalse(c.ble_band_enabled)
        with self.assertRaises(ValueError):
            c.ingest("lazarillo/band/7/event", sim_obs(), 100)
        r = c.ingest("uwb/tag/7/status", self._uwb(), 100)
        self.assertEqual(r["ble_band"], {})
        self.assertFalse(r["ble_band_enabled"])

    def test_flag_on_advisory_only_never_touches_fix_or_alarms(self):
        c = self._consumer(ble_band_enabled=True, ble_max_age_ms=1000)
        records = SimulatedBleBandProducer(
            SimulatedBleBandProducer.demo_morning(BASE), enabled=True).produce()
        topic, obs = records[0]
        self.assertIsNone(c.ingest(topic, obs, 100))
        r = c.ingest("uwb/tag/7/status", self._uwb(), 200)
        self.assertEqual(r["position_m"], [2, 2, 1])
        self.assertEqual(r["mode"], "UWB_ONLY_CSI_ADVISORY")
        self.assertEqual(r["alarm_control"], "NONE")
        self.assertEqual(r["ble_person_association"], "UNKNOWN")
        adv = r["ble_band"]["7"]
        self.assertTrue(adv["simulated"])
        self.assertEqual(adv["evidence"], "SIMULATED")
        self.assertEqual(adv["freshness"], "RECEIVE_AGE_ONLY")
        # Frescura por recepcion: pasado ble_max_age_ms desaparece.
        r = c.ingest("uwb/tag/7/status", self._uwb(seq=2), 1101)
        self.assertEqual(r["ble_band"], {})

    def test_identity_reorder_and_disguise_rejected(self):
        c = self._consumer(ble_band_enabled=True)
        with self.assertRaises(ValueError):  # tag topico != tag_id
            c.ingest("lazarillo/band/8/event", sim_obs(), 100)
        c.ingest("lazarillo/band/7/event", sim_obs(), 100)
        with self.assertRaises(ValueError):  # seq repetida/reordenada
            c.ingest("lazarillo/band/7/event", sim_obs(), 101)
        with self.assertRaises(ValueError):  # simulado disfrazado de real
            c.ingest("lazarillo/band/7/event",
                     sim_obs(seq=42, source="bridge"), 102)


if __name__ == "__main__":
    unittest.main()
