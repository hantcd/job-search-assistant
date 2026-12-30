#!/usr/bin/env python3
"""The application streak: planned days in a row with at least one application, freezes, earn-back, goals.

    python3 streak.py status --file jobsearch/pipeline.json --plan MASTER_PLAN.md [--today 2026-11-09] [--json]
    python3 streak.py at-risk --file jobsearch/pipeline.json --plan MASTER_PLAN.md   # exit 1 if today's streak is at risk

MASTER_PLAN.md lines it reads (defaults in brackets):
  Session days: Mon, Tue, Wed, Thu, Fri at 08:30      [weekdays at 08:30]
  Applications a day: 5-10                              [5-10: at least 5, at most 10]
  Top jobs a day: 2-3                                   [the same thing, with an overnight batch]
  Applications a week: 5-10                             [none; sets the week's goal, and the day's
                                                         maximum when there is no daily line]
  Streak counts: any useful step                        [applications; or any useful step: see below]
  Streak goal: 30                                       [7, then 14, 30, 50, 100]
  Streak start: 2026-11-09                              [the first day with an application]
  Streak pause: 2026-12-20 to 2027-01-04                [none; one line per break: holidays, exams, illness]

How it counts (lessons from Duolingo's published streak experiments):
- A planned day counts when at least one application went in that day: the streak
  is separate from the daily goal, so one application keeps it alive and a busy
  day doesn't break it. Days that aren't planned never break it; an application on
  one is a bonus. One email alone doesn't count: too easy to mean anything.
- With 'any useful step', a day also counts when they sent a message to someone, had
  a chat or an interview, or finished a story, proof, reply, contact or interview
  task. For someone still choosing a field, or meeting people rather than applying.
- Freezes: the person starts with 2 (giving new users two was one of Duolingo's
  biggest wins), earns 1 for every 10 planned days done, and holds at most 2
  (three was no better than two). A missed planned day uses one automatically.
- Earn back: a missed day with no freeze left is won back by applying to 2 jobs
  on the next planned day.
- A perfect streak is one that hasn't used a freeze.
- Milestones and goals: 7, 14, 30, 50, 100 and every 100 after; the person can
  set their own goal, and a goal they pick beats a pre-set harder one.
The job list is the only source: a job's `applied` date, or the date its application was
submitted when the job row has none. Nothing is stored.
"""

import argparse
import datetime
import json
import re
import sys

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MILESTONES = [3, 7, 14, 30, 50, 100]
FREEZE_START, FREEZE_MAX, FREEZE_EVERY = 2, 2, 10


def filled(row):
    """json.load's object_hook: an empty cell (null) in an export reads as a missing field."""
    return {k: v for k, v in row.items() if v is not None}


def day(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def read_plan(text):
    out = {"days": [0, 1, 2, 3, 4], "time": "08:30", "per_day": 10, "per_day_min": 5, "goal": None, "start": None,
           "pauses": [], "counts": "applications", "goal_set": False, "per_week_min": None, "per_week": None}
    daily = False
    for line in (text or "").splitlines():
        low = line.lower()
        if re.search(r"session days?|apply(?:ing)? days?|streak days?", low):
            ds = [i for i, d in enumerate(DAYS) if re.search(r"\b%s" % d, low)]
            if re.search(r"every ?day|daily|7 days", low):
                ds = list(range(7))
            elif re.search(r"weekdays", low):
                ds = [0, 1, 2, 3, 4]
            if ds:
                out["days"] = ds
            m = re.search(r"\b(\d{1,2})[:.](\d\d)\b", low)
            if m:
                out["time"] = "%02d:%s" % (int(m.group(1)), m.group(2))
        m = re.search(r"streak counts\W*(.*)", low)
        if m:  # the first words decide: "applications, not any useful step" is applications
            out["counts"] = "steps" if re.match(r"(?:any|every|useful|steps?)\b", m.group(1)) else "applications"
        m = re.search(r"(?:applications?|top jobs) (?:a|per) day:?\W*(\d+)(?:\s*(?:-|–|to)\s*(\d+))?", low)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
            out["per_day_min"], out["per_day"] = min(lo, hi), max(lo, hi)
            out["goal_set"] = True
            daily = True
        m = re.search(r"applications? (?:a|per) week\W*(\d+)(?:\s*(?:-|–|to)\s*(\d+))?", low)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
            out["per_week_min"], out["per_week"] = min(lo, hi), max(lo, hi)
            out["goal_set"] = True
        m = re.search(r"streak goal:?\s*(\d+)", low)
        if m:
            out["goal"] = int(m.group(1))
        m = re.search(r"streak pause:?\s*(\d{4}-\d\d-\d\d)\s*(?:-|–|to)\s*(\d{4}-\d\d-\d\d)", low)
        if m:
            out["pauses"].append((day(m.group(1)), day(m.group(2))))
        m = re.search(r"streak start:?\s*(\d{4}-\d\d-\d\d)", low)
        if m:
            out["start"] = day(m.group(1))
    if out["per_week"] is not None and not daily:  # spread the week over the session days
        n = len(out["days"])
        out["per_day_min"], out["per_day"] = out["per_week_min"] // n, -(-out["per_week"] // n)
    return out


def with_applied(data):
    """Fill a missing applied date from the application record, so a sent application always counts."""
    sent = {}
    for a in data.get("applications") or []:
        d = day(a.get("submitted"))
        if d and a.get("job_id"):
            sent[a["job_id"]] = min(d, sent.get(a["job_id"], d))
    for j in data.get("jobs") or []:
        if not j.get("applied") and j.get("id") in sent:
            j["applied"] = sent[j["id"]].isoformat()
    return data


def applied_counts(data):
    with_applied(data)
    counts = {}
    for j in data.get("jobs", []):
        d = day(j.get("applied"))
        if d:
            counts[d] = counts.get(d, 0) + 1
    return counts


USEFUL_TASKS = ("interview", "reply", "story", "proof", "contact")


def step_counts(data):
    """Applications, plus messages sent to people, chats, interviews and finished tasks that move the search on."""
    counts = dict(applied_counts(data))
    found = []
    rows = lambda x: [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []  # noqa: E731
    for o in rows(data.get("outreach")):
        found += [day(m.get("date")) for m in rows(o.get("messages")) if m.get("direction") == "out"]
        if o.get("chat_held") and not isinstance(o["chat_held"], bool):
            found.append(day(o["chat_held"]))
    for j in rows(data.get("jobs")):
        found += [day(i.get("date")) for i in rows(j.get("interviews"))]
    found += [day(t.get("closed")) for t in rows(data.get("tasks"))
              if t.get("status") == "done" and t.get("kind") in USEFUL_TASKS]
    for d in found:
        if d:
            counts[d] = counts.get(d, 0) + 1
    return counts


def next_milestone(n, goal=None):
    if goal and goal > n:
        return goal
    for m in MILESTONES:
        if m > n:
            return m
    return (n // 100 + 1) * 100


def paused(d, plan):
    return any(a and b and a <= d <= b for a, b in plan.get("pauses", []))


def status(data, plan, today):
    apps = applied_counts(data)
    counts = step_counts(data) if plan.get("counts") == "steps" else apps
    planned = set(plan["days"])
    is_planned = lambda x: x.weekday() in planned and not paused(x, plan)  # noqa: E731
    first = plan["start"] or (min(counts) if counts else today)
    streak, best, freezes, done_days, used_in_streak = 0, 0, FREEZE_START, 0, 0
    events = []
    d = first
    pending_earn_back = None  # (streak before the miss, the missed day)
    while d < today:
        n = counts.get(d, 0)
        if is_planned(d):
            if pending_earn_back and n >= 2:
                streak = pending_earn_back[0] + 1
                events.append(("earned back", d))
                pending_earn_back = None
                done_days += 1
            elif pending_earn_back:
                streak, used_in_streak, pending_earn_back = (1 if n else 0), 0, None
                events.append(("reset", d))
                done_days += 1 if n else 0
            elif n:
                streak += 1
                done_days += 1
            elif streak and freezes:
                freezes -= 1
                used_in_streak += 1
                events.append(("freeze used", d))
            elif streak:
                pending_earn_back = (streak, d)
                streak = 0
                events.append(("missed", d))
            if n and done_days and done_days % FREEZE_EVERY == 0 and freezes < FREEZE_MAX:
                freezes += 1
                events.append(("freeze earned", d))
        elif n:
            streak += 1 if streak else 0  # a bonus day extends a live streak
        best = max(best, streak)
        d += datetime.timedelta(days=1)
    today_n = counts.get(today, 0)
    planned_today = is_planned(today)
    earn_back = None
    if pending_earn_back:
        earn_back = {"missed": pending_earn_back[1].isoformat(), "streak": pending_earn_back[0],
                     "need_today": 2 if planned_today else None}
    if planned_today and today_n:
        if earn_back and today_n >= 2:
            streak = earn_back["streak"] + 1
            earn_back = None
        elif earn_back:
            streak = 1  # a new streak has started; one more application today wins the old one back
            earn_back["need_today"] = 2 - today_n
        else:
            streak += 1
        state = "done"
    elif planned_today:
        state = "at risk" if (streak or earn_back) else "start"
    elif paused(today, plan):
        state = "paused"
    else:
        state = "rest day"
        if today_n and streak:
            streak += 1
    best = max(best, streak)
    monday = today - datetime.timedelta(days=today.weekday())
    week_apps = sum(n for x, n in apps.items() if monday <= x <= today)
    open_days = sum(1 for i in range(7) if is_planned(monday + datetime.timedelta(days=i)))
    if plan.get("per_week_min") is not None:  # a pause in the week lowers the goal in proportion
        week_goal = -(-plan["per_week_min"] * open_days // max(1, len(planned)))
    else:
        week_goal = plan.get("per_day_min", plan["per_day"]) * open_days
    noes = sum(1 for j in data.get("jobs", []) if day(j.get("rejected")) and 0 <= (today - day(j["rejected"])).days < 7)
    resume = next((b for a, b in plan.get("pauses", []) if a and b and a <= today <= b), None)
    return {"streak": streak, "best": best, "freezes": freezes, "perfect": used_in_streak == 0 and streak > 0,
            "today": state, "applied_today": apps.get(today, 0), "steps_today": today_n,
            "unit": plan.get("counts", "applications"), "goal_set": plan.get("goal_set", False), "earn_back": earn_back,
            "next_milestone": next_milestone(streak, plan.get("goal")),
            "milestone_today": state == "done" and streak in MILESTONES + ([plan["goal"]] if plan.get("goal") else []),
            "week": {"applications": week_apps, "goal": week_goal}, "rejections_7d": noes,
            "paused_until": resume.isoformat() if resume else None, "last_events": [(k, x.isoformat())
                                                                                  for k, x in events[-3:]],
            "plan": {"days": [DAYS[i].title() for i in sorted(planned)], "time": plan["time"],
                     "per_day": plan["per_day"], "per_day_min": plan.get("per_day_min", plan["per_day"])}}


def bar(n, goal, width=10):
    filled = min(width, int(round(width * n / float(goal)))) if goal else 0
    return "#" * filled + "-" * (width - filled)


def welcome(s, ready=None):
    """The opening line of the daily message: the streak first, then what keeps it."""
    n, nxt = s["streak"], s["next_milestone"]
    steps = s.get("unit") == "steps"
    one = "useful step" if steps else "application"
    flame = "%d-day streak" % n if n else "No streak yet"
    perfect = " (perfect: no freezes used)" if s["perfect"] and n >= 7 else ""
    lines = []
    if s["today"] == "done" and s["earn_back"] and s["earn_back"]["need_today"]:
        lines.append("One more %s today wins back your %d-day streak." % (one, s["earn_back"]["streak"]))
    elif s["today"] == "done":
        if s["milestone_today"]:
            lines.append("%s%s. %d planned days in a row: that's a real habit. Next goal: %d." % (flame, perfect, n,
                                                                                            nxt))
        else:
            lines.append("%s%s. Today's done. %d to go to %d." % (flame, perfect, nxt - n, nxt))
    elif s["earn_back"] and s["earn_back"]["need_today"]:
        lines.append("You missed %s. %s today to win back your %d-day streak." % (
            datetime.date.fromisoformat(s["earn_back"]["missed"]).strftime("%A"), "Do 2 useful steps" if steps else "Apply to 2 jobs",
            s["earn_back"]["streak"]))
    elif s["today"] == "at risk":
        lines.append("%s%s. One %s keeps it going today." % (flame, perfect, one))
    elif s["today"] == "start":
        lines.append("Day 1 starts with one %s." % one)
    elif s["today"] == "paused":
        lines.append("%s, safe while you're away (paused until %s). No freezes used." % (flame, s["paused_until"]))
    else:
        lines.append("%s. Rest day: %s %s today is a bonus." % (flame, "a" if steps else "an", one))
    if s.get("rejections_7d", 0) >= 3 and s["today"] != "paused":
        lines.append("A tough week: %d noes. That's part of every search (most applications never reach an "
                     "interview, even good ones), and it says nothing about you. Today, one application or one chat "
                     "ask counts." % s["rejections_7d"])
    used = [x for x in s["last_events"] if x[0] == "freeze used"]
    if used and s["today"] != "done":
        lines.append("A streak freeze covered %s. %d left." % (
            datetime.date.fromisoformat(used[-1][1]).strftime("%A"), s["freezes"]))
    if ready:
        lines.append(ready)
    w = s["week"]
    if w["goal"] and not (steps and not s.get("goal_set")):  # no applications number chosen: don't show one
            lines.append("This week: [%s] %d of %d applications." % (bar(w["applications"], w["goal"]),
                                                                 w["applications"], w["goal"]))
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="The application streak.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("status", "at-risk"):
        x = sub.add_parser(name)
        x.add_argument("--file", default="jobsearch/pipeline.json")
        x.add_argument("--plan", default="MASTER_PLAN.md")
        x.add_argument("--today")
        x.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    try:
        text = open(a.plan, encoding="utf-8").read()
    except OSError:
        text = ""
    with open(a.file, encoding="utf-8") as fh:
        s = status(json.load(fh, object_hook=filled), read_plan(text), today)
    if a.json:
        print(json.dumps(s, indent=1))
    else:
        print(welcome(s))
    if a.cmd == "at-risk":
        return 1 if s["today"] == "at risk" or (s["earn_back"] and s["earn_back"]["need_today"]) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
