#!/usr/bin/env python3
"""Career exploration, kept honest: a sourced shortlist, cheap tests, and a page to share.

    python3 explore.py check fields.json --evidence EVIDENCE.md [--today 2026-12-30]
    python3 explore.py next fields.json [--today 2026-12-30]
    python3 explore.py page fields.json --for adviser|family
    python3 explore.py revisit --file jobsearch/pipeline.json [--today 2026-12-30]

fields.json (written by Claude, corrected by the person):
  {"person": {"stage": "graduate", "energised_by": ["explaining things"], "drained_by": ["cold calling"],
              "dealbreakers": ["evening shifts"], "private": ["needs income by March"]},
   "fields": [{"name": "Customer success", "kind": "safe",
     "why": [{"says": "You like explaining things", "evidence": "Taught 12 new starters the till"}],
     "way_in": "Graduate or support role, then promotion", "time_to_entry": "1-3 months",
     "day": "Calls and emails with customers, notes, a weekly team review",
     "downside": "Targets, and unhappy customers",
     "conflicts": [],
     "pay": {"says": "EUR 30-36k to start", "source": "https://...", "date": "2026-10"},
     "demand": {"says": "...", "source": "https://...", "date": "2026-11"},
     "tests": {"ads_read": 5, "must_haves_met": 3, "must_haves": 5,
               "chat": {"date": "2027-01-08", "energy": 4}, "task": {"date": "2027-01-10", "energy": 5}},
     "decision": "testing"}]}

kind: safe (most must-haves already shown), stretch (reachable with work) or surprise (the person wouldn't have
named it). decision: open, testing, main, backup, parked or dropped.

check: FAIL a shortlist without a safe, a stretch and a surprise option; a reason that isn't in the person's own
  words or evidence; a pay or demand claim with no link or date, or older than 3 years; a promise ("perfect for
  you"). WARN on pay that doesn't say whose it is, figures over 18 months old, fewer than 5 or more than 8 fields, no downside, a clash with a dealbreaker.
next: what's still untested for each field being tested, and what the tests so far suggest: keep, park or keep
  testing. It never picks the career: the person does.
page: a short summary for a careers adviser or for family. Anything in "private", and any email address, phone
  number or date of birth, stays out.
revisit: reads the job list. A field with 30+ applications at least two weeks old and no interview, or 3+ debriefs
  whose wants_job is mostly 'no', is worth another look. Exit 1 when there is one. It asks; it changes nothing.
Standard library only.
"""

import argparse
import datetime
import json
import re
import sys

KINDS = ("safe", "stretch", "surprise")
DECISIONS = ("open", "testing", "main", "backup", "parked", "dropped")
ADS = 5
PROMISE = re.compile(r"\b(perfect (?:for you|fit|match|career)|born to|dream job|"
                     r"you(?:'ll| will) (?:definitely|certainly|love|succeed)|can't go wrong|recession[- ]proof|"
                     r"always (?:be )?in demand|your true calling)\b", re.I)
# "a guaranteed job" is a promise; "no guaranteed hours" and "hours aren't guaranteed" are honest downsides
GUARANTEE = re.compile(r"(?<!no )(?<!not )(?<!n't )(?<!never )(?<!without )(?<!nothing is )(?<!nothing )\bguarantee\w*\b"
                       r"(?! (?:minimum |weekly |paid )*(?:hours?|shifts?)\b)", re.I)
STAGE = re.compile(r"\b(start\w*|entry|junior|graduate|trainee|apprentice|assistant|average|median|typical\w*|scale|point \d|"
                   r"first year|years?|experience\w*|hour\w*|not found|minimum wage|varies)\b", re.I)
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|(?<![\w,.])(?:\+|\(?0)\d[\d ()-]{6,}\d(?!\w)|"
                     r"\b(?:born|date of birth|dob)\b[^.\n]*", re.I)
STOP = set("a an and are as at be been but by did do doing for from had has have i in is it like likes me my of on or "
           "our she so that the their them they things this to was we were what when with work working would you "
           "your enjoy enjoys good really".split())


def plain(s):
    s = str(s or "").translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: "-", 0x2014: "-"})
    return re.sub(r"\s+", " ", s).strip()


def words(s):
    return {w for w in re.findall(r"[a-z0-9+#]+", plain(s).lower()) if w not in STOP and len(w) > 1}


def month(s):
    m = re.match(r"^((?:19|20)\d\d)(?:-(\d\d))?(?:-(\d\d))?$", str(s or "").strip())
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2) or 12), int(m.group(3) or 1))
    except ValueError:
        return None


def many(x):
    """A list, whatever was saved: one string counts as a list of one."""
    return [x] if isinstance(x, (str, dict)) else [i for i in x if i is not None] if isinstance(x, list) else []


def rows(x):
    return [i for i in many(x) if isinstance(i, dict)]


def day(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def facts(evidence):
    """Evidence lines a reason may rest on. GUESSED, UNKNOWN and SUPERSEDED lines don't count."""
    return [plain(l) for l in evidence.splitlines()
            if l.strip() and not re.search(r"\b(GUESSED|UNKNOWN|UNVERIFIED|SUPERSEDED)\b", l)]


def supported(quote, lines):
    """The quote is in one evidence line: word for word, or nearly all its words with every number."""
    q = plain(quote).lower().strip(" .\"'")
    if not q:
        return False
    qw, qn = words(q), set(re.findall(r"\d[\d,.]*", q))
    for l in lines:
        low = l.lower()
        if len(q) >= 8 and q in low:
            return True
        if len(qw) >= 3 and len(qw & words(low)) / len(qw) >= 0.8 and qn <= set(re.findall(r"\d[\d,.]*", low)):
            return True
    return False


def live(fields):
    return [f for f in fields if f.get("decision", "open") not in ("parked", "dropped")]


def check(data, evidence, today):
    out = []
    fields = rows(data.get("fields"))
    person = data.get("person") if isinstance(data.get("person"), dict) else {}
    said = [plain(x) for k in ("energised_by", "drained_by", "values", "said") for x in many(person.get(k))]
    lines = facts(evidence) + said
    if not fields:
        return [("FAIL", "there are no fields to compare")]
    for k in KINDS:
        if not any(f.get("kind") == k for f in fields):
            out.append(("FAIL", "no %s option: every shortlist has a safe, a stretch and a surprise one" % k))
    if not 5 <= len(fields) <= 8:
        out.append(("WARN", "%d fields: 5-8 is enough to react to without being too many" % len(fields)))
    names = [plain(f.get("name")).lower() for f in fields]
    for n in sorted({n for n in names if names.count(n) > 1}):
        out.append(("FAIL", "'%s' is listed twice" % n))
    for i, f in enumerate(fields, 1):
        who = plain(f.get("name")) or "field %d" % i
        if not plain(f.get("name")):
            out.append(("FAIL", "field %d has no name" % i))
        if f.get("kind") not in KINDS:
            out.append(("FAIL", "%s: kind must be safe, stretch or surprise" % who))
        if f.get("decision", "open") not in DECISIONS:
            out.append(("FAIL", "%s: decision must be one of %s" % (who, ", ".join(DECISIONS))))
        why = many(f.get("why"))
        if not why:
            out.append(("FAIL", "%s: no reason it fits this person" % who))
        for w in why:
            quote = w.get("evidence") if isinstance(w, dict) else ""
            if not quote:
                out.append(("FAIL", "%s: a reason with nothing behind it (%s)" % (
                    who, plain(w.get("says") if isinstance(w, dict) else w)[:60])))
            elif not supported(quote, lines):
                out.append(("FAIL", "%s: '%s' isn't in the evidence or what the person said" % (who, plain(quote)[:70])))
        for key, label in (("way_in", "the way in"), ("day", "what a normal day is like")):
            if not plain(f.get(key)):
                out.append(("FAIL", "%s: %s is missing" % (who, label)))
        if not plain(f.get("downside")):
            out.append(("WARN", "%s: no downside given, and every job has one" % who))
        for key in ("pay", "demand"):
            c = f.get(key)
            if not isinstance(c, dict) or not plain(c.get("says")):
                out.append(("FAIL", "%s: no %s given (write 'not found' with where you looked, if so)" % (who, key)))
                continue
            if not re.match(r"^https?://[^\s/]+\.[^\s/]+", str(c.get("source") or "")):
                out.append(("FAIL", "%s: %s has no link to its source" % (who, key)))
            if key == "pay" and not STAGE.search(plain(c["says"])):
                out.append(("WARN", "%s: say who the pay is for (to start, with 3 years, an average)" % who))
            d = month(c.get("date"))
            if not d:
                out.append(("FAIL", "%s: %s has no date (YYYY or YYYY-MM)" % (who, key)))
                continue
            age = (today - d).days
            if age < -31 and d.year > today.year:
                out.append(("FAIL", "%s: %s is dated in the future (%s)" % (who, key, c.get("date"))))
            elif age > 3 * 366:
                out.append(("FAIL", "%s: %s is over 3 years old (%s): find a newer figure" % (who, key, c.get("date"))))
            elif age > 548:  # a yearly guide stays current until the next one is out
                out.append(("WARN", "%s: %s is over 18 months old (%s): say so" % (who, key, c.get("date"))))
        for c in many(f.get("conflicts")):
            out.append(("WARN", "%s clashes with a dealbreaker: %s. Say so before anything else about it"
                        % (who, plain(c))))
        text = " ".join(plain(x) for x in _strings(f))
        m = PROMISE.search(text) or GUARANTEE.search(text)
        if m:
            out.append(("FAIL", "%s: '%s' is a promise nobody can make" % (who, m.group(0))))
    if person.get("dealbreakers"):
        for f in fields:
            if "conflicts" not in f:
                out.append(("WARN", "%s: not checked against the dealbreakers" % plain(f.get("name"))))
    mains = [f for f in fields if f.get("decision") == "main"]
    if len(mains) > 1:
        out.append(("FAIL", "%d main fields: choose one, the other is the backup" % len(mains)))
    testing = [f for f in fields if f.get("decision") == "testing"]
    if len(testing) > 3:
        out.append(("WARN", "%d fields being tested at once: 2-3 is enough" % len(testing)))
    if not any(s == "FAIL" for s, _ in out):
        out.append(("PASS", "%d fields, each with a reason of the person's own, a source and a date" % len(fields)))
    return out


def _strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            if k != "source":
                yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str):
        yield x


def number(x, default=0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def suggest(f):
    """(suggestion, why, what's left) for one field, from its tests."""
    t = f.get("tests") if isinstance(f.get("tests"), dict) else {}
    left = []
    ads = int(number(t.get("ads_read")))
    if ads < ADS:
        left.append("read %d more real ad%s with me (5 minutes)" % (ADS - ads, "" if ADS - ads == 1 else "s"))
    energies = []
    for key, todo in (("chat", "one 15-minute chat with someone who does it"),
                      ("task", "one small task from the job (an hour or two)")):
        d = t.get(key) if isinstance(t.get(key), dict) else {}
        e = number(d.get("energy"), None)
        if e is None or not 1 <= e <= 5:
            left.append(todo)
        else:
            energies.append(e)
    need, met = number(t.get("must_haves")), number(t.get("must_haves_met"))
    cover = met / need if need else None
    if len(energies) < 2 and not (energies and min(energies) <= 1):
        return "KEEP TESTING", "not enough tried yet to judge", left
    avg = sum(energies) / len(energies)
    if avg <= 2:
        return "PARK", "the parts tried took more energy than they gave (%.1f out of 5)" % avg, left
    if avg >= 3.5:
        if cover is not None and cover < 0.34:
            return "KEEP, WITH A BRIDGE", "liked it (%.1f out of 5), but few must-haves are met yet (%d of %d): " \
                   "look for a step in between" % (avg, met, need), left
        return "KEEP", "liked it (%.1f out of 5)%s" % (
            avg, "" if cover is None else ", and %d of %d must-haves are met" % (met, need)), left
    return "KEEP TESTING", "mixed so far (%.1f out of 5): try a different side of it" % avg, left


def next_steps(data, today):
    fields = live(rows(data.get("fields")))
    chosen = [f for f in fields if f.get("decision") in ("testing", "main", "backup")]
    out = []
    if not chosen:
        out.append("Nothing is being tested yet. Which 2 or 3 of these would you like to try? %s"
                   % ", ".join(plain(f.get("name")) for f in fields))
        return out
    for f in chosen:
        s, why, left = suggest(f)
        out.append("%s: %s. %s." % (plain(f.get("name")), s, why[:1].upper() + why[1:]))
        if left:
            out.append("  Next: %s" % left[0])
    keep = [f for f in chosen if suggest(f)[0].startswith("KEEP") and suggest(f)[0] != "KEEP TESTING"]
    if keep and not any(f.get("decision") == "main" for f in chosen):
        out.append("Ready to choose a main field%s? It's your call, and you can change it later."
                   % (" and a backup" if len(keep) > 1 else ""))
    if not keep and all(suggest(f)[0] == "PARK" for f in chosen):
        out.append("None of these suited you, which is a useful result. Go back to the shortlist, or start a new one "
                   "from what you disliked.")
    return out


INTERVIEWED = ("interview", "offer", "accepted")


def revisit(data, today, min_apps=30, wait=14, min_debriefs=3):
    """[(field, what the results say)] for fields whose results question the choice."""
    sent = {}
    for a in rows(data.get("applications")):
        if day(a.get("submitted")):
            sent.setdefault(str(a.get("job_id")), day(a["submitted"]))
    groups = {}
    for j in rows(data.get("jobs")):
        name = plain(j.get("role_family"))
        if name:
            groups.setdefault(name, []).append(j)
    out = []
    for name, jobs in sorted(groups.items()):
        old = [j for j in jobs if (day(j.get("applied")) or sent.get(str(j.get("id"))))
               and (today - (day(j.get("applied")) or sent[str(j.get("id"))])).days >= wait]
        met = [j for j in jobs if j.get("status") in INTERVIEWED or j.get("interviews")]
        if len(old) >= min_apps and not met:
            out.append((name, "%d applications, all at least %d days old, and no interview yet. Check the CV and the "
                              "route first; if they're sound, is it the right field?" % (len(old), wait)))
        said = [str(i.get("wants_job")).lower() for j in jobs for i in rows(j.get("interviews"))
                if i.get("wants_job") is not None]
        no = sum(x in ("no", "false") for x in said)
        if len(said) >= min_debriefs and no * 2 > len(said):
            out.append((name, "after %d of %d interviews you didn't want the job. What put you off: the work, the "
                              "company or the people?" % (no, len(said))))
    return out


def clean(s, private, figures=False):
    """Private things and contact details out. figures: a pay range is all digits, so numbers stay."""
    s = plain(s) if figures else CONTACT.sub("[left out]", plain(s))
    for p in private:
        if plain(p):
            s = re.sub(re.escape(plain(p)), "[left out]", s, flags=re.I)
    return s


def page(data, reader):
    person = data.get("person") if isinstance(data.get("person"), dict) else {}
    private = many(person.get("private"))
    c = lambda s: clean(s, private)  # noqa: E731
    fields = live(rows(data.get("fields")))
    order = {"main": 0, "backup": 1, "testing": 2, "open": 3}
    fields.sort(key=lambda f: order.get(str(f.get("decision", "open")), 3))
    out = ["# Career options I'm exploring", ""]
    if reader == "adviser":
        out += ["I'd like a second opinion on these. They came from my own answers and from sources I've linked.", ""]
        for key, label in (("energised_by", "What gives me energy"), ("drained_by", "What drains me"),
                           ("dealbreakers", "What I need or can't do")):
            if person.get(key):
                out.append("- **%s:** %s" % (label, "; ".join(c(x) for x in many(person[key]))))
        out.append("")
    else:
        out += ["Nothing is decided. I'd like to hear what you think, and whether you know anyone who does one of "
                "these.", ""]
    for f in fields:
        out.append("## %s%s" % (c(f.get("name")), {"main": " (my first choice so far)", "backup": " (my backup)",
                                                 "testing": " (trying it out)"}.get(str(f.get("decision")), "")))
        out.append("- **Why it might suit me:** %s" % "; ".join(c(w.get("says")) for w in rows(f.get("why"))))
        out.append("- **A normal day:** %s" % c(f.get("day")))
        out.append("- **How people get in:** %s%s" % (c(f.get("way_in")), " (%s)" % c(f["time_to_entry"])
                                                      if f.get("time_to_entry") else ""))
        for key, label in (("pay", "Pay"), ("demand", "Demand")):
            x = f.get(key) if isinstance(f.get(key), dict) else {}
            if x.get("says"):
                out.append("- **%s:** %s ([source](%s), %s)" % (label, clean(x["says"], private, figures=True),
                                                                x.get("source"), x.get("date")))
        if f.get("downside"):
            out.append("- **The hard part:** %s" % c(f["downside"]))
        out.append("")
    out += ["## Questions I'd like to ask", ""]
    if reader == "adviser":
        out += ["1. Is there a way into any of these that I've missed?",
                "2. Which local courses, schemes or employers should I look at, and when do they open?",
                "3. What would you test before choosing?",
                "4. Is there an option you'd have expected to see here?"]
    else:
        out += ["1. Which of these can you picture me doing, and why?",
                "2. Do you know anyone who does one of these and might talk to me for 15 minutes?",
                "3. What would worry you about my first choice?"]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Check a career shortlist, plan its tests, and make a page to share.")
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("check")
    k.add_argument("file")
    k.add_argument("--evidence", action="append", required=True)
    k.add_argument("--today")
    n = sub.add_parser("next")
    n.add_argument("file")
    n.add_argument("--today")
    g = sub.add_parser("page")
    g.add_argument("file")
    g.add_argument("--for", dest="reader", choices=("adviser", "family"), required=True)
    r = sub.add_parser("revisit")
    r.add_argument("--file", required=True)
    r.add_argument("--today")
    a = p.parse_args(argv)
    try:
        with open(a.file, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("it isn't a JSON object")
    except (OSError, ValueError) as e:
        print("FAIL  can't read %s: %s" % (a.file, e))
        return 1
    today = day(getattr(a, "today", None)) or datetime.date.today()
    if a.cmd == "revisit":
        found = revisit(data, today)
        for name, msg in found:
            print("%s: %s" % (name, msg))
        if not found:
            print("No field needs another look on the results so far.")
        return 1 if found else 0
    if a.cmd == "check":
        text = ""
        for path in a.evidence:
            try:
                with open(path, encoding="utf-8") as fh:
                    text += fh.read() + "\n"
            except OSError:  # a first chat with no CV has no evidence file yet: their own words still count
                print("WARN  no %s yet: reasons are checked against what the person said only" % path)
        res = check(data, text, today)
        for st, msg in res:
            print("%-4s  %s" % (st, msg))
        return 1 if any(s == "FAIL" for s, _ in res) else 0
    if a.cmd == "next":
        print("\n".join(next_steps(data, today)))
        return 0
    print(page(data, a.reader), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
