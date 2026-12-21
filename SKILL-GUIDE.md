# FlowGap Review 1.1

A free review skill for people building voice agents. No account, checkout or API key is required to generate reports. Using a hosted agent is optional and subject to its own terms.

The [FlowGap Free Use License](LICENSE) permits private installation and use.
Share the [official project link](https://github.com/d3vyansh/FlowGap).
Redistribution and resale require written permission. Keep your installed skill out of public commits.

## See the result

Extract the ZIP. Open `sample/v1.1/report.html` for the latest reviewed run with 63 flagged calls across 14 groups. The original `sample/report.html`, `--demo` and PDF show the v1.0 run with 96 flags across nine groups. The queue ranks groups by handoff signals. The next pages propose routing tests and explain which flags overlap with existing routes. The example uses a fixed, aggregate snapshot of 298 synthetic calls. The [FlowGap source](https://github.com/d3vyansh/FlowGap) includes the original synthetic transcripts.

## Run without an agent

Open PowerShell in the extracted folder. On Windows with Python 3.11 run

```powershell
py -3.11 flowgap-review/scripts/review.py --demo --out demo
Invoke-Item .\demo\report.html
```

On macOS or Linux use `python3` instead of `py -3.11` and open the HTML in a browser. The reporter requires Python 3.10+ and no packages. Choose a fresh output folder on each run.

For your own data, use a complete FlowGap analysis file. The two example commands below assume it is next to this guide. Run the first, edit draft/review.json using [the review guide](flowgap-review/references/review.md), then run the second.

```powershell
py -3.11 flowgap-review/scripts/review.py --analysis analysis.json --out draft
py -3.11 flowgap-review/scripts/review.py --analysis analysis.json --review draft/review.json --out reviewed
```

The draft uses neutral group numbers. Compare each ID with the analysis and your intended routes before naming it. The completed report includes your notes and a CSV for tracking actions. Print the HTML on A4 with background graphics enabled and browser headers disabled to save a PDF. Check page breaks before sharing.

## Use with an agent

Copy the entire `flowgap-review` folder into one of the following directories and start a new session. The agent needs access to Python 3.10+ and a writable folder.

| Host | Directory | Demo prompt |
|---|---|---|
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/` (`%USERPROFILE%\.agents\skills` on Windows) | `Use $flowgap-review to run the clinic demo.` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` | `/flowgap-review Run the clinic demo.` |
| [GitHub Copilot in VS Code](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | Your project's `.github/skills/` | `Use flowgap-review to run the clinic demo.` |

For Claude, choose the separate [Claude ZIP](https://github.com/d3vyansh/FlowGap/releases/download/v1.1.0/flowgap-review-claude.zip) in the skill upload dialog with code execution enabled. Keep the ZIP intact. Ask “Use FlowGap Review to run the live synthetic shop example, then return a report and a CSV.” Use only de-identified data in hosted tools.

For example, try these in Codex.

- “Use $flowgap-review to run the synthetic clinic demo and explain which transfer to test first.”
- “Use $flowgap-review on analysis.json and flow.yaml. Check the flagged groups against our existing routes and give me a report and a QA backlog.”

## Run the analyzer without installing anything

Use Python 3.10+ in the extracted kit. These commands need no network or packages.

```powershell
py -3.11 flowgap-review/scripts/analyze.py --calls offline/data/transcripts --flow offline/gen/intended_flow.yaml --out fresh.json
py -3.11 flowgap-review/scripts/review.py --analysis fresh.json --out fresh-report
Invoke-Item .\fresh-report\report.html
```

The fresh draft uses neutral group IDs. Group names and decisions in the reviewed sample came from checking synthetic labels. A weak match means at most half of the calls supported the chosen route individually. Inspect these and the ungrouped calls separately. Keep all analysis files private.

To test a proposed change, run the analyzer on the same ordered calls with a revised flow and save `after.json`. Run `py -3.11 flowgap-review/scripts/compare.py fresh.json after.json --out changes.json`. Check any newly flagged, newly matched or rerouted calls. Only the simulated routing changed.

## Use the CLI and evaluate synthetic calls

The ZIP includes a separate offline analyzer, 298 synthetic transcripts and the demo clinic's flow. From the folder containing this guide run the following in PowerShell. Only the initial dependency install needs internet access.

```powershell
Set-Location offline
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-offline.txt
.\.venv\Scripts\python.exe -m flowgap analyze data/transcripts -f gen/intended_flow.yaml --offline -o ..\analysis.json
.\.venv\Scripts\python.exe -m flowgap eval ..\analysis.json -g data/ground_truth.json
Set-Location ..
```

Use the draft command above to review the new analysis. The CLI and skill use the same offline engine. Evaluation scores individual calls, flagged groups and planted gap types separately. Of the 63 flags, 24 were planted gaps and 39 were false alarms. A further 14 planted gaps went undetected.

For your own project, from the offline folder run `.\.venv\Scripts\python.exe -m flowgap init my-agent`. Edit my-agent/flow.yaml. Put 10 to 3,000 UTF-8 text files with unique names in my-agent/transcripts. Use one file per call. For example

```text
CALLER: Can I change my delivery date?
AGENT: Let me connect you to the delivery team.
```

Run `.\.venv\Scripts\python.exe -m flowgap analyze my-agent/transcripts -f my-agent/flow.yaml --offline -o ..\my-analysis.json`. Return to the guide's folder and use my-analysis.json in the draft and review commands. Use a different output name for each run.

The offline analyzer groups similar words. It can miss paraphrases, mix unrelated requests and overlook rare issues. The full project's model-based mode and web server require additional dependencies outside this kit. The reporter never contacts an API. The agent you use may process what it reads remotely. Keep real logs and analysis files private, and inspect reviewer text before sharing.
