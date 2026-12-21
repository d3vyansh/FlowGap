"""Verify the four local archives against the CLI, then write checksums."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist/v1.1.0"
PACKAGES = ("1.1.0", "skill", "claude", "agensi")


def run():
    checksums = []
    with tempfile.TemporaryDirectory(prefix="FlowGap release ") as tmp:
        work = Path(tmp)
        cli = work / "cli.json"
        calls = ROOT / "data/transcripts"
        flow = ROOT / "gen/intended_flow.yaml"
        subprocess.run([sys.executable, "-m", "flowgap", "analyze", calls, "-f", flow, "-o", cli],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        reference = json.loads(cli.read_bytes())
        expected = {k:v for k,v in reference.items() if k not in ("graph", "cluster_labels")}
        for gap in expected["gaps"]:
            gap.pop("node_spec")
        for edition in PACKAGES:
            path = DIST / f"flowgap-review-{edition}.zip"
            folder = work / edition
            folder.mkdir()
            prefix = "" if edition == "agensi" else "flowgap-review/"
            with ZipFile(path) as z:
                if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
                    raise ValueError(f"Invalid archive {edition}")
                if edition == "1.1.0":
                    sample = json.loads(z.read("sample/v1.1/counts.json"))
                    if sample["metric"] != reference["metric"]:
                        raise ValueError("Sample does not match the CLI")
                for name in ("analyze.py", "compare.py", "review.py"):
                    (folder / name).write_bytes(z.read(prefix + "scripts/" + name))
                if edition in ("1.1.0", "skill"):
                    assets = folder / "assets"
                    assets.mkdir()
                    (assets / "report.css").write_bytes(z.read(prefix + "assets/report.css"))
            scripts = folder / "scripts"
            scripts.mkdir()
            for file in folder.glob("*.py"):
                file.rename(scripts / file.name)

            def execute(script, *args):
                subprocess.run([sys.executable, "-I", "-S", scripts / script, *args],
                               check=True, cwd=folder, timeout=60, stdout=subprocess.DEVNULL)

            execute("analyze.py", "--calls", calls, "--flow", flow, "--out", "before.json")
            result = json.loads((folder / "before.json").read_bytes())
            if result.pop("synthetic") or result != expected:
                raise ValueError(f"{edition} disagrees with the CLI")
            execute("review.py", "--analysis", "before.json", "--out", "draft")
            html = (folder / "draft/report.html").read_text(encoding="utf-8")
            if "Check 8 matched groups" not in html or "CALLER:" in html:
                raise ValueError("Check report evidence and privacy")
            revised = flow.read_text(encoding="utf-8").replace(
                "nodes:\n", "nodes:\n  - id: lab_reports\n    description: lab test report results\n", 1)
            (folder / "revised.yaml").write_text(revised, encoding="utf-8")
            execute("analyze.py", "--calls", calls, "--flow", "revised.yaml", "--out", "after.json")
            execute("compare.py", "before.json", "after.json", "--out", "changes.json")
            changes = json.loads((folder / "changes.json").read_bytes())
            if not changes["counts"]["newly_matched"] or changes["counts"]["newly_flagged"]:
                raise ValueError("Unexpected comparison results")
            print(edition, "matches CLI.", changes["counts"])
            checksums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    (DIST / "SHA256SUMS.txt").write_bytes("".join(checksums).encode("ascii"))


if __name__ == "__main__":
    run()
