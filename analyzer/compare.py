"""Compare two FlowGap audits of the same ordered calls without re-reading transcripts."""
import argparse
import json
from pathlib import Path


def compare(before, after):
    for field in ("batch_id", "engine_version", "method", "threshold"):
        if before.get(field) is None or before[field] != after.get(field):
            raise ValueError(f"Different or missing {field}. Re-run both flows on the same ordered calls.")
    if before["call_cluster_map"].keys() != after["call_cluster_map"].keys():
        raise ValueError("Mismatched call identifiers.")

    def classify(data):
        groups = {g["cluster_id"]: g for g in data["groups"]}
        if len(groups) != len(data["groups"]) or len(data["call_cluster_map"]) != data["metric"]["total_calls"]:
            raise ValueError("Invalid group IDs or call count.")
        def state(cid):
            if cid == -1:
                return ("ungrouped", None)
            g = groups[cid]
            return ("flagged", None) if g["flagged"] else ("matched", g["best_flow_match"])
        return {i: state(c) for i,c in data["call_cluster_map"].items()}

    old, new = classify(before), classify(after)
    results = dict(newly_matched=[], newly_flagged=[], changed_route=[],
                   newly_ungrouped=[], previously_ungrouped=[], still_flagged=[])
    for i, (was, first) in old.items():
        now, second = new[i]
        if was == now == "flagged":
            results["still_flagged"].append(i)
        elif was == now == "matched" and first != second:
            results["changed_route"].append(i)
        elif was != now:
            key = "previously_ungrouped" if was == "ungrouped" else "newly_" + now
            results[key].append(i)
    return dict(total_calls=len(old), before_flagged=before["metric"]["gap_calls"],
                after_flagged=after["metric"]["gap_calls"],
                counts={k:len(v) for k,v in results.items()}, call_numbers=results,
                interpretation="Simulated routing matches only. Check the changed calls before rollout.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = compare(*(json.loads(p.read_text(encoding="utf-8-sig")) for p in (args.before, args.after)))
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print(result["counts"], result["interpretation"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
