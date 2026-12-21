# FlowGap

**Find routing gaps in voice agent call transcripts.** FlowGap groups recurring requests, flags potential gaps and lets you test a revised call flow on the same conversations. Run it offline with Python or use the agent skill in Claude, Codex or GitHub Copilot.

[Download the offline kit](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-1.1.0.zip) · [Install the agent skill](#install-the-agent-skill) · [Download a sample report](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-sample.html) · [View release notes](https://github.com/d3vyansh/FlowGap/releases/tag/v1.1.0)

![FlowGap groups 12 synthetic calls, flags four broken-headphone requests and matches those four after a replacement route is added.](images/flowgap-demo.gif)

[Download the 16-second demo](https://github.com/d3vyansh/FlowGap/raw/refs/heads/main/images/flowgap-demo.mp4) · [Run the example](#run-a-live-example-in-two-commands) · [See accuracy and limitations](#results-on-the-synthetic-clinic)

The shop in this example handles parcel tracking and address changes. Four callers want to replace broken headphones. Adding a replacement route gives all four a match in simulation. A human still needs to check that the proposed route can help those callers.

### Try it from a clone

With Python 3.10+ and Git installed, run the following in a terminal. On Windows, replace `python3` with `py -3.11` if you have Python 3.11.

```sh
git clone https://github.com/d3vyansh/FlowGap.git
cd FlowGap
python3 analyzer/offline.py --example --out flowgap-reports/shop.json
python3 skills/flowgap-review/scripts/review.py --analysis flowgap-reports/shop.json --out flowgap-reports/shop
```

Open `flowgap-reports/shop/report.html` to see the flagged group. The same folder contains an editable review worksheet and an action CSV. No package installation or API key is needed.

## Try FlowGap Review 1.1

Prefer a ZIP? Choose one download. The analyzer, comparison script and printable report use only the Python standard library. No model download or tracking is required.

| Download | When to use it |
|---|---|
| [Full offline kit](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-1.1.0.zip) | Start here on a laptop. Extract the ZIP and open `START-HERE.md`. Includes 298 synthetic calls, an example flow, labels, two reviewed examples and an optional CLI. |
| [Agent skill](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-skill.zip) | Install the skill in Codex, Claude Code or another compatible agent. |
| [Claude ZIP](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-claude.zip) | Upload the unopened ZIP to Claude with code execution enabled. |
| [Agensi ZIP](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-agensi.zip) | Use the package with `SKILL.md` at the root. |

**Free to download and use.** Share the [official release link](https://github.com/d3vyansh/FlowGap/releases/tag/v1.1.0). Redistribution and resale require written permission under the [FlowGap Free Use License](LICENSE). You can share reports generated from your own data.

### Run a live example in two commands

Extract the offline kit or general agent skill ZIP. From the folder containing `flowgap-review`, run these commands in PowerShell.

```powershell
py -3.11 flowgap-review/scripts/analyze.py --example --out shop.json
py -3.11 flowgap-review/scripts/review.py --analysis shop.json --out shop-review
```

Open `shop-review/report.html`. You should see one group of four flagged calls. Use fresh output paths for each run. On macOS and Linux replace `py -3.11` with `python3`.

### Install the agent skill

For local tools, extract the agent skill ZIP and copy the
whole `flowgap-review` folder into the directory below. Keep the installation private
and exclude it from public commits. Start a new session.

| App | Where to install | First prompt |
|---|---|---|
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/` or a project's `.agents/skills/` | `Use $flowgap-review to run the clinic demo.` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` or a project's `.claude/skills/` | `/flowgap-review Run the clinic demo.` |
| [Claude.ai](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | Enable code execution and upload the Claude ZIP in the skill upload dialog. | `Use FlowGap Review to run the clinic demo.` |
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

Use the [v1.1 source ZIP](https://github.com/d3vyansh/FlowGap/archive/refs/tags/v1.1.0.zip) for these commands. For the full offline kit follow START-HERE.md instead.
Open the folder containing this README in File Explorer,
type `powershell` in the address bar and press Enter. With Python 3.11 installed,
try the original v1.0 clinic snapshot first. This uses only Python's standard library.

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

Keep transcripts, drafts and analysis files private. The default output omits raw turns but can contain identifying words, route names and call numbers. Check all reviewer text before sharing. Hosting an agent can send files to its provider.

### Results on the synthetic clinic

Same 298 calls, flow and threshold of 0.10 for both offline runs.

| Measure | v1.0 CLI | v1.1 CLI and skills |
|---|---:|---:|
| Calls flagged | 96 | 63 |
| Planted gap calls found | 24 of 38 | 24 of 38 |
| False alarms | 72 | 39 |
| Call precision | 25.0% | 38.1% |
| Call recall | 63.2% | 63.2% |
| Flagged groups | 9 | 14 |
| Groups led by a planted gap | 3 | 4 |
| Ungrouped calls | 46 | 32 |

Fewer calls need inspection, but reviewers have more groups to consider. Both runs found examples of all three planted types. Detection of named-doctor requests fell from 9 of 12 to 5 of 12 as detection of lab reports rose from 7 of 13 to 12 of 13. The original reviewed demo and PDF retain their v1.0 results. The smaller synthetic library test found 4 of 12 gap calls in v1.1. Results on real traffic remain unknown.

### How the offline review works

1. Use the caller's words, giving extra weight to the first substantive turn. Fit TF-IDF weights on calls alone and group them by average linkage. Groups need at least three calls.
2. Flag groups whose best cosine similarity to a route is below 0.10. Raising `--threshold` flags more groups. Review the two best positive matches in `alternatives`, their similarity difference in `score_margin`, the fraction of calls matching any route in `matched_share`, and individual `route_votes`. A `weak_match` is a separate warning when at most half the calls independently support a matched route.
3. Rank flags by transfer signals, then volume. Explicit `ended_in_transfer` values take priority over agent wording. Wording provides hints only. Absent evidence cannot prove a call was resolved. Transfers never determine gap membership.
4. Check the ungrouped records too. Word overlap can miss paraphrases, rare requests and mixed-language calls. Treat draft YAML as a starting point for human review.

## Your inputs

**Transcripts.** Either a `.txt` file per call:

```text
CALLER: I need to change my appointment.
AGENT: Let me check the available times.
```

or a `.json` file per call with a `"transcript"` field in that same format. Only the
`CALLER:` lines are used to work out what people wanted. The `AGENT:` lines are used to
spot transfers.

**Flow.** A YAML list of what your agent already handles. `flowgap init` writes a commented
template. The most important field is `description`. Write it the way callers phrase the
request, since that's what calls are matched against.

```yaml
nodes:
  - id: book_appointment
    description: "book an appointment, see a doctor, schedule a visit"
    tools: ["check_doctor_availability", "book_appointment"]
```

Use 10–3,000 calls per batch, up to 32 MiB. The offline analyzer also accepts a ZIP of individual files, a CSV, a JSON array, JSONL, or text with calls separated by a line of three hyphens. Use a `transcript` field for structured input. For standalone skills, use JSON or simple YAML with inline tools. For evaluation with filename-keyed labels, supply a folder of individual call files.

## Compare proposed changes

From the source checkout, provide an original and revised flow and a folder of the same calls.

```bash
python -m flowgap analyze calls -f original.yaml -o before.json
python -m flowgap analyze calls -f revised.yaml -o after.json
python -m flowgap compare before.json after.json -o changes.json
```

Compare requires the same ordered calls, outcome evidence, engine and threshold. It reports newly matched, newly flagged and rerouted calls. Check the changed examples before rollout. The comparison simulates matching and cannot demonstrate resolution or savings.

## Commands

| Command | What it does |
|---|---|
| `flowgap init [dir]` | Creates `flow.yaml`, `transcripts/` and `.env` |
| `flowgap analyze [transcripts]` | Runs the pipeline and writes `analysis.json` |
| `flowgap report` | Shows the headline number and the ranked gaps (`--json` for scripts) |
| `flowgap specs` | Prints drafted nodes (`--gap N`), or writes them to a folder (`-o`) |
| `flowgap serve` | Serves aggregate counts over loopback on port 8000 |
| `flowgap eval` | Scores calls, groups and gap types with `-g data/ground_truth.json` |
| `flowgap compare before.json after.json` | Compares two offline runs |

## Optional features

Install the source with `python -m pip install -e .` to use the `flowgap` command and the local API. The API omits quotes, keywords, call maps, route names and drafted specs. Older dashboard clients needing these fields will require changes.

For the original semantic pipeline, install `python -m pip install -e ".[embeddings]"` and pass `--embeddings` with a calls folder. The first run may download MiniLM. This mode uses UMAP and HDBSCAN and a default threshold of 0.60. Its results can differ from the portable offline engine.

Only enable the following options for approved, de-identified data. Remote services can cost money. A key alone never enables them.

- Installing the `openai` extra and using `--embeddings --remote-embeddings` sends caller text and route descriptions to OpenAI. Set `OPENAI_API_KEY`.
- Installing the `gemini` extra and using `--embeddings --gemini` sends sample caller text for labels and node drafts. Set `GEMINI_API_KEY` and `FLOWGAP_GEMINI_MODEL`.

## Build and test

Use Python 3.10+ in a virtual environment at the repository root.

```bash
python -m pip install -e .
python scripts/build_skill.py
python agensi/build.py
python scripts/build_claude.py
python -m unittest discover -s tests -v
python -I -S agensi/test_package.py
python scripts/verify_release.py
```

Builds go to `dist/v1.1.0/`. The verification script compares each archive against the CLI and writes checksums. The build checks the synthetic transcript manifest. Keep real calls outside the repository. The [design notes](BUILD.md) and dashboard screenshots describe the original project.
