#!/usr/bin/env python3
"""Sort an application form's questions: what Claude may fill, and what only the person answers.

    python3 answers.py form.json [--bank jobsearch/pipeline.json]
    python3 answers.py lengths filled.json     # before stopping at Submit: anything the form will cut off?

form.json: a list of questions, each a string or {"label": "...", "type": "text|select|checkbox|file", "required": true}.

Each question gets one of:
  FILL       a fact from PROFILE.md or EVIDENCE.md (name, links, education, availability)
  DRAFT      a written answer Claude drafts from evidence, for the person to approve
  STORY      something that happened to the person ("your most memorable cold call"). Never drafted from
             nothing: use the saved story that fits (--bank's story_grid), or ask for it in a five-minute
             interview, once, and save it
  YOU        only the person answers: eligibility and sponsorship, salary history,
             expected pay (Claude may suggest a market-based range), diversity and
             equality questions, health, criminal record, age or date of birth,
             references' contact details, legal declarations and consent boxes
  SKIP-PASSWORD  never typed by Claude: the person logs in themselves

Consent questions get a note: a marketing or talent-pool consent (sharing your
details for advertising, newsletters, future roles) is not a condition of being
considered, and 'required' means an option must be picked, not that it must be
Yes. Recording consent for interviews is the person's choice.

Standing answers: the job list's standing_answers table holds what the person settled once: {topic, answer,
confirmed (date), scope}. A question on that topic becomes STANDING: filled with their words, and still shown
before sending. Topics: right to work (scope lists the countries it covers), notice, relocation, licence,
education, pay, marketing consent, privacy notice, recording, diversity, AI use, video. One over 180 days old, or
about a country outside its scope, goes back to YOU. Legal declarations, health and criminal record never stand.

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
import datetime
import json
import re
import sys

RULES = [
    ("SKIP-PASSWORD", r"password|passcode|security question|one-time code|otp\b|verification code"),
    ("YOU", r"(?:did|have|will) you (?:use|used)\b.{0,40}\b(?:ai|chatgpt|claude|llm|generative)\b|\b(?:ai|chatgpt)\b.{0,40}\b(?:this|your) (?:application|answers?|cv|cover letter|responses?)\b|\buse of ai\b"),
    ("YOU", r"agreement with (?:your|a|any) (?:current|former|previous)|non-?compete|non-?solicit|restrictive covenant|conflicts? of interest"),
    ("YOU", r"(?:completed|finished|hold|have|obtained)(?: \w+){0,3} (?:degree|bachelor|diploma)|\bdid you graduate\b|have you graduated|highest (?:level of )?(?:education|qualification)"),
    ("YOU", r"driving licen[cs]e|driver'?s licen[cs]e"),
    ("YOU", r"right to work|work permit|visa|sponsor|stamp \d|eligib|authori[sz]ed to work|citizenship|nationality"),
    ("YOU", r"current salary|salary history|previous salary|past salary|current (?:pay|compensation|package)|last salary"),
    ("YOU", r"expected salary|salary expectation|desired (?:salary|pay)|compensation expectation|expected pay"),
    ("YOU", r"gender|\bsex\b|pronoun|ethnic|\brace\b|religio|belief|sexual orientation|disabilit|marital|civil status|family status|traveller|veteran|\bage\b|how old|date of birth|\bdob\b|pregnan"),
    ("YOU", r"health|medical|criminal|conviction|offence|garda vett|background check consent"),
    ("YOU", r"i (?:agree|consent|confirm|declare|certify)|\bconsent\b|opt[- ](?:in|out)|terms and conditions|privacy (?:notice|policy)|declaration|signature"),
    ("YOU", r"referee|reference (?:name|email|phone|contact)"),
    ("YOU", r"marketing|newsletter|talent (?:community|pool)|(?:email|contact|notify) me about|future (?:job |roles|opportunities|openings|vacancies)"),
    ("YOU", r"export control|sanction|embargo|previously (?:worked|been employed)|worked for .* before"),
    ("YOU", r"acknowledg|data (?:protection|transfer|processing)|gdpr"),
    ("STORY", r"a time (?:when|you|that)|most memorable|proudest|example of (?:a|when|how you|something you)|(?:frustrated|angry|difficult) (?:customer|client|colleague)|best (?:month|quarter|deal)|biggest (?:win|failure|mistake|achievement)|tell us about (?:a|an|something) (?:\w+ ){0,3}(?:you|achievement|deal|project)"),
    ("DRAFT", r"why (?:do you|are you|this)|tell us|describe|cover letter|motivation|what interests|additional information|anything else|example of|a time when|competenc"),
    ("FILL", r"how did you hear|hear about (?:this|us)|(?:current|most recent|previous) (?:company|employer)|name|email|phone|mobile|address|city|location|linkedin|github|portfolio|website|degree|university|college|school|graduat|qualification|employer|job title|start date|notice period|availability|relocat|language|years of experience|cv|resume|résumé"),
]


NOTES = [
    (r"marketing|advertis|third[- ]part|newsletter|talent (?:community|pool)|(?:email|contact|notify) me about|future (?:job |roles|opportunities|openings|vacancies)",
     "consent beyond this application: not a condition; the privacy-preserving answer is fine"),
    (r"record(?:ed|ing)? (?:the |your )?interview|interview.{0,20}record", "interview recording: the person's choice"),
]


def note(label):
    low = label.lower()
    return next((n for pat, n in NOTES if re.search(pat, low)), "")


def lengths(rows):
    out = []
    for r in rows:
        mx = r.get("max_length")
        n = len(str(r.get("answer") or ""))
        if str(mx or "").strip().isdigit() and n > int(mx):
            out.append("%s: %d characters, the field takes %s; shorten it before Submit" % (r.get("label"), n, mx))
    return out


def classify(label):
    low = label.lower()
    for kind, pat in RULES:
        if re.search(pat, low):
            return kind
    return "DRAFT"


NEVER_BANK = re.compile(r"eligib|authori[sz]ed|sponsor|visa|citizenship|consent|declar|confirm|certify|agree|"
                        r"gender|ethnic|disabilit|health|criminal|conviction|religio|orientation|age\b|birth",
                        re.I)


def bank_answer(label, bank):
    if NEVER_BANK.search(label or ""):
        return None
    stop = {"what", "are", "your", "the", "you", "for", "this", "role", "job", "have", "with", "does", "did", "how",
            "please", "state", "give", "our", "any", "would", "will", "can"}
    words = set(re.findall(r"[a-z]{3,}", (label or "").lower())) - stop
    best, score = None, 0
    for row in bank or []:
        if not row.get("reuse"):
            continue
        q = set(re.findall(r"[a-z]{3,}", str(row.get("question", "")).lower())) - stop
        overlap = len(words & q) / float(len(q) or 1)
        if overlap > score:
            best, score = row, overlap
    return best if score >= 0.6 else None


STANDING = {
    "right to work": r"right to work|work permit|authori[sz]ed to work|eligible to work|visa|sponsor",
    "notice": r"notice period|when (?:can|could) you start|start date|earliest start",
    "relocation": r"relocat|willing to move",
    "licence": r"driving licen[cs]e|driver'?s licen[cs]e",
    "education": r"(?:completed|finished|hold|have|obtained)(?: \w+){0,3} (?:degree|bachelor|diploma)|did you graduate|have you graduated|highest (?:level of )?(?:education|qualification)",
    "pay": r"(?:expected|desired) (?:salary|pay|compensation)|(?:salary|compensation|pay) expectation",
    "marketing consent": r"marketing|newsletter|talent (?:community|pool)|future (?:roles|opportunities|openings|vacancies)",
    "privacy notice": r"privacy (?:notice|policy)|data (?:protection|processing)|gdpr",
    "recording": r"record(?:ed|ing)?\b.{0,30}interview|interview.{0,20}record",
    "diversity": r"gender|\bsex\b|pronoun|ethnic|\brace\b|sexual orientation|disabilit|veteran|religio|traveller",
    "ai use": r"(?:did|have|will) you (?:use|used)\b.{0,40}\b(?:ai|chatgpt|claude|llm|generative)\b|\b(?:ai|chatgpt)\b.{0,40}\b(?:this|your) (?:application|answers?|cv|cover letter|responses?)\b|\buse of ai\b",
    "video": r"(?:record|send|submit|provide|share|upload|link to).{0,30}\b(?:video|loom)\b",
}
NEVER_STANDS = re.compile(r"criminal|conviction|offence|garda vett|medical|\bhealth\b|i (?:certify|declare|confirm)|declaration|"
                          r"signature|date of birth|\bage\b", re.I)
COUNTRY = re.compile(r"\b(uk|united kingdom|us|usa|united states|eu|european union|ireland|canada|australia|germany|france|"
                     r"netherlands|spain|switzerland|singapore|india)\b", re.I)
SAME = {"united kingdom": "uk", "usa": "us", "united states": "us", "european union": "eu"}
IN_EU = {"ireland", "germany", "france", "netherlands", "spain"}


def standing_answer(label, rows, today):
    """The person's settled answer for this question, or None."""
    low = (label or "").lower()
    if NEVER_STANDS.search(low):
        return None
    for topic, rx in STANDING.items():
        if not re.search(rx, low):
            continue
        for r in rows or []:
            if str(r.get("topic", "")).lower() != topic or not str(r.get("answer") or "").strip():
                continue
            try:
                age = (today - datetime.date.fromisoformat(str(r.get("confirmed"))[:10])).days
            except ValueError:
                continue
            if not 0 <= age <= 180:
                continue
            if topic == "right to work":
                scope = {SAME.get(x.strip().lower(), x.strip().lower()) for x in r.get("scope") or []}
                asked = {SAME.get(x.lower(), x.lower()) for x in COUNTRY.findall(low)}
                if not asked or not all(c in scope or ("eu" in scope and c in IN_EU) for c in asked):
                    continue  # no country named, or one it doesn't cover: the person answers
            return r
    return None


def saved_story(label, stories):
    """The saved story whose themes or name fit the question best, or None."""
    words = {w[:6] for w in re.findall(r"[a-z]{4,}", (label or "").lower())}
    best, score = None, 0
    for s in stories or []:
        have = {w[:6] for w in re.findall(r"[a-z]{4,}", " ".join([str(s.get("name", ""))] + list(s.get("themes") or [])).lower())}
        if len(words & have) > score:
            best, score = s, len(words & have)
    return best


def main(argv=None):
    p = argparse.ArgumentParser(description="Which form questions Claude may fill and which are yours.")
    p.add_argument("form", help="form.json, or 'lengths' then filled.json")
    p.add_argument("filled", nargs="?")
    p.add_argument("--bank", help="the job list (its answers_bank table)")
    a = p.parse_args(argv)
    joblist = json.load(open(a.bank, encoding="utf-8")) if a.bank else {}
    bank, today = joblist.get("answers_bank", []), datetime.date.today()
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
        fixed = standing_answer(label, joblist.get("standing_answers"), today) if kind in ("YOU", "FILL", "DRAFT") else None
        if fixed:
            print("%-13s %s  [settled %s: %s]" % ("STANDING", label, fixed["confirmed"], fixed["answer"]))
            continue
        banked = bank_answer(label, bank) if kind == "STORY" else None
        if kind == "STORY" and not banked:
            s = saved_story(label, joblist.get("story_grid"))
            print("%-13s %s  [%s]" % (kind, label, "your saved story: %s" % s.get("name") if s else
                                      "no story saved: a five-minute interview, once"))
            blocked += 1 if req and not s else 0
            continue
        banked = bank_answer(label, bank) if kind in ("YOU", "DRAFT", "FILL") else banked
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
