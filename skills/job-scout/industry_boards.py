#!/usr/bin/env python3
"""The few specialist job boards worth using for an industry, and which of them earn their place.

    python3 industry_boards.py pick --industry payments --industry sales --country IE [--top 5]
    python3 industry_boards.py add --file jobsearch/pipeline.json --name "Fintech Careers"
    python3 industry_boards.py add --file jobsearch/pipeline.json --name "New board" --url https://... --read hand
    python3 industry_boards.py review --file jobsearch/pipeline.json [--weeks 4]

pick     up to five boards from industry_boards.json: the person's country first, then those with email alerts.
         An industry with no checked board says so and gives a search to run, with what to check before using
         what it finds. It never makes one up. Investor boards (Y Combinator, a16z...) are for finding companies:
         run feeds.py detect on a job link there, then read that company's own feed.
add      puts a board the person chose in the job list's job_sites table. Save its jobs with that name as source.
review   what each board brought since it was added: jobs saved, applied to, and interviews. One with nothing
         after four weeks is suggested for dropping, once its alerts are known to be arriving. The person decides.

read: 'alert' = the person signs up for its emails and Claude reads them in Gmail. 'hand' = the person opens it
or pastes from it. Nothing here opens a website. Exit 1: nothing to show (pick), or a board to look at (review).
"""

import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SAME_COUNTRY = {"GB": "UK", "IRELAND": "IE", "UNITED KINGDOM": "UK", "ENGLAND": "UK"}
APPLIED = ("applied", "screen", "interview", "offer", "accepted", "rejected")
INTERVIEWED = ("interview", "offer", "accepted")


def filled(row):
    """json.load's object_hook: an empty cell (null) in an export reads as a missing field."""
    return {k: v for k, v in row.items() if v is not None}


def norm(s):
    return " ".join(re.sub(r"[\W_]+", " ", str(s or "").casefold()).split())


def library():
    with open(os.path.join(HERE, "industry_boards.json"), encoding="utf-8") as fh:
        return json.load(fh)


def industries_for(words, lib):
    """The library's industries that a phrase such as 'payments sales' names, whole words only."""
    text = " %s " % norm(words)
    return [name for name, terms in lib["industries"].items()
            if any(" %s " % norm(t) in text for t in [name] + terms)]


def country_code(c):
    c = str(c or "").strip().upper()
    return SAME_COUNTRY.get(c, c)


def pick(wanted, country, top=5, lib=None):
    """(boards, phrases with no checked board). Each industry gets its best board before any gets a second."""
    lib, country = lib or library(), country_code(country)
    lists, missing = [], []
    for phrase in wanted:
        names = industries_for(phrase, lib)
        rows = [b for b in lib["boards"] if set(b["industries"]) & set(names)
                and (country in b["countries"] or "any" in b["countries"])]
        rows.sort(key=lambda b: (country not in b["countries"], b["read"] != "alert", b.get("kind") == "investor"))
        if rows:
            lists.append(rows)
        else:
            missing.append(phrase)
    out = []
    for i in range(max(map(len, lists), default=0)):
        for rows in lists:
            if i < len(rows) and rows[i] not in out:
                out.append(rows[i])
    return out[:top], missing


def add(data, name, today, url="", read=""):
    """(status, message). A board from the library brings its own address; any other needs one."""
    known = next((b for b in library()["boards"] if norm(b["name"]) == norm(name)), None)
    dead = next((b for b in library()["why_not"] if norm(b["name"]) == norm(name)), None)
    if dead:
        return "REFUSED", "%s: %s" % (dead["name"], dead["why"])
    if not known and not (re.match(r"https?://[^\s/]+\.[^\s/]+", url or "") and read in ("alert", "hand")):
        return "REFUSED", "%s isn't in the checked list: give its --url and --read (alert or hand)" % name
    rows = data.setdefault("job_sites", [])
    row = next((r for r in rows if norm(r.get("name")) == norm(name)), None)
    if row and row.get("status") != "dropped":
        return "SKIPPED", "%s is already on the list" % row["name"]
    if not row:
        row = {}
        rows.append(row)
    row.update(name=known["name"] if known else name, url=url or known["url"], read=read or known["read"],
               added=today.isoformat(), status="active")
    return "ADDED", row["name"]


def day(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def review(data, today, weeks=4):
    """One row per active board: what it brought since it was added, and what to do about it."""
    out = []
    for b in data.get("job_sites") or []:
        since = day(b.get("added"))
        if b.get("status") == "dropped" or not norm(b.get("name")) or since is None:
            continue
        jobs = [j for j in data.get("jobs") or [] if norm(b["name"]) in norm(j.get("source"))
                and (day(j.get("first_found")) or since) >= since]
        row = {"name": b["name"], "days": (today - since).days, "jobs": len(jobs),
               "applied": sum(bool(j.get("applied")) or j.get("status") in APPLIED for j in jobs),
               "interviews": sum(j.get("status") in INTERVIEWED or bool(j.get("interviews")) for j in jobs)}
        if row["days"] < 7 * weeks:
            row["say"] = "too early to tell"
        elif not jobs:
            row["say"] = ("nothing saved in %d days. %s, then drop it?" % (
                row["days"], "Check its emails are arriving" if b.get("read") == "alert" else "Check it was opened"))
        elif not row["applied"]:
            row["say"] = "jobs saved, none worth applying to: narrow the alert, or drop it?"
        else:
            row["say"] = "keep"
        out.append(row)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="Specialist job boards by industry.")
    sub = p.add_subparsers(dest="cmd", required=True)
    pk = sub.add_parser("pick")
    pk.add_argument("--industry", action="append", required=True)
    pk.add_argument("--country", required=True, help="two letters, e.g. IE or UK")
    pk.add_argument("--top", type=int, default=5)
    ad = sub.add_parser("add")
    ad.add_argument("--name", required=True)
    ad.add_argument("--url", default="")
    ad.add_argument("--read", default="", choices=("", "alert", "hand"))
    rv = sub.add_parser("review")
    rv.add_argument("--weeks", type=int, default=4)
    for x in (ad, rv):
        x.add_argument("--file", default="jobsearch/pipeline.json")
        x.add_argument("--today")
    a = p.parse_args(argv)
    if a.cmd == "pick":
        rows, missing = pick(a.industry, a.country, a.top)
        for b in rows:
            print("%s  %s\n    %s%s" % (b["name"], b["url"], "email alerts" if b["read"] == "alert" else "open by hand",
                                        "; " + b["note"] if b.get("note") else ""))
        for m in missing:
            print("%s: no checked board for %s. Search '%s jobs board %s', and use one only if it has jobs from the last "
                  "2 weeks, is free to apply through, and names the employers. Then: add --url --read."
                  % (m, country_code(a.country), m, a.country))
        print("(checked %s)" % library()["checked"])
        return 0 if rows else 1
    today = day(a.today) if a.today else datetime.date.today()
    if today is None:
        print("error: --today must be YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        with open(a.file, encoding="utf-8") as fh:
            data = json.load(fh, object_hook=filled)
    except (OSError, ValueError) as e:
        print("error: can't read %s (%s)" % (a.file, e), file=sys.stderr)
        return 2
    if a.cmd == "review":
        rows = review(data, today, a.weeks)
        for r in rows:
            print("%-32s %3d jobs, %d applied, %d interviews in %d days: %s" % (
                r["name"][:32], r["jobs"], r["applied"], r["interviews"], r["days"], r["say"]))
        if not rows:
            print("No boards chosen yet: run pick, and add the ones the person wants.")
        return 1 if any(r["say"].endswith("?") for r in rows) else 0
    status, msg = add(data, a.name, today, a.url, a.read)
    print("%s %s" % (status, msg))
    if status == "ADDED":
        with open(a.file + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        os.replace(a.file + ".tmp", a.file)
    return 2 if status == "REFUSED" else 0


if __name__ == "__main__":
    sys.exit(main())
