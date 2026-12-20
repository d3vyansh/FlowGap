# FlowGap Review 1.0

A free review skill for people building voice agents. No account, checkout or API key is required to generate reports. Using a hosted agent is optional and subject to its own terms.

The [FlowGap Free Use License](LICENSE) permits private installation and use.
Share the [official release link](https://github.com/d3vyansh/FlowGap/releases/tag/v1.0.0).
Redistribution and resale require written permission. Keep your installed skill out of public commits.

## See the result

Extract the ZIP. Open `sample/report.html` or the included PDF. The queue ranks groups by handoff signals. The next pages propose routing tests and explain which flags overlap with existing routes. The example uses a fixed, aggregate snapshot of 298 synthetic calls. The [FlowGap source](https://github.com/d3vyansh/FlowGap) includes the original synthetic transcripts.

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

For [Claude.ai](https://support.claude.com/en/articles/12512180-use-skills-in-claude), enable code execution and upload the separate [skill-only ZIP](https://github.com/d3vyansh/FlowGap/releases/download/v1.0.0/flowgap-review-skill.zip) under Plugins → Add → Upload plugin. In older layouts use Customize → Skills. Enable the skill and ask “Use FlowGap Review to run the clinic demo.” Keep real transcripts on your machine.

For example, try these in Codex.

- “Use $flowgap-review to run the synthetic clinic demo and explain which transfer to test first.”
- “Use $flowgap-review on analysis.json and flow.yaml. Check the flagged groups against our existing routes and give me a report and a QA backlog.”

## Start from raw calls

The ZIP includes a separate offline analyzer, 298 synthetic transcripts and the demo clinic's flow. From the folder containing this guide run the following in PowerShell. Only the initial dependency install needs internet access.

```powershell
Set-Location offline
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-offline.txt
.\.venv\Scripts\python.exe -m flowgap analyze data/transcripts -f gen/intended_flow.yaml --offline -o ..\analysis.json
.\.venv\Scripts\python.exe -m flowgap eval ..\analysis.json -g data/ground_truth.json
Set-Location ..
```

Use the draft command above to review the new analysis. Results may vary by dependency version. The PDF uses the fixed demo run. The evaluation compares the most common request in each flagged group with the planted gaps. Only use it with demo calls.

For your own project, from the offline folder run `.\.venv\Scripts\python.exe -m flowgap init my-agent`. Edit my-agent/flow.yaml. Put 10 to 3,000 UTF-8 text files with unique names in my-agent/transcripts. Use one file per call. For example

```text
CALLER: Can I change my delivery date?
AGENT: Let me connect you to the delivery team.
```

Run `.\.venv\Scripts\python.exe -m flowgap analyze my-agent/transcripts -f my-agent/flow.yaml --offline -o ..\my-analysis.json`. Return to the guide's folder and use my-analysis.json in the draft and review commands. Use a different output name for each run.

The offline analyzer groups similar words. It can miss paraphrases, mix unrelated requests and overlook rare issues. The full project's model-based mode and web server require additional dependencies outside this kit. The reporter never contacts an API. The agent you use may process what it reads remotely. Keep real logs and analysis files private, and inspect reviewer text before sharing.
