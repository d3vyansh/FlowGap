"""FlowGap offline voice agent audit. Requires only Python 3.10+."""
import argparse
from array import array
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from math import log, sqrt
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

VERSION = "1.1.0"
MAX_CALLS = 3000
MAX_BYTES = 32 * 1024 * 1024
UTILITY = {"greeting", "intent_classification", "anything_else", "transfer_to_human"}
STOP = set("""
a about above across after again against all almost alone along already also although always
am among an and another any anyone anything anywhere are around as at back be became because
become been before being below between both but by can cannot could did do does doing done down
during each either else elsewhere enough even ever every everyone everything few first for from
further get give go had has have having he her here hers herself him himself his how i if in
into is it its itself just last less made many may me might more most much must my myself
neither never next no none nor not nothing now of off often on once one only or other others
our ours ourselves out over own part please put rather same see seem several she should since
so some someone something sometimes still such than that the their them themselves then there
these they this those through thus to too two under until up us very was we well were what
when where whether which while who whom why will with within without would you your yours yourself
hello hi good morning thank thanks okay yeah calling want need like right
anyway beforehand call de due find front full least mine name re somehow sometime somewhere
take yet three four five six seven eight nine ten eleven twelve twenty thirty hundred
uh um umm oh sure great bye alright help regarding information know yes ll ve tell actually
na sir madam namaste ji haan ha nahi hai hain mujhe mera meri mere main apna ki ka ke se
ko mai mein hoon toh tho ek chahta chahti woh tha thi pe kar ye yeh theek shukriya accha
aur ho gaya bhi sakta sakti chahiye karna karni liye kya karne kindly ok number afternoon
evening really perfect much fine ma something wonderful absolutely done exactly appreciate thankyou
""".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_text(path, limit=MAX_BYTES):
    require(path.is_file() and path.stat().st_size <= limit, "Missing or oversized file.")
    return path.read_text(encoding="utf-8-sig")


def simple_nodes(text):
    """Restricted YAML for common FlowGap files. Reject unsupported node syntax."""
    nodes = []
    inside = False
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace() and not line.startswith("-"):
            inside = bool(re.fullmatch(r"nodes:\s*(?:#.*)?", line))
            continue
        if not inside:
            continue
        entry = line.strip()
        if entry.startswith("- "):
            nodes.append({})
            entry = entry[2:].strip()
        key, _, value = entry.partition(":")
        msg = "Use JSON nodes for complex YAML. Supported fields are id, description and inline tools."
        require(nodes and key in {"id", "description", "tools"} and key not in nodes[-1], msg)
        value = value.strip()
        if value.startswith(('"', '[')):
            decoded, end = json.JSONDecoder().raw_decode(value)
            tail = value[end:].strip()
            require(not tail or tail.startswith("#"), msg)
            value = decoded
        elif value.startswith("'"):
            match = re.fullmatch(r"'((?:[^']|'')*)'\s*(?:#.*)?", value)
            require(match, msg)
            value = match[1].replace("''", "'")
        else:
            value = value.split(" #")[0].strip()
            require(value and value[0] not in "|>&*!{", msg)
        nodes[-1][key] = value
    return nodes


def routes(path):
    text = read_text(path, 1024 * 1024).strip()
    if text.startswith(("{", "[")):
        parsed = json.loads(text)
        nodes = parsed.get("nodes") if isinstance(parsed, dict) else parsed
    else:
        nodes = simple_nodes(text)
    return route_texts(nodes)


def route_texts(nodes):
    require(isinstance(nodes, list), "Supply a nodes list in the flow.")
    result = {}
    for node in nodes:
        require(isinstance(node, dict), "Each route needs an id.")
        name = node.get("id")
        require(isinstance(name, str) and name.strip() and name not in result, "Use unique route IDs.")
        if name in UTILITY:
            continue
        desc, tools = node.get("description", ""), node.get("tools", [])
        require(isinstance(desc, str) and isinstance(tools, list) and
                all(isinstance(t, str) for t in tools), "Expected description text and a tools list.")
        parts = [desc.strip() or name.replace("_", " "), *(t.replace("_", " ") for t in tools)]
        result[name] = " ".join(parts)
    require(result, "Provide at least one non-utility route. Convert complex YAML to JSON.")
    return result


def records(path):
    """Yield in sorted filename order or input row order. Never extract an archive."""
    def single(name, raw):
        text = raw.decode("utf-8-sig")
        return json.loads(text) if name.lower().endswith(".json") else {"transcript": text}

    if path.is_dir():
        size = 0
        for file in batch_files(path):
            size += file.stat().st_size
            require(size <= MAX_BYTES, "Split input into batches of at most 32 MiB.")
            yield single(file.name, file.read_bytes())
    elif path.suffix.lower() == ".zip":
        require(path.stat().st_size <= MAX_BYTES, "ZIP exceeds 32 MiB.")
        with ZipFile(path) as z:
            files = [f for f in z.infolist() if f.filename.lower().endswith((".txt", ".json"))
                     and "__MACOSX" not in f.filename and not Path(f.filename).name.startswith(".")]
            require(sum(f.file_size for f in files) <= MAX_BYTES, "Expanded text exceeds 32 MiB.")
            for file in sorted(files, key=lambda f: f.filename):
                require(not file.flag_bits & 1, "Use unencrypted input.")
                yield single(file.filename, z.read(file))
    else:
        text = read_text(path)
        if path.suffix.lower() == ".txt":
            for section in re.split(r"(?m)^[ \t]*---[ \t]*$", text):
                if section.strip():
                    yield {"transcript": section}
        elif path.suffix.lower() == ".csv":
            yield from csv.DictReader(io.StringIO(text, newline=""))
        elif path.suffix.lower() == ".jsonl":
            for line in text.splitlines():
                if line.strip():
                    yield json.loads(line)
        else:
            rows = json.loads(text)
            require(isinstance(rows, list), "Supply a JSON array of call objects.")
            yield from rows


def transfer_status(flag, turns, number="?"):
    """An explicit outcome wins. Conversation wording provides only a hint."""
    if flag is not None and flag != "":
        value = str(flag).strip().lower()
        require(value in {"true", "false", "1", "0"}, f"Bad transfer flag in call {number}.")
        return "confirmed" if value in {"true", "1"} else "denied"
    for line in reversed(turns[-2:]):
        line = line.lower().replace("’", "'")
        if not re.search(r"\b(transfer(?:ring|red)?|connect(?:ing)? you|put you through|hand you over)\b", line):
            continue
        if re.search(r"\b(no|never|not|cannot|unable|if|would|could|can|should|may|failed)\b|n't\b|\?", line):
            return "unknown"
        if re.search(r"\b(transfer(?:ring|red)? (?:you|this call)|connect(?:ing)? you|put you through|hand you over)\b", line):
            return "hint"
    return "unknown" if not turns else "no_hint"


def words(text):
    text = re.sub(r"\S+@\S+|https?://\S+", " ", text)
    tokens = re.findall(r"\b[^\W\d_]{2,}\b", text.lower())
    return [w[:-1] if len(w)>4 and w.endswith("s") and not w.endswith(("ss","us","is")) else w
            for w in tokens if w not in STOP]


def parse(row, number):
    require(isinstance(row, dict) and isinstance(row.get("transcript"), str),
            f"Call {number} needs a transcript string.")
    caller, agent = [], []
    for line in row["transcript"].splitlines():
        role, _, body = line.partition(":")
        body = body.strip()
        if not body or body == "[generation failed]":
            continue
        if role.strip().lower() == "caller":
            caller.append(body)
        if role.strip().lower() == "agent":
            agent.append(body.lower())
    require(caller, f"Call {number} has no CALLER: text.")
    # Keep later context but emphasize the first informative request over small talk.
    parts = []
    for turn in caller:
        # Limit the impact of introductions and contact details on intent clusters.
        cleaned = re.sub(r"\b(?:Dr\.\s+)?[A-Z][a-z]+\s+[A-Z][a-z]+\b", " ", turn)
        terms = words(cleaned)
        if terms:
            parts.append(terms)
    if not parts:
        parts = [words(" ".join(caller))]
    return parts[0]*3 + [w for part in parts[1:] for w in part], transfer_status(row.get("ended_in_transfer"), agent, number), bool(agent)


def unit(vector):
    scale = sqrt(sum(x*x for x in vector.values())) or 1
    return {word: value / scale for word, value in vector.items()}


def tfidf(texts, routes):
    """Only calls set the vocabulary and weights. Editing routes cannot regroup calls."""
    counts = [Counter(text) for text in texts]
    df, freq = Counter(), Counter()
    for row in counts:
        df.update(row.keys())
        freq.update(row)
    vocab = {w for w, _ in freq.most_common(12000)}
    def encode(row, route=False):
        return unit({w: (1 + log(n)) * (1 + log((1 + len(texts)) / (1 + df[w])))
                     for w, n in row.items() if route or w in vocab})
    return [encode(row) for row in counts] + [encode(Counter(words(t)), True) for t in routes]


def cluster(vectors):
    """Average linkage on cosine similarities, using a reciprocal nearest-neighbor chain."""
    live = {i: [i] for i, v in enumerate(vectors) if v}
    scores = {i: array("d", [0]) * len(vectors) for i in live}
    postings = defaultdict(list)
    for i in live:
        for term, weight in vectors[i].items():
            for j, prev in postings[term]:
                scores[i][j] += weight * prev
                scores[j][i] = scores[i][j]
            postings[term].append((i, weight))

    groups, chain = [], []
    while live:
        if not chain:
            chain.append(next(iter(live)))
        a = chain[-1]
        # A tie with the predecessor must close the chain, not create a cycle.
        b = chain[-2] if len(chain) > 1 else a
        best = scores[a][b]
        for j in live:
            if scores[a][j] > best:
                b, best = j, scores[a][j]
        if best <= 0.09:
            # Future averages cannot exceed the best remaining similarity.
            members = live.pop(a)
            if len(members) >= 3:
                groups.append(sorted(members))
            chain.pop()
        elif len(chain) < 2 or b != chain[-2]:
            chain.append(b)
        else:
            left, right = live.pop(a), live.pop(b)
            for j in live:
                score = (len(left)*scores[a][j] + len(right)*scores[b][j]) / (len(left)+len(right))
                scores[j][a] = scores[a][j] = score
            live[a] = left + right
            del chain[-2:]
    return sorted(groups)


def outcomes(signals):
    counts = Counter(signals)
    return dict(transfer_count=counts["confirmed"]+counts["hint"],
                confirmed_transfers=counts["confirmed"], transfer_hints=counts["hint"],
                explicit_no_transfer=counts["denied"], unknown_outcomes=counts["unknown"],
                no_transfer_hint=counts["no_hint"])


def analyze(rows, nodes, threshold):
    require(0 <= threshold <= 1, "Invalid similarity threshold.")
    digest = hashlib.sha256()
    texts, signals, agents = [], [], []
    for i, row in enumerate(rows, 1):
        require(i <= MAX_CALLS, "Split calls into batches of up to 3,000.")
        body, signal, has_agent = parse(row, i)
        digest.update(json.dumps([row["transcript"], signal]).encode()+b"\n")
        texts.append(body)
        signals.append(signal)
        agents.append(has_agent)
    n = len(texts)
    require(n >= 10, f"Found {n} calls. Need at least 10.")
    vectors = tfidf(texts, nodes.values())
    require(any(vectors[:n]), "No usable caller vocabulary. Check the transcripts.")
    require(all(vectors[n:]), "Add descriptive words to every route.")
    groups = cluster(vectors[:n])
    assignment = dict.fromkeys(map(str, range(1, n+1)), -1)
    findings = []
    for cid, members in enumerate(groups, 1):
        center, support = Counter(), Counter()
        for idx in members:
            assignment[str(idx+1)] = cid
            center.update(vectors[idx])
            support.update(vectors[idx].keys())
        center = unit(center)
        scores = {name: sum(center.get(w, 0)*v for w, v in vec.items())
                  for name, vec in zip(nodes, vectors[n:])}
        ranked = sorted(scores, key=scores.get, reverse=True)
        match = ranked[0]
        votes = Counter()
        for j in members:
            individual = {name:sum(vectors[j].get(w, 0)*v for w,v in vec.items())
                          for name,vec in zip(nodes, vectors[n:])}
            best = max(individual, key=individual.get)
            if individual[best] >= threshold and individual[best] > 0:
                votes[best] += 1
        # No raw caller turns or filenames in the output. Keywords are still private.
        terms = [w for w in sorted(center, key=lambda w: (-center[w], w))
                 if support[w] >= 2 and w.isalpha() and 3 <= len(w) <= 30][:5]
        stats = outcomes(signals[j] for j in members)
        transfers = stats["transfer_count"]
        findings.append(dict(cluster_id=cid, call_count=len(members), **stats,
                             transfer_rate=transfers/len(members), keywords=terms,
                             intent_name="_".join(terms[:3]) or f"group_{cid}",
                             best_flow_match=match if scores[match] else None,
                             max_flow_similarity=round(scores[match], 5),
                             score_margin=(round(scores[match]-scores[ranked[1]], 5)
                                           if len(ranked)>1 else None),
                             matched_share=round(sum(votes.values())/len(members), 5),
                             alternatives=[dict(route=k, similarity=round(scores[k], 5))
                                           for k in ranked[:2] if scores[k] > 0],
                             route_votes=dict(votes), matched_calls=sum(votes.values()),
                             weak_match=scores[match] >= threshold and votes[match]*2 <= len(members),
                             flagged=scores[match] < threshold))
    gaps = sorted((r for r in findings if r["flagged"]), key=lambda r: (-r["transfer_count"], -r["call_count"]))
    flagged = sum(g["call_count"] for g in gaps)
    counts = outcomes(signals)
    metric = dict(total_calls=n, gap_calls=flagged, gap_rate=flagged/n, n_gaps=len(gaps),
                  total_transfers=counts.pop("transfer_count"), **counts,
                  ungrouped_calls=list(assignment.values()).count(-1),
                  weak_match_groups=sum(g["weak_match"] for g in findings),
                  calls_without_agent=n-sum(agents))
    return dict(engine_version=VERSION, batch_id=digest.hexdigest(), method="tfidf-average-linkage", threshold=threshold, metric=metric, gaps=gaps,
                groups=findings, call_cluster_map=assignment, outcome_by_call=signals)


def batch_files(path):
    files = sorted(p for p in path.iterdir() if p.is_file() and not p.is_symlink()
                   and p.suffix.lower() in (".txt", ".json"))
    require(len({p.stem for p in files}) == len(files), "Use unique filenames for calls.")
    return sorted(files, key=lambda p: p.stem)


def source_key(names):
    return hashlib.sha256(json.dumps(list(names)).encode()).hexdigest()


def audit(path, nodes, threshold):
    result = analyze(records(path), nodes, threshold)
    if path.is_dir():
        result["source_key"] = source_key(p.stem for p in batch_files(path))
    return result


def example():
    """A small live clustering exercise with one missing route and two covered routes."""
    nodes = {"track_order": "track shipment delivery parcel",
             "change_address": "change delivery address"}
    rows = []
    for noun in ("today", "now", "again", "please"):
        for goal, reply in (("track shipment parcel", "Here is your tracking update."),
                            ("change address", "Which address?"),
                            ("replace broken headphones", "Let me connect you to support.")):
            rows.append({"transcript": f"CALLER: {goal} {noun}\nAGENT: {reply}"})
    return rows, nodes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--calls", type=Path)
    source.add_argument("--example", action="store_true")
    parser.add_argument("--flow", type=Path)
    parser.add_argument("--threshold", type=float, default=0.10)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        require(0 <= args.threshold <= 1, "Threshold must be between zero and one.")
        require(not args.out.exists(), "Output exists. Choose a fresh analysis path.")
        require(bool(args.flow) == bool(args.calls), "Pair --calls with --flow, or use --example alone.")
        if args.calls:
            require(not args.calls.is_dir() or args.flow.resolve().parent != args.calls.resolve(),
                    "Keep the flow file outside the calls folder.")
            require(not args.calls.is_dir() or args.out.resolve().parent != args.calls.resolve(),
                    "Write the output outside the calls folder.")
        result = (analyze(*example(), args.threshold) if args.example
                  else audit(args.calls, routes(args.flow), args.threshold))
        result["synthetic"] = args.example
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps(result["metric"]))
    except (OSError, ValueError, BadZipFile, csv.Error, NotImplementedError) as exc:
        parser.error(str(exc))
