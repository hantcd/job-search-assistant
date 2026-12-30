"""Shared text helpers for keywords.py and truth_check.py (standard library; PyMuPDF only for PDFs)."""

import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Terms that are also ordinary words, nationalities or very short: matched case-sensitively,
# and only ever a warning in the truth check, never a failure.
AMBIGUOUS = {"R", "Go", "Word", "Spring", "Sage", "Swift", "Rust", "Node", "React", "Oracle", "lean",
             "tax", "audit", "validation", "Workday", "AI", "UI", "UX", "AP", "AR", "QA", "QC", "ML", "JS",
             "TS", "Git", "Irish", "French", "German", "Spanish", "Italian", "Polish", "Chinese", "Japanese",
             "Arabic", "Portuguese", "Scrum", "Agile", "ERP", "CAD", "PLC", "SEM", "B2B", "B2C", "Outreach", "Gong", "Apollo", "POS"}


def load_terms(path=None):
    with open(path or os.path.join(HERE, "terms.json"), encoding="utf-8") as fh:
        return [t for t in json.load(fh)["terms"]]


def pdftotext(path):
    """A PDF's text without PyMuPDF, from the pdftotext command most systems have."""
    try:
        r = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True, encoding="utf-8")
    except OSError:
        sys.exit("Can't read PDFs here: pip install pymupdf")
    if r.returncode:
        sys.exit("Can't read %s: %s" % (path, r.stderr.strip()))
    return r.stdout


def read_text(path):
    """Plain text from .md/.txt/.tex/.pdf."""
    if path.lower().endswith(".pdf"):
        try:
            import pymupdf as fitz
        except ImportError:
            return pdftotext(path)
        doc = fitz.open(path)
        return "\n".join(p.get_text() for p in doc)
    text = open(path, encoding="utf-8").read()
    if path.lower().endswith(".tex"):
        text = tex_to_text(text)
    return text


def tex_to_text(s):
    i = s.find("\\begin{document}")
    if i >= 0:
        s = s[i:]  # the content, not the preamble
    s = re.sub(r"(?m)(?<!\\)%.*$", "", s)  # comments, not \%
    s = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})?", " ", s)
    s = re.sub(r"-?\d*\.?\d+(?:pt|in|em|cm|mm|ex)\b", " ", s)
    s = s.replace("\\%", "%").replace("\\&", "&").replace("\\$", "$").replace("\\#", "#").replace("\\_", "_")
    s = re.sub(r"\\(?:href)\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?", " ", s)
    s = s.replace("{", " ").replace("}", " ").replace("$|$", " | ").replace("~", " ")
    return re.sub(r"[ \t]+", " ", s)


# "Could we talk for 15 minutes?" asks for time; it claims nothing.
CALL_LENGTH = re.compile(r"\b(?:\d+|[a-z]+teen|ten|twenty|thirty)(?:\s?(?:-|\u2013|to)\s?(?:\d+|twenty|thirty))?[\s-]min(?:ute)?s?\b(?=[^.!\n]*\?)"
                         r"|\b(?:\d+|[a-z]+teen|ten|twenty|thirty)[\s-]min(?:ute)?s?[\s-](?:call|chat|conversation)\b", re.I)


def without_call_length(text):
    return CALL_LENGTH.sub("a few minutes", text)


def term_regex(word):
    esc = re.escape(word)
    flags = 0 if (word in AMBIGUOUS or len(word) <= 3) else re.I
    return re.compile(r"(?<![\w+#.])" + esc + r"(?![\w+#])", flags)


def find_terms(text, terms):
    """Return {canonical: wording_found} for every term in text."""
    found = {}
    for group in terms:
        hits = [w for w in group if term_regex(w).search(text)]
        if hits:
            found[group[0]] = max(hits, key=len)  # 'MS Excel' beats 'Excel' inside it
    return found


NUM_RE = re.compile(r"(?<![\w.])(?:[€$£]\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|per ?cent|percent|k|K|m|M|bn|x|×)?(?![\w])")


def numbers(text):
    """Normalised numbers: '€1,200' -> '1200', '38 per cent' -> '38%', '4M' -> '4m'. Dates stay as years/day numbers."""
    out = set()
    for m in NUM_RE.finditer(text):
        raw = m.group(0)
        n = re.sub(r"[€$£,\s]", "", raw)
        n = re.sub(r"(per ?cent|percent)$", "%", n, flags=re.I)
        n = n.replace("×", "x")
        n = re.sub(r"([kmKM])$", lambda x: x.group(1).lower(), n)
        if re.fullmatch(r"\d", n):  # single digits are mostly list markers and ordinals; still compared
            pass
        out.add(n)
    return out


_ONES = dict((w, i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen".split()))
_ONES.update((w, 10 * i) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2))
_BIG = {"hundred": 100, "thousand": 1000, "million": 1000000}
_WORD = "(?:%s)" % "|".join(sorted(list(_ONES) + list(_BIG), key=len, reverse=True))
SPELLED_RE = re.compile(r"\b(?:an? (?=hundred|thousand|million))?%s(?:(?:[\s-]+(?:and\s+)?)%s)*\b(\s*per ?cent)?" % (_WORD, _WORD), re.I)


def spelled(text):
    """{number: the words}: 'two hundred' -> '200', 'twelve per cent' -> '12%'."""
    out = {}
    for m in SPELLED_RE.finditer(text):
        total = part = 0
        for w in re.findall(_WORD, m.group(0).lower()):
            if w in _ONES:
                part += _ONES[w]
            elif w == "hundred":
                part = (part or 1) * 100
            else:
                total, part = total + (part or 1) * _BIG[w], 0
        out[str(total + part) + ("%" if m.group(1) else "")] = m.group(0)
    return out


SUPERSEDED = re.compile(r"\bsuperseded\b", re.I)
_HEAD = re.compile(r"^(#{1,6})\s")
_BULLET = re.compile(r"^(\s*)(?:[-*\u2022]|\d+[.)])\s")


def split_withdrawn(text):
    """(live, withdrawn): a line marked SUPERSEDED is no longer evidence.

    A marked heading withdraws its whole section, and a marked bullet its indented
    continuation lines. ~~Struck-through~~ text is withdrawn too.
    """
    live, gone = [], []
    lines = text.splitlines()
    level, i = 0, 0
    while i < len(lines):
        line = lines[i]
        h = _HEAD.match(line)
        if h and level and len(h.group(1)) <= level:
            level = 0
        if h and not level and SUPERSEDED.search(line):
            level = len(h.group(1))
        block = [line]
        b = _BULLET.match(line)
        if b:
            while i + 1 < len(lines) and lines[i + 1].strip() and not _BULLET.match(lines[i + 1]) \
                    and not _HEAD.match(lines[i + 1]) \
                    and len(lines[i + 1]) - len(lines[i + 1].lstrip()) > len(b.group(1)):
                i += 1
                block.append(lines[i])
        (gone if level or any(SUPERSEDED.search(x) for x in block) else live).extend(block)
        i += 1
    live = "\n".join(live)
    gone += re.findall(r"~~(.+?)~~", live)
    return re.sub(r"~~.+?~~", " ", live), "\n".join(gone)
