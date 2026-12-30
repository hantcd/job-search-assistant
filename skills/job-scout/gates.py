#!/usr/bin/env python3
"""Find the hidden gates in a job ad before anyone scores it or opens a form.

    python3 gates.py ad.txt [--title "Account Executive, French"] [--years-have 2.5] [--needs-sponsorship] [--languages "English:C2,Irish:B1"]
                            [--not-citizen] [--right-to-work "Ireland,EU,UK"] [--degree no] [--licence yes] [--json]

Titles mislead: "Early Career" can mean 1-3 years after graduating, a plain
"Analyst" ad can say "this is a senior role" in paragraph three, and a company
that sponsors visas can refuse it for one role. This reads the whole ad and
lists, with the surrounding words so a person can judge:

  YEARS        "3+ years", "six (6) years", "1-3 years post-graduation" (founder bios
               like "spent 18 years at Google" are shown, not counted)
  SENIORITY    senior, staff-level, lead, proven track record, at scale, expert, on-call
  SPONSORSHIP  "sponsorship is not offered", "must have the right to work"
  CITIZENSHIP  citizenship, security clearance, export control
  NOT-GRAD     "not a role for new graduates / internships"
  INTERNSHIP   an internship that reads like a full-time title
  PAY          a pay range in the text (feeds often leave the pay field empty)
  ELIGIBILITY  who may apply: citizenship or permanent residency, or an explicit welcome
               ("international applicants welcome", "we sponsor"). Silence is not permission:
               big graduate schemes often state their rules only on their own site, and a
               company-wide welcome doesn't cover every role, so a silent ad is UNVERIFIED
  BLOCKERS     where you must live or may work, a required degree or driving licence, an employer that
               wants no AI in the answers. --right-to-work, --degree and --licence settle them; without
               one, it's a question for the person, never a guess
  LANGUAGE     a language the role itself requires, with its level, against the person's
               languages (--languages, CEFR A1-C2): not spoken at all is a FAIL; a higher
               level than theirs ("fluent", "native", "C1") is a FLAG for them to decide.
               "French or German" needs one of them. The language the ad is written in is not
               a requirement; one the title names is (feeds give the title apart: pass --title).

Years are a guide, not a wall, and so are skills and education: if the person has
about half of what's asked, apply. Count relevant internships, placements, part-time
work and coursework or projects as experience (--years-have is that total, e.g. 2.5).
Overshooting is fine (ads are wish lists, and people a step short get hired), and so is
undershooting slightly: a role a level below isn't excluded for being junior. As a
rough guide, from about half the minimum asked a job is in (2.5 years: "4-5 years"
is in, and so is "5+"); a third to a half is a STRETCH, kept and flagged for the
readiness card; under a third (2.5 against 8+) is skipped. --years-max is the older
name, read the same way.

With --years-have or --needs-sponsorship, a hard mismatch is marked SKIP (no fact
could make the person eligible), which is different from a missing detail the
person could supply. Quote the exact wording when ruling a job out. Ideas from
please-hire-me's field notes (MIT, Alex Wang) and ai-job-search's eligibility and
language gates (MIT, Mads Lorentzen).
"""

import argparse
import json
import re
import sys

NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "nine": 9, "ten": 10}
YEARS = re.compile(r"\b(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*years?\b"
                   r"|\b(one|two|three|four|five|six|seven|eight|nine|ten)\s*\(?(\d{0,2})\)?\s*\+?\s*years?\b", re.I)
BIO = re.compile(r"\b(spent|founded|founder|ceo|our team has|combined|history|since|over the past|for the past"
                 r"|trading|in business|established|celebrat\w+|been (?:helping|building|serving|making|running|operating)|years? (?:old|ago)"
                 r"|(?:next|last|coming|first) (?:\w+ )?years?|contract|fixed[- ]term|vesting|vest)\b", re.I)
REQ = re.compile(r"\b(experience|require|minimum|at least|must|you have|you've|qualification)\b", re.I)
SENIOR = re.compile(r"\b(senior|staff[- ]level|principal|lead (?:engineer|analyst)|proven track record|track record"
                    r"|at (?:\w+ )?scale|expert(?:ise)? in|on-call rotations?|seasoned|extensive experience)\b", re.I)
SPONSOR = re.compile(r"(sponsorship (?:is )?not (?:offered|available|provided)|(?:not|unable to|cannot|can't) (?:offer|provide|support) "
                     r"(?:visa |immigration )?sponsorship|no (?:visa |immigration )?sponsorship|must (?:already )?have (?:the )?right to work"
                     r"|without (?:the need for )?(?:visa )?sponsorship)", re.I)
CITIZEN = re.compile(r"\b(citizenship|citizens? only|security clearance|clearance required|itar|export control|us person)\b", re.I)
NOTGRAD = re.compile(r"not (?:a role |suitable |open )?for (?:interns(?:hips)?|new grad(?:uate)?s?|graduates)", re.I)
INTERN = re.compile(r"\b(as an intern|internship|summer 20\d\d|placement year|12-month placement)\b", re.I)
PR = re.compile(r"\b(permanent residen(?:t|cy|ce)|pr (?:holders?|required)|stamp 4|right to reside|full working rights)\b", re.I)
WELCOME = re.compile(r"(international (?:applicants|candidates) (?:are )?welcome|visa (?:holders|sponsorship) (?:considered|available|offered)"
                     r"|we (?:can |will |do )?sponsor|(?<!\bno )(?<!\bno visa )sponsorship (?:is )?(?:available|offered|provided)|critical skills (?:employment )?permit)", re.I)
LANGS = ["English", "Irish", "French", "German", "Spanish", "Italian", "Portuguese", "Dutch", "Flemish", "Polish",
         "Danish", "Swedish", "Norwegian", "Finnish", "Mandarin", "Chinese", "Cantonese", "Japanese", "Korean",
         "Arabic", "Russian", "Ukrainian", "Hindi", "Turkish", "Greek", "Czech", "Slovak", "Hungarian", "Romanian",
         "Bulgarian", "Croatian", "Lithuanian", "Latvian", "Estonian", "Hebrew", "Vietnamese", "Thai", "Indonesian"]
LEVEL_WORDS = [(r"native|mother[- ]tongue|bilingual|c2", 6), (r"fluent|fluency|business(?:[- ]level)?|professional|proficien\w*|c1|excellent|full professional", 5),
               (r"b2|good|strong|working", 4), (r"conversational|b1|intermediate", 3), (r"basic|a2|a1|elementary", 2)]
CEFR = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "NATIVE": 6}
_LANG = "|".join(LANGS)
_LEVEL = (r"native(?:[- ]level)?|fluent(?: in)?|fluency in|bilingual in|business[- ]level|professional|proficient in|proficiency in|excellent"
          r"|good|strong|working|conversational|basic|C1|C2|B1|B2")
LANG_REQ = re.compile(r"(?:(?P<lvl1>%s)\s+(?:both |an? )?(?:(?:written|spoken|verbal) (?:and (?:written|spoken|verbal) )?)?(?:knowledge of |command of |skills in )?(?P<lang1>%s)\b(?:\s+(?:speaker|skills|language))?)"
                      r"|(?:\b(?P<lang2>%s)\b(?: language)?(?: skills)?\s*(?:\((?P<lvl2>[ABC][12])\)|(?:at |to )?(?P<lvl3>[ABC][12]) level|(?:is |are )?(?:required|essential|a must|mandatory|needed)))" % (_LEVEL, _LANG, _LANG), re.I)
# "Polish or Romanian", "French, German or Spanish", "English and French"
MORE_LANG = re.compile(r"\s*(?P<join>,?\s*and/or|,?\s*or|/|,?\s*and|&|,)\s*(?:an? )?(?P<lang>%s)\b" % _LANG, re.I)
BEFORE_LANG = re.compile(r"\b(?P<lang>%s)\s*(?P<join>and/or|or|/|,)\s*$" % _LANG, re.I)
# A title that names the language: "(Dutch Fluency)", "French Speaking". A bare "- French" is a flag, not a fail.
TITLE_LANG = re.compile(r"\b(?P<lang>%s)\b(?P<speak>[\s-]*(?:speak|fluen|language))?(?![\s-]*(?:market|region|territory|accounts?|desk)\b)" % _LANG, re.I)
PAY = re.compile(r"(?:€|\$|£)\s?\d[\d,.]*\s?(?:k|K)?\s*(?:-|–|to)\s*(?:€|\$|£)?\s?\d[\d,.]*\s?(?:k|K)?"
                 r"|(?:€|\$|£)\s?\d[\d,.]*\s?k?\s*(?:per (?:year|annum)|a year|p\.?a\b|OTE)", re.I)


EU = ("austria belgium bulgaria croatia cyprus czechia denmark estonia finland france germany greece hungary ireland italy "
      "latvia lithuania luxembourg malta netherlands poland portugal romania slovakia slovenia spain sweden").split()
PLACES = {"the uk": "uk", "united kingdom": "uk", "great britain": "uk", "england": "uk", "the us": "us", "usa": "us",
          "u.s.": "us", "the u.s.": "us", "united states": "us", "the united states": "us", "america": "us",
          "european union": "eu", "the eu": "eu", "the european union": "eu", "eea": "eu", "european": "eu",
          "republic of ireland": "ireland"}
_PLACE = (r"(?P<%s>(?:the )?(?:uk|united kingdom|great britain|england|us|usa|u\.s\.|united states|eu|eea|european union"
          r"|european|republic of ireland|canada|australia|switzerland|norway|india|singapore|" + "|".join(EU) + r"))\b")
WORK_IN = re.compile(r"(?:right to (?:live and )?work|authori[sz]ed to work|work authori[sz]ation|eligible to work|work permit)"
                     r"(?: \w+){0,3}? (?:in|for) " + _PLACE % "a" + r"|\b(?:an? |valid )?" + _PLACE % "b"
                     + r"[- ](?:work permit|work authori[sz]ation|passport)", re.I)
NEXT_PLACE = re.compile(r"\s*(?:,|/|\bor\b|\band/or\b)\s*(?:or )?(?:in )?" + _PLACE % "c", re.I)
LIVES_IN = re.compile(r"\b(?:must|need to|required to|should)(?: \w+){0,2}? (?:be (?:based|located|resident|living)|live|reside)"
                      r"(?: \w+){0,2}? (?:in|within)(?: or near)? (?:" + _PLACE % "a" + r"|(?:the )?(?-i:[A-Z][a-z]+))", re.I)
DEGREE = re.compile(r"\b(?:bachelor(?:['\u2019]?s)?|degree|university degree|undergraduate degree|2[:.]1)(?: degree)?"
                    r"(?: \w+){0,4}? (?:is |are )?(?:required|essential|mandatory|a must|needed)\b"
                    r"|\bmust (?:have|hold)(?: \w+){0,3}? (?:degree|bachelor)", re.I)
LICENCE = re.compile(r"\b(?:driving|driver(?:['\u2019]?s)?) licen[cs]e\b", re.I)
NO_AI = re.compile(r"\b(?:do not|don['\u2019]?t|not|without|avoid)\b[^.\n]{0,30}\b(?:us(?:e|ing)|rely on)?[^.\n]{0,15}"
                   r"\b(?:ai|chatgpt|llms?|generative)\b[^.\n]{0,40}\b(?:answer|application|respon|writ|cover)", re.I)


def place(word):
    w = re.sub(r"\s+", " ", str(word).lower()).strip()
    w = PLACES.get(w, w)
    return w[4:] if w.startswith("the ") else w


def work_places(spec):
    """'Ireland,EU,UK' -> every place that covers. The EU covers each member country."""
    out = {place(x) for x in (spec or "").split(",") if x.strip()}
    if "eu" in out:
        out |= set(EU)
    return out


def blockers(text, work=None, degree=None, licence=None):
    """(rows, skips): conditions an ad states in one line. Unknown answers are questions, never guesses."""
    rows, skip = [], []

    def add(kind, m, verdict):
        rows.append({"kind": kind, "match": m.group(0).strip(), "context": ctx(text, m), "verdict": verdict})

    for m in WORK_IN.finditer(text):
        if (m.group("a") or m.group("b")) == "us":  # "eligible to work for us"
            continue
        p = place(m.group("a") or m.group("b"))
        # "the UK or Ireland", "the UK/EU": any one of the places named is enough.
        either, x = {p}, NEXT_PLACE.match(text, m.end())
        while x:
            either.add(place(x.group("c")))
            x = NEXT_PLACE.match(text, x.end())
        ok = work is not None and bool(either & work)
        add("right to work", m, "PASS" if ok else "ASK" if work is None else "FAIL")
        if work is not None and not ok:
            skip.append('needs the right to work in %s: "%s"' % (p.upper() if len(p) < 3 else p.title(), m.group(0).strip()))
    for m in LIVES_IN.finditer(text):
        add("where you live", m, "ASK")
    for kind, rx, have in (("degree", DEGREE, degree), ("driving licence", LICENCE, licence)):
        for m in rx.finditer(text):
            near = ctx(text, m, 40)
            if kind == "driving licence" and re.search(r"\b(?:a plus|preferred|desirable|advantage|not (?:required|needed))", near, re.I):
                continue
            if kind == "degree" and re.search(r"\bor (?:an? )?(?:equivalent|relevant|similar)|\bno degree|\bnot (?:required|needed)", near, re.I):
                continue
            add(kind, m, "ASK" if have is None else "PASS" if have else "FLAG")
    for m in NO_AI.finditer(text):
        if re.search(r"\b(?:we|our team)\s*$", text[max(0, m.start() - 12): m.start()], re.I):
            continue  # what the employer does, not what it asks
        add("employer AI rule", m, "PERSON WRITES")
    return rows, skip


def ctx(text, m, width=60):
    a, b = max(0, m.start() - width), min(len(text), m.end() + width)
    return re.sub(r"\s+", " ", text[a:b]).strip()


def years_found(text):
    out = []
    for m in YEARS.finditer(text):
        if m.group(1):
            low = int(m.group(1))
        else:
            low = int(m.group(4)) if m.group(4) else NUMWORDS[m.group(3).lower()]
        sentence = ctx(text, m, 80)
        bio = bool(BIO.search(sentence)) and not REQ.search(sentence)
        out.append({"years": low, "bio": bio, "post_grad": bool(re.search(r"post[- ]?grad", sentence, re.I)),
                    "context": sentence})
    return out


def level_of(word):
    w = (word or "").lower()
    for pat, n in LEVEL_WORDS:
        if re.fullmatch(pat, w) or re.search(r"\b(%s)\b" % pat, w):
            return n
    return 1  # named without a level


def parse_languages(spec):
    out = {}
    for part in (spec or "").split(","):
        if ":" in part:
            name, lvl = part.split(":", 1)
            out[name.strip().lower()] = CEFR.get(lvl.strip().upper(), 1)
    return out


def choices(text, m):
    """(groups, end): the languages a requirement names. Any one of a group is enough; each group is needed."""
    pairs, pos = [(None, m.group("lang1") or m.group("lang2"))], m.end()
    x = MORE_LANG.match(text, pos)
    while x:
        pairs.append((re.sub(r"[\s,]", "", x.group("join")).lower(), x.group("lang")))
        pos = x.end()
        x = MORE_LANG.match(text, pos)
    x = BEFORE_LANG.search(text[max(0, m.start() - 60): m.start()]) if m.group("lang2") else None
    if x:
        pairs[:1] = [(None, x.group("lang")), ("or", pairs[0][1])]
    groups, join = [], "and"
    for how, lang in reversed(pairs):  # a comma means whatever the last join in the list meant
        if groups and join in ("or", "/", "and/or"):
            groups[0].insert(0, lang.title())
        else:
            groups.insert(0, [lang.title()])
        join = how or join
    return groups, pos


def verdict_for(group, need, mine):
    """The best the person can do among the languages of which one is enough."""
    best = "FAIL"
    for lang in group:
        have = mine.get(lang.lower())
        if have is None and lang in ("Mandarin", "Cantonese"):
            have = mine.get("chinese")
        if have is not None:
            best = "PASS" if best == "PASS" or need <= have else "FLAG"
    return best


def languages(text, mine=None, title=""):
    found, done = [], 0
    for m in LANG_REQ.finditer(text):
        if m.start() < done:
            continue
        groups, done = choices(text, m)
        lvl_word = m.group("lvl1") or m.group("lvl2") or m.group("lvl3") or ""
        need = level_of(lvl_word)
        after = re.split(r"[.;,\n]| and ", text[done: done + 40])[0]  # this clause only
        preferred = bool(re.search(r"\b(a plus|nice to have|desirable|an advantage|advantageous|preferred|bonus|beneficial)\b", after, re.I))
        for group in groups:
            item = {"language": " or ".join(group), "level_word": lvl_word or "required", "need": need,
                    "match": re.sub(r"\s+", " ", text[m.start(): done]).strip(), "preferred": preferred, "context": ctx(text, m)}
            if preferred:
                item["verdict"] = "NICE TO HAVE"
            elif mine is not None:
                item["verdict"] = verdict_for(group, need, mine)
            found.append(item)
    for m in TITLE_LANG.finditer(title or ""):
        lang = m.group("lang").title()
        if any(lang in f["language"].split(" or ") and not f["preferred"] for f in found) \
                or (lang in ("English", "Irish") and not m.group("speak")):
            continue
        item = {"language": lang, "level_word": "in the title", "need": 5 if m.group("speak") else 1,
                "match": m.group(0).strip(), "preferred": False, "context": title}
        if mine is not None:
            v = verdict_for([lang], item["need"], mine)
            soft = not m.group("speak") or any(lang in f["language"].split(" or ") for f in found)
            item["verdict"] = "FLAG" if v == "FAIL" and soft else v
        found.append(item)
    return found


APPLY_AT, STRETCH_FROM = 0.5, 0.33  # a guide: about half of the asked-for years is in; a third to a half is a stretch


def years_verdict(need, have):
    """IN (about half the minimum asked or more), STRETCH (a third to a half) or SKIP (under a third)."""
    if not need or have is None:
        return "IN", 1.0
    ratio = float(have) / need
    return ("IN" if ratio >= APPLY_AT else "STRETCH" if ratio >= STRETCH_FROM else "SKIP"), round(ratio, 2)


def scan(text, years_max=None, needs_sponsorship=False, my_languages=None, not_citizen=False, years_have=None,
         work=None, degree=None, licence=None, title=""):
    if years_have is None:
        years_have = years_max
    found = {"YEARS": years_found(text)}
    for name, rx in (("SENIORITY", SENIOR), ("SPONSORSHIP", SPONSOR), ("CITIZENSHIP", CITIZEN),
                     ("NOT-GRAD", NOTGRAD), ("INTERNSHIP", INTERN), ("PAY", PAY)):
        found[name] = [{"match": m.group(0), "context": ctx(text, m)} for m in rx.finditer(text)]
    elig = [{"match": m.group(0), "context": ctx(text, m), "kind": "requires citizenship or residency"}
             for m in PR.finditer(text)]
    elig += [{"match": m.group(0), "context": ctx(text, m), "kind": "welcomes international applicants (this role)"}
             for m in WELCOME.finditer(text)]
    if not elig and not found["CITIZENSHIP"]:
        elig.append({"match": "", "context": "", "kind": "UNVERIFIED: the ad doesn't say who may apply; check the "
                     "employer's own careers or international-applicant page (silence is not permission)"})
    found["ELIGIBILITY"] = elig
    found["LANGUAGE"] = languages(text, my_languages, title)
    found["BLOCKERS"], skip = blockers(text, work, degree, licence)
    if not_citizen and (found["CITIZENSHIP"] or any(e["kind"].startswith("requires") for e in elig)):
        q = (found["CITIZENSHIP"] or [e for e in elig if e["kind"].startswith("requires")])[0]
        skip.append('citizenship, residency or clearance required: "%s"' % q["match"])
    for l in found["LANGUAGE"]:
        if l.get("verdict") == "FAIL":
            skip.append('needs %s, which the person doesn\'t list: "%s"' % (l["language"], l["match"]))
    req_years = [y["years"] for y in found["YEARS"] if not y["bio"]]
    if years_have is not None and req_years:
        need = min(req_years)
        verdict, ratio = years_verdict(need, years_have)
        found["YEARS_FIT"] = [{"need": need, "have": years_have, "share": ratio, "verdict": verdict}]
        if verdict == "SKIP":
            skip.append("needs %d+ years; %s is under a third of that" % (need, ("%g" % years_have)))
    if needs_sponsorship and found["SPONSORSHIP"]:
        skip.append("this role offers no visa sponsorship")
    if found["NOT-GRAD"] and years_have is not None and years_have <= 1:
        skip.append("not open to new graduates")
    return found, skip


def main(argv=None):
    p = argparse.ArgumentParser(description="Hidden gates in a job ad.")
    p.add_argument("ad")
    p.add_argument("--title", default="", help="the job's title: some ads name the language only there")
    p.add_argument("--years-have", type=float, help="the person's relevant years of experience, e.g. 2.5")
    p.add_argument("--years-max", type=float, help="older name for --years-have")
    p.add_argument("--needs-sponsorship", action="store_true")
    p.add_argument("--languages", help='the person\'s languages, e.g. "English:C2,Irish:B1"')
    p.add_argument("--not-citizen", action="store_true", help="the person isn't a citizen or resident where the job is")
    p.add_argument("--right-to-work", help='where the person may work, e.g. "Ireland,EU,UK"')
    yn = lambda s: {"yes": True, "no": False}[s.lower()]  # noqa: E731
    p.add_argument("--degree", type=yn, help="yes if completed, no if not")
    p.add_argument("--licence", type=yn, help="a full driving licence: yes or no")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    found, skip = scan(open(a.ad, encoding="utf-8").read(), a.years_max, a.needs_sponsorship,
                       parse_languages(a.languages) if a.languages else None, a.not_citizen, a.years_have,
                       work_places(a.right_to_work) if a.right_to_work else None, a.degree, a.licence, a.title)
    if a.json:
        print(json.dumps({"found": found, "skip": skip}, indent=1, ensure_ascii=False))
        return 1 if skip else 0
    for k, items in found.items():
        if k == "YEARS_FIT":
            for it in items:
                print("%-12s asks %d+, the person has %g: %s" % (k, it["need"], it["have"], it["verdict"]))
            continue
        for it in items:
            if k == "BLOCKERS":
                print("%-12s %s  [%s: %s]" % (k, it["context"], it["kind"], it["verdict"]))
                continue
            tag = " (looks like a bio, not a requirement)" if it.get("bio") else ""
            if k == "ELIGIBILITY":
                tag = "  [%s]" % it["kind"]
            if k == "LANGUAGE":
                tag = "  [%s %s%s]" % (it["language"], it["level_word"], (": " + it["verdict"]) if it.get("verdict") else "")
            print("%-12s %s%s" % (k, it["context"] or "-", tag))
    flags = [l for l in found["LANGUAGE"] if l.get("verdict") == "FLAG"]
    for l in flags:
        print("FLAG: %s at '%s' may be above the person's level; they decide." % (l["language"], l["level_word"]))
    print("SKIP: " + "; ".join(skip) if skip else "No hard mismatch found. Read the whole ad anyway.")
    return 1 if skip else 0


if __name__ == "__main__":
    sys.exit(main())
