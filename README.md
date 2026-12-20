# FlowGap

**Find voice agent requests worth reviewing, straight from your call logs.**

## Try FlowGap for free

[Download the skill](https://github.com/d3vyansh/FlowGap/releases/download/v1.0.0/flowgap-review-skill.zip) · [Get the full offline kit](https://github.com/d3vyansh/FlowGap/releases/download/v1.0.0/flowgap-review-1.0.0.zip) · [View the sample PDF](output/pdf/flowgap-sample.pdf)

FlowGap Review turns voice agent call logs into a printable report, an editable review
worksheet and a CSV of routing tests. Start with 298 synthetic clinic calls. The demo
and report generator need Python 3.10+ and no API key, model download or pip packages.
For raw transcripts, the full kit includes the analyzer and its installation guide.

**Free to download and use.** Please share the [official release link](https://github.com/d3vyansh/FlowGap/releases/tag/v1.0.0).
Redistribution and resale require written permission under the [FlowGap Free Use License](LICENSE).
You can share reports generated from your own data.

### Install the agent skill

Download **flowgap-review-skill.zip** above. For local tools, extract it and copy the
whole `flowgap-review` folder into the directory below. Keep the installation private
and exclude it from public commits. Start a new session.

| App | Where to install | First prompt |
|---|---|---|
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/` or a project's `.agents/skills/` | `Use $flowgap-review to run the clinic demo.` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` or a project's `.claude/skills/` | `/flowgap-review Run the clinic demo.` |
| [Claude.ai](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | Enable code execution. Under [Plugins](https://claude.ai/plugins), choose Add → Upload plugin and upload the unopened skill ZIP. In older layouts use Customize → Skills → Upload a skill. | `Use FlowGap Review to run the clinic demo.` |
| [GitHub Copilot in VS Code](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | A project's `.github/skills/` | `Use flowgap-review to run the clinic demo.` |

On Windows, `~` means your user folder. For example, Codex should find
`%USERPROFILE%\.agents\skills\flowgap-review\SKILL.md`. Install in just one location
per app. The agent needs permission to run Python and write files. See the
[skill instructions](skills/flowgap-review/SKILL.md) for the complete workflow.

For your own calls, create an analysis locally and ask “Use FlowGap Review on
analysis.json and flow.yaml. Check each flag against our existing routes and
produce a printable report and CSV.” Only provide de-identified data to hosted tools.
For other chat apps, run the Python script locally and share a sanitized CSV for discussion.

### Windows walkthrough

The commands below use the [source ZIP](https://github.com/d3vyansh/FlowGap/archive/refs/tags/v1.0.0.zip).
For the full offline kit, follow its START-HERE.md instead. Extract the source ZIP,
open the folder containing this README in File Explorer,
type `powershell` in the address bar and press Enter. With Python 3.11 installed,
try the report first. This uses only Python's standard library.

```powershell
py -3.11 skills/flowgap-review/scripts/review.py --demo --out flowgap-reports/demo
Invoke-Item .\flowgap-reports\demo\report.html
```

For a second run, pick a different output folder.
The [download guide](SKILL-GUIDE.md) uses paths relative to the extracted full offline kit.

### Analyze the calls from scratch

The first two commands set up a local environment once. Skip them if this project
already has a working `.venv`. The package installation needs internet access.
No PowerShell activation or execution-policy change is needed.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-offline.txt
.\.venv\Scripts\python.exe -m flowgap analyze data/transcripts -f gen/intended_flow.yaml --offline
.\.venv\Scripts\python.exe -m flowgap report
.\.venv\Scripts\python.exe -m flowgap eval -g data/ground_truth.json
```

On macOS or Linux use `python3 -m venv .venv` and `.venv/bin/python`.
The analyzer writes `analysis.json` in the current folder. Use `-o path/to/analysis.json`
to keep previous results. Use the evaluation command only with the supplied synthetic calls.

To make a draft from the new run, use

```powershell
py -3.11 skills/flowgap-review/scripts/review.py --analysis analysis.json --out flowgap-reports/draft
```

Review the neutral group IDs against the analysis and flow. Fill in
`flowgap-reports/draft/review.json` using the [decision guide](skills/flowgap-review/references/review.md),
or ask the skill to review a de-identified export. Then generate the final report.

```powershell
py -3.11 skills/flowgap-review/scripts/review.py --analysis analysis.json --review flowgap-reports/draft/review.json --out flowgap-reports/final
Invoke-Item .\flowgap-reports\final\report.html
```

For your own calls run `.\.venv\Scripts\python.exe -m flowgap init flowgap-reports/my-agent`.
Edit the generated flow.yaml and put one transcript per file in its transcripts folder.
From the project root run

```powershell
.\.venv\Scripts\python.exe -m flowgap analyze flowgap-reports/my-agent/transcripts -f flowgap-reports/my-agent/flow.yaml --offline -o flowgap-reports/my-agent/analysis.json
```

Keep transcripts and analysis files private. The analysis contains example caller
text. The report generator only includes aggregate counts and reviewer-entered text.
An agent may send the data it reads to its provider.

### What the offline demo found

The bundled run flagged **96 of 298 calls** across nine groups, with 24 transfer signals.
Three groups had a planted gap as their most common request. They represent all
three planted types, but contain just 19 of 38 planted gap calls. Six flags were
false positives under this evaluation. This is a review queue, not a failure rate.

`--offline` groups calls by shared words using TF-IDF and average linkage. It excludes
groups smaller than three, uses 0.10 as the default route threshold and supports
10–3,000 calls per batch. It can miss paraphrases and mix languages or unrelated
requests. The minimal install supports this mode, reports, templates and evaluation.
For the original embedding pipeline or API server, install the full dependencies
with `python -m pip install -e .` in your environment.

## Original embedding pipeline

Some requests fall outside the routes a voice agent's designers planned. The evidence
can be spread across thousands of transcripts.

FlowGap reads those transcripts and tells you:

- **what share of calls** fall into groups with low similarity to existing routes,
- **which requests they were**, ranked by call volume, and
- **a drafted node for each one**, so you can close the gap.

![flowgap report on the demo calls](images/report.png)

Then pick a gap to see what callers said and the node drafted to handle it:

![flowgap specs for one gap](images/specs.png)

*Real output on the 298 demo calls, run without an API key. Gaps are named by the words that
set them apart (`surgery worried wound` is post-op care questions) and the node is a
template. With `GEMINI_API_KEY` set, gaps get written names and fully drafted nodes.*

It runs offline on logs you already have. Nothing sits in your live call path, and it never
edits your flow: you review every drafted node yourself.

### Full installation

```bash
pipx install git+https://github.com/d3vyansh/flowgap
flowgap init my-agent && cd my-agent
```

Then give it two things:

1. **Your calls**: put transcripts in `transcripts/`, one file per call.
2. **Your flow**: list the nodes your agent already handles in `flow.yaml`.

```bash
flowgap analyze            # takes a minute or two → analysis.json
flowgap report             # the headline % and ranked gaps
flowgap specs --gap 1      # caller quotes + drafted node for the biggest gap
flowgap specs -o specs/    # one YAML file per gap
```

Requires Python 3.10+. The first run downloads a ~80 MB embedding model. You'll want at least
100 calls for meaningful clusters (it refuses to run on fewer than 10).

## Your inputs

**Transcripts.** Either a `.txt` file per call:

```text
CALLER: Hi, I had surgery here last week and the wound looks a bit red.
AGENT: I'm sorry to hear that. Let me connect you to our staff.
```

or a `.json` file per call with a `"transcript"` field in that same format. Only the
`CALLER:` lines are used to work out what people wanted. The `AGENT:` lines are used to
spot transfers.

**Flow.** A YAML list of what your agent already handles. `flowgap init` writes a commented
template. The most important field is `description`: write it the way callers phrase the
request, since that's what calls are matched against.

```yaml
nodes:
  - id: book_appointment
    description: "book an appointment, see a doctor, schedule a visit"
    tools: ["check_doctor_availability", "book_appointment"]
```

**API key (optional).** Add `GEMINI_API_KEY` to `.env` for readable gap names (`lab_reports`
instead of `ready test days`) and full drafted nodes. Without it, everything still runs.

## Commands

| Command | What it does |
|---|---|
| `flowgap init [dir]` | Creates `flow.yaml`, `transcripts/` and `.env` |
| `flowgap analyze [transcripts]` | Runs the pipeline and writes `analysis.json` |
| `flowgap report` | Shows the headline number and the ranked gaps (`--json` for scripts) |
| `flowgap specs` | Prints drafted nodes (`--gap N`), or writes them to a folder (`-o`) |
| `flowgap serve` | Serves the analysis as a JSON API on `:8000` |
| `flowgap eval` | Scores results against planted labels (synthetic data only) |

Useful `analyze` options: `--threshold 0.5` makes matching to your nodes looser, so fewer
gaps; `--org "Acme Dental"` sets the business name used in drafted nodes; `--no-llm` skips
Gemini. Run `flowgap <command> --help` for everything else.

## How it works

1. **Parse** the caller's side of each call: what they wanted, not what the bot said.
2. **Embed** each call locally with MiniLM, so calls that mean the same thing sit close
   together.
3. **Cluster** with UMAP → HDBSCAN. This *discovers* intents rather than sorting calls into
   a fixed list, which matters because the intent you're missing is the one you didn't
   think to list.
4. **Label** each cluster (Gemini, or a keyword fallback).
5. **Match** each cluster to your flow by meaning. Clusters that match no node are gaps.
6. **Draft** a node for each gap.

## Does it work?

Tested on **298 synthetic clinic calls**: 6 intents the flow handles, plus 3 gaps planted on
purpose so detection could be scored. Synthetic data is what makes scoring possible, but it
also means **this hasn't been proven on real production calls yet.**

| Planted gap | Calls | Found? |
|---|---|---|
| post_op_care | 13 | ✅ 100% cluster purity |
| lab_reports | 13 | ✅ 90% cluster purity |
| doctor_availability_specific | 12 | ❌ merged into normal booking |

This embedding run finds 2 of 3 planted gaps (recall 0.67), but it also flags handled intents as gaps
(precision 0.25–0.33 across runs). Those runs used keyword labels only, because of API rate
limits. Some false gaps sit just below the matching threshold, so richer route descriptions or a lower
`--threshold` should cut them. The 49% headline in an earlier run vs 39% in a later rerun
shows that clustering shifts somewhat between library versions.

### Known limits

- **Narrower versions of a handled request get missed.** "An appointment with Dr. Mehta
  *specifically*" looks like ordinary booking, so it merges in. Splitting clusters a second
  time is the obvious next step.
- **Keyword labels are rough.** They work, but they're harder to read and slightly blur matching.
- **Real-world transcripts are untested.** Heavy Hindi-English code-switching is partly
  covered by the test set; other languages and messy ASR output aren't.

## Roadmap

- Importers for common voice platforms' transcript exports
- Rolling analysis: "your flow started missing X this week: N calls, all transferred"
- Splitting fine-grained sub-intents
- Publishing the dashboard frontend

If you run a voice agent and want to try it on real logs, open an issue. That's the most
useful feedback this project can get right now.

## Dashboard (preview)

The analysis was built to drive a three-view flow dashboard. The Next.js frontend isn't in
this repo yet; `flowgap serve` exposes the API it reads (`/api/analysis`, `/api/gaps`,
`/api/graph`, `/api/intended_flow`).

**Intended**: the flow as designed. **Actual**: red nodes are discovered gaps draining to a
human. **Patched**: gap nodes wired in for review.

![Intended flow](images/flo1.PNG)
![Actual flow with gaps](images/flo2.PNG)
![Patched flow](images/flo3.PNG)

## Running the demo / development

From a clone:

```bash
pip install -e .
flowgap analyze data/transcripts -f gen/intended_flow.yaml
flowgap eval -g data/ground_truth.json
flowgap serve -f gen/intended_flow.yaml
```

`gen/` contains the synthetic call generator (`distribution.yaml` controls the intent mix and
the planted gaps). The original scripts (`python analyzer/run.py`, `python eval/evaluate.py`,
`uvicorn api.main:app`) still work with the repo's default paths. `BUILD.md` has the original
design notes.

**Stack:** Python · Typer · sentence-transformers (MiniLM) · UMAP · HDBSCAN · FastAPI.
LLMs are used offline only, for generating test calls, labeling and drafting nodes.
