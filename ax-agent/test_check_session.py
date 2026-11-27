"""The shipped session checker accepts the service-face bundle and rejects amount locks."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = Path(__file__).resolve().parent / "check_session.py"
SESSION = ROOT / "examples" / "ax-agent" / "sessions" / "service-face-v0.5"
NODE_CHECKER = Path(__file__).resolve().parent / "check_node_output.py"


def load_session_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_session", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SessionBundleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_session_checker()

    def test_cli_accepts_service_face_bundle(self):
        result = subprocess.run(
            [sys.executable, str(CHECKER), "examples/ax-agent/sessions/service-face-v0.5"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision: ACCEPT", result.stdout)
        self.assertIn("serve_calls_graph: no", result.stdout)

    def test_nine_nodes_pass_the_output_checker(self):
        for node_id in self.mod.ORDER:
            path = SESSION / f"{node_id}.json"
            result = subprocess.run(
                [sys.executable, str(NODE_CHECKER), str(path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, f"{node_id}: {result.stdout}{result.stderr}")
            self.assertIn("ACCEPT", result.stdout)

    def test_posted_status_in_the_bundle_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            for path in SESSION.glob("*.json"):
                shutil.copy(path, dest / path.name)
            frame = json.loads((dest / "frame.json").read_text(encoding="utf-8"))
            frame["status"] = "posted"
            (dest / "frame.json").write_text(json.dumps(frame), encoding="utf-8")
            reasons = self.mod.evaluate_session(dest, ROOT)
            self.assertTrue(any("approved_amount" in reason for reason in reasons), reasons)

    def test_serve_does_not_call_the_graph(self):
        self.assertFalse(self.mod.serve_calls_graph(ROOT))
        web = (ROOT / "product" / "service" / "web.py").read_text(encoding="utf-8")
        self.assertNotIn("ax-agent", web)
        self.assertNotIn("graph.yaml", web)

    def test_mapping_and_dashboard_are_linked(self):
        sources = " ".join(self.mod.session_sources(SESSION))
        self.assertIn("check/check_mapping_proposal.py", sources)
        self.assertIn("product/service/web.py", sources)
        self.assertIn("examples/adapters/", sources)

    def test_work_units_are_not_extra_nodes(self):
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_graph", NODE_CHECKER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        graph = module.load_graph()
        self.assertEqual(len(graph["order"]), 9)
        self.assertIn("graph_handoff", graph["work_units"])
        self.assertIn("sheet_merge", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))

    def test_graph_has_sheet_inventory_work_unit(self):
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_sheet_inventory", NODE_CHECKER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        graph = module.load_graph()
        self.assertEqual(len(graph["order"]), 9)
        self.assertIn("sheet_inventory", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))

    def test_graph_has_sheet_fidelity_work_unit(self):
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_sheet_fidelity", NODE_CHECKER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        graph = module.load_graph()
        self.assertEqual(len(graph["order"]), 9)
        self.assertIn("sheet_fidelity_check", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))

    def test_graph_has_calc_definition_work_unit(self):
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_calc_definition", NODE_CHECKER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        graph = module.load_graph()
        self.assertEqual(len(graph["order"]), 9)
        self.assertIn("calc_definition", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))

    def test_graph_has_feature_split_work_unit(self):
        spec = importlib.util.spec_from_file_location(
            "guildops_check_node_output_feature_split", NODE_CHECKER
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        graph = module.load_graph()
        self.assertEqual(len(graph["order"]), 9)
        self.assertIn("feature_split", graph["work_units"])
        self.assertTrue(set(graph["work_units"]).isdisjoint(graph["order"]))


if __name__ == "__main__":
    unittest.main()
