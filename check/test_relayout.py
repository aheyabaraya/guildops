import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parent / "relayout.py"
ROOT = CHECK.parents[1]


def load():
    spec = importlib.util.spec_from_file_location("guildops_relayout", CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RelayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()

    def test_map_uses_longest_prefix(self):
        m = self.mod.map_path
        self.assertEqual(m("ax-agent/fixtures/good.json"), "examples/ax-agent/fixtures/good.json")
        self.assertEqual(m("ax-agent/graph.yaml"), "ax-agent/graph.yaml")
        self.assertEqual(m("schema/v07/023_content_kind.sql"), "product/db/v07/023_content_kind.sql")
        self.assertEqual(m("schema/draft/schema.sql"), "examples/db/draft/schema.sql")
        self.assertEqual(m("model-context/features/x.md"), "ax-agent/feature-context/features/x.md")
        self.assertEqual(m("sources/docs/ARCHITECTURE.md"), "wiki/sources/docs/ARCHITECTURE.md")
        self.assertEqual(m("facebook/x"), "facebook/x")
        for old, new in self.mod.MOVES:
            self.assertEqual(self.mod.unmap_path(new), old)

    def test_text_rewrite_paths_and_modules(self):
        text = (
            "`face/lib/http.js`, `schema/v07/`, ./bin/guildops, ../bin/x, $ROOT/face/x, "
            "python3 -m service.cli, from service.web import x, import adapters.zeus, "
            "ax-agent/model-context/nodes, https://example.test/face/x, surface/x, wiki/sources/a"
        )
        out = self.mod.rewrite_text(text, "NOTES.md", exists=lambda rel: False)
        self.assertIn("`product/face/lib/http.js`", out)
        self.assertIn("`product/db/v07/`", out)
        self.assertIn("./product/bin/guildops", out)
        self.assertIn("../bin/x", out)
        self.assertIn("$ROOT/product/face/x", out)
        self.assertIn("-m product.service.cli", out)
        self.assertIn("from product.service.web import", out)
        self.assertIn("import examples.adapters.zeus", out)
        self.assertIn("ax-agent/model-context/nodes", out)
        self.assertIn("https://example.test/face/x", out)
        self.assertIn("surface/x", out)
        self.assertNotIn("wiki/wiki", out)
        self.assertEqual(self.mod.rewrite_text(out, "NOTES.md", exists=lambda rel: False), out)

    def test_markdown_links_follow_both_ends(self):
        text = "[목적](../sources/vision/PURPOSE.md) [면](../face/app/page.js#top) [위](INDEX.md)"
        files = {"wiki/INDEX.md"}
        out = self.mod.rewrite_text(text, "wiki/INDEX.md", exists=lambda rel: rel in files)
        self.assertIn("](sources/vision/PURPOSE.md)", out)
        self.assertIn("](../product/face/app/page.js#top)", out)
        self.assertIn("](INDEX.md)", out)
        moved = "[계약](../model-context/MODEL_CONTEXT.md)"
        out = self.mod.rewrite_text(moved, "wiki/sources/README.md", exists=lambda rel: False)
        self.assertIn("](../../ax-agent/feature-context/MODEL_CONTEXT.md)", out)

    def test_python_root_depth_and_chains(self):
        src = (
            "ROOT = Path(__file__).resolve().parents[1]\n"
            'SQL = ROOT / "schema" / "v07" / "001_tenancy.sql"\n'
            'HERE = ROOT / "service" / "web.py"\n'
            'KEEP = ROOT / "ax-agent" / "model-context"\n'
        )
        out = self.mod.fix_parents(src, "product/service/x.py")
        out = self.mod.rewrite_chains(out, "product/service/x.py")
        self.assertIn("parents[2]", out)
        self.assertIn('ROOT / "product" / "db" / "v07" / "001_tenancy.sql"', out)
        self.assertIn('ROOT / "product" / "service" / "web.py"', out)
        self.assertIn('ROOT / "ax-agent" / "model-context"', out)
        again = self.mod.rewrite_chains(self.mod.fix_parents(out, "product/service/x.py"), "product/service/x.py")
        self.assertEqual(again, out)

    def test_imported_root_counts_as_repo_root(self):
        src = 'from product.service.test_next_face import ROOT, NextFaceTest\nCSS = ROOT / "face" / "components" / "x.css"\n'
        self.assertTrue(self.mod.stale_references(src, "product/service/test_x.py"))
        out = self.mod.rewrite_chains(src, "product/service/test_x.py")
        self.assertIn('ROOT / "product" / "face" / "components" / "x.css"', out)
        multi = 'from product.service.store import (\n    ALLOWED,\n    ROOT,\n)\nV07 = ROOT / "schema" / "v07"\n'
        self.assertTrue(self.mod.stale_references(multi, "product/service/v07_apply.py"))

    def test_chain_on_a_folder_root_is_left_alone(self):
        src = 'ROOT = Path(__file__).resolve().parent\nPACKS = ROOT / "model-context" / "nodes"\n'
        self.assertEqual(self.mod.rewrite_chains(src, "ax-agent/check_node_output.py"), src)

    def test_stale_reference_is_reported(self):
        hits = self.mod.stale_references("run `python3 face/x.js` and see sources/docs/A.md", "NEXT.md")
        self.assertEqual(hits, ["face", "sources"])
        py = 'ROOT = Path(__file__).resolve().parents[1]\nX = ROOT / "schema" / "v07"\n'
        self.assertTrue(self.mod.stale_references(py, "check/x.py"))
        self.assertEqual(self.mod.stale_references("`product/face/lib`", "NEXT.md"), [])

    def test_historic_files_are_skipped(self):
        self.assertTrue(self.mod.is_historic("CHANGELOG.md"))
        self.assertTrue(self.mod.is_historic("goals/archive/x.md"))
        self.assertTrue(self.mod.is_historic("wiki/sources/implementation/v0.4.md"))
        self.assertFalse(self.mod.is_historic("NEXT.md"))
        self.assertFalse(self.mod.is_historic("wiki/sources/docs/ARCHITECTURE.md"))

    def test_shipped_repo_has_no_old_paths(self):
        result = subprocess.run([sys.executable, str(CHECK), "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == "__main__":
    unittest.main()
