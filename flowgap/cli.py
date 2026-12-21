"""
flowgap — find the caller intents your voice agent's flow doesn't handle.

    flowgap init my-agent          # scaffold flow.yaml + transcripts/
    flowgap analyze                # transcripts/ + flow.yaml -> analysis.json
    flowgap report                 # headline number + ranked gaps
    flowgap specs --out specs/     # drafted node spec per gap
    flowgap serve                  # API for the dashboard

Heavy imports (sentence-transformers, UMAP, HDBSCAN) happen inside commands so
`--help` stays instant.
"""

import csv
import json
from zipfile import BadZipFile
import os
import re
from importlib import resources
from pathlib import Path
from typing import Optional

import typer
from dotenv import find_dotenv, load_dotenv
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

app = typer.Typer(
    help="Find the caller intents your voice agent's flow doesn't handle, and draft nodes to close them.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console(highlight=False)

DEFAULT_ANALYSIS = Path("analysis.json")

AnalysisArg = typer.Argument(DEFAULT_ANALYSIS, help="analysis.json produced by `flowgap analyze`.")


def _load_env():
    # Look for .env starting from where the user runs the command, not the install dir
    load_dotenv(find_dotenv(usecwd=True))


def _fail(msg: str):
    console.print(f"[bold #a78bfa]error:[/] {msg}")
    raise typer.Exit(1)


def _read_analysis(path: Path) -> dict:
    if not path.exists():
        _fail(f"{path} not found — run `flowgap analyze` first.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_") or "gap"


# One accent color; everything else is plain or dim
ACCENT = "#a78bfa"


def _rate_style(rate: float) -> str:
    """Only high transfer rates get the accent, so the expensive gaps stand out."""
    return f"bold {ACCENT}" if rate >= 0.7 else "" if rate >= 0.3 else "dim"


def _yaml_text(spec: str) -> Text:
    """Comments dim, keys dim, values plain — a calmer read than full syntax colors."""
    out = Text()
    for line in spec.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            out.append(line + "\n", style="dim")
            continue
        m = re.match(r"^(\s*(?:- )?)([\w-]+:)(.*)$", line)
        if m:
            out.append(m.group(1))
            out.append(m.group(2), style="dim")
            out.append(m.group(3) + "\n")
        else:
            out.append(line + "\n")
    out.rstrip()
    return out


def _is_keyword_label(g: dict) -> bool:
    return g.get("description", "").startswith("Keyword-derived")


def _display_name(g: dict) -> Text:
    return Text(g["intent_name"].replace("_", " "), style="bold")


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[:width - 1].rstrip() + "…"


def _next_steps(*steps: tuple[str, str]):
    width = max(len(cmd) for cmd, _ in steps)
    for cmd, what in steps:
        console.print(f"  [bold]{cmd.ljust(width)}[/bold]   [dim]{what}[/dim]")
    console.print()


def _title(subtitle: str):
    console.print()
    console.print(Text(subtitle, style="dim"))
    console.print()


def _print_report(analysis: dict, top: Optional[int] = None):
    m = analysis["metric"]
    console.print()
    if "confirmed_transfers" in m:
        console.print(f"{m['ungrouped_calls']} ungrouped calls. Transfer evidence across all calls")
        console.print(f"  {m['confirmed_transfers']} explicit yes, {m['explicit_no_transfer']} explicit no, "
                      f"{m['transfer_hints']} wording hints, {m['no_transfer_hint']} without a hint, "
                      f"{m['unknown_outcomes']} unknown.")
    weak = [str(g["cluster_id"]) for g in analysis.get("groups", []) if g.get("weak_match")]
    if weak:
        console.print("Check weak matches (at most half support the route). Group IDs " + ", ".join(weak))
    if not analysis["gaps"]:
        console.print(f"[bold]No potential gaps flagged in {m['total_calls']} calls.[/bold]\n")
        return

    console.print(Text.assemble(
        ("Potential gaps flagged in ", "bold"), (f"{m['gap_rate'] * 100:.0f}% of calls", f"bold {ACCENT}"),
    ))
    console.print(f"[dim]{m['gap_calls']} of {m['total_calls']} calls[/dim]\n")

    gaps = analysis["gaps"][:top] if top else analysis["gaps"]
    table = Table(title="Intents to review", title_justify="left", title_style="bold",
                  box=box.ROUNDED, border_style="dim", header_style="dim")
    table.add_column("Rank", justify="right", style="dim")
    table.add_column("Group ID", justify="right")
    table.add_column("Intent", style="bold")
    table.add_column("Calls", justify="right")
    table.add_column("Signal", justify="right")
    if "weak_match_groups" in m:
        table.add_column("Matched*", justify="right")
    for i, g in enumerate(gaps, 1):
        rate = g["transfer_rate"]
        table.add_row(
            str(i),
            str(g["cluster_id"]),
            _display_name(g),
            str(g["call_count"]),
            Text(f"{rate * 100:.0f}%", style=f"bold {ACCENT}" if rate >= 0.7 else ""),
            *([str(g["matched_calls"])] if "weak_match_groups" in m else []),
        )
    console.print(table)
    if "weak_match_groups" in m:
        console.print("[dim]* Individual calls matching any existing route within a flagged group.[/dim]")
    console.print()
    console.print(Text.assemble(("Next  ", "dim"), ("flowgap specs --gap 1", "bold"),
                                ("   inspect the draft for group rank 1", "dim")))
    console.print()


@app.command()
def init(
    directory: Path = typer.Argument(Path("."), help="Folder to set up (created if missing)."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing flow.yaml / .env."),
):
    """Scaffold a project: flow.yaml template, transcripts/ folder and .env."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "transcripts").mkdir(exist_ok=True)

    flow = directory / "flow.yaml"
    if flow.exists() and not force:
        console.print(f"[dim]skip[/dim]   {flow} (exists)")
    else:
        template = resources.files("flowgap").joinpath("templates/flow.yaml")
        flow.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        console.print(f"[dim]wrote[/dim] {flow}")

    env = directory / ".env"
    if env.exists() and not force:
        console.print(f"[dim]skip[/dim]   {env} (exists)")
    else:
        env.write_text(
            "# Optional: enables LLM cluster labels and drafted node specs.\n"
            "# Without it FlowGap uses keyword labels and template specs.\n"
            "GEMINI_API_KEY=\nFLOWGAP_GEMINI_MODEL=\n"
        )
        console.print(f"[dim]wrote[/dim] {env}")

    console.print(
        "\nNext:\n"
        f"  1. Describe your agent's nodes in [bold]{flow}[/bold]\n"
        f"  2. Put call transcripts in [bold]{directory / 'transcripts'}[/bold]\n"
        "     (.txt with CALLER:/AGENT: lines, or .json with a \"transcript\" field)\n"
        f"  3. {'cd ' + str(directory) + ' && ' if directory != Path('.') else ''}flowgap analyze"
    )


@app.command()
def analyze(
    transcripts: Path = typer.Argument(Path("transcripts"), help="Calls folder, ZIP, text, JSON array, JSONL or CSV."),
    flow: Path = typer.Option(Path("flow.yaml"), "--flow", "-f", help="Your agent's intended flow."),
    out: Path = typer.Option(DEFAULT_ANALYSIS, "--out", "-o", help="Where to write the analysis."),
    threshold: Optional[float] = typer.Option(
        None, "--threshold", "-t", min=0, max=1,
        help="Minimum route similarity. Defaults to 0.60 for embeddings or 0.10 offline.",
    ),
    org: Optional[str] = typer.Option(None, "--org", help="Business name used when drafting node specs."),
    no_llm: bool = typer.Option(False, "--no-llm", help="Skip Gemini even if GEMINI_API_KEY is set."),
    offline: bool = typer.Option(False, "--offline", help="Use local TF-IDF only. No model download or API calls."),
    embeddings: bool = typer.Option(False, "--embeddings", help="Use the optional semantic model. May download weights."),
    remote_embeddings: bool = typer.Option(False, "--remote-embeddings", help="Send call text and routes to OpenAI with --embeddings."),
    gemini: bool = typer.Option(False, "--gemini", help="Send sample caller text to Gemini with --embeddings."),
    ground_truth: Optional[Path] = typer.Option(
        None, "--ground-truth", help="Optional labels JSON (only for synthetic/eval data).",
    ),
):
    """Analyze offline by default. Remote processing requires explicit flags."""
    if offline and embeddings:
        _fail("Choose either --offline or --embeddings.")
    if (remote_embeddings or gemini) and not embeddings:
        _fail("Remote options require --embeddings.")
    if gemini and no_llm:
        _fail("--gemini conflicts with --no-llm.")
    if not transcripts.exists() or (embeddings and not transcripts.is_dir()):
        _fail("Provide a valid calls input. Embeddings require a folder.")
    if not flow.is_file():
        _fail(f"Missing {flow}. Pass --flow or run flowgap init.")
    if out.resolve() in (flow.resolve(), transcripts.resolve()) or (
            transcripts.is_dir() and out.resolve().parent == transcripts.resolve()):
        _fail("Choose a separate output outside the transcripts folder.")
    if remote_embeddings or gemini:
        _load_env()
        if gemini and not (os.getenv("GEMINI_API_KEY") and os.getenv("FLOWGAP_GEMINI_MODEL")):
            _fail("Set GEMINI_API_KEY and FLOWGAP_GEMINI_MODEL first.")
        if remote_embeddings and not os.getenv("OPENAI_API_KEY"):
            _fail("Set OPENAI_API_KEY first.")
    method = "OpenAI embeddings" if remote_embeddings else "local MiniLM" if embeddings else "offline TF-IDF"
    labels = "Gemini labels and drafts" if gemini else "local keywords and templates"
    console.print(f"Using {method} with {labels}.")
    from analyzer.run import run_pipeline
    try:
        analysis = run_pipeline(
            transcripts_dir=transcripts,
            flow_path=flow,
            out_path=out,
            ground_truth_path=ground_truth,
            sim_threshold=threshold, offline=not embeddings,
            remote_embeddings=remote_embeddings, use_gemini=gemini,
            org_name=org,
        )
    except ImportError as e:
        _fail(f"Missing dependency {e.name}. Install the appropriate optional extras.")
    except (ValueError, OSError, BadZipFile, csv.Error, NotImplementedError) as e:
        _fail(str(e))
    _print_report(analysis)


@app.command()
def report(
    analysis: Path = AnalysisArg,
    top: Optional[int] = typer.Option(None, "--top", "-n", help="Only show the N biggest gaps."),
    as_json: bool = typer.Option(False, "--json", help="Print the metric + gaps as JSON."),
):
    """Show the headline number and the ranked gap list."""
    data = _read_analysis(analysis)
    if as_json:
        gaps = [{k: v for k, v in g.items() if k != "sample_turns"} for g in data["gaps"]]
        print(json.dumps({"metric": data["metric"], "gaps": gaps[:top] if top else gaps}, indent=2, ensure_ascii=False))
        return
    _print_report(data, top)


@app.command()
def specs(
    analysis: Path = AnalysisArg,
    gap: Optional[str] = typer.Option(None, "--gap", "-g", help="Gap rank (1, 2, …) or intent name."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Write one ranked YAML file per gap into this folder."),
):
    """Print or export the drafted node spec for each gap."""
    gaps = _read_analysis(analysis)["gaps"]
    if not gaps:
        console.print("No gaps — nothing to draft.")
        return

    ranked = list(enumerate(gaps, 1))
    gaps = ranked
    if gap is not None:
        if gap.isdigit():
            idx = int(gap) - 1
            if not 0 <= idx < len(ranked):
                _fail(f"gap #{gap} doesn't exist — there are {len(ranked)}.")
            gaps = [ranked[idx]]
        else:
            gaps = [(r, g) for r, g in ranked if g["intent_name"] == gap]
            if not gaps:
                _fail(f"no gap named {gap!r} — see `flowgap report`.")

    from analyzer.nodegen import _template_node_spec
    for _, group in gaps:
        if not group.get("node_spec"):
            group["node_spec"] = _template_node_spec(group)
    if out:
        out.mkdir(parents=True, exist_ok=True)
        exports = [(out / f"{rank:03d}_{_slug(g['intent_name'])[:72]}.yaml", g) for rank, g in gaps]
        for path, _ in exports:
            if path.exists():
                _fail(f"{path} exists. Choose a new output folder.")
        for path, g in exports:
            with path.open("x", encoding="utf-8") as file:
                file.write(g["node_spec"].rstrip() + "\n")
            console.print(f"[dim]wrote[/dim] {path}")
        return

    total = len(ranked)
    for rank, g in gaps:
        rate = g["transfer_rate"]
        _title(f"Gap {rank} of {total}")
        line = Text.assemble(_display_name(g), ("   ", ""), (f"{g['call_count']} calls", "dim"))
        if rate >= 0.7:
            line.append("  ·  ", style="dim")
            line.append("frequent transfer signals", style=ACCENT)
        console.print(line)
        if g.get("sample_turns"):
            console.print("\n[bold]What callers said[/bold]")
        quote_width = max(console.width - 8, 40)
        for t in g.get("sample_turns", [])[:3]:
            console.print(Text(f"  “{_truncate(t, quote_width)}”", style="italic dim"), no_wrap=True)
        console.print()
        spec = _yaml_text(g["node_spec"].rstrip())
        console.print(Panel(spec, title="[bold]Drafted step[/bold] [dim]· review it, then add it to your flow[/dim]",
                            title_align="left", border_style="dim", box=box.ROUNDED, padding=(0, 1)))

    console.print("\n[bold]Next[/bold]\n")
    steps = [(f"flowgap specs --gap {rank} -o specs/", "save this step as a file")]
    if rank < total:
        steps.insert(0, (f"flowgap specs --gap {rank + 1}", "next gap"))
    _next_steps(*steps)


@app.command("eval")
def eval_cmd(
    analysis: Path = AnalysisArg,
    ground_truth: Path = typer.Option(..., "--ground-truth", "-g", help="Planted-label JSON for the transcripts."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Also save the results as JSON."),
):
    """Score detected gaps against planted ground truth (synthetic data only)."""
    from eval.evaluate import evaluate, print_eval
    if not ground_truth.exists():
        _fail(f"{ground_truth} not found.")
    try:
        result = evaluate(_read_analysis(analysis), ground_truth)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        _fail(str(exc))
    print_eval(result)
    if out:
        out.write_text(json.dumps(result, indent=2))
        console.print(f"\n[dim]wrote[/dim] {out}")


@app.command()
def compare(before: Path, after: Path, out: Optional[Path] = typer.Option(None, "--out", "-o")):
    """Compare simulated matches on the same ordered offline calls and threshold."""
    from analyzer.compare import compare as compare_runs
    try:
        result = compare_runs(_read_analysis(before), _read_analysis(after))
        if out:
            with out.open("x", encoding="utf-8") as file:
                json.dump(result, file, indent=2)
        print(json.dumps(result if not out else {k:v for k,v in result.items() if k != "call_numbers"}, indent=2))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        _fail(str(exc))


@app.command()
def serve(
    analysis: Path = AnalysisArg,
    flow: Path = typer.Option(Path("flow.yaml"), "--flow", "-f", help="Intended flow shown in the dashboard."),
    port: int = typer.Option(8000, "--port", "-p"),
    host: str = typer.Option("127.0.0.1", "--host"),
):
    """Serve an analysis over HTTP for the dashboard (GET /api/analysis, /api/gaps, …)."""
    if not analysis.exists():
        _fail(f"{analysis} not found — run `flowgap analyze` first.")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        _fail("Use a loopback host for this local API.")
    # api.main reads these at import time
    os.environ["FLOWGAP_ANALYSIS"] = str(analysis.resolve())
    os.environ["FLOWGAP_FLOW"] = str(flow.resolve())
    os.environ.setdefault("FLOWGAP_EVAL", str(analysis.resolve().with_name("eval_results.json")))
    import uvicorn
    uvicorn.run("api.main:app", host=host, port=port)


def main():
    app()


if __name__ == "__main__":
    main()
