#!/usr/bin/env python3
"""Check company notes before anyone relies on them: every finding labelled, linked and dated.

    python3 notes_check.py acme.md [--today 2026-10-16]

A finding is a bullet line ('- ' or '* '). Each needs:
  a label: OFFICIAL, SEVERAL REPORTS, ONE REPORT or GUESS
  a link (http...) unless it's a GUESS
  a date (YYYY-MM or YYYY-MM-DD)
Notes older than 90 days (the 'Researched:' line, or the newest finding date) are due a refresh.
Lines with '(fill in)' are allowed and listed, never filled from memory.
Prints the research level: C (the ad and little else), B (enough to apply) or A (enough for a top job
or an interview), and what the next level needs. Save it as research_level on the company's row: job-apply's
preflight.py stops an application below the plan's level.
Exit 1 if any finding is missing its label or link.
A flat 'no' or 'never' (no layoffs, doesn't sponsor, no reviews) is warned: not
finding something isn't proof it doesn't exist, so say 'found no ... in <where>'.
"""

import argparse
import datetime
import re
import sys

LABELS = ("OFFICIAL", "SEVERAL REPORTS", "ONE REPORT", "GUESS")
DATE = re.compile(r"\b(20\d\d-\d\d(?:-\d\d)?)\b")
ABSOLUTE = re.compile(r"\b(?:no (?:layoffs|reviews|complaints|visa|sponsorship|remote|graduate|reports?)|never|does(?:n't| not) "
                      r"(?:sponsor|hire|offer|allow)|not hiring|there (?:are|is) no)\b", re.I)
FOUND_NO = re.compile(r"\b(?:found no|couldn't find|could not find|no .{0,40} found|none found|not found)\b", re.I)


# What each level answers. A finding counts once it has a label and isn't '(fill in)'; 'found no ...' counts.
QUESTIONS = {
    "why the job exists": r"why (?:the |this )?(?:job|role) exists|problem this hire",
    "the hiring system": r"applies through|hiring system|\bats\b",
    "who gets in": r"who gets in|who they hire|people hired",
    "the AI rule for applicants": r"\bai (?:policy|rule)|ai in applications",
    "what it changed": r"what it changed|used in (?:the )?(?:cv|application|answer|message)",
    "who doesn't get in, and why": r"who does(?:n't| not) get in|why people are (?:turned down|rejected)",
    "hiring stages": r"\bstages?\b|interview process",
    "something recent": r"\brecent\b|\bnews\b|\blaunch|\bfunding\b",
}
FOR_B = list(QUESTIONS)[:5]


def level(text):
    """('A' | 'B' | 'C', what the next level still needs)."""
    found = [l.strip()[2:] for l in text.splitlines() if l.strip().startswith(("- ", "* ")) and "(fill in)" not in l
             and any(x in l for x in LABELS)]
    have = {q for q, rx in QUESTIONS.items() if any(re.search(rx, l.split(":")[0] + ":", re.I) or re.match(rx, l, re.I)
                                                    for l in found)}
    need_b = [q for q in FOR_B if q not in have]
    if need_b:
        return "C", need_b
    need_a = [q for q in QUESTIONS if q not in have]
    return ("B", need_a) if need_a else ("A", [])


def check(text, today, warnings=None):
    errors, todo, dates = [], [], []
    warnings = warnings if warnings is not None else []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        m = re.match(r"Researched:\s*(20\d\d-\d\d-\d\d)", s, re.I)
        if m:
            dates.append(datetime.date.fromisoformat(m.group(1)))
        if not s.startswith(("- ", "* ")):
            continue
        if "(fill in)" in s:
            todo.append("line %d: %s" % (n, s[2:60]))
            continue
        if ABSOLUTE.search(s) and not FOUND_NO.search(s):
            warnings.append("line %d: not finding something isn't proof: write 'found no ... in <where you looked>': %s"
                            % (n, s[2:70]))
        label = next((l for l in LABELS if l in s), None)
        if not label:
            errors.append("line %d: no label (%s): %s" % (n, " / ".join(LABELS), s[2:70]))
        elif label != "GUESS" and "http" not in s:
            errors.append("line %d: %s finding has no link: %s" % (n, label, s[2:70]))
        d = DATE.search(s)
        if not d:
            errors.append("line %d: no date: %s" % (n, s[2:70]))
        else:
            v = d.group(1)
            try:
                dates.append(datetime.date.fromisoformat(v if len(v) == 10 else v + "-01"))
            except ValueError:
                errors.append("line %d: bad date %s" % (n, v))
    newest = max(dates) if dates else None
    stale = newest is None or (today - newest).days > 90
    return errors, todo, newest, stale


def main(argv=None):
    p = argparse.ArgumentParser(description="Every company-notes finding labelled, linked and dated.")
    p.add_argument("file")
    p.add_argument("--today")
    a = p.parse_args(argv)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    warns = []
    with open(a.file, encoding="utf-8") as fh:
        text = fh.read()
    errors, todo, newest, stale = check(text, today, warns)
    lv, need = level(text)
    for e in errors:
        print("FAIL  " + e)
    for w in warns:
        print("WARN  " + w)
    for t in todo:
        print("TODO  " + t)
    print("Newest finding: %s%s" % (newest or "none", "  (over 3 months old: refresh)" if stale else ""))
    print("Research level: %s%s" % (lv, "  (for the next level: %s)" % ", ".join(need) if need else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
