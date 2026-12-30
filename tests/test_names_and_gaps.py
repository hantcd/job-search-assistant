"""Names in any spelling or alphabet, and job lists with gaps in them."""

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest

from _load import ROOT, load

TODAY = dt.date(2026, 12, 30)


def job(i, company, title="Analyst", **kw):
    return dict(dict(id=i, company=company, title=title, status="new"), **kw)


SENT = dict(status="applied", applied="2026-12-20")


class Names(unittest.TestCase):
    p = load("job-tracker", "pipeline")
    t = load("job-scout", "triage")
    n = load("job-connector", "network")
    h = load("job-scout", "hidden")

    def listed(self, *jobs):
        return dict(self.p.empty(), jobs=list(jobs))

    def test_one_company_in_two_spellings(self):
        for a, b in (("Société Générale", "Societe Generale"), ("Nestl\u00e9", "Nestle\u0301"), ("Ørsted", "Orsted Ltd"),
                     ("Marks & Spencer", "Marks and Spencer"), ("Moody's", "Moodys"), ("Moody\u2019s", "Moody's")):
            with self.subTest(b):
                data = self.listed(job("a", a, **SENT), job("b", b))
                self.assertEqual(self.p.can_apply(data, "b", TODAY)[0], "BLOCK")
                self.assertTrue(self.n.same_company(a, b))

    def test_two_companies_in_another_alphabet(self):
        data = self.listed(job("a", "メルカリ", "営業", **SENT), job("b", "楽天", "エンジニア"))
        self.assertEqual(self.p.can_apply(data, "b", TODAY), ("OK", []))
        self.assertTrue(self.p.add_job(data, TODAY, "ソニー", "営業")[1])
        self.assertFalse(self.n.same_company("メルカリ", "楽天"))
        self.assertNotEqual(self.h.norm("メルカリ"), self.h.norm("楽天"))
        rows = [{"company": "メルカリ", "title": "営業", "url": "https://a/1"}, {"company": "楽天", "title": "技術", "url": "https://a/2"}]
        self.assertEqual(len(self.t.triage(rows, {}, today=TODAY)["keep"]), 2)

    def test_a_name_that_is_only_a_suffix(self):
        self.assertNotEqual(self.p.norm("Limited"), "")
        self.assertEqual(self.p.norm("Acme Ltd."), self.p.norm("ACME (Ireland) Limited"))

    def test_no_company_name_is_asked_about(self):
        data = self.listed(job("a", "", **SENT), job("b", ""))
        verdict, why = self.p.can_apply(data, "b", TODAY)
        self.assertEqual(verdict, "ASK")
        self.assertIn("no company name", why[0])

    def test_jobs_that_need_a_second_look(self):
        for kw in (dict(status="closed"), dict(status="ignored"), dict(status="withdrawn"), dict(legitimacy="SUSPICIOUS")):
            with self.subTest(kw):
                self.assertEqual(self.p.can_apply(self.listed(job("a", "Acme", **kw)), "a", TODAY)[0], "ASK")
        self.assertEqual(self.p.can_apply(self.listed(job("a", "Acme", status="Applied")), "a", TODAY)[0], "BLOCK")

    def test_excluded_company_under_a_longer_name(self):
        rules = {"companies": ["Palantir Technologies"]}
        self.assertEqual(self.p.can_apply(self.listed(job("a", "Palantir")), "a", TODAY, 2, rules)[0], "ASK")


class Gaps(unittest.TestCase):
    """A real export has empty cells (null). No reader may crash on them."""
    READERS = [["job-tracker/pipeline.py", "--file", "F", "validate"], ["job-tracker/pipeline.py", "--file", "F", "summary"],
               ["job-tracker/pipeline.py", "--file", "F", "stale"], ["job-weekly/funnel.py", "--file", "F", "report"],
               ["job-weekly/funnel.py", "--file", "F", "north-star"], ["job-followup/followup.py", "--file", "F", "due"],
               ["job-followup/streak.py", "status", "--file", "F"], ["job-followup/today.py", "--file", "F"],
               ["job-scout/learn.py", "patterns", "--file", "F"], ["job-connector/network.py", "--file", "F", "companies"],
               ["job-connector/network.py", "--file", "F", "rank", "--job", "acme-junior-data-analyst"]]

    def test_empty_cells(self):
        with open(os.path.join(ROOT, "tests", "fixtures", "pipeline.json"), encoding="utf-8") as fh:
            base = json.load(fh)
        for table in ("jobs", "applications", "contacts", "outreach", "run_log"):
            data = json.loads(json.dumps(base))
            for row in data[table]:
                for field in row:
                    if field not in ("id", "job_id", "contact_id"):
                        row[field] = None
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "pipeline.json")
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh)
                for cmd in self.READERS:
                    with self.subTest(table=table, script=" ".join(cmd)):
                        out = subprocess.run([sys.executable, os.path.join(ROOT, "skills", cmd[0])]
                                             + [path if c == "F" else c for c in cmd[1:]],
                                             capture_output=True, text=True, cwd=d)
                        self.assertNotIn("Traceback", out.stderr)

    def test_a_row_that_is_not_a_row(self):
        p = load("job-tracker", "pipeline")
        self.assertTrue(p.validate(dict(p.empty(), jobs=["text"]))[0])
        for table, row in (("jobs", job("a", "Acme", interviews=5)), ("outreach", {"messages": ["text"]}),
                           ("contacts", {"id": "c", "email": 5}), ("applications", {"screening_weights": 5})):
            with self.subTest(table):
                self.assertIn("must be", p.validate(dict(p.empty(), **{table: [row]}))[0][0])


if __name__ == "__main__":
    unittest.main()
