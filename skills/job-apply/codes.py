#!/usr/bin/env python3
"""An emailed code that stops an application: may Claude enter it, and which one is it?

    python3 codes.py check code.json --plan MASTER_PLAN.md [--now 2026-12-30T10:06]

Optional. MASTER_PLAN.md turns it on with 'Emailed codes: Claude enters them'. Without that line, or with
'Emailed codes: I enter them', every code is the person's.

code.json: {"company": "Acme", "submitted_at": "2026-12-30T10:04", "approved": true,
            "page": "the text around the code box",
            "emails": [{"from": "...", "subject": "...", "received": "2026-12-30T10:05", "text": "..."}]}
approved: preflight.py said GO for this exact application and Submit was pressed after it.

ENTER   the code from the newest email for this application. Type it once, then never keep it.
WAIT    no email for this application yet: look again, for 3 minutes at most, then it's the person's.
PERSON  the person types it. Always, whatever the setting: a check that they're a human and not a bot
        (Greenhouse's says so), a texted or app code, a sign-in, password or account code, anything about money
        or ID, a code that was already refused, or an email that isn't clearly about this application.
Exit 0 ENTER, 3 WAIT, 1 PERSON. The code is printed for ENTER only and saved nowhere.
"""

import argparse
import datetime
import json
import re
import sys

MAX_AGE = 15  # minutes
HUMAN = re.compile(r"\bhuman\b|\bsecurity (?:check|challenge|verification)\b|\brobots?\b|\bbots?\b|\breal person\b|captcha|\bautomated\b|\bnot (?:an? )?(?:ai|machine)\b", re.I)
OTHER = re.compile(r"\bsign(?:ing)?[ -]?in\b|\blog(?:ging|ged)?[ -]?(?:in|into|on|onto)\b|\bverif\w+ (?:that )?(?:it'?s|this is) you\b|\b(?:your|confirm|verify) identity\b|\b(?:create|access|open|activate|set up|register)\w*\b[^.\n]{0,30}\b(?:profile|account|portal)\b|\bpassword|\bpasscode\b|two[- ](?:factor|step)|\b2fa\b|"
                   r"multi-factor|authenticator|new device|\byour account\b|\brecover|\bpayment|\bbank\b|\bcard\b|"
                   r"\bpassport\b|\bppsn?\b|\bnational insurance\b", re.I)
PHONE = re.compile(r"\bsms\b|whatsapp|\bcall(?:ed|ing)? you\b|\bsent (?:a code )?to \+?[\d(][\d ()*\u2022-]{6,}|\btext(?:ed)? message\b|\btexted\b|\byour (?:phone|mobile)\b|\bphone number\b", re.I)
REFUSED = re.compile(r"\b(?:incorrect|invalid|wrong|expired)\b[^.\n]{0,30}\bcode\b|\bcode\b[^.\n]{0,30}\b(?:incorrect|invalid|"
                     r"wrong|expired)\b(?! (?:in|after|within))", re.I)
CODE = re.compile(r"(?<![\w-])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{4,10}(?![\w-])")
CUE = re.compile(r"\bcode\b", re.I)


def setting(plan):
    """True only for a clear 'Emailed codes: Claude enters them'."""
    m = re.search(r"^\W*emailed codes\W*(.*)$", plan or "", re.I | re.M)
    return bool(m and re.match(r"(?:claude|on\b|yes\b)", m.group(1).strip(), re.I)
                and not re.search(r"\b(?:never|not|don't|off|no)\b", m.group(1), re.I))


def when(s):
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def minutes(a, b):
    """a minus b in minutes, or None when one is missing or only one has a time zone."""
    if a is None or b is None or (a.tzinfo is None) != (b.tzinfo is None):
        return None
    return (a - b).total_seconds() / 60


def about(company, email):
    name = re.sub(r"\b(?:ltd|limited|inc|plc|llc|gmbh|dac)\b\.?", "", str(company or "").lower())
    words = re.findall(r"[a-z0-9]+", name)
    text = " ".join(re.findall(r"[a-z0-9]+", ("%s %s" % (email.get("subject"), email.get("text"))).lower()))
    return bool(words) and " %s " % " ".join(words) in " %s " % text


def codes_in(text):
    """Codes in the text: on a line that says 'code', or alone on a line after one."""
    found, cue = [], False
    for line in str(text or "").splitlines():
        if CUE.search(line):
            found += CODE.findall(line)
            cue = True
        elif cue and CODE.fullmatch(line.strip()):
            found.append(line.strip())
    return list(dict.fromkeys(x for x in found if not re.fullmatch(r"(?:19|20)\d\d", x)))


def check(d, plan, now):
    """(verdict, reason, code or None)"""
    if not setting(plan):
        return "PERSON", "the plan doesn't say 'Emailed codes: Claude enters them'", None
    if d.get("approved") is not True:
        return "PERSON", "this application has no approval and GO on record", None
    sent = when(d.get("submitted_at"))
    if sent is None:
        return "PERSON", "no time for the Submit, so the right email can't be told from an old one", None
    page = str(d.get("page") or "").replace("\u2019", "'")
    if not page.strip():
        return "PERSON", "the page's own words weren't read, so what the code is for isn't known", None
    if REFUSED.search(page):
        return "PERSON", "the page refused a code: no guessing and no second try", None
    mine = []
    for e in d.get("emails") or []:
        if isinstance(e, dict) and about(d.get("company"), e):
            after = minutes(when(e.get("received")), sent)
            if after is not None and after >= -1:
                mine.append((after, e))
    mine.sort(key=lambda x: x[0])
    email = mine[-1][1] if mine else {}
    text = "\n".join((page, str(email.get("subject") or ""), str(email.get("text") or "")))
    for rx, why in ((HUMAN, "it's a check that a human is applying, so a human answers it"),
                    (PHONE, "it's a phone code"), (OTHER, "it's about a sign-in, an account, money or ID, not this form")):
        if rx.search(text):
            return "PERSON", why, None
    if not mine:
        return "WAIT", "no email about %s since Submit" % (d.get("company") or "this application"), None
    age = minutes(now, when(email.get("received")))
    if age is None or age > MAX_AGE:
        return "PERSON", "the newest email is over %d minutes old, or its time isn't clear" % MAX_AGE, None
    found = codes_in(email.get("text")) or codes_in(email.get("subject"))
    if len(found) != 1:
        return "PERSON", "%s in the email" % ("no clear code" if not found else "more than one possible code"), None
    return "ENTER", "the newest email for this application; type it once", found[0]


def main(argv=None):
    p = argparse.ArgumentParser(description="May Claude enter this emailed code?")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("file")
    c.add_argument("--plan", default="MASTER_PLAN.md")
    c.add_argument("--now")
    a = p.parse_args(argv)
    try:
        with open(a.file, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as e:
        print("PERSON  can't read %s (%s)" % (a.file, e))
        return 1
    try:
        with open(a.plan, encoding="utf-8") as fh:
            plan = fh.read()
    except OSError:
        plan = ""
    now = when(a.now)
    if now is None:
        sent = when(d.get("submitted_at"))
        now = datetime.datetime.now(datetime.timezone.utc) if sent and sent.tzinfo else datetime.datetime.now()
    verdict, why, code = check(d, plan, now)
    print("%s  %s%s" % (verdict, why, ": " + code if code else ""))
    return {"ENTER": 0, "WAIT": 3, "PERSON": 1}[verdict]


if __name__ == "__main__":
    sys.exit(main())
