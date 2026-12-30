#!/usr/bin/env python3
"""Outreach for the five best applications of the week, proof first, in the person's own words.

    python3 focus.py top --file jobsearch/pipeline.json [--n 5] [--today 2026-12-30]
    python3 focus.py brief --file jobsearch/pipeline.json --job JOB_ID --contact CONTACT_ID    # the person writes it
    python3 focus.py sent --file jobsearch/pipeline.json --contact CONTACT_ID [--job JOB_ID]   # one tap after Send

top    ranks this week's applications (and top jobs not sent yet) by level, people known there and Fit, and stops
       at five, counting those already messaged this week. No message is drafted for the rest. A hiring post from
       today or yesterday comes first, before applying (its poster is the message), and a newly funded company's
       job counts too: both routes share the same five.
brief  gives the facts, one item of proof and the limits, with no draft: the "you write it" mode. Check the
       person's own text afterwards with outreach.py check and the truth check.
sent   records a message the person sent, today, so the follow-up clock starts. Draft counts and sent counts
       drift apart without it.

Lead with something useful to the reader (a two-minute demo, a short finding about their product), never "I've
just applied". With no proof saved, top says so: that comes before any message.
"""

import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "job-tracker"))
try:
    import pipeline  # noqa: E402
except ImportError:
    sys.exit("focus.py needs the job-tracker skill from the same pack: install both, then run it again")
from network import fresh_post, same_company  # noqa: E402

PER_WEEK = 5


def messaged(data, job_id, since=None):
    for o in data.get("outreach") or []:
        if o.get("job_id") != job_id:
            continue
        for m in o.get("messages") or []:
            d = pipeline.day_or_none(str(m.get("date"))[:10])
            if m.get("direction") == "out" and d and (since is None or d >= since):
                return True
    return False


def direct(job, today):
    """The direct route this job takes before anyone has applied, or None (job-connector's direct-routes.md)."""
    source = str(job.get("source") or "").strip().lower()
    if source == "fresh-post" and fresh_post(job, today):
        return "DIRECT TO POSTER"
    return "FOUNDER NOTE" if source == "funding" else None


def founder_notes(data, since):
    """Notes sent this week to a founder with no job behind them (outreach rows with route 'founder_note')."""
    return sum(1 for o in data.get("outreach") or [] if o.get("route") == "founder_note" and not o.get("job_id") and any(
        m.get("direction") == "out" and (pipeline.day_or_none(str(m.get("date"))[:10]) or datetime.date.min) >= since
        for m in o.get("messages") or []))


def top(data, today, n=PER_WEEK):
    monday = today - datetime.timedelta(days=today.weekday())
    sent = pipeline.submitted_dates(data)
    done = sum(messaged(data, j.get("id"), monday) for j in data["jobs"]) + founder_notes(data, monday)
    rows = []
    for j in data["jobs"]:
        d = pipeline.day_or_none(j.get("applied")) or sent.get(j.get("id"))
        recent = d and (today - d).days <= 10
        if j.get("status") not in ("new", "open", "applied") or not (recent or j.get("apply_queue")
                                                                       or direct(j, today)) \
                or messaged(data, j.get("id")):
            continue
        known = [c for c in (data.get("network") or []) + (data.get("contacts") or [])
                 if same_company(j.get("company"), c.get("company")) and not c.get("do_not_contact")]
        rows.append((bool(known), j["fit"] if isinstance(j.get("fit"), (int, float)) else 0, bool(j.get("proof")), j, known))
    rows.sort(key=lambda r: (direct(r[3], today) != "DIRECT TO POSTER", -(r[1] + 15 * r[0] + 10 * r[2]),
                             str(r[3].get("id"))))
    left = max(0, n - done)
    return {"already_this_week": done, "pick": [
        {"job_id": j.get("id"), "company": j.get("company"), "title": j.get("title"), "fit": j.get("fit"),
         "direct": direct(j, today),
         "people": list(dict.fromkeys(c.get("name") for c in known))[:3], "proof": j.get("proof")
         or next((p.get("name") for p in data.get("proof") or []), None)}
        for _, _, _, j, known in rows[:left]],
        "no_message": max(0, len(rows) - left),
        "first": None if data.get("proof") or any(r[2] for r in rows[:left]) else
        "No proof is saved. Make one thing worth opening (a two-minute demo or a one-page case) before writing to anyone."}


def brief(data, job_id, contact_id):
    j = next((x for x in data["jobs"] if x.get("id") == job_id), None)
    c = next((x for x in data["contacts"] if x.get("id") == contact_id), None)
    if j is None or c is None:
        raise pipeline.PipelineError("no such job or contact on the list")
    return {"to": "%s, %s at %s" % (c.get("name"), c.get("role") or "role unknown", c.get("company")),
            "about": "%s (%s)" % (j.get("title"), j.get("url") or j.get("id")),
            "you_share": c.get("in_common") or "nothing recorded", "they_care_about": j.get("problem")
            or "read the ad: what does this hire fix?",
            "proof": j.get("proof") or next((p for p in data.get("proof") or []), None) or "none saved yet",
            "limits": {"email": "under 75 words, one question", "linkedin": "2-4 sentences; a connection note is 200 "
                       "characters at most"}, "draft": None}


def record_sent(data, contact_id, today, job_id=None, channel="linkedin"):
    if not any(c.get("id") == contact_id for c in data["contacts"]):
        raise pipeline.PipelineError("no contact with id %r" % contact_id)
    o = next((x for x in data["outreach"] if x.get("contact_id") == contact_id
              and (not job_id or x.get("job_id") == job_id) and x.get("status") == "drafted"), None)
    if o is None:
        o = {"contact_id": contact_id, "channel": channel, "messages": []}
        if job_id:
            o["job_id"] = job_id
        data["outreach"].append(o)
    draft = o.pop("draft", None) or {}
    o.setdefault("messages", []).append({"date": today.isoformat(), "direction": "out", "text": draft.get("text", "")})
    o["status"] = "sent"
    return o


def main(argv=None):
    p = argparse.ArgumentParser(description="The week's five messages.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("top", "brief", "sent"):
        x = sub.add_parser(name)
        x.add_argument("--file", default=pipeline.DEFAULT_FILE)
        x.add_argument("--today")
        if name == "top":
            x.add_argument("--n", type=int, default=PER_WEEK)
        else:
            x.add_argument("--contact", required=True)
            x.add_argument("--job", required=name == "brief")
        if name == "sent":
            x.add_argument("--channel", default="linkedin", choices=pipeline.CHANNELS)
    a = p.parse_args(argv)
    try:
        data, today = pipeline.load(a.file), pipeline.today_from(a.today)
        if a.cmd == "top":
            print(json.dumps(top(data, today, a.n), indent=1, ensure_ascii=False))
        elif a.cmd == "brief":
            print(json.dumps(brief(data, a.job, a.contact), indent=1, ensure_ascii=False))
        else:
            record_sent(data, a.contact, today, a.job, a.channel)
            pipeline.save(a.file, data)
            print("recorded: sent %s" % today)
        return 0
    except pipeline.PipelineError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
