#!/usr/bin/env python3
"""Tests del arnes HIL con datos sinteticos. No requieren hardware."""
import contextlib
import csv
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hil_validate as H


def write_text(path, text):
    Path(path).write_text(text, encoding="utf-8")
    return str(path)


def write_jsonl(path, rows):
    return write_text(path, "\n".join(json.dumps(r) for r in rows) + "\n")


RANGES_HEADER = (
    "Tag_ID,Timestamp_ms,Anchor_ID,Raw_Distance_m,Filtered_Distance_m,"
    "Signal_Power_dBm,Anchor_Status\n"
)


def ranges_rows(anchors=(1, 2, 3), cycles=10, start=1000, step=100):
    out = []
    for cycle in range(cycles):
        for index, anchor in enumerate(anchors):
            stamp = start + cycle * step + index * 5
            out.append(
                "%d,%d,%d,%.3f,%.3f,-80.0,1"
                % (1, stamp, anchor, 1.0 + anchor, 1.0 + anchor)
            )
    return RANGES_HEADER + "\n".join(out) + "\n"


def declarations(anchors=None, tags=(1,)):
    anchors = anchors or {
        "1": (0.0, 0.0, 0.0),
        "2": (4.0, 0.0, 0.0),
        "3": (0.0, 4.0, 0.0),
    }
    return H.Declarations(anchors=dict(anchors), tags=set(tags), frame="test")


TRUTH_EPOCH = H.parse_time("2026-12-09T12:00:00+00:00")


def truth_rows(points, start=0.0, source="tape", tolerance=0.02):
    rows = []
    for index, (x, y, z) in enumerate(points):
        stamp = "2026-12-09T12:00:%06.3f+00:00" % (start + index)
        rows.append(
            {
                "t": stamp,
                "xyz_m": [x, y, z],
                "source": source,
                "tolerance_m": tolerance,
            }
        )
    return rows


def load_truth_for(path, options):
    report = H.Report(name="truth")
    samples = H.load_truth(str(path), options, report)
    return samples, report


def dist(anchor, point):
    return math.sqrt(
        sum((anchor[i] - point[i]) ** 2 for i in range(3))
    )


class RangesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.options = H.Options()

    def tearDown(self):
        self.tmp.cleanup()

    def test_pass(self):
        path = write_text(self.dir / "ranges.csv", ranges_rows())
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.stats["rows"], 30)

    def test_unknown_anchor(self):
        path = write_text(self.dir / "ranges.csv", ranges_rows(anchors=(1, 2, 9)))
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("no declaradas" in e for e in report.errors))

    def test_missing_declared_anchor(self):
        anchors = {"1": (0, 0, 0), "2": (4, 0, 0), "3": (0, 4, 0), "4": (0, 0, 3)}
        path = write_text(self.dir / "ranges.csv", ranges_rows(anchors=(1, 2, 3)))
        report = H.validate_ranges_csv(path, declarations(anchors), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("sin respuestas" in e for e in report.errors))

    def test_units_in_header(self):
        text = ranges_rows().replace("Raw_Distance_m", "Raw_Distance_cm")
        path = write_text(self.dir / "ranges.csv", text)
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("requeridas" in e or "SI" in e for e in report.errors))

    def test_negative_and_nan_distance(self):
        text = ranges_rows().replace("2.000,2.000", "-2.000,2.000", 1)
        text = text.replace("3.000,3.000", "nan,3.000", 1)
        path = write_text(self.dir / "ranges.csv", text)
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("distancia" in e for e in report.errors))

    def test_timestamp_backwards(self):
        text = ranges_rows().replace("1100,1,", "900,1,", 1)
        path = write_text(self.dir / "ranges.csv", text)
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("retrocede" in e for e in report.errors))

    def test_gap(self):
        rows = ranges_rows(cycles=40).splitlines()
        text = "\n".join(rows[:12] + rows[-9:]) + "\n"
        path = write_text(self.dir / "ranges.csv", text)
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("hueco" in e for e in report.errors))

    def test_bad_status_is_warning_not_error(self):
        text = ranges_rows().replace(",-80.0,1", ",-80.0,0", 1)
        path = write_text(self.dir / "ranges.csv", text)
        report = H.validate_ranges_csv(path, declarations(), self.options)
        self.assertTrue(report.ok, report.errors)
        self.assertTrue(any("Anchor_Status" in w for w in report.warnings))


class DeclarationTests(unittest.TestCase):
    def test_product_config_anchors_m(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                json.dumps(
                    {
                        "units": "m",
                        "anchors_m": {"0": [0, 0, 0], "1": [4, 0, 0]},
                        "tags": [7],
                    }
                ),
                encoding="utf-8",
            )
            decl = H.load_declarations(str(path))
            self.assertEqual(decl.anchors["0"], (0.0, 0.0, 0.0))
            self.assertEqual(decl.tags, {7})

    def test_list_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anchors.json"
            path.write_text(
                json.dumps(
                    {
                        "anchors": [
                            {"id": 1, "xyz_m": [0, 0, 0]},
                            {"id": "2", "x": 4, "y": 0, "z": 0},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            decl = H.load_declarations(str(path))
            self.assertEqual(len(decl.anchors), 2)

    def test_bad_units_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anchors.json"
            path.write_text(
                json.dumps({"units": "cm", "anchors_m": {"1": [0, 0, 0]}}),
                encoding="utf-8",
            )
            with self.assertRaises(H.HarnessError):
                H.load_declarations(str(path))


class PositionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.options = H.Options(
            assume_units="m", truth_tolerance_m=0.30, range_tolerance_m=0.50
        )
        self.decl = declarations()

    def tearDown(self):
        self.tmp.cleanup()

    def positions_csv(self, x, y):
        rows = [
            "timestamp,tag_id,x,y,anchor_1_dist,anchor_2_dist,anchor_3_dist",
            "2026-12-09T12:00:00+00:00,1,%.3f,%.3f,%.3f,%.3f,%.3f"
            % (
                x,
                y,
                dist(self.decl.anchors["1"], (x, y, 0.0)) + 0.01,
                dist(self.decl.anchors["2"], (x, y, 0.0)) + 0.01,
                dist(self.decl.anchors["3"], (x, y, 0.0)) + 0.01,
            ),
        ]
        return write_text(self.dir / "positions.csv", "\n".join(rows) + "\n")

    def test_pass_with_truth(self):
        truth_path = write_jsonl(self.dir / "truth.jsonl", truth_rows([(1, 2, 0)]))
        truth, truth_report = load_truth_for(truth_path, self.options)
        self.assertTrue(truth_report.ok, truth_report.errors)
        report = H.validate_positions_csv(
            self.positions_csv(1.05, 2.02), self.decl, truth, self.options
        )
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.stats["truth_aligned"], 1)

    def test_truth_mismatch(self):
        truth_path = write_jsonl(self.dir / "truth.jsonl", truth_rows([(4, 4, 0)]))
        truth, _ = load_truth_for(truth_path, self.options)
        report = H.validate_positions_csv(
            self.positions_csv(1.0, 2.0), self.decl, truth, self.options
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("posicion vs verdad" in e for e in report.errors))

    def test_forbidden_truth_source(self):
        truth_path = write_jsonl(
            self.dir / "truth.jsonl",
            truth_rows([(1, 2, 0)], source="solver"),
        )
        truth, truth_report = load_truth_for(truth_path, self.options)
        self.assertFalse(truth_report.ok)
        self.assertEqual(truth, [])
        report = H.validate_positions_csv(
            self.positions_csv(1.0, 2.0), self.decl, truth, self.options
        )
        self.assertFalse(report.ok)

    def test_truth_tolerance_worse_than_threshold(self):
        truth_path = write_jsonl(
            self.dir / "truth.jsonl",
            truth_rows([(1, 2, 0)], tolerance=0.5),
        )
        _, truth_report = load_truth_for(truth_path, self.options)
        self.assertFalse(truth_report.ok)
        self.assertTrue(any("tolerancia" in e for e in truth_report.errors))

    def test_units_not_declared(self):
        self.options.assume_units = None
        truth_path = write_jsonl(self.dir / "truth.jsonl", truth_rows([(1, 2, 0)]))
        truth, _ = load_truth_for(truth_path, self.options)
        report = H.validate_positions_csv(
            self.positions_csv(1.0, 2.0), self.decl, truth, self.options
        )
        self.assertFalse(report.ok)
        self.assertTrue(any("unidades" in e.lower() for e in report.errors))

    def test_units_suffix_m_allows_without_flag(self):
        self.options.assume_units = None
        rows = [
            "timestamp,tag_id,x,y,anchor_1_dist_m,anchor_2_dist_m,anchor_3_dist_m",
            "2026-12-09T12:00:00+00:00,1,1.0,2.0,2.25,4.47,2.24",
        ]
        path = write_text(self.dir / "positions.csv", "\n".join(rows) + "\n")
        report = H.validate_positions_csv(path, self.decl, None, self.options)
        self.assertTrue(report.ok, report.errors)

    def test_gap(self):
        rows = [
            "timestamp,tag_id,x,y,anchor_1_dist,anchor_2_dist,anchor_3_dist",
            "2026-12-09T12:00:00+00:00,1,1,2,2.2,4.4,2.2",
            "2026-12-09T12:00:01+00:00,1,1,2,2.2,4.4,2.2",
            "2026-12-09T12:00:09+00:00,1,1,2,2.2,4.4,2.2",
        ]
        path = write_text(self.dir / "positions.csv", "\n".join(rows) + "\n")
        report = H.validate_positions_csv(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("hueco" in e for e in report.errors))


class MqttTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.options = H.Options()
        self.decl = declarations()

    def tearDown(self):
        self.tmp.cleanup()

    def mqtt_rows(self, positions=None, seqs=(1, 2, 3), units="m", ages=(50, 50, 50)):
        rows = []
        base_positions = positions or [(1, 2, 0), (1.1, 2.1, 0), (1.2, 2.2, 0)]
        for index, xyz in enumerate(base_positions):
            seconds = TRUTH_EPOCH + index
            rows.append(
                {
                    "received_s": 100 + index,
                    "topic": "uwb/tag/1/status",
                    "payload": {
                        "tag_id": 1,
                        "timestamp_ms": 1000 + index * 100,
                        "seq": seqs[index],
                        "boot_id": 1,
                        "utc_s": seconds,
                        "utc_ms": 0,
                        "units": units,
                        "fix_valid": True,
                        "fix_age_ms": ages[index],
                        "z_clamped": False,
                        "position": {"x": xyz[0], "y": xyz[1], "z": xyz[2]},
                        "anchor_distances": {
                            str(a): dist(self.decl.anchors[str(a)], xyz)
                            for a in (1, 2, 3)
                        },
                    },
                }
            )
        return rows

    def test_pass(self):
        path = write_jsonl(self.dir / "mqtt.jsonl", self.mqtt_rows())
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.stats["messages"], 3)

    def test_stale_fix(self):
        path = write_jsonl(
            self.dir / "mqtt.jsonl", self.mqtt_rows(ages=(50, 900, 50))
        )
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("fix_age" in e for e in report.errors))

    def test_units_cm_rejected(self):
        path = write_jsonl(self.dir / "mqtt.jsonl", self.mqtt_rows(units="cm"))
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("units" in e for e in report.errors))

    def test_unknown_anchor(self):
        rows = self.mqtt_rows()
        rows[0]["payload"]["anchor_distances"]["9"] = 1.0
        path = write_jsonl(self.dir / "mqtt.jsonl", rows)
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("no declaradas" in e for e in report.errors))

    def test_missing_declared_anchor(self):
        rows = self.mqtt_rows()
        for row in rows:
            row["payload"]["anchor_distances"].pop("3")
        path = write_jsonl(self.dir / "mqtt.jsonl", rows)
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("sin ninguna distancia" in e for e in report.errors))

    def test_unknown_tag(self):
        rows = self.mqtt_rows()
        for row in rows:
            row["payload"]["tag_id"] = 7
            row["topic"] = "uwb/tag/7/status"
        path = write_jsonl(self.dir / "mqtt.jsonl", rows)
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("tags no declarados" in e for e in report.errors))

    def test_seq_gap(self):
        path = write_jsonl(
            self.dir / "mqtt.jsonl", self.mqtt_rows(seqs=(1, 2, 4))
        )
        report = H.validate_mqtt_jsonl(path, self.decl, None, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("hueco" in e and "seq" in e for e in report.errors))

    def test_truth_mismatch(self):
        truth_path = write_jsonl(
            self.dir / "truth.jsonl", truth_rows([(8, 8, 0), (9, 8, 0), (8, 9, 0)])
        )
        truth, _ = load_truth_for(truth_path, self.options)
        path = write_jsonl(self.dir / "mqtt.jsonl", self.mqtt_rows())
        report = H.validate_mqtt_jsonl(path, self.decl, truth, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("posicion vs verdad" in e for e in report.errors))


class CsiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.options = H.Options()

    def tearDown(self):
        self.tmp.cleanup()

    def csi_csv(self, frames=20, subcarriers=64, gap_at=None, node="n1", seq=True):
        header = ["type", "local_timestamp", "data", "node_id"]
        if seq:
            header.append("seq")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header)
        base = 1765000000000000
        for index in range(frames):
            stamp = base + index * 33333
            if gap_at is not None and index >= gap_at:
                stamp += 5000000
            data = [((i % 7) - 3) for i in range(subcarriers * 2)]
            row = ["CSI_DATA", stamp, json.dumps(data), node]
            if seq:
                row.append(index + 1)
            writer.writerow(row)
        return write_text(self.dir / "csi.csv", buffer.getvalue())

    def test_pass(self):
        report = H.validate_csi_csv(self.csi_csv(), self.options)
        self.assertTrue(report.ok, report.errors)
        self.assertEqual(report.stats["frames"], 20)

    def test_inconsistent_subcarriers(self):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["type", "local_timestamp", "data", "node_id"])
        base = 1765000000000000
        for index in range(2):
            count = 128 if index == 0 else 64
            writer.writerow(
                ["CSI_DATA", base + index * 33333, json.dumps([1] * count), "n1"]
            )
        path = write_text(self.dir / "csi.csv", buffer.getvalue())
        report = H.validate_csi_csv(path, self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("subportadoras" in e for e in report.errors))

    def test_gap(self):
        report = H.validate_csi_csv(self.csi_csv(gap_at=10), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("hueco" in e for e in report.errors))

    def test_declared_node(self):
        self.options.csi_nodes = {"other"}
        report = H.validate_csi_csv(self.csi_csv(), self.options)
        self.assertFalse(report.ok)
        self.assertTrue(any("no declarado" in e for e in report.errors))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = H.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes_and_json(self):
        ranges = write_text(self.dir / "ranges.csv", ranges_rows())
        anchors = self.dir / "anchors.json"
        anchors.write_text(
            json.dumps({"anchors_m": dict(declarations().anchors)}),
            encoding="utf-8",
        )
        out_json = self.dir / "report.json"
        code, out, _ = self.call(
            [
                "--ranges",
                ranges,
                "--anchors",
                str(anchors),
                "--json-out",
                str(out_json),
            ]
        )
        self.assertEqual(code, 0, out)
        payload = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertTrue(payload["ok"])

        text = ranges_rows(anchors=(1, 2, 9))
        bad = write_text(self.dir / "bad.csv", text)
        code, _, _ = self.call(["--ranges", bad, "--anchors", str(anchors)])
        self.assertEqual(code, 1)

    def test_usage_errors(self):
        code, _, err = self.call([])
        self.assertEqual(code, 2)
        self.assertIn("al menos uno", err)

        ranges = write_text(self.dir / "ranges.csv", ranges_rows())
        code, _, err = self.call(["--ranges", ranges])
        self.assertEqual(code, 2)
        self.assertIn("--anchors", err)

    def test_require_truth_without_truth(self):
        ranges = write_text(self.dir / "ranges.csv", ranges_rows())
        anchors = self.dir / "anchors.json"
        anchors.write_text(
            json.dumps({"anchors_m": dict(declarations().anchors)}),
            encoding="utf-8",
        )
        code, _, err = self.call(
            ["--positions", ranges, "--anchors", str(anchors), "--require-truth"]
        )
        self.assertEqual(code, 2)
        self.assertIn("--truth", err)


if __name__ == "__main__":
    unittest.main(verbosity=2)
