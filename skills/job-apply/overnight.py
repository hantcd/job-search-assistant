#!/usr/bin/env python3
"""Prepare many applications overnight; ask and submit only in the morning.

    python3 overnight.py plan --file jobsearch/pipeline.json --plan MASTER_PLAN.md --prefs PREFERENCES_AND_SCORING.md
    python3 overnight.py morning --file jobsearch/pipeline.json --packs packs/ --source EVIDENCE.md --out morning.json
    python3 overnight.py answer --packs packs/ --answers answers.json      # one answer, every form that asks it

MASTER_PLAN.md lines it reads:
  Top jobs a day: 3               done in full: research, contacts, proof, answers the person has a hand in [3]
  Overnight applications: 100     the most to prepare in a night [0: off]

plan     picks tonight's jobs: open, scored at level A or B, not suspicious, not blocked by can-apply, one per
         company. The best few are the top jobs; the rest are prepared overnight. If fewer good jobs exist than
         the plan asks for, it says how many there are and never fills the gap with poor ones.
morning  runs the submit check (preflight.py --stage prepare) on every pack and sorts them: ready, one question
         away, for the person to press Submit, or stopped and why. A question asked by several forms is listed
         once. It writes one approval row per ready pack, tied to that exact version.
answer   puts the person's answer into every pack that asks that question (answers.json: morning's question rows,
         each with an "answer" added). Versions change, so run morning again.

Nothing here submits. A night run prepares; the person answers, gives the final OK and can be reached while it goes out.
"""

import argparse
import datetime
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for sibling in ("job-tracker", "job-cv", "job-connector", "job-scout", "job-apply"):
    sys.path.insert(0, os.path.join(HERE, "..", sibling))

SECONDS_READY, SECONDS_QUESTION, SECONDS_SUBMIT = 5, 30, 20
STALE_PACK_DAYS = 14
STORIES = 6


def settings(text):
    out = {"top": 3, "overnight": 0}
    m = re.search(r"top (?:jobs|applications) (?:a|per) day\W*(\d+)(?:\s*(?:-|\u2013|to)\s*(\d+))?", text or "", re.I)
    if m:
        out["top"] = int(m.group(2) or m.group(1))
    m = re.search(r"overnight applications\W*(\d+)", text or "", re.I)
    if m:
        out["overnight"] = int(m.group(1))
    return out


def plan(data, today, conf, exclusions=None, prefs=None, cap=2):
    import pipeline
    import preflight
    import score
    skipped, rows = {}, []

    def skip(reason):
        skipped[reason] = skipped.get(reason, 0) + 1

    for j in data["jobs"]:
        if j.get("status", "new") not in ("new", "open"):
            continue
        if not isinstance(j.get("fit"), (int, float)):
            skip("not scored yet")
            continue
        known = preflight.known_people(data, j)
        lv = score.level(j, prefs, bool(known))
        closes = pipeline.day_or_none(j.get("deadline"))
        if lv == "C":
            skip("below the bar (level C)")
        elif j.get("legitimacy") == "SUSPICIOUS":
            skip("posting looks suspicious")
        elif preflight.failed_dealbreaker(j):
            skip("fails a dealbreaker")
        elif closes and closes < today:
            skip("closed")
        elif pipeline.can_apply(data, j["id"], today + datetime.timedelta(days=1), cap, exclusions)[0] == "BLOCK":
            skip("blocked: company limit, sent before or excluded")
        else:
            rows.append((lv, j, known, closes))
    rows.sort(key=lambda r: (r[0] != "A", -r[1]["fit"], r[3] or datetime.date.max))
    seen, picked = set(), []
    for r in rows:
        co = pipeline.norm(r[1].get("company"))
        if co in seen:
            skip("another role at the same company is tonight's pick")
            continue
        seen.add(co)
        picked.append(r)
    line = lambda r: {"job_id": r[1]["id"], "company": r[1].get("company"), "title": r[1].get("title"),  # noqa: E731
                      "level": r[0], "fit": r[1]["fit"], "people_you_know": r[2][:3],
                      "recheck": stale_pack(r[1], today)}
    top = [line(r) for r in picked[: conf["top"]]]
    rest = [line(r) for r in picked[conf["top"]: conf["top"] + conf["overnight"]]]
    out = {"top": top, "overnight": rest, "skipped": skipped,
           "waiting_for_another_night": max(0, len(picked) - len(top) - len(rest))}
    first = []
    stories = len(data.get("story_grid") or [])
    if conf["overnight"] > 10 and stories < STORIES:
        first.append("%d of %d stories saved. Tell the rest by voice, so forms that ask for one don't wait" % (stories, STORIES))
    if conf["overnight"] > 10 and not data.get("proof"):
        first.append("no proof saved: one demo or one-page case to link to")
    if first:
        out["before_a_big_batch"] = first
    if len(rest) < conf["overnight"]:
        unscored = skipped.get("not scored yet", 0)
        out["short"] = ("%d good open jobs tonight, not %d. %sFind more or widen the search; don't lower the bar to "
                        "fill the number." % (len(rest), conf["overnight"], "Score the %d unscored ones first. "
                                              % unscored if unscored else ""))
    return out


def stale_pack(job, today):
    """True when a pack was made so long ago that the job must be checked again first."""
    q = job.get("apply_queue")
    try:
        added = datetime.date.fromisoformat(str((q or {}).get("added"))[:10]) if isinstance(q, dict) else None
    except ValueError:
        added = None
    return bool(added and (today - added).days > STALE_PACK_DAYS)


def qkey(q):
    return " ".join(re.sub(r"[\W_]+", " ", str(q or "").casefold()).split())


def depends_on_country(q):
    """'Can you work where this job is based?' has a different answer per country, so it isn't asked just once."""
    import answers
    return bool(re.search(answers.ELIGIBILITY, str(q or ""), re.I)) and not answers.countries(str(q))


def morning(data, packs, today, check):
    """check(pack) -> preflight rows. Returns what the person sees, and the approval rows."""
    import preflight
    ready, asks, submit, stopped, questions, approvals = [], [], [], [], {}, []
    jobs = {j.get("id"): j for j in data["jobs"]}
    for pack in packs:
        jid = pack.get("job_id")
        j = jobs.get(jid, {})
        label = "%s, %s" % (j.get("company"), j.get("title"))
        try:
            rows = check(pack)
        except Exception as e:  # one broken pack never costs the person the whole morning
            rows = [("STOP", "couldn't be checked", "%s: %s" % (type(e).__name__, e))]
        mine = [d.replace("only you can answer: ", "") for l, n, d in rows if l == "STOP" and n == "your answers"]
        stops = ["%s: %s" % (n, d) for l, n, d in rows if l == "STOP" and n != "your answers"]
        points = [(n, d) for l, n, d in rows if l == "ASK" and n != "employer AI rule"]
        if stops:
            stopped.append({"job_id": jid, "job": label, "why": stops})
            continue
        for q in mine:
            where = str(j.get("location") or "place not recorded") if depends_on_country(q) else ""
            row = questions.setdefault((qkey(q), where), {"question": q, "jobs": []})
            row["jobs"].append(label)
            if where:
                row["location"] = where
                row.setdefault("job_ids", []).append(jid)
        if mine:
            continue
        item = {"job_id": jid, "job": label, "version": preflight.version(pack)}
        if points:
            item["settle"] = [{"check": n, "point": d} for n, d in points]
            asks.append(item)
        elif preflight.person_submits(data, pack, j):
            submit.append(item)
        else:
            ready.append(item)
        approvals.append({"id": "%s-%s" % (today.isoformat(), jid), "date": today.isoformat(), "kind": "APPLY",
                          "job_id": jid, "item": label, "version": item["version"], "status": "waiting",
                          "preview": {"answers": pack.get("answers"), "files": pack.get("files"),
                                      "declarations": pack.get("declarations")},
                          "settle": item.get("settle"), "person_submits": item in submit})
    qs = sorted(questions.values(), key=lambda q: -len(q["jobs"]))
    held = len({x for q in qs for x in q["jobs"]})
    secs = (len(ready) * SECONDS_READY + (len(qs) + len(asks)) * SECONDS_QUESTION + len(submit) * SECONDS_SUBMIT)
    return {"summary": "%d prepared: %d ready, %d with a point to settle, %d waiting on %d question%s, %d for you to "
                       "submit, %d stopped. About %d minutes."
                       % (len(packs), len(ready), len(asks), held, len(qs), "" if len(qs) == 1 else "s", len(submit),
                          len(stopped), max(1, round(secs / 60.0)) if packs else 0),
            "questions": qs, "settle": asks, "ready": ready, "you_submit": submit, "stopped": stopped,
            "approvals": approvals}


def put_answers(packs, given):
    """given: [{question, answer, job_ids}]. Fills every pack that asks; returns how many answers were placed.

    A question whose answer depends on the job's country goes only to the job_ids that morning listed with it."""
    n = 0
    for g in given:
        ids, k = g.get("job_ids"), qkey(g["question"])
        if not k or (not ids and depends_on_country(g["question"])):
            continue
        for pack in packs:
            for a in pack.get("answers") or []:
                if qkey(a.get("question")) == k and (not ids or pack.get("job_id") in ids):
                    a["answer"], a["from"] = g["answer"], "person"
                    n += 1
    return n


def read_packs(folder):
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            out.append((path, json.load(fh)))
    return out


def main(argv=None):
    import pipeline
    import preflight
    from cvtext import read_text
    p = argparse.ArgumentParser(description="Prepare overnight, decide in the morning.")
    sub = p.add_subparsers(dest="cmd", required=True)
    pl, mo, an = sub.add_parser("plan"), sub.add_parser("morning"), sub.add_parser("answer")
    for x in (pl, mo):
        x.add_argument("--file", default="jobsearch/pipeline.json")
        x.add_argument("--plan", default="MASTER_PLAN.md")
        x.add_argument("--prefs", default="PREFERENCES_AND_SCORING.md")
        x.add_argument("--today")
    for x in (mo, an):
        x.add_argument("--packs", required=True, help="a folder with one pack.json per application")
    mo.add_argument("--source", action="append", required=True)
    mo.add_argument("--corrections", default="CORRECTIONS.md")
    mo.add_argument("--out", help="also write the result, with the approval rows, here")
    an.add_argument("--answers", required=True)
    a = p.parse_args(argv)
    if a.cmd == "answer":
        packs = read_packs(a.packs)
        with open(a.answers, encoding="utf-8") as fh:
            given = json.load(fh)
        n = put_answers([x for _, x in packs], given)
        for g in given:
            if not g.get("job_ids") and depends_on_country(g["question"]):
                print("not placed: %r. The answer depends on the job's country: add the job_ids morning listed with it"
                      % g["question"])
        for path, pack in packs:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(pack, fh, indent=1, ensure_ascii=False)
        print("placed %d answer(s). Run morning again: the versions have changed." % n)
        return 0
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    data = pipeline.load(a.file)
    text = read_text(a.plan) if os.path.exists(a.plan) else ""
    if not os.path.exists(a.prefs):
        print("error: %s not found, so exclusions can't be checked" % a.prefs, file=sys.stderr)
        return 2
    excl, prefs = pipeline.read_exclusions(a.prefs), preflight.load_prefs(a.prefs)
    if a.cmd == "plan":
        out = plan(data, today, settings(text), excl, prefs, preflight.settings(text)["cap"])
    else:
        sources = [read_text(s) for s in a.source]
        corr = read_text(a.corrections) if os.path.exists(a.corrections) else ""
        out = morning(data, [x for _, x in read_packs(a.packs)], today,
                      lambda pack: preflight.check(data, pack, today, text, excl, sources, corr, prefs, "prepare"))
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(out, fh, indent=1, ensure_ascii=False)
        out = {k: v for k, v in out.items() if k != "approvals"}
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ImportError as e:
        print("error: %s. This check needs the whole pack (job-tracker, job-cv, job-scout and job-connector beside "
              "job-apply). Until it runs, nothing is submitted." % e, file=sys.stderr)
        sys.exit(2)
