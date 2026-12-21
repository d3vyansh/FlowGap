"""Build a free, self-contained FlowGap Review archive from an explicit file list."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/flowgap-review"
FILES = ("SKILL.md", "agents/openai.yaml", "assets/report.css", "assets/clinic.json",
         "assets/decisions.json", "scripts/review.py", "references/review.md")
SOURCE = ("requirements-offline.txt", "gen/intended_flow.yaml", "flowgap/templates/flow.yaml",
          "flowgap/__init__.py", "flowgap/__main__.py", "flowgap/cli.py",
          "eval/__init__.py", "eval/evaluate.py")
MODULES = "__init__ cluster compare embed gaps graph label llm nodegen offline parse run".split()
DEMO_DIGEST = "333450dcc2f1dfba4703afbbe035439d6f93aa2ff62bb03417b59b483c0ec85a"


def synthetic_files():
    """Only distribute the exact synthetic dataset, even if other logs are present."""
    truth = "data/ground_truth.json"
    labels = json.loads((ROOT / truth).read_bytes())
    if len(labels) != 298 or not all(re.fullmatch(r"batch_[0-9]{3}", k) for k in labels):
        raise ValueError("Unexpected demo manifest")
    names = [truth] + [f"data/transcripts/{key}.json" for key in sorted(labels)]
    files = {f"offline/{name}": (ROOT / name).read_bytes() for name in names}
    canonical = json.dumps([json.loads(b) for b in files.values()], sort_keys=True)
    if hashlib.sha256(canonical.encode()).hexdigest() != DEMO_DIGEST:
        raise ValueError("Synthetic data changed. Refusing to package unverified transcripts.")
    return files


def write_archive(target, contents):
    with ZipFile(target, "w") as archive:
        for name, data in contents.items():
            # Git for Windows may change line endings on checkout.
            if not name.endswith((".pdf", ".csv")):
                data = data.replace(b"\r\n", b"\n")
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    print(target)


def reviewed_example(folder, dataset):
    # Run only the verified, allowlisted demo records, even when the user's folder contains other calls.
    calls = folder / "calls"
    calls.mkdir()
    for name, payload in dataset.items():
        if name.startswith("offline/data/transcripts/"):
            (calls / Path(name).name).write_bytes(payload)
    result = folder / "fresh.json"
    subprocess.run([sys.executable, "-I", "-S", ROOT / "analyzer/offline.py", "--calls", calls,
                    "--flow", ROOT / "gen/intended_flow.yaml", "--out", result], check=True)
    data = json.loads(result.read_bytes())
    mapping = json.dumps(data["call_cluster_map"], sort_keys=True).encode()
    if hashlib.sha256(mapping).hexdigest() != "2b1764b52099d07b453ef2952cd05769a2b5c8cd94e2754ec334355a60af2a23":
        raise ValueError("The demo groups changed. Review the new assignments before packaging.")
    snapshot = dict(synthetic=True, metric=data["metric"], gaps=[
        {k: g[k] for k in ("cluster_id", "call_count", "transfer_count")} for g in data["gaps"]])
    preview = folder / "v1.1"
    preview.mkdir()
    source = preview / "counts.json"
    source.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    subprocess.run([sys.executable, "-I", "-S", SKILL / "scripts/review.py", "--analysis", source,
                    "--review", ROOT / "scripts/clinic-review-1.1.json", "--out", preview], check=True)
    return {f"sample/v1.1/{name}": (preview / name).read_bytes()
            for name in ("report.html", "review.json", "actions.csv", "counts.json")}


def build():
    target = ROOT / "dist/v1.1.0/flowgap-review-1.1.0.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-I", "-S", str(SKILL / "scripts/review.py"),
                        "--demo", "--out", tmp], check=True)
        entries = {f"flowgap-review/{f}": SKILL / f for f in FILES}
        entries["flowgap-review/LICENSE"] = ROOT / "LICENSE"
        entries["flowgap-review/scripts/analyze.py"] = ROOT / "analyzer/offline.py"
        entries["flowgap-review/scripts/compare.py"] = ROOT / "analyzer/compare.py"
        entries["LICENSE"] = ROOT / "LICENSE"
        entries.update({f"offline/{f}": ROOT / f for f in SOURCE})
        entries.update({f"offline/analyzer/{m}.py": ROOT / f"analyzer/{m}.py" for m in MODULES})
        entries.update({"START-HERE.md": ROOT / "SKILL-GUIDE.md",
                        "sample/report.html": folder / "report.html",
                        "sample/actions.csv": folder / "actions.csv",
                        "sample/flowgap-sample.pdf": ROOT / "output/pdf/flowgap-sample.pdf"})
        contents = {name: path.read_bytes() for name, path in entries.items()}
        dataset = synthetic_files()
        contents.update(dataset)
        contents.update(reviewed_example(folder, dataset))
        write_archive(target, contents)
        # Hosted skill importers expect one top-level folder containing SKILL.md.
        write_archive(target.with_name("flowgap-review-skill.zip"),
                      {n: b for n, b in contents.items() if n.startswith("flowgap-review/")})


if __name__ == "__main__":
    build()
