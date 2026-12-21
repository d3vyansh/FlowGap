import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/flowgap-review/scripts/review.py"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="FlowGap review ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.analysis = self.work / "analysis.json"
        self.data = dict(metric=dict(total_calls=35, gap_calls=15, n_gaps=2), gaps=[
            dict(cluster_id=4, call_count=10, transfer_count=1, sample_turns=["SENSITIVE"],
                 intent_name="SENSITIVE", node_spec="SENSITIVE"),
            dict(cluster_id=2, call_count=5, transfer_count=3)])
        self.analysis.write_text(json.dumps(self.data), encoding="utf-8")

    def run_tool(self, *args, script=SCRIPT, ok=True):
        run = subprocess.run([sys.executable, "-I", "-S", script, *args], cwd=self.work,
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0 if ok else 2, run.stderr)
        return run

    def test_isolated_demo(self):
        self.run_tool("--demo", "--out", "demo")
        with (self.work / "demo/actions.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["calls"]) for r in rows), 96)
        self.assertEqual(sum(int(r["transfers"]) for r in rows), 24)
        self.assertEqual(sum(r["state"] == "test" for r in rows), 3)

    def test_draft_privacy_rank_review_and_no_overwrite(self):
        self.run_tool("--analysis", self.analysis, "--out", "draft")
        for output in (self.work / "draft").iterdir():
            self.assertNotIn("SENSITIVE", output.read_text(encoding="utf-8"))
        path = self.work / "draft/review.json"
        notes = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(list(notes["groups"]), ["2", "4"])
        notes["groups"]["2"].update(title="=2+2", state="test", owner="Support",
                                   evidence="<script>alert(1)</script>", change="Test fallback", check="Routed")
        path.write_text(json.dumps(notes), encoding="utf-8")
        args = ["--analysis", self.analysis, "--review", path, "--out", "final"]
        self.run_tool(*args)
        report = (self.work / "final/report.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertIn("'=2+2", (self.work / "final/actions.csv").read_text(encoding="utf-8"))
        self.run_tool(*args, ok=False)
        self.data["gaps"][0]["transfer_count"] = 2
        self.analysis.write_text(json.dumps(self.data), encoding="utf-8")
        self.run_tool(*args[:-1], "other", ok=False)
        self.assertFalse((self.work / "other").exists())

    def test_invalid_counts_then_empty_result(self):
        self.data["gaps"][1]["transfer_count"] = 6
        self.analysis.write_text(json.dumps(self.data), encoding="utf-8")
        self.run_tool("--analysis", self.analysis, "--out", "draft", ok=False)
        self.data.update(gaps=[], metric=dict(total_calls=5, gap_calls=0, n_gaps=0))
        self.analysis.write_text(json.dumps(self.data), encoding="utf-8")
        self.run_tool("--analysis", self.analysis, "--out", "draft")
        self.assertIn("0.0%", (self.work / "draft/report.html").read_text(encoding="utf-8"))

    def test_build_and_extract(self):
        subprocess.run([sys.executable, ROOT / "scripts/build_skill.py"], check=True, cwd=self.work)
        folder = self.work / "extracted skill"
        with ZipFile(ROOT / "dist/v1.1.0/flowgap-review-1.1.0.zip") as archive:
            self.assertTrue(all(p.startswith(("flowgap-review/", "sample/", "offline/")) or p in ("START-HERE.md", "LICENSE")
                                for p in archive.namelist()))
            self.assertEqual(archive.read("LICENSE"), (ROOT / "LICENSE").read_text(encoding="utf-8").encode())
            self.assertEqual(sum(p.startswith("offline/data/transcripts/") for p in archive.namelist()), 298)
            self.assertFalse(any(Path(p).name in (".env", "analysis.json") for p in archive.namelist()))
            self.assertIsNone(archive.testzip())
            archive.extractall(folder)
        self.run_tool("--demo", "--out", "repeat", script=folder / "flowgap-review/scripts/review.py")
        for file in ("report.html", "actions.csv"):
            self.assertEqual((self.work / "repeat" / file).read_text(encoding="utf-8"),
                             (folder / "sample" / file).read_text(encoding="utf-8"))
        skill = self.work / "standalone skill"
        with ZipFile(ROOT / "dist/v1.1.0/flowgap-review-skill.zip") as archive:
            self.assertIn("flowgap-review/SKILL.md", archive.namelist())
            self.assertEqual(archive.read("flowgap-review/LICENSE"), (ROOT / "LICENSE").read_text(encoding="utf-8").encode())
            self.assertTrue(all(n.startswith("flowgap-review/") for n in archive.namelist()))
            self.assertIsNone(archive.testzip())
            archive.extractall(skill)
        self.run_tool("--demo", "--out", "standalone", script=skill / "flowgap-review/scripts/review.py")
        self.assertEqual((self.work / "standalone/report.html").read_text(encoding="utf-8"),
                         (folder / "sample/report.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
