"""
Phase 6 Eval: compare detected gaps to ground_truth.json.

Matching strategy: for each detected gap cluster, look up which calls belong to
it (via call_cluster_map saved in analysis.json), find the dominant planted intent
of those calls from ground_truth.json (majority vote), and treat the cluster as a
true positive if the dominant intent is a planted gap.

This is ground-truth-based, not label-string-based, so it works regardless of
whether label.py returned a good human-readable name or a fallback "cluster_N".
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
GROUND_TRUTH_PATH = ROOT / "data" / "ground_truth.json"
ANALYSIS_PATH = ROOT / "data" / "analysis.json"


def evaluate(analysis: dict | None = None, ground_truth_path: Path = GROUND_TRUTH_PATH) -> dict:
    with open(ground_truth_path, encoding="utf-8") as f:
        gt = json.load(f)

    if analysis is None:
        with open(ANALYSIS_PATH, encoding="utf-8") as f:
            analysis = json.load(f)

    if not isinstance(gt, dict) or not gt or any(not isinstance(v, dict) or not isinstance(v.get("intent"), str)
                     or type(v.get("is_gap")) is not bool for v in gt.values()):
        raise ValueError("Expected a nonempty label file with intent and boolean is_gap per call.")
    gt_gap_intents = {v["intent"] for v in gt.values() if v["is_gap"]}

    # Build cluster_id → [planted_intents] using the call→cluster map saved in analysis.json
    raw_map = analysis.get("call_cluster_map", {})
    if not raw_map:
        raise ValueError(
            "analysis.json has no 'call_cluster_map' key — re-run analyzer/run.py to regenerate it"
        )
    call_cluster_map: dict[str, int] = {k: int(v) for k, v in raw_map.items()}

    if "source_key" in analysis:
        from analyzer.offline import source_key
        ordered = sorted(gt)
        if (analysis["source_key"] != source_key(ordered)
                or set(call_cluster_map) != {str(i) for i in range(1, len(gt)+1)}):
            raise ValueError("Source filenames or call count do not match this ground truth.")
        call_cluster_map = {name: call_cluster_map[str(i)] for i, name in enumerate(ordered, 1)}
    if set(call_cluster_map) != set(gt):
        raise ValueError("Call IDs differ from ground truth. Use the matching full dataset.")
    if analysis.get("metric", {}).get("total_calls", len(gt)) != len(gt):
        raise ValueError("The analysis total disagrees with the label count.")
    cluster_to_intents: dict[int, list[str]] = defaultdict(list)
    for call_id, cluster_id in call_cluster_map.items():
        if call_id in gt:
            cluster_to_intents[cluster_id].append(gt[call_id]["intent"])

    detected_gaps = analysis.get("gaps", [])
    detected_gt_intents: set[str] = set()
    rows = []

    for gap in detected_gaps:
        cid = int(gap["cluster_id"])
        intents = cluster_to_intents.get(cid, [])
        if not intents or len(intents) != gap["call_count"]:
            raise ValueError("Flagged group size does not match the assignments.")
        leading = Counter(intents).most_common(2)
        dominant, dom_count = leading[0]
        if len(leading) == 2 and dom_count == leading[1][1]:
            dominant = None
        dom_frac = dom_count / len(intents)

        is_tp = dominant in gt_gap_intents
        if is_tp:
            detected_gt_intents.add(dominant)

        rows.append({
            "cluster_id": cid,
            "detected_label": gap["intent_name"],
            "size": gap["call_count"],
            "dominant_planted_intent": dominant,
            "dominant_fraction": round(dom_frac, 2),
            "is_true_positive": is_tp,
        })

    flagged_ids = {r["cluster_id"] for r in rows}
    if len(flagged_ids) != len(rows):
        raise ValueError("Duplicate flagged group ID.")
    if analysis.get("metric", {}).get("n_gaps", len(rows)) != len(rows):
        raise ValueError("Number of groups disagrees with reported metric.")
    actual = {key for key, label in gt.items() if label["is_gap"]}
    flagged = {key for key, cid in call_cluster_map.items() if cid in flagged_ids}
    if analysis.get("metric", {}).get("gap_calls", len(flagged)) != len(flagged):
        raise ValueError("Number of flagged calls disagrees with reported metric.")
    hits = len(actual & flagged)
    call_p = hits / len(flagged) if flagged else 0
    call_r = hits / len(actual) if actual else 0
    calls = dict(matched=len(gt), tp=hits, fp=len(flagged-actual), fn=len(actual-flagged),
                 tn=len(gt)-len(actual | flagged), precision=round(call_p, 4), recall=round(call_r, 4),
                 f1=round(2*hits / (len(actual)+len(flagged)), 4) if actual or flagged else 0)
    by_type = {}
    for intent in sorted(gt_gap_intents):
        ids = {key for key in actual if gt[key]["intent"] == intent}
        found = len(ids & flagged)
        by_type[intent] = dict(found=found, total=len(ids), recall=round(found/len(ids), 4))
    tp = len(detected_gt_intents & gt_gap_intents)
    fp = sum(1 for r in rows if not r["is_true_positive"])
    fn = len(gt_gap_intents - detected_gt_intents)

    precision = (len(rows)-fp) / len(rows) if rows else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0

    return {
        "calls": calls,
        "calls_by_gap_type": by_type,
        "correct_groups": len(rows)-fp,
        "group_precision": round(precision, 3),
        "type_recall": round(recall, 3),
        "planted_gaps": sorted(gt_gap_intents),
        "cluster_breakdown": rows,
        "matched_planted_gaps": sorted(detected_gt_intents),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": calls["f1"],  # legacy key now reports the call-level F1 only
        "planted_k": len(gt_gap_intents),
        "detected_k": len(detected_gaps),
    }


def print_eval(result: dict):
    print("\n=== FlowGap Eval ===")
    print(f"Planted gaps ({result['planted_k']}): {', '.join(result['planted_gaps'])}")
    print(f"\nCluster breakdown ({result['detected_k']} detected gaps):")
    for row in result["cluster_breakdown"]:
        marker = "[TP]" if row["is_true_positive"] else "[FP]"
        print(
            f"  {marker} cluster_{row['cluster_id']:2d}  "
            f"label: {row['detected_label']!r:35s}  "
            f"size: {row['size']:4d}  "
            f"dominant intent: {row['dominant_planted_intent']} ({row['dominant_fraction']*100:.0f}%)"
        )
    print(f"\nGroup precision: {result['correct_groups']}/{result['detected_k']} "
          f"| Type recall: {result['true_positives']}/{result['planted_k']}")
    for intent, counts in result["calls_by_gap_type"].items():
        print(f"  {intent}: {counts['found']}/{counts['total']} calls flagged")
    c = result["calls"]
    print(f"Calls: TP={c['tp']}  FP={c['fp']}  FN={c['fn']}  TN={c['tn']}")
    print(f"Call precision={c['precision']:.1%}  Recall={c['recall']:.1%}  F1={c['f1']:.3f}")


if __name__ == "__main__":
    result = evaluate()
    print_eval(result)
    out = ROOT / "data" / "eval_results.json"
    with open(out, "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n[OK] Eval results saved to {out}")
