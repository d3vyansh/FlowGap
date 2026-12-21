"""
FastAPI: serves analysis.json for the frontend.
Run with: uvicorn api.main:app --reload
"""

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException


ROOT = Path(__file__).parent.parent
# Overridable so `flowgap serve` can point the API at any analysis run
ANALYSIS_PATH = Path(os.getenv("FLOWGAP_ANALYSIS", ROOT / "data" / "analysis.json"))
EVAL_PATH = Path(os.getenv("FLOWGAP_EVAL", ROOT / "data" / "eval_results.json"))
INTENDED_FLOW_PATH = Path(os.getenv("FLOWGAP_FLOW", ROOT / "gen" / "intended_flow.yaml"))

app = FastAPI(title="FlowGap API")

def _numbers(data, keys):
    return {k: data[k] for k in keys.split() if type(data.get(k)) in (int, float)}


def public_view(data):
    """Explicit numeric allowlist. Older files may contain quotes, names or identifiers."""
    totals = "total_calls gap_calls gap_rate n_gaps weak_match_groups total_transfers ungrouped_calls calls_without_agent"
    outcomes = "confirmed_transfers transfer_hints explicit_no_transfer unknown_outcomes no_transfer_hint"
    columns = "cluster_id call_count transfer_count transfer_rate matched_calls " + outcomes
    gaps = [_numbers(g, columns) for g in data["gaps"]]
    graph = data.get("graph", {})
    clean = _numbers(graph, "total_calls total_transfers transfer_rate")
    nodes, identifiers = [], {}
    for item in graph.get("nodes", []):
        row = _numbers(item, columns)
        cid = row.get("cluster_id")
        if type(cid) is not int:
            continue
        label = {-3: "transfer_to_human", -2: "intent_classification", -1: "ungrouped"}.get(cid, f"cluster_{cid}")
        identifiers[item["id"]] = label
        nodes.append(dict(row, id=label, label=label))
    edges = [{"from": identifiers[e["from"]], "to": identifiers[e["to"]], "count": e["count"]}
             for e in graph.get("edges", []) if type(e.get("count")) is int and
             e.get("from") in identifiers and e.get("to") in identifiers]
    return dict(metric=_numbers(data["metric"], totals + " " + outcomes), gaps=gaps,
                graph=dict(clean, nodes=nodes, edges=edges))


def _load_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=404, detail="Run the pipeline first")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _load_intended_flow() -> dict:
    import yaml
    if not INTENDED_FLOW_PATH.exists():
        return {}
    with open(INTENDED_FLOW_PATH, encoding="utf-8-sig") as f:
        return yaml.safe_load(f)


@app.get("/api/analysis")
def get_analysis():
    """Aggregate counts with anonymous graph IDs."""
    return public_view(_load_json(ANALYSIS_PATH))


@app.get("/api/metric")
def get_metric():
    """Headline metric only."""
    analysis = get_analysis()
    return analysis["metric"]


@app.get("/api/graph")
def get_graph():
    """Transition graph nodes and edges."""
    analysis = get_analysis()
    return analysis["graph"]


@app.get("/api/gaps")
def get_gaps():
    """Counts for flagged groups."""
    analysis = get_analysis()
    return {"gaps": analysis["gaps"]}


@app.get("/api/eval")
def get_eval():
    """Precision/recall eval results."""
    data = _load_json(EVAL_PATH)
    return dict(_numbers(data, "group_precision type_recall correct_groups detected_k planted_k"),
                calls=_numbers(data.get("calls", {}), "matched tp fp fn tn precision recall f1"))


@app.get("/api/intended_flow")
def get_intended_flow():
    """Only the size of the configured flow is public."""
    return {"node_count": len((_load_intended_flow() or {}).get("nodes", []))}


@app.get("/health")
def health():
    return {"status": "ok"}
