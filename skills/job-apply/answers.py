#!/usr/bin/env python3
"""Sort an application form's questions: what Claude may fill, and what only the person answers.

    python3 answers.py form.json [--bank jobsearch/pipeline.json]
    python3 answers.py lengths filled.json     # before stopping at Submit: anything the form will cut off?

form.json: a list of questions, each a string or {"label": "...", "type": "text|select|checkbox|file", "required": true}.

Each question gets one of:
  FILL       a fact from PROFILE.md or EVIDENCE.md (name, links, education, availability)
  DRAFT      a written answer Claude drafts from evidence, for the person to approve
  YOU        only the person answers: the right to work and sponsorship, salary history,
             expected pay (Claude may suggest a market-based range), diversity and
             equality questions, health and adjustments, criminal record, age or date
             of birth, references' contact details, ID and bank numbers, legal
             declarations and consent boxes
  SKIP-PASSWORD  never typed by Claude: the person logs in themselves

Consent questions get a note: a marketing or talent-pool consent (sharing your
details for advertising, newsletters, future roles) is not a condition of being
considered, and 'required' means an option must be picked, not that it must be
Yes. Recording consent for interviews is the person's choice.

With --bank, the job list's answers_bank table ({question, answer, reuse: true, date})
holds answers the person gave once and said to reuse (notice period, a salary-range
answer, "how did you hear", work-pattern preferences, a standard 'why this field'):
a YOU or DRAFT question that matches one becomes BANK, filled with the person's own
answer and still shown in the preview, so the same question never costs a tap twice
(from AIHawk's answer file). Eligibility, declarations, consent, health and diversity
questions are never banked: they stay YOU every time.

Prints a table and exits 1 if any required question is YOU (so the form can't be
called finished until the person has answered it).

lengths: filled.json is a list of {"label", "answer", "max_length"} read back from
the form. Many forms silently cut text at their limit (255 characters is common);
this lists every answer that's too long, so it can be shortened before Submit.
Ideas from please-hire-me's field notes (MIT, Alex Wang).
"""

import argparse
import json
import re
import sys

# Only the person answers these, and a saved answer is never reused for them: the right answer
# depends on the country, the job and the day.
ELIGIBILITY = (r"right to (?:live|work)|work(?:ing)? (?:permit|authori[sz]ation|permission|rights|visa)|visa|sponsor|"
               r"stamp ?\d|eligib|(?:authori[sz]ed|entitled|permitted|allowed|permission) to (?:\w+ and )?(?:legally )?work|"
               r"legally (?:work|able|allowed|permitted|entitled)|citizen|nationality|immigration|"
               r"(?:employment|residence|residency|skills) permit|settled status|security clearance")
DIVERSITY = (r"gender|\bsex\b|pronoun|ethnic|\brac(?:e|ial)\b|hispanic|latin[oax]\b|religio|belief|sexual orientation|"
             r"sexuality|lgbt|transgender|disab|neurodiver|marital|civil (?:status|partner)|family status|traveller|"
             r"veteran|\bage\b|how old|(?:over|under|at least) (?:16|18|21)\b|date of birth|\bdob\b|pregnan|"
             r"caring responsib|carer|socio-?economic")
HEALTH = (r"health|medical|criminal|convict|offence|garda vett|background check|\bdbs\b|"
          r"reasonable adjustment|adjustments? (?:for|to|during)|(?:need|require|request)\w* .{0,30}(?:accommodation|adjustment)")
DECLARATION = (r"i (?:agree|consent|confirm|declare|certify|understand|accept|authori[sz]e)\b|\bconsent\b|opt[- ](?:in|out)|"
               r"terms and conditions|privacy (?:notice|policy)|declaration|signature|by submitting|acknowledg|"
               r"data (?:protection|transfer|processing)|gdpr|export control|sanction|embargo|"
               r"previously (?:worked|been employed)|worked for .* before|non-?compete|restrictive covenant|"
               r"conflicts? of interest|(?:dismissed|fired|terminated) from|"
               r"(?:relative|family member|relation)s?\b.{0,40}(?:work|employ)")
IDENTITY = (r"\bpps\b|national insurance|social security|\bssn\b|passport|driving licen[cs]e number|tax (?:number|id)|"
            r"bank (?:account|details)|\biban\b")
MARKETING = (r"marketing|newsletter|talent (?:community|pool)|(?:email|contact|notify) me about|"
             r"future (?:job |roles|opportunities|openings|vacancies)")
PAY = (r"salar|remunerat|compensation|\bpay (?:expect|require|range|rate)|(?:expected|desired|current|minimum|target) pay|"
       r"(?:current|expected|desired) (?:package|base|ote)\b|\bote\b|(?:day|hourly|daily) rate")
PAST_PAY = r"(?:current|previous|past|last|present|history).{0,20}(?:salar|pay\b|compensation|package|base\b|ote\b)|salary history"

RULES = [
    ("SKIP-PASSWORD", r"password|passcode|security question|one-time code|otp\b|verification code"),
    # A story about work is drafted from evidence even when it mentions health, pay or disability.
    ("DRAFT", r"^(?:please )?(?:describe|tell us about|give (?:us )?an example of|share an example of) (?:a|an|your|one) "
              r"(?:time|project|example|experience|situation|occasion|achievement)"),
    ("YOU", ELIGIBILITY),
    ("YOU", PAY + "|" + PAST_PAY),
    ("YOU", DIVERSITY),
    ("YOU", HEALTH),
    ("YOU", DECLARATION),
    ("YOU", IDENTITY),
    ("YOU", r"referee|reference(?:'s|s')? (?:name|email|phone|contact)"),
    ("YOU", MARKETING),
    ("DRAFT", r"why (?:do you|are you|this)|tell us|describe|cover letter|motivation|what interests|additional information|anything else|example of|a time when|competenc"),
    ("FILL", r"how did you hear|hear about (?:this|us)|(?:current|most recent|previous) (?:company|employer)|name|email|phone|mobile|address|city|location|linkedin|github|portfolio|website|degree|university|college|school|graduat|qualification|employer|job title|start date|notice period|availability|relocat|language|years of experience|cv|resume|résumé"),
]


NOTES = [
    (r"marketing|advertis|third[- ]part|newsletter|talent (?:community|pool)|(?:email|contact|notify) me about|future (?:job |roles|opportunities|openings|vacancies)",
     "consent beyond this application: not a condition; the privacy-preserving answer is fine"),
    (r"record(?:ed|ing)? (?:the |your )?interview|interview.{0,20}record", "interview recording: the person's choice"),
]


def filled(row):
    """json.load's object_hook: an empty cell (null) in an export reads as a missing field."""
    return {k: v for k, v in row.items() if v is not None}


def note(label):
    low = label.lower()
    return next((n for pat, n in NOTES if re.search(pat, low)), "")


def lengths(rows):
    out = []
    for r in rows:
        mx = r.get("max_length")
        n = len(r.get("answer", ""))
        if mx and n > int(mx):
            out.append("%s: %d characters, the field takes %s; shorten it before Submit" % (r.get("label"), n, mx))
    return out


def classify(label):
    low = label.lower()
    for kind, pat in RULES:
        if re.search(pat, low):
            return kind
    return "DRAFT"


NEVER_BANK = re.compile("|".join((ELIGIBILITY, DIVERSITY, HEALTH, DECLARATION, IDENTITY, MARKETING, PAST_PAY,
                                  r"declar|confirm|certify|agree|referee|reference")), re.I)

# Words that make a question about someone or something else: a saved 'Name' is never the answer to
# 'Current company name', nor 'Email' to 'Manager's email'.
OTHERS = set("""company employer employers organisation organization business manager supervisor referrer referred
referral reference references recruiter emergency relative relatives friend spouse partner parent guardian school
university college institution user username account preferred former previous before middle maiden team colleague
employee""".split())


def bank_answer(label, bank):
    """A saved answer to the same question, or None. Never for eligibility, declarations, health, diversity or IDs."""
    if NEVER_BANK.search(label or ""):
        return None
    stop = {"what", "are", "your", "the", "you", "for", "this", "role", "job", "have", "with", "does", "did", "how",
            "please", "state", "give", "our", "any", "would", "will", "can", "about", "and", "current"}
    words = set(re.findall(r"[a-z]{3,}", (label or "").lower())) - stop
    best, score = None, 0
    for row in bank or []:
        saved = str(row.get("question") or "")
        if not row.get("reuse") or NEVER_BANK.search(saved):
            continue
        q = set(re.findall(r"[a-z]{3,}", saved.lower())) - stop
        if (words ^ q) & OTHERS:
            continue
        overlap = min(len(words & q) / float(len(q) or 1), 2 * len(words & q) / float(len(words) or 1))
        if overlap > score:
            best, score = row, overlap
    return best if score >= 0.6 else None


def main(argv=None):
    p = argparse.ArgumentParser(description="Which form questions Claude may fill and which are yours.")
    p.add_argument("form", help="form.json, or 'lengths' then filled.json")
    p.add_argument("filled", nargs="?")
    p.add_argument("--bank", help="the job list (its answers_bank table)")
    a = p.parse_args(argv)
    bank = json.load(open(a.bank, encoding="utf-8"), object_hook=filled).get("answers_bank", []) if a.bank else []
    if a.form == "lengths":
        bad = lengths(json.load(open(a.filled, encoding="utf-8")))
        for b in bad:
            print("TOO LONG  " + b)
        print("All answers fit." if not bad else "%d answer(s) would be cut off." % len(bad))
        return 1 if bad else 0
    qs = json.load(open(a.form, encoding="utf-8"))
    blocked = 0
    for q in qs:
        label = q if isinstance(q, str) else q.get("label", "")
        req = (not isinstance(q, str)) and bool(q.get("required"))
        kind = classify(label)
        banked = bank_answer(label, bank) if kind in ("YOU", "DRAFT", "FILL") else None
        if banked:
            print("%-13s %s  [your saved answer: %s]" % ("BANK", label, banked.get("answer")))
            continue
        if kind == "YOU" and req:
            blocked += 1
        n = note(label)
        print("%-13s %s%s%s" % (kind, label, " (required)" if req else "", ("  [" + n + "]") if n else ""))
    if blocked:
        print("\n%d required question(s) only you can answer. Claude leaves them blank and flagged." % blocked)
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
