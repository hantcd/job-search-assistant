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

Standing answers: the job list's standing_answers table holds what the person settled once: {topic, answer,
confirmed (date), scope}. A question on that topic becomes STANDING: filled with their words, and still shown
before sending. Topics: right to work (scope lists the countries it covers), notice, relocation, licence,
education, pay, marketing consent, privacy notice, recording, diversity, AI use, video. One over 180 days old, or
about a country outside its scope, goes back to YOU. A question that names no country is about the job's own (--where). Legal declarations, health and criminal record never stand.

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
               r"previously (?:worked|been employed)|worked for .* before|non-?(?:compete|solicit)|restrictive covenant|"
               r"agreement with (?:your|a|any) (?:current|former|previous)|"
               r"conflicts? of interest|(?:dismissed|fired|terminated) from|"
               r"(?:relative|family member|relation)s?\b.{0,40}(?:work|employ)")
IDENTITY = (r"\bpps\b|national insurance|social security|\bssn\b|passport|driving licen[cs]e number|tax (?:number|id)|"
            r"bank (?:account|details)|\biban\b")
MARKETING = (r"(?:receive|subscribe|opt|agree|consent|like to|send (?:me|you))\b.{0,60}marketing|"
             r"marketing (?:consent|communications?|e-?mails?|preferences|purposes)|newsletter|talent (?:community|pool)|(?:email|contact|notify) me about|"
             r"future (?:job |roles|opportunities|openings|vacancies)")
PAY = (r"salar|remunerat|compensation|\bpay (?:expect|require|range|rate)|(?:expected|desired|current|minimum|target) pay|"
       r"(?:current|expected|desired) (?:package|base|ote)\b|\bote\b|(?:day|hourly|daily) rate")
CREDENTIALS = (r"(?:completed|finished|hold|have|obtained)(?: \w+){0,3} (?:degree|bachelor|diploma)|\bdid you graduate\b|"
               r"have you graduated|highest (?:level of )?(?:education|qualification)|driving licen[cs]e|driver'?s licen[cs]e")
AI_USE = (r"(?:did|have|will) you (?:use|used)\b.{0,40}\b(?:ai|chatgpt|claude|llm|generative)\b|"
          r"\b(?:ai|chatgpt)\b.{0,40}\b(?:this|your) (?:application|answers?|cv|cover letter|responses?)\b|\buse of ai\b")
STORY = (r"a time (?:when|you|that)|most memorable|proudest|example of (?:a|when|how you|something you)|"
         r"(?:frustrated|angry|difficult) (?:customer|client|colleague)|best (?:month|quarter|deal)|"
         r"biggest (?:win|failure|mistake|achievement)|"
         r"tell us about (?:a|an|something) (?:\w+ ){0,3}(?:you|achievement|deal|project)")
PAST_PAY = r"(?:current|previous|past|last|present|history).{0,20}(?:salar|pay\b|compensation|package|base\b|ote\b)|salary history"

RULES = [
    ("SKIP-PASSWORD", r"password|passcode|security question|one-time code|otp\b|verification code"),
    # Something that happened to them is a story, even when it mentions health, pay or disability.
    ("STORY", STORY),
    ("DRAFT", r"^(?:please )?(?:describe|tell us about) your (?:\w+ ){0,2}experience"),
    ("YOU", AI_USE),
    ("YOU", ELIGIBILITY),
    ("YOU", PAY + "|" + PAST_PAY),
    ("YOU", DIVERSITY),
    ("YOU", HEALTH),
    ("YOU", DECLARATION),
    ("YOU", CREDENTIALS),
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


# Each topic is one question with one answer. "Have the right to work" and "need sponsorship" have
# opposite answers, so they are two topics, and a question that asks both goes to the person.
SPONSOR = r"sponsor|(?:need|require|obtain)\w*\b.{0,30}\b(?:visa|work permit)|visa support"
STANDING = {
    "right to work": r"right to (?:live and )?work|(?:authori[sz]ed|eligible|entitled|permitted|allowed|permission) to "
                     r"(?:legally )?work|legally (?:able|allowed|permitted|entitled) to work",
    "sponsorship": SPONSOR,
    "notice": r"notice period|when (?:can|could) you start|start date|earliest start",
    "relocation": r"relocat|willing to move",
    "licence": r"driving licen[cs]e|driver'?s licen[cs]e",
    "education": r"(?:completed|finished|hold|have|obtained)(?: \w+){0,3} (?:degree|bachelor|diploma)|did you graduate|have you graduated",
    "highest education": r"highest (?:level of )?(?:education|qualification)",
    "pay": r"(?:expected|desired) (?:salary|pay|compensation)|(?:salary|compensation|pay) expectation",
    "marketing consent": r"\b(?:receive|send|subscribe|opt|agree|consent|join|like to|keep|contact)\b.{0,60}(?:marketing|newsletter|"
                         r"talent (?:community|pool)|future (?:roles|opportunities|openings|vacancies))",
    "privacy notice": r"(?:accept|agree|read|consent|acknowledge)\b.{0,60}(?:privacy (?:notice|policy)|data (?:protection|processing)|gdpr)",
    "recording": r"record(?:ed|ing)?\b.{0,30}interview|interview.{0,20}record",
    "diversity": r"gender|\bsex\b|pronoun|ethnic|\brace\b|sexual orientation|disabilit|veteran|religio|traveller",
    "ai use": AI_USE,
    "video": r"(?:record|send|submit|provide|share|upload|link to).{0,30}\b(?:video|loom)\b",
}
NEVER_STANDS = re.compile(r"criminal|conviction|offence|garda vett|medical|\bhealth\b|i (?:certify|declare|confirm)|declaration|"
                          r"signature|date of birth|\bage\b|\b(?:describe|explain|why|tell us|experience)\b", re.I)
PER_COUNTRY = ("right to work", "sponsorship")
COUNTRY = re.compile(r"\b(uk|united kingdom|usa|united states|eu|european union|ireland|canada|australia|germany|france|"
                     r"netherlands|spain|switzerland|singapore|india)\b", re.I)
SAME = {"united kingdom": "uk", "usa": "us", "united states": "us", "european union": "eu"}
IN_EU = {"ireland", "germany", "france", "netherlands", "spain"}
DECLINES = re.compile(r"prefer not|rather not|not to (?:say|answer|disclose)|decline|don['\u2019]?t wish", re.I)


def countries(text):
    """The countries a question names. 'US' counts only in capitals: 'work for us' names none."""
    return ({SAME.get(x.lower(), x.lower()) for x in COUNTRY.findall(text or "")}
            | ({"us"} if re.search(r"\bUS\b|\bU\.S\.", text or "") else set()))


def standing_answer(label, rows, today, where=""):
    """The person's settled answer for this question, or None. where: the job's location, for a question about
    working or sponsorship that names no country."""
    label = label or ""
    topics = [t for t, rx in STANDING.items() if re.search(rx, label, re.I)]
    if len(topics) != 1 or NEVER_STANDS.search(label):
        return None  # nothing settled, or two questions in one
    topic = topics[0]
    for r in rows or []:
        if str(r.get("topic", "")).lower() != topic or not str(r.get("answer") or "").strip():
            continue
        try:
            age = (today - datetime.date.fromisoformat(str(r.get("confirmed"))[:10])).days
        except ValueError:
            continue
        if not 0 <= age <= 180:
            continue
        if topic == "diversity" and not DECLINES.search(str(r["answer"])):
            continue  # one answer can't fit gender, race and disability, unless it's "prefer not to say"
        if topic in PER_COUNTRY:
            scope = r.get("scope") or []
            scope = {SAME.get(x.strip().lower(), x.strip().lower()) for x in (scope.split(",") if isinstance(scope, str) else scope)}
            asked = countries(label) or countries(where)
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
    p.add_argument("--bank", help="the job list (its answers_bank and standing_answers tables)")
    p.add_argument("--where", default="", help="the job's location, e.g. 'Dublin, Ireland': for a sponsorship or right-to-work "
                   "question that names no country")
    a = p.parse_args(argv)
    joblist = json.load(open(a.bank, encoding="utf-8"), object_hook=filled) if a.bank else {}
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
        fixed = standing_answer(label, joblist.get("standing_answers"), today, a.where) if kind in ("YOU", "FILL") else None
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
