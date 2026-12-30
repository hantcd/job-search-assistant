"""job-chief's wiki lint, no outside skills, and the pack's own versions of what they did."""

import contextlib
import datetime as dt
import glob
import io
import json
import os
import re
import tempfile
import unittest

from _load import ROOT, fixture, load


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class Wiki(unittest.TestCase):
    w = load("job-chief", "wiki_check")
    TODAY = dt.date(2026, 11, 3)

    def status(self, results):
        return {(s, page) for s, page, _ in results}

    def test_clean_wiki_passes(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "index.md", "# Wiki\n- [Languages](languages.md): German roles\n- [Referrals](referrals.md): routes\n")
            write(d, "languages.md", "- 2026-11-03: Aoife skips roles needing German. See [Referrals](referrals.md).\n")
            write(d, "referrals.md", "- 2026-11-03: 4 of 5 interviews came from referrals ([languages](languages.md)).\n")
            res = self.w.check(d, self.TODAY)
            self.assertEqual(res[0][0], "PASS", res)

    def test_problems_found(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "index.md", "- [A](a.md): a\n- [Gone](gone.md): missing\n")
            write(d, "a.md", "- Referrals are currently the best route.\n- 2026-01-02: an old note. Superseded.\n")
            write(d, "b.md", "- 2026-11-01: not in the index\n")
            res = self.w.check(d, self.TODAY)
            s = self.status(res)
            self.assertIn(("FAIL", "index.md"), s)  # links to gone.md
            self.assertIn(("FAIL", "b.md"), s)  # not indexed
            details = " ".join(x[2] for x in res if x[1] == "a.md")
            self.assertIn("no date", details)
            self.assertIn("superseded, but by what", details)
            self.assertIn("over 90 days old", details)

    def test_no_index(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "a.md", "- 2026-11-01: x\n")
            self.assertEqual(self.w.check(d, self.TODAY)[0][0], "FAIL")


class OwnVersions(unittest.TestCase):
    OUTSIDE = r"last30days|superpowers|skill-creator|obra/|if installed\)|humanizer skill"

    def test_skills_and_readme_need_no_outside_skill(self):
        paths = glob.glob(os.path.join(ROOT, "skills", "*", "*.md")) + [os.path.join(ROOT, "README.md")]
        for p in paths:
            if p.endswith("writing-check.md"):
                continue  # carries the credit its licence asks for
            text = open(p, encoding="utf-8").read().split("## Credits and licence")[0]
            text = re.sub(r"Adapted from [^.]*?\(MIT\)[^.]*\.", "", text)  # credits stay
            self.assertIsNone(re.search(self.OUTSIDE, text), p)

    def test_document_skill_sections_name_only_built_in_ones(self):
        found = 0
        for p in glob.glob(os.path.join(ROOT, "skills", "*", "SKILL.md")):
            m = re.search(r"## Claude's built-in document skills\n([\s\S]*?)\n## ", open(p, encoding="utf-8").read())
            if m:
                found += 1
                self.assertLessEqual(set(re.findall(r"\*\*([\w-]+)\*\*", m.group(1))), {"docx", "pdf", "xlsx", "pptx"}, p)
        self.assertEqual(found, 6)

    def test_methods_are_there_and_reachable(self):
        for skill, name in (("job-research", "recent.md"), ("job-research", "signals.py"),
                            ("job-apply", "proof-project.md"), ("job-weekly", "own-skill.md")):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "skills", skill, name)))
            self.assertIn(name, open(os.path.join(ROOT, "skills", skill, "SKILL.md"), encoding="utf-8").read())

    def test_recent_never_uses_accounts(self):
        text = open(os.path.join(ROOT, "skills", "job-research", "recent.md"), encoding="utf-8").read()
        self.assertIn("Never the person's LinkedIn, X", text)

    def test_alert_limit_is_not_an_apply_limit(self):
        text = open(os.path.join(ROOT, "skills", "job-scout", "SKILL.md"), encoding="utf-8").read()
        self.assertIn("limits reading, not applying", text)


class Signals(unittest.TestCase):
    s = load("job-research", "signals")
    TODAY = dt.date(2026, 12, 30)

    def row(self, title, posted="2026-12-20", place="Dublin"):
        return {"title": title, "posted": posted, "location": place}

    def test_counts_new_roles_by_area(self):
        rows = [self.row(t) for t in ("Account Executive", "Sales Manager", "SDR", "Data Analyst", "Software Engineer")]
        out = self.s.report(rows + [self.row("Payroll Lead", "2026-06-01")], self.TODAY)
        self.assertEqual((out["open_roles"], out["new_roles"], out["enough"]), (6, 5, True))
        self.assertEqual(out["new_by_area"]["sales"], 3)

    def test_same_title_in_two_places_is_one_role_dated_from_the_first(self):
        out = self.s.report([self.row("Data Analyst"), self.row("data  analyst", "2026-08-01", "Cork")], self.TODAY)
        self.assertEqual((out["open_roles"], out["new_roles"]), (1, 0))

    def test_few_undated_and_future_rows(self):
        out = self.s.report([self.row("A", ""), self.row("B", "2027-02-01"), self.row("C")], self.TODAY)
        self.assertEqual((out["new_roles"], out["undated"], out["enough"]), (1, 2, False))
        self.assertIn("Too few to tell", out["note"])

    def test_areas(self):
        for title, want in (("Customer Success Manager", "customer support and success"), ("Accountant", "finance and legal"),
                            ("Technical Recruiter", "people and hiring"), ("Barista", "other"),
                            ("Sales Engineer", "sales"), ("Data Engineer", "data")):
            self.assertEqual(self.s.area(title), want, title)

    def test_reads_what_feeds_writes(self):
        feeds = load("job-scout", "feeds")
        rows = feeds.normalise("greenhouse", json.load(open(fixture("job-scout", "greenhouse.json"), encoding="utf-8")))
        self.assertEqual(self.s.report(rows, dt.date(2026, 10, 20))["new_titles"], ["Junior Data Analyst"])

    def test_bad_file_is_an_error_not_an_empty_answer(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "x.json", "{}")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.s.main([os.path.join(d, "x.json")]), 2)


class Evidence(unittest.TestCase):
    def test_evidence_rule_in_consent(self):
        self.assertIn("Evidence before claims", open(os.path.join(ROOT, "CONSENT.md"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
