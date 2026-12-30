#!/usr/bin/env python3
"""The one check before every submit, and the receipt after it.

    python3 preflight.py check --file jobsearch/pipeline.json --pack pack.json --source EVIDENCE.md \
        [--corrections CORRECTIONS.md] [--prefs PREFERENCES_AND_SCORING.md] [--plan MASTER_PLAN.md] [--stage prepare]
    python3 preflight.py receipt --file jobsearch/pipeline.json --pack pack.json --confirmation shot.png
    python3 preflight.py not-sent --file jobsearch/pipeline.json --job JOB_ID     # it stopped before Submit
    python3 preflight.py version --pack pack.json                                 # the id an approval is tied to

pack.json, one application exactly as it will be sent:
  {"job_id", "url", "posting_text" (as posting_guard cleaned it), "files": ["cv.pdf", "letter.pdf"],
   "answers": [{"question", "answer", "max_length", "from": "person|standing|story"}], "declarations": ["..."]}

GO     send it. ASK   the person settles each point first. STOP  it can't go like this.
A point the person has settled is listed in the approval row's "accepted"; a STOP can't be accepted.

What it checks: company limits, the same job sent before, exclusions (job-tracker can-apply); a failed
dealbreaker; an earlier
"don't apply" note; people the person knows there; the Fit score and level; the company research level; the pace;
every claim against the evidence; answers only the person can give; answers too long for the box; the employer's
AI rule; and that the person approved this exact version within 2 days. A check that couldn't run is a STOP.

--stage prepare (overnight): the same checks without the approval, so the morning shows only what is left.

GO opens a receipt. Nothing else gets a GO until that receipt is completed (receipt) or closed (not-sent), so an
application can't go out unrecorded. The receipt keeps the ad's text, the answers, the files with their
fingerprints and the confirmation, and marks the job applied.

MASTER_PLAN.md lines it reads: 'Applications a week: 5-10' (asks once the week is over the top number),
'Research level: B' (default B) and 'Company cap: 2' (default 2).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
for sibling in ("job-tracker", "job-cv", "job-connector", "job-scout", "job-apply"):
    sys.path.insert(0, os.path.join(HERE, "..", sibling))

APPROVAL_DAYS = 2
LEVELS = "CBA"
DONT = re.compile(r"\b(?:do not|don['\u2019]?t|never|shouldn['\u2019]?t|not worth|decided (?:not to|against)) apply(?:ing)?\b"
                  r"|\bnot applying\b|\bskip this (?:one|job|role|company)\b", re.I)


def day(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def version(pack):
    """A short id for exactly what would be sent. Any changed answer, file or declaration changes it."""
    body = {"job": pack.get("job_id"), "url": pack.get("url"), "declarations": pack.get("declarations") or [],
            "answers": [[a.get("question"), a.get("answer")] for a in pack.get("answers") or []],
            "files": [[os.path.basename(f), sha(f) if os.path.exists(f) else "missing"] for f in pack.get("files") or []]}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def settings(text):
    out = {"week": None, "research": "B", "cap": 2}
    m = re.search(r"applications? (?:a|per) week\W*(\d+)(?:\s*(?:-|\u2013|to)\s*(\d+))?", text or "", re.I)
    if m:
        out["week"] = int(m.group(2) or m.group(1))
    m = re.search(r"research level\W*([ABC])\b", text or "", re.I)
    if m:
        out["research"] = m.group(1).upper()
    m = re.search(r"company cap\W*(\d+)", text or "", re.I)
    if m:
        out["cap"] = int(m.group(1))
    return out


def failed_dealbreaker(job):
    """Why the job failed one of the person's dealbreakers, or ''."""
    v = job.get("dealbreakers_passed")
    text = str(v or "").strip()
    if v is False or re.match(r"(?:no|fail|false)", text, re.I):
        return str(job.get("dealbreaker_notes") or text or "failed").strip()
    return ""


def known_people(data, job):
    """Names of people the person knows at this company."""
    from network import same_company
    co = job.get("company")
    names = [c.get("name") for c in data.get("network") or [] if same_company(co, c.get("company"))]
    names += [c.get("name") for c in data.get("contacts") or [] if same_company(co, c.get("company"))
              and (c.get("knows_work") or str(c.get("tie_strength") or "").lower() not in ("", "unknown", "none"))
              and not c.get("do_not_contact")]
    return list(dict.fromkeys(n for n in names if n))


def claims(pack, sources, corrections, job):
    """(stops, asks) from the truth check on written answers and on the documents."""
    import answers
    import truth_check as tc
    from cvtext import read_text
    allow = [str(job.get("company") or ""), str(job.get("title") or "")]
    ad = (pack.get("posting_text") or "").lower()
    texts = [(a.get("question") or "answer", a.get("answer") or "") for a in pack.get("answers") or []
             if answers.classify(a.get("question") or "") in ("DRAFT", "STORY") and a.get("from") != "standing"]
    stops, asks = [], []
    for f in pack.get("files") or []:
        if f.lower().endswith((".pdf", ".tex", ".md", ".txt")) and os.path.exists(f):
            texts.append((os.path.basename(f), read_text(f)))
        elif os.path.exists(f):
            asks.append("%s can't be read here: check its claims by hand" % os.path.basename(f))
    for label, text in texts:
        fails, warns = tc.check(text, sources, allow, corrections)
        stops += ["%s: %s" % (label[:60], x) for x in fails]
        for w in warns:
            m = re.match(r"new word '(.+?)'", w)
            if not m:
                asks.append("%s: %s" % (label[:60], w))
            elif m.group(1).lower() not in ad:
                asks.append("%s: '%s' isn't in the evidence or the ad" % (label[:60], m.group(1)))
    return stops, asks


def check(data, pack, today, plan="", exclusions=None, sources=None, corrections="", prefs=None, stage="submit"):
    """[(STOP | ASK | PASS, check name, detail)] for one application."""
    import answers
    import pipeline
    import score
    conf = settings(plan)
    rows = []

    def add(level, name, detail=""):
        rows.append((level, name, detail))

    job = next((j for j in data["jobs"] if j.get("id") == pack.get("job_id")), None)
    if job is None:
        return [("STOP", "job", "no job %r on the list" % pack.get("job_id"))]

    verdict, why = pipeline.can_apply(data, job["id"], today, conf["cap"], exclusions)
    if verdict == "OK":
        add("PASS", "company limits")
    for w in why:
        add("STOP" if verdict == "BLOCK" else "ASK", "company limits", w)
    if exclusions is None:
        add("STOP", "exclusions", "not checked: pass --prefs with the preferences file")

    note = next((l for l in str(job.get("notes") or "").splitlines() if DONT.search(l)), None)
    add("ASK" if note else "PASS", "earlier note", note or "")

    broken = failed_dealbreaker(job)
    add("ASK" if broken else "PASS", "dealbreakers", broken[:200])

    known = known_people(data, job)
    if known and not job.get("connections_reviewed"):
        add("ASK", "connections", "%s at %s: ask for a referral first, or say to go ahead"
            % (", ".join(known[:3]) + (" and %d more" % (len(known) - 3) if len(known) > 3 else ""), job.get("company")))
    else:
        add("PASS", "connections")

    if not isinstance(job.get("fit"), (int, float)):
        add("STOP", "score", "no Fit score saved: score it first")
    else:
        lv = score.level(job, prefs, bool(known))
        add("ASK" if lv == "C" else "PASS", "score", "Fit %s is level %s%s" % (
            job["fit"], lv, ": below the bar" if lv == "C" else ""))

    co = next((c for c in data.get("companies") or [] if pipeline.norm(c.get("company") or c.get("name"))
               == pipeline.norm(job.get("company"))), {})
    have = str(co.get("research_level") or job.get("research_level") or "").upper()[:1]
    if have not in tuple(LEVELS) or LEVELS.index(have) < LEVELS.index(conf["research"]):
        add("STOP", "research", "company notes are at level %s; the plan asks for %s" % (have or "none", conf["research"]))
    else:
        add("PASS", "research")

    if conf["week"] is not None:
        sent = pipeline.submitted_dates(data)
        monday = today - datetime.timedelta(days=today.weekday())
        n = sum(1 for j in data["jobs"] for d in [day(j.get("applied")) or sent.get(j.get("id"))]
                if d and monday <= d <= today)
        add("ASK" if n >= conf["week"] else "PASS", "weekly pace",
            "%d sent this week; the plan's most is %d" % (n, conf["week"]) if n >= conf["week"] else "")

    if not sources:
        add("STOP", "claims", "not checked: pass --source with the evidence file")
    else:
        stops, asks = claims(pack, sources, corrections, job)
        for x in stops:
            add("STOP", "claims", x)
        for x in asks:
            add("ASK", "claims", x)
        if not stops and not asks:
            add("PASS", "claims")

    missing = []
    for a in pack.get("answers") or []:
        q, kind = a.get("question") or "", answers.classify(a.get("question") or "")
        if a.get("required") and not str(a.get("answer") or "").strip():
            missing.append(q)
        elif kind in ("YOU", "STORY") and str(a.get("answer") or "").strip() and a.get("from") not in (
                ("person", "standing") if kind == "YOU" else ("person", "story")):
            missing.append(q)
        elif a.get("from") == "standing" and not settled(q, a["answer"], data, today, job.get("location")):
            add("STOP", "your answers", "%s: this isn't the person's settled answer to that question" % q[:60])
        elif re.search(r"\[[A-Z][^\]]{2,30}\]|\bTODO\b|\bXX+\b", str(a.get("answer") or "")):
            add("STOP", "placeholders", "%s still has a gap to fill" % q[:60])
    for q in missing:
        add("STOP", "your answers", "only you can answer: %s" % q)
    if not any(r[:2] == ("STOP", "your answers") for r in rows):
        add("PASS", "your answers")
    for x in answers.lengths([{"label": a.get("question"), "answer": a.get("answer") or "",
                               "max_length": a.get("max_length")} for a in pack.get("answers") or []]):
        add("STOP", "answer length", x)
    for f in pack.get("files") or []:
        if not os.path.exists(f):
            add("STOP", "files", "%s isn't there" % f)
    if not (pack.get("posting_text") or "").strip():
        add("STOP", "ad text", "the ad's text isn't in the pack, so it can't be kept for the interview")

    if person_submits(data, pack, job):
        add("ASK", "employer AI rule", "the employer asks AI agents not to apply: the person presses Submit")

    open_ones = [r for r in data.get("receipts") or [] if r.get("status") == "open" and r.get("job_id") != job["id"]]
    if stage == "submit":
        for r in open_ones:
            add("STOP", "last receipt", "%s has no receipt yet: finish it (receipt) or close it (not-sent)" % r.get("job_id"))
        ok = approval(data, pack, today)
        if not ok:
            add("STOP", "approval", "the person hasn't approved this exact version in the last %d days" % APPROVAL_DAYS)
        else:
            accepted = {str(x).lower() for x in ok.get("accepted") or []}
            rows = [("PASS", n, "settled by the person: " + d) if l == "ASK" and n in accepted else (l, n, d)
                    for l, n, d in rows]
            add("PASS", "approval")
    return rows


def settled(question, answer, data, today, where=""):
    """The answer in the pack is the one the person settled for this very question."""
    import answers
    row = answers.standing_answer(question, data.get("standing_answers"), today, where or "")
    return bool(row) and str(row["answer"]).strip().lower() == str(answer).strip().lower()


def approval(data, pack, today):
    v = version(pack)
    for a in data.get("approvals") or []:
        d = day(a.get("decided_at") or a.get("date"))
        if a.get("job_id") == pack.get("job_id") and a.get("status") == "approved" and a.get("version") == v \
                and d and 0 <= (today - d).days <= APPROVAL_DAYS:
            return a
    return None


def person_submits(data, pack, job):
    from posting_guard import ai_opt_out
    q = job.get("apply_queue") if isinstance(job.get("apply_queue"), dict) else {}
    return bool(job.get("ai_opt_out") or q.get("person_submits") or ai_opt_out(pack.get("posting_text") or ""))


def verdict_of(rows):
    levels = {r[0] for r in rows}
    return "STOP" if "STOP" in levels else "ASK" if "ASK" in levels else "GO"


def open_receipt(data, pack, now):
    v = version(pack)
    rs = data.setdefault("receipts", [])
    rs[:] = [r for r in rs if not (r.get("job_id") == pack["job_id"] and r.get("status") == "open")]
    rs.append({"job_id": pack["job_id"], "version": v, "checked": now, "status": "open"})


def complete(data, pack, confirmation, now):
    """Record what was sent, mark the job applied, and close the receipt."""
    import pipeline
    v = version(pack)
    r = next((x for x in data.get("receipts") or [] if x.get("job_id") == pack["job_id"]
              and x.get("status") == "open"), None)
    if r is None:
        raise ValueError("no GO is open for %s: run check first" % pack["job_id"])
    if r["version"] != v:
        raise ValueError("the pack changed after the check: what was sent isn't what was approved. Tell the person")
    if not confirmation:
        raise ValueError("a receipt needs the confirmation (a screenshot, the page's text or the email)")
    if re.fullmatch(r"\S+\.(?:png|jpe?g|webp|pdf|html?|txt|eml)", confirmation, re.I) and not os.path.exists(confirmation):
        raise ValueError("there's no file %s: without proof it was sent, it isn't recorded as sent" % confirmation)
    today = now[:10]
    files = [{"name": os.path.basename(f), "sha256": sha(f)} for f in pack.get("files") or []]
    r.update(status="complete", sent=now, confirmation=confirmation, files=files,
             posting_text=pack.get("posting_text"), answers=pack.get("answers") or [],
             declarations=pack.get("declarations") or [])
    row = next((a for a in data["applications"] if a.get("job_id") == pack["job_id"]), None)
    if row is None:
        row = {"job_id": pack["job_id"]}
        data["applications"].append(row)
    row.update(submitted=today, answers=pack.get("answers") or [], confirmation=confirmation, version=v,
               documents=[f["name"] for f in files], posting_text=pack.get("posting_text"))
    for a in data.get("approvals") or []:
        if a.get("job_id") == pack["job_id"] and a.get("version") == v:
            a.update(status="done", closed_at=today)
    return pipeline.move(data, pack["job_id"], "applied", day(today))


def main(argv=None):
    import pipeline
    p = argparse.ArgumentParser(description="The check before every submit, and the receipt after it.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    r = sub.add_parser("receipt")
    n = sub.add_parser("not-sent")
    ve = sub.add_parser("version")
    for x in (c, r, n):
        x.add_argument("--file", default="jobsearch/pipeline.json")
        x.add_argument("--now", help="YYYY-MM-DDTHH:MM (default: now)")
    for x in (c, r, ve):
        x.add_argument("--pack", required=True)
    c.add_argument("--source", action="append", default=[])
    c.add_argument("--corrections", default="CORRECTIONS.md")
    c.add_argument("--prefs", default="PREFERENCES_AND_SCORING.md")
    c.add_argument("--plan", default="MASTER_PLAN.md")
    c.add_argument("--stage", choices=("submit", "prepare"), default="submit")
    r.add_argument("--confirmation", required=True)
    n.add_argument("--job", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd != "not-sent":
            with open(a.pack, encoding="utf-8") as fh:
                pack = json.load(fh)
        if a.cmd == "version":
            print(version(pack))
            return 0
        now = a.now or datetime.datetime.now().isoformat(timespec="minutes")
        data = pipeline.load(a.file)
        if a.cmd == "not-sent":
            closed = [x for x in data.get("receipts") or [] if x.get("job_id") == a.job and x.get("status") == "open"]
            for x in closed:
                x.update(status="not sent", closed=now)
            pipeline.save(a.file, data)
            print("closed: %s wasn't sent" % a.job if closed else "nothing open for %s" % a.job)
            return 0 if closed else 1
        if a.cmd == "receipt":
            complete(data, pack, a.confirmation, now)
            pipeline.save(a.file, data)
            print("receipt saved: %s is applied" % pack["job_id"])
            host = re.sub(r"^www\.", "", urllib.parse.urlsplit(pack.get("url") or "").netloc.lower())
            if host and not any(host in str(n.get("site") or "").lower() for n in data.get("form_notes") or []):
                print("No form note for %s yet: if anything about this form was odd, save it now (form_notes)." % host)
            return 0
        from cvtext import read_text
        corr = ""
        if os.path.exists(a.corrections):
            corr = read_text(a.corrections)
        rows = check(data, pack, day(now), read_text(a.plan) if os.path.exists(a.plan) else "",
                     pipeline.read_exclusions(a.prefs) if os.path.exists(a.prefs) else None,
                     [read_text(s) for s in a.source], corr, load_prefs(a.prefs), a.stage)
        if not corr:
            print("NOTE  no corrections file at %s" % a.corrections)
        for level, name, detail in rows:
            print("%-5s %s%s" % (level, name, ": " + detail if detail else ""))
        v = verdict_of(rows)
        if v == "GO" and a.stage == "submit":
            open_receipt(data, pack, now)
            pipeline.save(a.file, data)
        job = next((j for j in data["jobs"] if j.get("id") == pack.get("job_id")), {})
        who = "the person presses Submit" if person_submits(data, pack, job) else "Claude submits"
        print({"GO": "GO: %s. Then save the receipt." % who if a.stage == "submit" else "READY for the person's OK",
               "ASK": "ASK: settle the points above with the person",
               "STOP": "STOP: this can't go out like this"}[v])
        return {"GO": 0, "ASK": 3, "STOP": 1}[v]
    except (pipeline.PipelineError, ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


def load_prefs(path):
    import score
    try:
        return score.read_prefs(path)
    except (OSError, ValueError, score.ScoreError):
        return None


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ImportError as e:
        print("error: %s. This check needs the whole pack (job-tracker, job-cv, job-scout and job-connector beside "
              "job-apply). Until it runs, nothing is submitted." % e, file=sys.stderr)
        sys.exit(2)
