import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from analyzer.compare import compare
from analyzer.graph import build_graph
from analyzer.offline import analyze, example, transfer_status
from analyzer.run import run_pipeline
from eval.evaluate import evaluate
from flowgap.cli import app
from library_batch import make_batch


ROOT = Path(__file__).resolve().parents[1]


class AccuracyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def invoke(self, *args, valid=True):
        result = CliRunner().invoke(app, list(map(str, args)))
        self.assertEqual(result.exit_code, 0 if valid else 1, (result.output, result.exception))

    def test_offline_provider_fallback(self):
        from analyzer.label import label_clusters
        from analyzer.nodegen import generate_node_spec
        with patch("analyzer.llm.available", return_value=True), \
                patch("analyzer.llm.generate", side_effect=RuntimeError("mock offline")):
            label = label_clusters([1, 1], ["broken headphones"] * 2, use_gemini=True)[1]
            self.assertIn("broken", label["intent_name"])
            node = generate_node_spec(dict(label, cluster_id=1), ["broken headphones"])
            self.assertIn("TODO", node)
            self.assertIn("tools: []", node)

    def test_library(self):
        make_batch(self.work)
        data = run_pipeline(self.work / "calls", self.work / "flow.yaml", self.work / "analysis.json")
        c = evaluate(data, self.work / "truth.json")["calls"]
        self.assertEqual((c["tp"], c["fp"], c["fn"], c["tn"]), (4, 0, 8, 18))
        self.assertTrue(any(g["weak_match"] and "card" in g["keywords"] for g in data["groups"]))
        self.assertEqual(sum(g["call_count"] for g in data["groups"]) + data["metric"]["ungrouped_calls"], 30)
        self.assertEqual(data["metric"]["confirmed_transfers"], 10)
        self.assertNotIn("CALLER:", json.dumps(data))
        (self.work / "calls/call_01.json").rename(self.work / "calls/other.json")
        new = run_pipeline(self.work / "calls", self.work / "flow.yaml", self.work / "new.json")
        with self.assertRaisesRegex(ValueError, "filenames"):
            evaluate(new, self.work / "truth.json")

    def test_transfer_evidence(self):
        for flag, line, expected in [
            (False, "I will transfer you", "denied"), ("false", "OK", "denied"),
            (None, "Do you want me to transfer you?", "unknown"),
            (None, "I cannot connect you", "unknown"), (None, "No need to transfer you", "unknown"),
            (None, "Let me put you through.", "hint"), (None, "Booked", "no_hint"),
            (True, "", "confirmed"), (None, "", "unknown"),
        ]:
            self.assertEqual(transfer_status(flag, [line] if line else []), expected)

    def test_labels_and_outcomes_cannot_drive_flags(self):
        rows, routes = example()
        first = analyze(rows, routes, .1)
        second = analyze([dict(row, ended_in_transfer=(i % 3 != 2), is_gap=True, intent="junk")
                          for i, row in enumerate(rows)], routes, .1)
        self.assertEqual(first["call_cluster_map"], second["call_cluster_map"])
        self.assertEqual(first["gaps"][0]["cluster_id"], second["gaps"][0]["cluster_id"])
        self.assertEqual(second["gaps"][0]["transfer_count"], 0)
        self.assertEqual(second["metric"]["total_transfers"], 8)

    def test_compare_and_guardrails(self):
        rows, routes = example()
        first = analyze(rows, routes, .1)
        second = analyze(rows, dict(routes, repair="replace broken headphones"), .1)
        self.assertEqual(first["call_cluster_map"], second["call_cluster_map"])
        self.assertEqual(compare(first, second)["counts"]["newly_matched"], 4)
        self.assertEqual(compare(second, first)["counts"]["newly_flagged"], 4)
        for field in ("threshold", "batch_id", "engine_version", "method"):
            with self.assertRaises(ValueError):
                compare(first, dict(second, **{field: "other"}))
        with self.assertRaises(ValueError):
            compare(first, analyze(rows[::-1], routes, .1))
        for name, data in (("a", first), ("b", second)):
            (self.work / name).write_text(json.dumps(data), encoding="utf-8")
        args = ("compare", self.work / "a", self.work / "b", "-o", self.work / "changes")
        self.invoke(*args)
        self.invoke(*args, valid=False)
        self.assertEqual(json.loads((self.work / "changes").read_bytes())["after_flagged"], 0)

    def test_tie_is_inconclusive(self):
        truth = self.work / "labels"
        labels = {"a": dict(intent="lost", is_gap=True), "b": dict(intent="book", is_gap=False)}
        truth.write_text(json.dumps(labels), encoding="utf-8")
        gap = dict(cluster_id=2, call_count=2, intent_name="group")
        data = dict(call_cluster_map=dict(a=2, b=2), gaps=[gap])
        result = evaluate(data, truth)
        self.assertEqual(result["correct_groups"], 0)
        self.assertEqual(result["calls"]["tp"], 1)
        with self.assertRaises(ValueError):
            evaluate(dict(data, gaps=[gap, gap]), truth)

    def test_unique_exports_and_graph(self):
        gaps = [dict(intent_name="same", cluster_id=i) for i in (1, 2)]
        source = self.work / "source.json"
        source.write_text(json.dumps(dict(gaps=gaps)), encoding="utf-8")
        out = self.work / "specs"
        self.invoke("specs", source, "-o", out)
        self.assertEqual(len({f.read_bytes() for f in out.glob("*.yaml")}), 2)
        self.invoke("specs", source, "-o", out, valid=False)
        mapping = dict(a=1, b=2, c=-1)
        graph = build_graph([dict(call_id=k, ended_in_transfer=True) for k in mapping], mapping,
                            {v: dict(intent_name="same", description="") for v in mapping.values()})
        self.assertEqual(len({n["id"] for n in graph["nodes"]}), 5)
        for field, name in [("from", "intent_classification"), ("to", "transfer_to_human")]:
            self.assertEqual(sum(e["count"] for e in graph["edges"] if e[field] == name), 3)

    def test_api_omits_details(self):
        from api.main import public_view
        group = dict(cluster_id=3, call_count=2, intent_name="private", node_spec="private",
                     sample_turns=["private"], keywords=["private"])
        graph = dict(nodes=[dict(group, id="private", label="private")],
                     edges=[{"from":"private", "to":"private", "count":2}])
        data = public_view(dict(graph=graph, metric=dict(total_calls=2, note="private"),
                                gaps=[group], call_cluster_map={"private":3}))
        self.assertNotIn("private", json.dumps(data))
        self.assertEqual(data["graph"]["edges"][0]["from"], "cluster_3")

    def test_clinic_default_and_remote_guards(self):
        out = self.work / "results.json"
        args = ("analyze", ROOT / "data/transcripts", "-f", ROOT / "gen/intended_flow.yaml", "-o", out)
        with patch.dict(os.environ, GEMINI_API_KEY="dummy", EMBEDDING_PROVIDER="openai",
                        FLOWGAP_GEMINI_MODEL="dummy", OPENAI_API_KEY="dummy"), \
                patch("socket.socket.connect", side_effect=AssertionError), \
                patch("analyzer.llm.available", side_effect=AssertionError):
            self.invoke(*args)
            for flags in [("--offline", "--embeddings"), ("--remote-embeddings",), ("--gemini",)]:
                self.invoke(*args, *flags, valid=False)
        data = json.loads(out.read_bytes())
        score = evaluate(data)
        self.assertEqual(score["calls"]["tp"], 24)
        self.assertEqual(score["calls"]["fp"], 39)
        self.assertEqual(score["calls_by_gap_type"]["doctor_availability_specific"]["found"], 5)
        self.assertEqual(score["correct_groups"], 4)
        self.assertEqual(score["type_recall"], 1)
        self.assertEqual(sum(e["count"] for e in data["graph"]["edges"]
                             if e["from"] == "intent_classification"), 298)
        self.assertEqual(sum(e["count"] for e in data["graph"]["edges"]
                             if e["to"] == "transfer_to_human"), 38)
