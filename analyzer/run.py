"""
Orchestrates the full analysis pipeline:
  parse -> embed -> cluster -> label -> graph -> gaps -> nodegen
Writes analysis.json to data/.

Embedding is per-call (concatenated caller turns), not per-turn, so that
each call gets one vector representing its primary intent rather than
fragmenting into per-turn junk clusters.
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from analyzer.parse import load_calls, TRANSCRIPTS_DIR, GROUND_TRUTH_PATH
from analyzer.graph import build_graph
from analyzer.offline import audit, routes
INTENDED_FLOW_PATH = ROOT / "gen" / "intended_flow.yaml"
from analyzer.nodegen import generate_all_node_specs


def _call_text(call: dict) -> str:
    """One representative text per call: join caller turns, skip generation failures."""
    real = [t for t in call["caller_turns"] if t.strip() != "[generation failed]"]
    return " ".join(real) if real else "[generation failed]"


def run_offline(path, flow, out, threshold):
    from analyzer.nodegen import _template_node_spec
    if path.is_dir() and path.resolve() in (out.resolve().parent, flow.resolve().parent):
        raise ValueError("Keep flow and output files outside the calls directory.")
    if out.resolve() in (flow.resolve(), path.resolve()):
        raise ValueError("Output must be separate from the input.")
    try:
        node_text = routes(flow)
    except ValueError:
        if flow.stat().st_size > 1024 * 1024:
            raise
        # Retain full YAML support for CLI projects using multiline descriptions.
        import yaml
        from analyzer.offline import route_texts
        try:
            config = yaml.safe_load(flow.read_text(encoding="utf-8-sig"))
        except yaml.YAMLError as exc:
            raise ValueError("Invalid flow YAML.") from exc
        if not isinstance(config, dict):
            raise
        node_text = route_texts(config.get("nodes"))
    result = audit(path, node_text, threshold)
    labels = {g["cluster_id"]: dict(intent_name=g["intent_name"], description="Keyword group",
                                  size=g["call_count"]) for g in result["groups"]}
    if result["metric"]["ungrouped_calls"]:
        labels[-1] = dict(intent_name="ungrouped", description="Insufficient repeated evidence",
                          size=result["metric"]["ungrouped_calls"])
    calls = [dict(call_id=str(i), ended_in_transfer=status in ("confirmed", "hint"))
             for i, status in enumerate(result["outcome_by_call"], 1)]
    result["graph"] = build_graph(calls, result["call_cluster_map"], labels)
    result["cluster_labels"] = {str(k):v for k,v in labels.items()}
    result["gaps"] = [dict(g, node_spec=_template_node_spec(g)) for g in result["gaps"]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def run_pipeline(
    transcripts_dir: Path = TRANSCRIPTS_DIR,
    flow_path: Path = INTENDED_FLOW_PATH,
    out_path: Path = ROOT / "data" / "analysis.json",
    ground_truth_path: Path | None = GROUND_TRUTH_PATH,
    sim_threshold: float | None = None,
    org_name: str | None = None,
    offline: bool = True,
    use_gemini: bool = False,
    remote_embeddings: bool = False,
    include_samples: bool = False,
) -> dict:
    if sim_threshold is None:
        sim_threshold = 0.10 if offline else 0.60
    if offline:
        if remote_embeddings or use_gemini:
            raise ValueError("Offline analysis cannot use remote providers.")
        return run_offline(Path(transcripts_dir), Path(flow_path), Path(out_path), sim_threshold)
    from analyzer.embed import embed_texts
    from analyzer.cluster import cluster_embeddings
    from analyzer.label import label_clusters
    from analyzer.gaps import detect_gaps, compute_headline_metric, load_intended_nodes
    print("=== FlowGap Analysis Pipeline ===\n")

    print("[1/6] Loading and parsing transcripts...")
    calls = load_calls(transcripts_dir, ground_truth_path)
    print(f"      Loaded {len(calls)} calls")
    if len(calls) < 10:
        raise ValueError(
            f"Only {len(calls)} transcripts found in {transcripts_dir} — "
            "clustering needs at least 10 (ideally 100+)."
        )

    # One text per call — captures full caller intent rather than individual turns
    call_texts = [_call_text(c) for c in calls]
    failed = sum(1 for t in call_texts if t == "[generation failed]")
    if failed:
        print(f"      ({failed} calls have no real content — [generation failed])")

    routes = load_intended_nodes(flow_path)
    print(f"[2/6] Embedding {len(call_texts)} calls...")
    vectors = embed_texts(call_texts, remote=remote_embeddings)
    print("[3/6] Clustering...")
    labels = cluster_embeddings(vectors)

    label_counts = Counter(labels.tolist())
    n_clusters = sum(1 for k in label_counts if k != -1)
    noise = label_counts.get(-1, 0)
    print(f"      {n_clusters} clusters, {noise} noise calls")
    for cid, count in sorted(label_counts.items(), key=lambda x: -x[1])[:12]:
        tag = "  noise" if cid == -1 else f"  cluster_{cid:2d}"
        print(f"        {tag}: {count} calls")

    # call_cluster_map: direct 1-to-1 since we embedded per call
    call_cluster_map = {calls[i]["call_id"]: int(labels[i]) for i in range(len(calls))}

    # Cluster centroids in 384-dim embedding space (not UMAP space) for semantic matching
    unique_cids = set(labels.tolist()) - {-1}
    cluster_centroids = {
        cid: vectors[labels == cid].mean(axis=0)
        for cid in unique_cids
    }

    print("[4/6] Labeling clusters...")
    cluster_labels = label_clusters(labels.tolist(), call_texts, use_gemini=use_gemini)
    for cid, info in sorted(cluster_labels.items()):
        if cid != -1:
            print(f"        cluster_{cid:2d}: {info['intent_name']!r} ({info['size']} calls)")

    graph = build_graph(calls, call_cluster_map, cluster_labels)
    print(f"      Graph: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges")

    print("[5/6] Detecting gaps...")
    flow_vectors = embed_texts([r["text"] for r in routes], remote=remote_embeddings)
    gaps = detect_gaps(graph, cluster_labels, cluster_centroids, sim_threshold, flow_path,
                       flow_vectors=flow_vectors, routes=routes)
    gaps.sort(key=lambda g: (-g["transfer_count"], -g["call_count"]))
    metric = compute_headline_metric(graph, gaps)
    print(f"      Headline: {metric['gap_calls']}/{metric['total_calls']} calls "
          f"({metric['gap_rate']*100:.1f}%) flagged for review")
    for g in gaps:
        print(f"        GAP: {g['intent_name']!r} - {g['call_count']} calls, "
              f"{g['transfer_rate']*100:.0f}% transfer, sim={g.get('max_flow_similarity', '?')}")

    print("[6/6] Generating node specs for gaps...")
    gaps_with_specs = generate_all_node_specs(gaps, labels.tolist(), call_texts, org_name,
                                               use_gemini=use_gemini, include_samples=include_samples)

    analysis = {
        "method": "remote-embeddings" if remote_embeddings else "embeddings",
        "threshold": sim_threshold,
        "metric": metric,
        "graph": graph,
        "gaps": gaps_with_specs,
        "cluster_labels": {str(k): v for k, v in cluster_labels.items()},
        "call_cluster_map": call_cluster_map,
    }

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)
    print(f"\n[OK] analysis.json written to {out_path}")
    return analysis


if __name__ == "__main__":
    run_pipeline()
