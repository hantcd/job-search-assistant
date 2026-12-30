#!/usr/bin/env python3
"""Prove a tailored CV, cover letter or answer adds nothing that isn't in your evidence.

    python3 truth_check.py draft.tex --source EVIDENCE.md --source master_cv.md [--allow "Acme" --allow "Data Analyst"] [--corrections CORRECTIONS.md]

FAIL  a number (12, twelve or 1st), or a known skill or qualification, that no source contains (exit 1)
FAIL  'published' for work the evidence calls under review, submitted, a preprint or internal
FAIL  a mistake the person already corrected is back, or a phrase they never want used. In
      CORRECTIONS.md:  wrong -> right ;  Label: "wrong 1", "wrong 2" -> "right" ;  Never say: "phrase"
FAIL  a fact the evidence marks SUPERSEDED (or strikes through) is used: it no longer counts as evidence
WARN  an ownership verb stronger than the evidence: the CV says 'led' where the
      matching evidence line says 'contributed to' or 'helped'
WARN  a number the evidence uses for something else, 'doubled' or 'over 180', and praise the evidence
      doesn't give ('top performer', 'first-class', 'award')
WARN  other new capitalised words to check by hand (names, places, products)

Sources are the files the facts come from: EVIDENCE.md, PROFILE.md, the master
CV, and answers the person confirmed. --allow adds words you know are fine
(the company and role you're writing to). Rewording is fine; inventing isn't.
Adapted from the truth check in hunter-skill (MIT, Jake Schincariol).
"""

import argparse
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cvtext import AMBIGUOUS, find_terms, load_terms, numbers, read_text, spelled, split_withdrawn, without_call_length

COMMON = set("""a an and the of to in for on with at by from as or but not is are was were be been this that
these those it its our your their my we you they i he she his her them us me who whom which what when where why
how all any each more most other some such no nor only own same so than too very can will just should now
dear hello hi regards sincerely kind best thanks thank yours faithfully january february march april may june
july august september october november december monday tuesday wednesday thursday friday saturday sunday
experience education skills projects summary profile interests volunteering references available request
leadership activities certifications awards publications languages contact email phone linkedin github portfolio
present current""".split())


def cap_words(text):
    """Capitalised words that aren't at the start of a sentence or line."""
    out = set()
    for m in re.finditer(r"(?<=[a-z0-9,;:)]\s)([A-Z][A-Za-z0-9&+.-]{1,})", text):
        w = m.group(1).rstrip(".")
        if w.lower() not in COMMON:
            out.add(w)
    for m in re.finditer(r"\b([A-Z]{2,}[A-Za-z0-9]*)\b", text):  # acronyms anywhere
        out.add(m.group(1))
    return out


# How much ownership a verb claims: 1 helped, 2 did it, 3 led or owned it.
VERB_TIERS = {
    1: r"helped|helping|assisted|supported|contributed|participated|took part|was involved|worked on|collaborated",
    2: r"built|developed|created|designed|wrote|implemented|analy[sz]ed|ran|delivered|produced|automated|made|"
       r"prepared|tested|researched|organi[sz]ed|coordinated|improved|reduced|increased",
    3: r"led|lead|owned|managed|headed|directed|spearheaded|drove|oversaw|launched|founded|architected|championed|"
       r"supervised|ran the|was responsible for",
}
VERB_RE = {t: re.compile(r"\b(?:%s)\b" % pat, re.I) for t, pat in VERB_TIERS.items()}
STOP = COMMON | set("""using used across into over under within team project projects work worked new data""".split())
UNPUBLISHED = re.compile(r"under review|submitted|preprint|in preparation|internal|unpublished|draft", re.I)


def tier(line):
    """The strongest ownership a line claims (0 when it names none)."""
    return max([t for t, rx in VERB_RE.items() if rx.search(line)], default=0)


def content_words(line):
    return {w for w in re.findall(r"[a-z][a-z0-9+#-]{3,}", line.lower()) if w not in STOP
            and not any(rx.fullmatch(w) for rx in VERB_RE.values())}


def lines_of(text):
    out = []
    for l in text.splitlines():
        l = re.sub(r"\\(?:item|resumeItem|textbf|emph)\b|[{}\\]", " ", l)
        l = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", l).strip()
        if len(l) > 15:
            out.append(l)
    return out


def best_match(line, src_lines, need=3):
    words = content_words(line)
    best, score = None, 0
    for s in src_lines:
        n = len(words & content_words(s))
        if n > score:
            best, score = s, n
    return best if score >= need else None


def overclaims(draft, sources):
    """CV lines that claim more ownership, or a firmer publication status, than the evidence."""
    src_lines = [l for s in sources for l in lines_of(s)]
    fails, warns = [], []
    for line in lines_of(draft):
        ev = best_match(line, src_lines)
        if not ev:
            continue
        if re.search(r"\bpublished\b", line, re.I) and UNPUBLISHED.search(ev) and not re.search(r"\bpublished\b", ev, re.I):
            fails.append("'published' is too strong: the evidence says %r" % UNPUBLISHED.search(ev).group(0))
        d, e = tier(line), tier(ev)
        if d > e and e:
            dv = next(rx.search(line).group(0) for t, rx in sorted(VERB_RE.items(), reverse=True) if t == d)
            ev_v = next(rx.search(ev).group(0) for t, rx in sorted(VERB_RE.items(), reverse=True) if t == e)
            warns.append("ownership upgraded: the CV says '%s' where the evidence says '%s' (%s...): use the "
                         "evidence's verb unless the person confirms more" % (dv, ev_v, ev[:60]))
    return fails, warns


ARROW = re.compile(r"\s*(?:->|=>|\u2192)\s*")
QUOTED = re.compile(r'"([^"]+)"')
NEVER = re.compile(r"^never (?:say|claim|write|use)\b(?:[^:\"]*:)?\s*", re.I)


def _plain(s):
    """Straight quotes, no markdown bold or code marks, single spaces."""
    s = s.translate({0x201c: '"', 0x201d: '"', 0x201e: '"', 0x2018: "'", 0x2019: "'", 0xa0: " "})
    return re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", s)).strip()


def _phrases(s):
    """The quoted phrases in s, or its unquoted ones split on ' / ' and ';'."""
    q = QUOTED.findall(s)
    return [x.strip(" .,") for x in (q or re.split(r"\s+/\s+|;", s)) if x.strip(" .,")]


def read_corrections(text):
    """[(wrong, right)] from CORRECTIONS.md; right is '' for a phrase never to use.

    Reads  wrong -> right ;  Label: "wrong" -> "right" ;  Label: "wrong 1", "wrong 2" -> "right"
    and    Never say: "phrase", "phrase"  or bullets under a 'Never say' heading.
    """
    out, never = [], False
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            never = bool(NEVER.match(_plain(raw.lstrip("# "))))
            continue
        l = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", raw)
        l = _plain(l)
        if not l:
            continue
        parts = ARROW.split(l, maxsplit=1)
        if len(parts) == 2 and all(parts):
            left, right = parts
            rq = QUOTED.findall(right)
            right = rq[0] if rq else right
            wrongs = _phrases(left)
            if not QUOTED.search(left):  # 'Job title: Data Scientist' means 'Data Scientist'
                wrongs = [re.sub(r"^[^:]{1,60}:\s+", "", w) for w in wrongs]
            out += [(w, right.strip()) for w in wrongs]
        elif never or NEVER.match(l):
            out += [(w, "") for w in _phrases(NEVER.sub("", l))]
    return out


RANK = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b(?=(?: place| position)?,?\s+(?:out )?of\b|\s+(?:place|in)\b)", re.I)
RANK_WORD = re.compile(r"\b(?:ranked|placed|finished|came)\s+(first|second|third|top|number one|no\.? ?1)\b", re.I)
RANKS = {"first": "1", "top": "1", "number one": "1", "second": "2", "third": "3"}
PRAISE = re.compile(r"\b(top[- ](?:performer|performing|seller|ranked)|best[- ](?:performer|performing|seller)|number one|"
                    r"award(?:ed|s|-winning)?|president['\u2019]s club|first[- ]class|distinction|with honou?rs|"
                    r"expert|world[- ]class|record[- ]breaking|exceeded (?:target|quota)s?|"
                    r"(?:dozens|hundreds|thousands|millions) of)\b", re.I)
TIMES = re.compile(r"\b(doubl(?:ed|ing)|tripl(?:ed|ing)|quadrupl(?:ed|ing)|halv(?:ed|ing)|(?:two|three|four|five|ten)fold)\b", re.I)
MORE = re.compile(r"\b(?:over|more than|above|upwards of|at least)\s+[\u20ac$\u00a3]?(\d[\d,.]*)|(\d[\d,.]*)\+", re.I)


def ranks(text):
    return ({m.group(1) for m in RANK.finditer(text)}
            | {RANKS.get(m.group(1).lower(), "1") for m in RANK_WORD.finditer(text)})


def loose_claims(draft, src):
    """(fails, warns) for claims that carry no plain digit, or a digit borrowed from another fact."""
    fails, warns, low = [], [], src.lower()
    for n in sorted(ranks(draft) - ranks(src)):
        fails.append("a ranking (%s) is not in your sources" % n)
    for m in PRAISE.finditer(draft):
        if re.sub(r"[-\u2019']", " ", m.group(0).lower()) not in re.sub(r"[-\u2019']", " ", low):
            warns.append("'%s' isn't in the evidence: keep it only if the person can show it" % m.group(0))
    for m in TIMES.finditer(draft):
        if m.group(0).lower()[:5] not in low:
            warns.append("'%s' isn't in the evidence: check the sum behind it" % m.group(0))
    for m in MORE.finditer(draft):
        n = (m.group(1) or m.group(2)).rstrip(".,")
        if n in src and not any((x.group(1) or x.group(2)).rstrip(".,") == n for x in MORE.finditer(src)):
            warns.append("'%s': the evidence says %s, not more" % (m.group(0), n))
    src_lines = lines_of(src)
    by = [(numbers(l) | set(spelled(l)), content_words(l), l) for l in src_lines]
    for line in lines_of(draft):
        for part in re.split(r"(?<=[.!?;])\s+", line):
            have = content_words(part)
            for n in sorted(numbers(part) | set(spelled(part))):
                if len(n) < 2 or not have or re.fullmatch(r"(?:19|20)\d\d", n):
                    continue
                homes = [(w, l) for ns, w, l in by if n in ns]
                if homes and not any(have & w for w, _ in homes):
                    warns.append("%s is in the evidence for something else (%s...)" % (n, homes[0][1][:50]))
    return fails, list(dict.fromkeys(warns))


def corrections_back(draft, corrections_text):
    out = []
    draft = _plain(draft)
    for wrong, right in read_corrections(corrections_text):
        rx = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(wrong), re.I)
        # The right wording may contain the wrong one ('SQL' -> 'SQL (basic)'): that isn't the mistake.
        text = re.sub(re.escape(right), " ", draft, flags=re.I) if right and rx.search(right) else draft
        if rx.search(text):
            out.append("a corrected mistake is back: '%s' (the person changed it to '%s')" % (wrong, right) if right
                       else "'%s' is on the never-say list" % wrong)
    return out


def withdrawn_back(draft, live, gone):
    """Draft lines closest to a SUPERSEDED fact, using words no live fact has."""
    out = []
    live_words = content_words(live)
    live_lines, gone_lines = lines_of(live), lines_of(gone)
    for line in lines_of(draft):
        old = best_match(line, gone_lines)
        if not old:
            continue
        words = content_words(line)
        now = best_match(line, live_lines, need=1)
        only_old = sorted((words & content_words(old)) - live_words - {"superseded"})
        if only_old and len(words & content_words(old)) > (len(words & content_words(now)) if now else 0):
            out.append("a withdrawn fact is back (%s): the evidence marks it SUPERSEDED (%s...)"
                       % (", ".join(only_old), old[:60]))
    return out


def check(draft, sources, allow=(), corrections=""):
    draft = without_call_length(draft)
    terms = load_terms()
    pairs = [split_withdrawn(s) for s in sources]
    sources, gone = [p[0] for p in pairs], "\n".join(p[1] for p in pairs)
    src = "\n".join(sources) + "\n" + "\n".join(allow)
    src_low = src.lower()
    fails, warns = [], []
    src_nums = numbers(src) | set(spelled(src))
    for n in sorted(numbers(draft) - src_nums, key=lambda x: (len(x), x)):
        fails.append("number %s is not in your sources" % n)
    for n, said in sorted(spelled(draft).items()):
        if n not in src_nums and int(n.rstrip("%")) >= 10:  # 'one of', 'two weeks' are ordinary words
            fails.append("number '%s' is not in your sources" % said)
    d_terms = find_terms(draft, terms)
    s_terms = find_terms(src, terms)
    for canon, word in sorted(d_terms.items()):
        if canon not in s_terms:
            msg = "skill or qualification '%s' is not in your sources" % word
            (warns if word in AMBIGUOUS or canon in AMBIGUOUS else fails).append(msg)
    known = {w for g in terms for w in g}
    for w in sorted(cap_words(draft)):
        if w.lower() not in src_low and w not in known and w.lower() not in COMMON and not tier(w) \
                and w.lower() != "published":
            warns.append("new word '%s': check it's true (a name, place or product?)" % w)
    f1, w1 = loose_claims(draft, src)
    fails, warns = fails + f1, warns + w1
    f2, w2 = overclaims(draft, sources)
    fails += f2 + corrections_back(draft, corrections or "") + withdrawn_back(draft, "\n".join(sources), gone)
    warns += w2
    return fails, warns


def main(argv=None):
    p = argparse.ArgumentParser(description="Nothing invented: numbers and skills must come from your sources.")
    p.add_argument("draft")
    p.add_argument("--source", action="append", required=True)
    p.add_argument("--allow", action="append", default=[])
    p.add_argument("--corrections", help="CORRECTIONS.md: 'wrong -> right' lines and a never-say list")
    a = p.parse_args(argv)
    corr = ""
    if a.corrections and not os.path.exists(a.corrections):
        print("WARN  %s not found: past corrections weren't checked" % a.corrections)
    elif a.corrections:
        corr = read_text(a.corrections)
        if corr.strip() and not read_corrections(corr):
            print("WARN  no corrections could be read from %s: use 'wrong -> right' lines" % a.corrections)
    fails, warns = check(read_text(a.draft), [read_text(s) for s in a.source], a.allow, corr)
    for f in fails:
        print("FAIL  " + f)
    for w in warns:
        print("WARN  " + w)
    print("Truth check: " + ("CLEAN" if not fails else "%d invented item(s): remove them, or confirm them with the person and add them to EVIDENCE.md" % len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
