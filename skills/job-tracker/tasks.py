#!/usr/bin/env python3
"""One list of what needs the person, cut to a few minutes a day. The rest expires.

    python3 tasks.py add --file jobsearch/pipeline.json --kind story --item "A frustrated customer" [--minutes 5] [--job ID]
    python3 tasks.py day --file jobsearch/pipeline.json [--minutes 10]     # today's tasks, most useful first
    python3 tasks.py close --file jobsearch/pipeline.json --id ID --as done|failed|dropped
    python3 tasks.py sweep --file jobsearch/pipeline.json                  # expire old tasks, close old approvals

The job list's tasks table is the only task list: no second spreadsheet. The same task asked twice stays one
task and gains the second job. `day` shows what fits in the daily minutes (default 10, or MASTER_PLAN.md's
'Minutes a day: N'); anything else waits, and each kind expires by itself:
  interview, reply  until done      code  1 day       answer  7 days (an open form needs it)
  story, proof      until done      contact  10 days   follow-up  7 days   other  14 days

sweep also ends every approval: done (the application went in), failed (the job closed first) or expired
(approved but not carried out within 2 days, or waiting for 7). An approval never sits open for weeks.
"""

import argparse
import datetime
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pipeline  # noqa: E402

#        value, minutes, days until it expires (None: never)
KINDS = {"interview": (100, 10, None), "reply": (90, 2, None), "code": (85, 1, 1), "answer": (70, 1, 7),
         "story": (65, 5, None), "proof": (60, 10, None), "contact": (50, 3, 10), "follow-up": (30, 2, 7),
         "other": (20, 3, 14)}
OPEN_APPROVAL = ("waiting", "approved")


def key(kind, item):
    """An id for this exact item: long or non-Latin items get a short code, so two never share one."""
    s = pipeline.slug(item)
    if len(s) > 60 or not item.isascii():
        s = "%s-%s" % (s[:50], hashlib.sha256(item.strip().lower().encode()).hexdigest()[:8])
    return "%s-%s" % (kind, s)


def add(data, today, kind, item, minutes=None, job=None):
    """(task, is new). The same item asked again adds the job to the first one."""
    if kind not in KINDS:
        raise pipeline.PipelineError("unknown kind %r (one of: %s)" % (kind, ", ".join(KINDS)))
    rows = data.setdefault("tasks", [])
    tid = key(kind, item)
    t = next((x for x in rows if x.get("id") == tid and x.get("status") == "open"), None)
    new = t is None
    _, mins, days = KINDS[kind]
    if new:
        t = {"id": tid, "kind": kind, "item": item, "minutes": minutes or mins, "jobs": [],
             "created": today.isoformat(), "status": "open"}
        rows.append(t)
    if job and job not in t["jobs"]:
        t["jobs"].append(job)
    t["expires"] = (today + datetime.timedelta(days=days)).isoformat() if days else ""
    return t, new


def value(t, today):
    v = KINDS.get(t.get("kind"), KINDS["other"])[0] + 5 * min(6, max(0, len(t.get("jobs") or []) - 1))
    due = pipeline.day_or_none(t.get("due") or t.get("expires"))
    return v + (15 if due and (due - today).days <= 1 else 0)


def for_today(data, today, budget=10):
    rows = sorted((t for t in data.get("tasks") or [] if t.get("status") == "open" and t.get("item") and t.get("id")),
                  key=lambda t: -value(t, today))
    show, later, used = [], [], 0
    for t in rows:
        if not isinstance(t.get("minutes"), int):
            t["minutes"] = KINDS.get(t.get("kind"), KINDS["other"])[1]
        m = t["minutes"]
        if used + m <= budget or (not show and t.get("kind") in ("interview", "reply", "code")):
            show.append(t)
            used += m
        else:
            later.append(t)
    if later and not show:  # nothing fits the minutes: show the most useful one, or it would wait forever
        show, later = later[:1], later[1:]
        used = show[0]["minutes"]
    return show, later, used


def close(data, task_id, how, today):
    for t in data.get("tasks") or []:
        if t.get("id") == task_id and t.get("status") == "open":
            t.update(status=how, closed=today.isoformat())
            return t
    raise pipeline.PipelineError("no open task %r" % task_id)


def sweep(data, today):
    out = {"tasks expired": 0, "approvals done": 0, "approvals failed": 0, "approvals expired": 0}
    jobs = {j.get("id"): j for j in data["jobs"]}
    sent = pipeline.submitted_dates(data)
    for t in data.get("tasks") or []:
        d = pipeline.day_or_none(t.get("expires"))
        about = [jobs[j] for j in t.get("jobs") or [] if j in jobs]
        over = about and all(j.get("status") in ("closed", "rejected", "withdrawn", "ignored") for j in about)
        if t.get("status") == "open" and ((d and d < today) or (over and t.get("kind") not in ("story", "proof"))):
            t.update(status="expired", closed=today.isoformat())
            out["tasks expired"] += 1
    for a in data.get("approvals") or []:
        if a.get("status") not in OPEN_APPROVAL:
            continue
        j = jobs.get(a.get("job_id"), {})
        d = pipeline.day_or_none(a.get("decided_at")) or pipeline.day_or_none(a.get("date"))
        how = None
        if a.get("kind") == "APPLY" and (j.get("applied") or a.get("job_id") in sent):
            how = "done"
        elif j.get("status") in ("closed", "rejected", "withdrawn", "ignored"):
            how = "failed"
        elif d is None or (today - d).days > (2 if a["status"] == "approved" else 7):
            how = "expired"
        if how:
            a.update(status=how, closed_at=today.isoformat())
            out["approvals " + how] += 1
    return out


def minutes_from(path):
    try:
        with open(path, encoding="utf-8") as fh:
            m = re.search(r"minutes a day\W*(\d+)", fh.read(), re.I)
        return int(m.group(1)) if m else 10
    except OSError:
        return 10


def main(argv=None):
    p = argparse.ArgumentParser(description="One task list with a daily limit.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("add", "day", "close", "sweep"):
        x = sub.add_parser(name)
        x.add_argument("--file", default=pipeline.DEFAULT_FILE)
        x.add_argument("--today")
        if name == "add":
            x.add_argument("--kind", required=True, choices=sorted(KINDS))
            x.add_argument("--item", required=True)
            x.add_argument("--job")
        if name in ("add", "day"):
            x.add_argument("--minutes", type=int)
        if name == "day":
            x.add_argument("--plan", default="MASTER_PLAN.md")
        if name == "close":
            x.add_argument("--id", required=True)
            x.add_argument("--as", dest="how", required=True, choices=("done", "failed", "dropped"))
    a = p.parse_args(argv)
    try:
        data, today = pipeline.load(a.file), pipeline.today_from(a.today)
        if a.cmd == "add":
            t, new = add(data, today, a.kind, a.item, a.minutes, a.job)
            print("%s %s" % ("added" if new else "already on the list:", t["id"]))
        elif a.cmd == "close":
            print("%s: %s" % (close(data, a.id, a.how, today)["id"], a.how))
        elif a.cmd == "sweep":
            print(", ".join("%d %s" % (n, k) for k, n in sweep(data, today).items()))
        else:
            sweep(data, today)
            show, later, used = for_today(data, today, a.minutes or minutes_from(a.plan))
            print("Today, about %d minutes:" % used if show else "Nothing needs you today.")
            for t in show:
                print("  %s (%d min)%s  [%s]" % (t["item"], t["minutes"], ", for %d jobs" % len(t["jobs"])
                                                 if len(t.get("jobs") or []) > 1 else "", t["id"]))
            if later:
                print("%d more can wait." % len(later))
        pipeline.save(a.file, data)
        return 0
    except pipeline.PipelineError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
