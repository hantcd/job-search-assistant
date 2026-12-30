#!/usr/bin/env python3
"""What a company's own job board shows about where it's hiring.

    python3 ../job-scout/feeds.py fetch greenhouse acme --no-text > rows.json
    python3 signals.py rows.json --days 30 [--today 2026-12-30]

Counts open roles by area and place, and how many were posted in the last N days.
It reports counts, never reasons: "6 of 9 new roles are in sales" is a fact,
"they're expanding" is a guess for the person to make. Under 5 new roles is too few to tell.

Exit codes: 0 enough to report, 1 too few to tell, 2 couldn't read the file.
"""

import argparse
import collections
import datetime
import json
import re
import sys

ENOUGH = 5
# First match wins, so the more specific areas come first.
AREAS = (
    ("customer support and success", r"customer (?:success|support|service|experience)|technical support|support (?:engineer|specialist|agent)"),
    ("sales", r"sales|account (?:executive|manager|director)|business development|\b[bs]dr\b|partnerships?"),
    ("marketing", r"marketing|brand|content|communications|growth|\bseo\b"),
    ("data", r"\bdata\b|analytics|machine learning|business intelligence|\b(?:bi|ml|ai)\b"),
    ("product and design", r"product (?:manager|owner|designer|lead)|designer|\bux\b"),
    ("engineering and IT", r"engineer|developer|software|devops|security|architect|\bit\b"),
    ("finance and legal", r"financ|account(?:ant|ing)|audit|tax|payroll|legal|counsel|compliance|risk"),
    ("people and hiring", r"recruit|talent|\bhr\b|human resources|people (?:partner|operations|ops)"),
    ("operations", r"operations|logistics|supply|warehouse|project manager|programme|program manager"),
)


def area(title):
    for name, pattern in AREAS:
        if re.search(pattern, title or "", re.I):
            return name
    return "other"


def day(value):
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def report(rows, today, days=30):
    """Counts for one board. The same title advertised in several places is one role."""
    roles = {}
    for r in rows:
        title = re.sub(r"\s+", " ", str(r.get("title") or "")).strip()
        if not title:
            continue
        role = roles.setdefault(title.lower(), {"title": title, "places": set(), "posted": None})
        if r.get("location"):
            role["places"].add(r["location"])
        d = day(r.get("posted"))
        if d and d <= today and (role["posted"] is None or d < role["posted"]):
            role["posted"] = d  # the first listing: a new city for an old role isn't a new role
    new = [r for r in roles.values() if r["posted"] and (today - r["posted"]).days <= days]
    by = lambda items: dict(collections.Counter(area(r["title"]) for r in items).most_common())
    places = collections.Counter(p for r in new for p in r["places"])
    return {"open_roles": len(roles), "new_roles": len(new), "days": days, "read": today.isoformat(),
            "undated": sum(1 for r in roles.values() if not r["posted"]),
            "open_by_area": by(roles.values()), "new_by_area": by(new), "new_by_place": dict(places.most_common(5)),
            "new_titles": sorted(r["title"] for r in new)[:15], "enough": len(new) >= ENOUGH,
            "note": "Open roles only: filled ones are gone, so this isn't a trend." if len(new) >= ENOUGH
            else "Too few to tell: %d new role%s." % (len(new), "" if len(new) == 1 else "s")}


def main(argv=None):
    p = argparse.ArgumentParser(description="Hiring signals from a company's own job board.")
    p.add_argument("rows", help="the JSON printed by job-scout's feeds.py fetch")
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--today")
    a = p.parse_args(argv)
    try:
        with open(a.rows, encoding="utf-8") as fh:
            rows = json.load(fh)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("expected a list of jobs")
    except (OSError, ValueError) as e:
        print("couldn't read %s: %s" % (a.rows, e), file=sys.stderr)
        return 2
    out = report(rows, day(a.today) or datetime.date.today(), a.days)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out["enough"] else 1


if __name__ == "__main__":
    sys.exit(main())
