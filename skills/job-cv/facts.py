#!/usr/bin/env python3
"""One facts file with its history: what is true now, what it replaced, and who was told the old version.

    python3 facts.py add --topic "merchants signed" --claim "Sourced 200 merchants" --source "CRM export, 12 Dec"
    python3 facts.py correct FACT_ID --claim "Sourced 180 merchants" --source "confirmed by the person, 30 Dec"
    python3 facts.py withdraw FACT_ID --why "never happened"
    python3 facts.py check                                  # missing sources, two live versions of one topic
    python3 facts.py affected --file jobsearch/pipeline.json [--id FACT_ID]    # applications sent with an old version
    python3 facts.py export --out EVIDENCE.md               # what CVs, letters and answers are built from

FACTS.json holds {id, topic, claim, status: live | superseded | withdrawn, source, date, replaces, was}. A fact is
never edited or deleted: correcting one adds the new version and keeps the old one, marked. The export lists live
facts by topic and marks old ones SUPERSEDED, so truth_check.py refuses them everywhere. It keeps the older
files' place: move their facts in once, then stop editing EVIDENCE.md by hand.
"""

import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cvtext import numbers  # noqa: E402

SMALL = set("the and for with that this from was were has have had are into over per who his her their our its".split())


def words(s):
    return {w for w in re.findall(r"[a-z][a-z0-9+#-]{2,}", str(s).lower()) if w not in SMALL}


def load(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(path, facts):
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(facts, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(path + ".tmp", path)


def topic_key(s):
    return " ".join(re.sub(r"[\W_]+", " ", str(s).casefold()).split())


def add(facts, topic, claim, source, today, replaces=""):
    if not str(source or "").strip():
        raise ValueError("every fact needs a source: a document, or 'confirmed by the person' and the date")
    # 'Merchants  Signed' is the topic 'merchants signed': a second name would hide a conflict.
    topic = next((f["topic"] for f in facts if topic_key(f["topic"]) == topic_key(topic)), " ".join(topic.split()))
    base = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") or "fact"
    ids, n = {f["id"] for f in facts}, 1
    while "%s-%d" % (base, n) in ids:
        n += 1
    f = {"id": "%s-%d" % (base, n), "topic": topic, "claim": claim, "status": "live", "source": source,
         "date": today, "replaces": replaces}
    facts.append(f)
    return f


def find(facts, fid):
    f = next((x for x in facts if x["id"] == fid), None)
    if f is None:
        raise ValueError("no fact with id %r" % fid)
    return f


def correct(facts, fid, claim, source, today):
    old = find(facts, fid)
    if old["status"] != "live":
        raise ValueError("%s is already %s" % (fid, old["status"]))
    new = add(facts, old["topic"], claim, source, today, fid)
    old.update(status="superseded", ended=today)
    return new


def problems(facts):
    out = []
    by = {}
    for f in facts:
        if f["status"] != "live":
            continue
        if not f.get("source"):
            out.append("%s has no source" % f["id"])
        by.setdefault(topic_key(f["topic"]), []).append(f)
    for topic, fs in sorted(by.items()):
        nums = {frozenset(numbers(f["claim"])) for f in fs if numbers(f["claim"])}
        if len(nums) > 1:
            out.append("'%s' has more than one live version: %s. Ask which is right, then correct the other"
                       % (topic, " / ".join('"%s"' % f["claim"] for f in fs)))
    return out


def uses(text, claim, live=()):
    """True when text makes the old claim: its numbers and most of its words, and no live fact fits better."""
    w, n = words(claim), numbers(claim)
    for part in re.split(r"(?<=[.!?])\s+|\n", str(text)):
        have = words(part)
        if not w or not n <= numbers(part) or len(w & have) < max(2, 0.6 * len(w)):
            continue
        score = len(w & have) / float(len(w))
        if not any(numbers(c) <= numbers(part) and numbers(c) == n
                   and len(words(c) & have) / float(len(words(c)) or 1) >= score for c in live):
            return True
    return False


def affected(facts, data, fid=None):
    live = [f["claim"] for f in facts if f["status"] == "live"]
    jobs = {j.get("id"): j for j in data.get("jobs") or []}
    out = []
    for f in facts:
        if f["status"] == "live" or (fid and f["id"] != fid):
            continue
        for a in data.get("applications") or []:
            if not a.get("submitted"):
                continue
            hits = [x.get("question") or "an answer" for x in a.get("answers") or []
                    if isinstance(x, dict) and uses(x.get("answer") or "", f["claim"], live)]
            hits += [k for k in ("cv_text", "letter_text") if uses(a.get(k) or "", f["claim"], live)]
            if hits:
                j = jobs.get(a.get("job_id"), {})
                out.append({"fact": f["id"], "old": f["claim"], "job_id": a.get("job_id"), "company": j.get("company"),
                            "status": j.get("status"), "sent": a.get("submitted"), "where": hits})
    return out


def export(facts):
    lines = ["# Evidence", "", "Built by facts.py from FACTS.json. Change a fact there, not here.", ""]
    for topic in dict.fromkeys(f["topic"] for f in facts):
        lines.append("## %s" % topic)
        for f in (x for x in facts if x["topic"] == topic):
            mark = "" if f["status"] == "live" else "SUPERSEDED (%s): " % f["status"]
            lines.append("- %s%s (source: %s, %s)" % (mark, f["claim"], f.get("source") or "none", f.get("date")))
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="One facts file, with history.")
    p.add_argument("--facts", default="FACTS.json")
    sub = p.add_subparsers(dest="cmd", required=True)
    a1, c1, w1 = sub.add_parser("add"), sub.add_parser("correct"), sub.add_parser("withdraw")
    a1.add_argument("--topic", required=True)
    for x in (c1, w1):
        x.add_argument("id")
    for x in (a1, c1):
        x.add_argument("--claim", required=True)
        x.add_argument("--source", required=True)
    w1.add_argument("--why", required=True)
    for x in (a1, c1, w1):
        x.add_argument("--today", default=datetime.date.today().isoformat())
    sub.add_parser("check")
    af = sub.add_parser("affected")
    af.add_argument("--file", default="jobsearch/pipeline.json")
    af.add_argument("--id")
    ex = sub.add_parser("export")
    ex.add_argument("--out", required=True)
    a = p.parse_args(argv)
    try:
        facts = load(a.facts)
        if a.cmd == "check":
            bad = problems(facts)
            print("\n".join(bad) or "%d live facts, each with a source" % sum(f["status"] == "live" for f in facts))
            return 1 if bad else 0
        if a.cmd == "affected":
            with open(a.file, encoding="utf-8") as fh:
                rows = affected(facts, json.load(fh), a.id)
            print(json.dumps(rows, indent=1, ensure_ascii=False))
            return 1 if rows else 0
        if a.cmd == "export":
            with open(a.out, "w", encoding="utf-8") as fh:
                fh.write(export(facts))
            print("wrote %s" % a.out)
            return 0
        if a.cmd == "add":
            f = add(facts, a.topic, a.claim, a.source, a.today)
        elif a.cmd == "correct":
            f = correct(facts, a.id, a.claim, a.source, a.today)
        else:
            f = find(facts, a.id)
            f.update(status="withdrawn", ended=a.today, why=a.why)
        save(a.facts, facts)
        print("%s: %s" % (f["id"], f["status"]))
        if a.cmd != "add":
            print("Next: export, then run affected to see which sent applications used the old version.")
        return 0
    except (ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
