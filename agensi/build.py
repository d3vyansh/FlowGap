"""Build the marketplace ZIP with three separately executable scripts."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PACKAGE = HERE / "flowgap-review"
REPORT = ROOT / "skills/flowgap-review"
TARGET = ROOT / "dist/v1.1.0/flowgap-review-agensi.zip"


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Reporter changed. Review the packaging rule for {before!r}.")
    return text.replace(before, after)


def reporter():
    """Inline only static dependencies, keeping the original renderer and validation."""
    script = (REPORT / "scripts/review.py").read_text(encoding="utf-8")
    assets = {}
    for name in ("clinic.json", "decisions.json", "report.css"):
        value = (REPORT / "assets" / name).read_text(encoding="utf-8")
        if name.endswith(".json"):
            value = json.dumps(json.loads(value), separators=(",", ":"), ensure_ascii=False)
        assets[name] = value
    return replace(script, "EMBEDDED = None", f"EMBEDDED = {assets!r}")


def build():
    # Keep the license terms, omitting only the public project link on this marketplace.
    terms = (ROOT / "LICENSE").read_text(encoding="utf-8")
    terms = replace(terms, " You may share links to the official project\n"
                    "and releases at https://github.com/d3vyansh/FlowGap.", "")
    entries = {
        "SKILL.md": (PACKAGE / "SKILL.md").read_text(encoding="utf-8"),
        "scripts/analyze.py": (ROOT / "analyzer/offline.py").read_text(encoding="utf-8"),
        "scripts/review.py": reporter(),
        "scripts/compare.py": (ROOT / "analyzer/compare.py").read_text(encoding="utf-8"),
        "LICENSE": terms,
    }
    for name, content in entries.items():
        if name.endswith(".py") and len(content.encode()) >= 20000:
            raise ValueError(f"Check {name} size.")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(TARGET, "w") as archive:
        for name, text in entries.items():
            if name.endswith(".py"):
                compile(text, name, "exec")
            archive.writestr(ZipInfo(name), text.encode("utf-8"), compress_type=ZIP_DEFLATED)
    print(TARGET)


if __name__ == "__main__":
    build()
