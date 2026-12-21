"""Build and smoke test the Claude edition of the standalone FlowGap skill."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "dist/v1.1.0/flowgap-review-agensi.zip"
TARGET = ROOT / "dist/v1.1.0/flowgap-review-claude.zip"
NAME = "flowgap-review"
FILES = {"SKILL.md", "LICENSE", "scripts/analyze.py", "scripts/review.py", "scripts/compare.py"}


def instructions(original):
    before, actions = original.split("Choose the input below.", 1)
    _, after = actions.split("Treat transcripts,", 1)
    return before + """Use Python 3.10+ with code execution and file creation enabled. Resolve ANALYZER as scripts/analyze.py and REPORTER as scripts/review.py and COMPARE as scripts/compare.py relative to this SKILL.md. Substitute their absolute paths in the commands below. Run the supplied files directly with python3, in a fresh writable working directory for each audit. The scripts use only the standard library. They need no package installs, API keys or network requests.

For uploaded call archives pass the ZIP itself to --calls. Do not run files from user uploads. Keep analysis.json separate from the final deliverables. Make the final HTML, CSV and review worksheet available as downloadable files in the chat. Use the environment's designated output folder if provided.

Treat transcripts,""" + after


def smoke_test(path):
    with tempfile.TemporaryDirectory(prefix="Claude smoke test ") as temp, ZipFile(path) as z:
        if set(z.namelist()) != {f"{NAME}/{f}" for f in FILES} or z.testzip() is not None:
            raise ValueError("Unexpected skill archive structure or invalid ZIP")
        z.extractall(temp)
        skill = Path(temp) / NAME
        if not (skill / "SKILL.md").read_text(encoding="utf-8").startswith(f"---\nname: {NAME}\n"):
            raise ValueError("Folder name and skill metadata must agree")
        work = Path(temp) / "new workspace"
        work.mkdir()

        def run(script, *args):
            subprocess.run([sys.executable, "-I", "-S", skill / "scripts" / script, *args],
                           cwd=work, check=True, timeout=60)

        run("analyze.py", "--example", "--out", "shop.json")
        shop = json.loads((work / "shop.json").read_text(encoding="utf-8"))
        if (shop["metric"]["gap_calls"], shop["metric"]["n_gaps"]) != (4, 1):
            raise ValueError("Shop example produced unexpected groups")
        run("review.py", "--analysis", "shop.json", "--out", "draft")
        run("review.py", "--analysis", "shop.json", "--review", "draft/review.json", "--out", "reviewed")
        run("review.py", "--demo", "--out", "clinic")
        run("analyze.py", "--calls", ROOT / "data/transcripts", "--flow", ROOT / "gen/intended_flow.yaml",
            "--out", "fresh.json")
        run("review.py", "--analysis", "fresh.json", "--out", "fresh")
        run("compare.py", "fresh.json", "fresh.json", "--out", "same.json")
        for folder in ("draft", "reviewed", "clinic", "fresh"):
            for filename in ("report.html", "review.json", "actions.csv"):
                if not (work / folder / filename).stat().st_size:
                    raise ValueError(f"Missing output in {folder}")
        print("Standalone tests passed")


def build():
    if not SOURCE.exists():
        raise SystemExit("Run python agensi/build.py first.")
    with ZipFile(SOURCE) as src:
        if set(src.namelist()) != FILES or src.testzip() is not None:
            raise ValueError("Check the Agensi archive before converting")
        items = {entry: src.read(entry) for entry in FILES}
    items["SKILL.md"] = instructions(items["SKILL.md"].decode()).encode()
    items["LICENSE"] = (ROOT / "LICENSE").read_text(encoding="utf-8").encode()
    with tempfile.TemporaryDirectory(dir=TARGET.parent) as work:
        path = Path(work) / TARGET.name
        with ZipFile(path, "w") as out:
            for filename, data in sorted(items.items()):
                out.writestr(ZipInfo(f"{NAME}/{filename}"), data, compress_type=ZIP_DEFLATED)
        smoke_test(path)
        path.replace(TARGET)
    print(TARGET)


if __name__ == "__main__":
    build()
