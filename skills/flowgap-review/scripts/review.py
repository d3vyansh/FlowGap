"""Generate a local, printable review of a FlowGap result. Python 3.10+."""
import argparse
import csv
import hashlib
import html
import json
from pathlib import Path

EMBEDDED = None


def asset(name):
    if EMBEDDED is not None:
        return EMBEDDED[name]
    return (Path(__file__).resolve().parents[1] / "assets" / name).read_text(encoding="utf-8")


STATES = {"review": "Review", "test": "Test", "covered": "Covered", "split": "Split"}
FIELDS = ("title", "state", "evidence", "owner", "change", "check")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prepare(data):
    require(isinstance(data, dict) and isinstance(data.get("metric"), dict)
            and isinstance(data.get("gaps"), list), "Expected FlowGap metric and gaps.")
    m = data["metric"]
    total = m.get("total_calls")
    require(type(total) is int and total > 0, "Expected a positive total_calls.")
    rows = []
    ids = set()
    for g in data["gaps"]:
        require(isinstance(g, dict), "Invalid gap entry.")
        cid, calls, transfers = (g.get(k) for k in ("cluster_id", "call_count", "transfer_count"))
        require(all(type(v) is int for v in (cid, calls, transfers))
                and 0 <= transfers <= calls <= total and calls > 0 and cid >= 0
                and cid not in ids, "Invalid counts or duplicate cluster ID.")
        ids.add(cid)
        rows.append(dict(id=cid, calls=calls, transfers=transfers))
    flagged = sum(r["calls"] for r in rows)
    require(flagged <= total and flagged == m.get("gap_calls") and len(rows) == m.get("n_gaps"),
            "Counts disagree with metric. Use one complete analysis file.")
    rows.sort(key=lambda r: (-r["transfers"], -r["calls"], r["id"]))
    return total, rows


def worksheet(data, rows):
    key = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    return dict(source=key, organization="Voice agent", context="", summary="", note="",
                groups={str(r["id"]):dict(title=f'Group {r["id"]}', state="review",
                        evidence="", owner="", change="", check="") for r in rows})


def validate(notes, base):
    require(isinstance(notes, dict) and notes.get("source") == base["source"],
            "Review belongs to a different analysis. Generate a fresh worksheet.")
    groups = notes.get("groups")
    require(isinstance(groups, dict) and groups.keys() == base["groups"].keys(),
            "Review must include exactly the source groups.")
    for k in ("organization", "context", "summary", "note"):
        require(isinstance(notes.get(k), str), f"Invalid {k}.")
    for cid, item in groups.items():
        require(isinstance(item, dict) and item.keys() == set(FIELDS)
                and all(isinstance(v, str) for v in item.values())
                and item["title"].strip() and item["state"] in STATES, f"Invalid group {cid}.")
        needed = {"review": (), "split": ("evidence", "change"), "covered": ("evidence",),
                  "test": FIELDS}[item["state"]]
        require(all(item[k].strip() for k in needed), f"Missing decision details for group {cid}.")


def cell(value):
    # Keep spreadsheet readers from evaluating reviewer text as a formula.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def render(total, rows, notes, demo):
    esc = html.escape
    org = esc(notes["organization"])
    tag = "Synthetic demo" if demo else "Internal review"
    flagged = sum(r["calls"] for r in rows)
    transfers = sum(r["transfers"] for r in rows)
    peak = max((r["calls"] for r in rows), default=1)
    tests = [r for r in rows if r["state"] == "test"]
    summary = notes["summary"] or (
        "Review the groups with the most transfer signals first. Check the existing routes before adding a new one."
        if rows else "No groups crossed the detection threshold. Spot-check unflagged calls before drawing conclusions.")
    css = asset("report.css")

    def page(num, title, body):
        return f"""<section><header><b><i></i> FlowGap</b><span>{org} &nbsp; / &nbsp; {tag}</span></header>
        <h1>{title}</h1>{body}<footer>FlowGap Review &nbsp; / &nbsp; {tag}<span>{num:02}</span></footer></section>"""

    def line(r):
        calls, count = r["calls"], r["transfers"]
        return f"""<tr><td><small>#{r['id']}</small> {esc(r['title'])}</td>
          <td><div class="bar" style="width:{100*calls/peak:.2f}%"><div style="width:{100*count/calls:.2f}%"></div></div></td>
          <td>{calls}</td><td>{count}</td><td>{count/calls:.0%}</td>
          <td><span class="{r['state']}">{STATES[r['state']]}</span></td></tr>"""

    def table(batch):
        return f"""<table><thead><tr><th>Caller request</th><th>Volume</th>
        <th>Calls</th><th>Signals</th><th>Rate</th><th>Decision</th></tr></thead>
        <tbody>{''.join(map(line, batch))}</tbody></table>
        <p class="key"><em></em> Transfer signal &nbsp; <em></em> No signal &nbsp; / &nbsp; Ranked by signals, then calls</p>"""

    body = f"""<p class="lead">{esc(summary)}</p>
    <div class="stats"><div><strong>{total:,}</strong>Calls analyzed</div>
    <div><strong>{flagged:,}</strong>Flagged ({flagged/total:.1%})</div>
    <div><strong>{transfers:,}</strong>Signals in flags</div>
    <div><strong>{len(tests)}</strong>Groups to test</div></div>
    <h2>Review queue</h2>{table(rows[:9]) if rows else '<p>No flagged groups.</p>'}
    <aside><b>How to read this</b><br>Flags are possible gaps. A signal means the call record or agent wording suggests a handoff.
    The rate is signals divided by calls in each group. Some transfers are appropriate.</aside>"""
    pages = [page(1, "Voice agent coverage", body)]
    for start in range(9, len(rows), 13):
        pages.append(page(len(pages)+1, "Review queue", table(rows[start:start+13])))
    for start in range(0, len(tests), 3):
        cards = ""
        for i, r in enumerate(tests[start:start+3], start+1):
            cards += f"""<article><div class="meta">TEST {i:02} &nbsp; / &nbsp; GROUP {r['id']} &nbsp; / &nbsp; {r['transfers']} OF {r['calls']} CALLS WITH SIGNALS</div>
            <h2>{esc(r['title'])}</h2><p>{esc(r['evidence'])}</p>
            <p><b>{esc(r['owner'])}</b> &nbsp; {esc(r['change'])}</p>
            <div class="check"><b>Pass when</b> &nbsp; {esc(r['check'])}</div></article>"""
        if start == 0 and notes["note"]:
            cards += f"<aside><b>Watch for missed requests</b><br>{esc(notes['note'])}</aside>"
        pages.append(page(len(pages)+1, "Routing tests", cards))
    if notes["context"] or (notes["note"] and not tests) or any(
            r["evidence"] and r["state"] != "test" for r in rows):
        extra = f"<p class='lead'>{esc(notes['context'])}</p>"
        if not tests:
            extra += f"<p>{esc(notes['note'])}</p>"
        decisions = [r for r in rows if r["state"] != "test" and r["evidence"]]
        for index, r in enumerate(decisions):
            if index and index % 6 == 0:
                pages.append(page(len(pages)+1, "Decision notes", extra))
                extra = ""
            extra += f"""<div class="reason"><b>#{r['id']} &nbsp; {esc(r['title'])}</b>
            <p>{esc(r['evidence'])} {esc(r['change'])}</p></div>"""
        pages.append(page(len(pages)+1, "Decision notes", extra))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
    <title>{org} | FlowGap Review</title><style>{css}</style><body>{''.join(pages)}</body></html>"""


def generate(source, review, dest):
    demo = source is None
    data = json.loads(asset("clinic.json")) if demo else read(source)
    total, rows = prepare(data)
    base = worksheet(data, rows)
    m = data["metric"]
    counts = [m.get(k) for k in ("confirmed_transfers", "explicit_no_transfer", "transfer_hints",
                                  "no_transfer_hint", "unknown_outcomes", "ungrouped_calls")]
    if all(type(n) is int and 0 <= n <= total for n in counts) and sum(counts[:5]) == total:
        yes, no, hints, silent, unknown, ungrouped = counts
        base["context"] = (f"Across all calls, {yes} transfers and {no} non-transfers were explicitly "
                           f"recorded. Wording suggested {hints} more transfers. Another {silent} calls "
                           f"had no transfer hint and {unknown} lacked clear evidence. "
                           f"{ungrouped} calls stayed outside the recurring groups.")
        weak = m.get("weak_match_groups")
        if type(weak) is int and 0 < weak <= total:
            base["context"] += (f" Check {weak} matched groups where at most half the individual "
                                "calls backed the chosen route. These are outside the flagged queue.")
    notes = json.loads(asset("decisions.json")) if demo else read(review) if review else base
    validate(notes, base)
    for r in rows:
        r.update(notes["groups"][str(r["id"])])
    report = render(total, rows, notes, demo or data.get("synthetic") is True)
    dest.mkdir(parents=True, exist_ok=True)
    if any((dest / f).exists() for f in ("report.html", "actions.csv", "review.json")):
        raise ValueError("Output already exists. Pick a new --out directory.")
    (dest / "report.html").write_text(report, encoding="utf-8")
    (dest / "review.json").write_text(json.dumps(notes, indent=2, ensure_ascii=False), encoding="utf-8")
    with (dest / "actions.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        keys = ("id", "calls", "transfers", *FIELDS)
        writer.writerow(keys)
        writer.writerows([cell(r[k]) for k in keys] for r in rows)
    print(f"{total} calls | {len(rows)} groups | {dest / 'report.html'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--analysis", type=Path)
    parser.add_argument("--review", type=Path, help="Completed review.json for this analysis")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.demo and args.review:
        parser.error("Use --analysis with --review.")
    try:
        generate(args.analysis, args.review, args.out)
    except (OSError, ValueError) as error:
        parser.error(str(error))
