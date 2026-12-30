#!/usr/bin/env python3
"""Cheap first pass: drop what plainly doesn't fit before Claude reads or scores anything.

    python3 triage.py --rows found.json --pipeline jobsearch/pipeline.json --prefs PREFERENCES_AND_SCORING.md [--json]

found.json: the raw rows from every source in one list ({title, company, location, url,
posted, remote, ref}; feeds.py shortlist, the Indeed connector and alert emails all give
these). The scoring JSON's optional "triage" block sets the rules:
  {"titles": ["account executive", "business development"],   # at least one must appear
   "exclude_titles": ["senior", "principal", "director", "intern"],
   "locations": ["dublin", "ireland", "remote"], "days": 30,
   "exclude_companies": ["Acme"], "exclude_industries": ["defence"]}
With no triage block nothing is filtered, and this says so.
A job already on the job list (by link or reference), a duplicate within the batch, a
title outside the families or with an excluded word, the wrong place, an ad older than
`days`, or an excluded company is dropped here, with a count by reason. Only the rest
go through the posting check, the gates and scoring, which is where the usage goes.
career-ops showed deduplication saves more than better scoring; this is that, at no
cost. Nothing is dropped for being a stretch: level and fit are scored, not filtered.
"""

import argparse
import datetime
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from feeds import seen_keys  # noqa: E402


def filled(row):
    """json.load's object_hook: an empty cell (null) in an export reads as a missing field."""
    return {k: v for k, v in row.items() if v is not None}


def norm(s):
    """Lower case, accents off, '&' as 'and', any alphabet kept: 'Nestlé' = 'Nestle', and '楽天' is still a name."""
    s = unicodedata.normalize("NFKD", str(s or "")).casefold()
    s = re.sub("[\u0300-\u036f'\u2019]", "", s).replace("&", " and ")
    s = s.translate({0xf8: "o", 0x142: "l", 0x111: "d", 0xe6: "ae", 0x153: "oe"})
    return " ".join(re.sub(r"[\W_]+", " ", unicodedata.normalize("NFC", s)).split())


def firm(s):
    """A company name without its legal ending, so 'Acme Ltd' and 'Acme' match."""
    return re.sub(r"\s+(?:ltd|limited|plc|inc|llc|gmbh|dac|uc|clg|sa|ag|bv)$", "", norm(s))


def rules_from(prefs_path):
    if not prefs_path or not os.path.exists(prefs_path):
        return {}
    text = open(prefs_path, encoding="utf-8").read()
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    prefs = json.loads(text) if prefs_path.endswith(".json") else json.loads(m.group(1)) if m else {}
    rules = dict(prefs.get("triage") or {})
    cur = prefs.get("current_job") if isinstance(prefs.get("current_job"), dict) else {}
    group = cur.get("group") or []
    own = [c for c in [cur.get("employer")] + (group if isinstance(group, list) else [group]) if c]
    if own:  # never show someone in work a job at their own employer or its group
        rules["exclude_companies"] = list(rules.get("exclude_companies") or []) + own
    return rules


def triage(rows, rules, seen=(), today=None):
    today = today or datetime.date.today()
    titles = [norm(t) for t in rules.get("titles", [])]
    excl = [norm(t) for t in rules.get("exclude_titles", [])]
    places = [norm(p) for p in rules.get("locations", [])]
    companies = [firm(c) for c in rules.get("exclude_companies", []) if firm(c)]
    industries = [norm(i).replace("defense", "defence") for i in rules.get("exclude_industries", []) if norm(i)]
    days = rules.get("days")
    keep, dropped, batch = [], {}, set()

    def drop(reason):
        dropped[reason] = dropped.get(reason, 0) + 1

    for r in rows:
        url = str(r.get("url", "")).rstrip("/").lower()
        key = url or "%s|%s|%s" % (norm(r.get("company")), norm(r.get("title")), norm(r.get("location")))
        dup_key = "%s|%s" % (norm(r.get("company")), norm(r.get("title")))
        t = " %s " % norm(r.get("title"))
        if url in seen or (r.get("ref") and str(r["ref"]).lower() in seen):
            drop("already on the job list")
        elif key in batch or dup_key in batch:
            drop("duplicate in this batch")
        elif any((firm(r.get("company")) + " ").startswith(c + " ") for c in companies):
            drop("excluded company")
        elif any(" %s " % i in " %s " % norm(" ".join(str(r.get(k) or "") for k in ("industry", "company", "title")))
                 .replace("defense", "defence") for i in industries):
            drop("excluded industry")
        elif titles and not any(" %s " % x in t or x in t for x in titles):
            drop("title outside the role families")
        elif any(" %s " % x in t for x in excl):
            drop("excluded title word")
        elif places and not (any(p in norm(r.get("location")) for p in places)
                             or (r.get("remote") and "remote" in places)):
            drop("wrong place")
        elif days and r.get("posted") and _age(r["posted"], today) is not None and _age(r["posted"], today) > days:
            drop("older than %d days" % days)
        else:
            keep.append(r)
            batch.update([key, dup_key])
            continue
        batch.add(key)
    return {"read": len(rows), "keep": keep, "dropped": dropped}


def _age(posted, today):
    try:
        return (today - datetime.date.fromisoformat(str(posted)[:10])).days
    except ValueError:
        return None


def main(argv=None):
    p = argparse.ArgumentParser(description="Free first-pass filter before scoring.")
    p.add_argument("--rows", required=True)
    p.add_argument("--pipeline")
    p.add_argument("--prefs")
    p.add_argument("--today")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    rows = json.load(open(a.rows, encoding="utf-8"))
    seen = seen_keys(json.load(open(a.pipeline, encoding="utf-8"), object_hook=filled)) if a.pipeline else set()
    rules = rules_from(a.prefs)
    if not set(rules) - {"exclude_companies"}:
        print("WARN  no triage block in %s: nothing was filtered by title, place or age. Add one "
              "(score.py example-prefs shows it)." % (a.prefs or "the preferences (pass --prefs)"), file=sys.stderr)
    out = triage(rows, rules, seen, today)
    if a.json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
    else:
        print("Read %d, kept %d for scoring; dropped: %s" % (out["read"], len(out["keep"]), ", ".join(
            "%d %s" % (n, k) for k, n in sorted(out["dropped"].items(), key=lambda x: -x[1])) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
