"""Exercise the upload ZIP offline. Run with py -3.11 -I -S agensi/test_package.py."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "dist/v1.1.0/flowgap-review-agensi.zip"


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="FlowGap test ")
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.flow = {"nodes": [{"id": "book_appointment"}, {"id": "change_address"}]}
        self.write("flow.json", self.flow)
        self.rows = [{"transcript": "CALLER: " + goal + "\nAGENT: I will transfer you",
                      "ended_in_transfer": goal.startswith("locate")}
                     for goal in ("book appointment", "change address", "locate missing umbrella")
                     for _ in range(4)]

    def write(self, name, obj):
        (self.work / name).write_text(json.dumps(obj), encoding="utf-8")

    def load(self, name):
        return json.loads((self.work / name).read_text(encoding="utf-8"))

    def invoke(self, name, *args, valid=True):
        # The marketplace only makes the current script available on disk.
        with tempfile.TemporaryDirectory() as folder, ZipFile(ZIP) as archive:
            path = Path(folder) / "temporary.py"
            path.write_bytes(archive.read("scripts/" + name + ".py"))
            proc = subprocess.run([sys.executable, "-I", "-S", path, *args],
                                  cwd=self.work, capture_output=True, text=True, timeout=40)
        self.assertEqual(proc.returncode, 0 if valid else 2, proc.stderr)
        return proc.stdout

    def test_archive_and_snapshot(self):
        with ZipFile(ZIP) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {"SKILL.md", "scripts/analyze.py",
                                                 "scripts/review.py", "scripts/compare.py", "LICENSE"})
            for name in z.namelist():
                self.assertNotIn("https://", z.read(name).decode())
        self.invoke("review", "--demo", "--out", "clinic")
        self.assertIn("Sunrise Clinic", (self.work / "clinic/report.html").read_text(encoding="utf-8"))
        with (self.work / "clinic/actions.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["calls"]) for r in rows), 96)
        self.assertEqual(sum(int(r["transfers"]) for r in rows), 24)

    def test_live_example_review(self):
        self.invoke("analyze", "--example", "--out", "analysis.json")
        result = self.load("analysis.json")
        self.assertTrue(result["synthetic"])
        self.assertEqual(len(result["gaps"]), 1)
        gap = result["gaps"][0]
        self.assertEqual(gap["call_count"], 4)
        self.assertIn("headphone", gap["keywords"])
        self.invoke("review", "--analysis", "analysis.json", "--out", "draft")
        worksheet = self.load("draft/review.json")
        worksheet["groups"][str(gap["cluster_id"])].update(
            state="test", title="Damaged headphones", evidence="Four requests to replace broken headphones.",
            change="Route damaged products to support.", owner="Returns team",
            check="Damage goes to support. A tracking request stays on tracking.")
        self.write("notes.json", worksheet)
        args = ["--analysis", "analysis.json", "--review", "notes.json", "--out", "final"]
        self.invoke("review", *args)
        html = (self.work / "final/report.html").read_text(encoding="utf-8")
        self.assertIn("Synthetic demo", html)
        self.assertIn("Damaged headphones", html)
        self.invoke("review", *args, valid=False)
        result["threshold"] = 0.22
        self.write("analysis.json", result)
        self.invoke("review", *args[:-1], "stale", valid=False)

    def test_formats_exclude_agent_and_respect_transfer_flags(self):
        self.write("calls.json", self.rows)
        text = [r["transcript"] for r in self.rows]
        (self.work / "calls.jsonl").write_text("\n".join(map(json.dumps, self.rows)), encoding="utf-8")
        (self.work / "calls.txt").write_text("\n---\n".join(text), encoding="utf-8-sig")
        with (self.work / "calls.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=self.rows[0])
            writer.writeheader()
            writer.writerows(self.rows)
        with ZipFile(self.work / "calls.zip", "w") as z:
            for i, row in enumerate(self.rows):
                z.writestr(f"raw/{i:03}.json", json.dumps(row))
        for ext in ("zip", "csv", "jsonl", "json", "txt"):
            out = f"analysis-{ext}.json"
            self.invoke("analyze", "--calls", "calls."+ext, "--flow", "flow.json", "--out", out)
            report = self.load(out)
            self.assertEqual(report["metric"]["gap_calls"], 4)
            self.assertEqual(report["metric"]["total_transfers"], 12 if ext == "txt" else 4)
            self.assertNotIn("transfer", report["gaps"][0]["keywords"])
            self.assertIn("umbrella", report["gaps"][0]["keywords"])
        self.invoke("review", "--analysis", "analysis-zip.json", "--out", "draft")
        for file in (self.work / "draft").iterdir():
            self.assertNotIn("umbrella", file.read_text(encoding="utf-8"))
        self.flow["nodes"].append({"id":"lost_item", "description":"locate missing umbrella"})
        self.write("flow.json", self.flow)
        self.invoke("analyze", "--calls", "calls.csv", "--flow", "flow.json", "--out", "fixed.json")
        self.assertEqual(self.load("fixed.json")["gaps"], [])

    def test_input_errors(self):
        for rows in [self.rows[:9], self.rows + [{}], [{"transcript":"AGENT: hi"}]*10,
                     self.rows + [{"transcript":"CALLER: Hello", "ended_in_transfer":"maybe"}]]:
            self.write("calls.json", rows)
            self.invoke("analyze", "--calls", "calls.json", "--flow", "flow.json",
                        "--out", "analysis.json", valid=False)
            self.assertFalse((self.work / "analysis.json").exists())

    def test_clinic_from_raw(self):
        folder = ROOT / "data/transcripts"
        self.invoke("analyze", "--calls", folder, "--flow", ROOT / "gen/intended_flow.yaml",
                    "--out", "analysis.json")
        data = self.load("analysis.json")
        self.invoke("review", "--analysis", "analysis.json", "--out", "results")
        self.assertEqual(data["metric"]["total_calls"], 298)
        self.assertEqual(data["metric"]["total_transfers"], 38)
        self.assertEqual(sum(g["call_count"] for g in data["groups"]) +
                         data["metric"]["ungrouped_calls"], 298)
        self.assertNotIn("CALLER:", json.dumps(data))
        self.assertNotIn("batch_001", json.dumps(data))
        # Load the evaluator only in this test, after both isolated scripts finished.
        sys.path.insert(0, str(ROOT))
        from eval.evaluate import evaluate
        score = evaluate(data)
        print("Synthetic audit:", data["metric"], "precision", score["precision"],
              "recall", score["recall"], "false positives", score["false_positives"])
        self.assertEqual(score["true_positives"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
