import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from typer.testing import CliRunner
from flowgap.cli import app


class OfflineTests(unittest.TestCase):
    def test_local_workflow_never_calls_providers(self):
        runner = CliRunner()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(runner.invoke(app, ["init", tmp]).exit_code, 0)
            for i in range(12):
                request = "book appointment" if i < 6 else "lost umbrella"
                agent = "Booked" if i < 6 else "I will transfer you"
                (root / "transcripts" / f"{i}.txt").write_text(
                    f"CALLER: {request}\nAGENT: {agent}", encoding="utf-8")
            out = root / "analysis.json"
            with patch("analyzer.embed.embed_texts", side_effect=AssertionError), \
                    patch("analyzer.llm.generate", side_effect=AssertionError):
                result = runner.invoke(app, ["analyze", str(root / "transcripts"), "-f",
                    str(root / "flow.yaml"), "--offline", "-o", str(out)])
            self.assertEqual(result.exit_code, 0, (result.output, result.exception))
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["metric"]["gap_calls"], 6)
            self.assertEqual(data["gaps"][0]["transfer_count"], 6)
            self.assertEqual(len(data["call_cluster_map"]), 12)
            self.assertEqual(runner.invoke(app, ["specs", str(out), "-o", str(root / "specs")]).exit_code, 0)
            self.assertEqual(len(list((root / "specs").glob("*.yaml"))), 1)
