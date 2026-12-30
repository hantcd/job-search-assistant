"""Job boards by industry: the list is sound, the pick is relevant, and the review is fair to a quiet board."""

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest

from _load import ROOT, load

ib = load("job-scout", "industry_boards")
SCRIPT = os.path.join(ROOT, "skills", "job-scout", "industry_boards.py")
TODAY = datetime.date(2027, 2, 1)


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8", timeout=60)


class Library(unittest.TestCase):
    def test_every_entry_is_complete_and_uses_known_words(self):
        lib = ib.library()
        self.assertEqual(len({b["name"] for b in lib["boards"]}), len(lib["boards"]))
        for b in lib["boards"]:
            self.assertRegex(b["url"], r"^https://", b["name"])
            self.assertIn(b["read"], ("alert", "hand"), b["name"])
            self.assertTrue(b["industries"] and set(b["industries"]) <= set(lib["industries"]), b["name"])
            self.assertTrue(b["countries"] and set(b["countries"]) <= {"IE", "UK", "any"}, b["name"])

    def test_every_industry_has_a_board(self):
        for name in ib.library()["industries"]:
            self.assertTrue(ib.pick([name], "IE")[0] or ib.pick([name], "UK")[0], name)


class Pick(unittest.TestCase):
    def names(self, *a, **k):
        return [b["name"] for b in ib.pick(*a, **k)[0]]

    def test_two_industries_share_the_five_places(self):
        got = self.names(["payments", "sales"], "IE")
        self.assertEqual(len(got), 5)
        self.assertIn("Fintech Careers", got)
        self.assertIn("RepVue", got)

    def test_country_is_respected_and_spelt_any_way(self):
        self.assertEqual(self.names(["charity"], "Ireland"), ["ActiveLink"])
        self.assertEqual(self.names(["charity"], "gb")[0], "CharityJob")

    def test_whole_words_only(self):
        self.assertEqual(ib.industries_for("Lawn care", ib.library()), [])
        self.assertEqual(ib.industries_for("SaaS-sales", ib.library()), ["sales", "technology"])

    def test_an_uncovered_industry_says_so_instead_of_guessing(self):
        rows, missing = ib.pick(["falconry", "law"], "IE")
        self.assertEqual(missing, ["falconry"])
        self.assertEqual([b["name"] for b in rows], ["Law Society of Ireland vacancies"])
        r = run(SCRIPT, "pick", "--industry", "falconry", "--country", "IE")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no checked board", r.stdout)


class AddAndReview(unittest.TestCase):
    def test_add_uses_the_checked_address_and_refuses_unknown_or_closed_boards(self):
        d = {}
        self.assertEqual(ib.add(d, "fintech careers", TODAY)[0], "ADDED")
        self.assertEqual(d["job_sites"][0]["url"], "https://www.fintechcareers.com/")
        self.assertEqual(ib.add(d, "Fintech Careers", TODAY)[0], "SKIPPED")
        self.assertEqual(ib.add(d, "Mystery Jobs", TODAY)[0], "REFUSED")
        self.assertEqual(ib.add(d, "Marketing Week Jobs", TODAY, "https://x.com/a", "hand")[0], "REFUSED")
        self.assertEqual(ib.add(d, "Mystery Jobs", TODAY, "https://mystery.ie/jobs", "hand")[0], "ADDED")
        d["job_sites"][0].update(status="dropped", added="2026-01-01")
        self.assertEqual(ib.add(d, "Fintech Careers", TODAY)[0], "ADDED")
        self.assertEqual((len(d["job_sites"]), d["job_sites"][0]["added"]), (2, "2027-02-01"))

    def test_review(self):
        def site(name, added, **k):
            return dict({"name": name, "added": added, "status": "active", "read": "alert"}, **k)
        d = {"job_sites": [site("New", "2027-01-20"), site("Quiet", "2027-01-01"), site("Gone", "2026-01-01", status="dropped"),
                           site("Weak", "2027-01-01"), site("Good", "2027-01-01"), {"name": "No date"}],
             "jobs": [{"source": "Weak alert", "first_found": "2027-01-05", "status": "skipped"},
                      {"source": "Good", "first_found": "2027-01-05", "status": "interview"},
                      {"source": "Quiet", "first_found": "2026-06-01"}, {"status": "new"}]}
        got = {r["name"]: r for r in ib.review(d, TODAY)}
        self.assertEqual(set(got), {"New", "Quiet", "Weak", "Good"})
        self.assertEqual(got["New"]["say"], "too early to tell")
        self.assertIn("emails are arriving", got["Quiet"]["say"])
        self.assertIn("none worth applying", got["Weak"]["say"])
        self.assertEqual((got["Good"]["say"], got["Good"]["interviews"]), ("keep", 1))

    def test_command_line_saves_and_survives_empty_cells(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "p.json")
            with open(f, "w", encoding="utf-8") as fh:
                json.dump({"jobs": [{"id": "1", "source": None, "status": None}], "job_sites": None}, fh)
            r = run(SCRIPT, "add", "--file", f, "--name", "RepVue", "--today", "2027-01-01")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = run(SCRIPT, "review", "--file", f, "--today", "2027-02-01")
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("Check it was opened", r.stdout)


class HiddenFeeds(unittest.TestCase):
    def test_addresses_are_real_hosts_and_every_system_can_be_recorded(self):
        hidden = load("job-scout", "hidden")
        got = {f["kind"]: f["url"] for f in hidden.feeds("Acme") if f["token"] == "acme"}
        self.assertEqual(got["recruitee"], "https://acme.recruitee.com/api/offers/")
        self.assertTrue(got["teamtailor"].startswith("https://acme.teamtailor.com/"))
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "p.json")
            with open(f, "w", encoding="utf-8") as fh:
                json.dump({"hidden": [{"company": "Acme", "status": "candidate"}]}, fh)
            for kind in got:
                r = run(os.path.join(ROOT, "skills", "job-scout", "hidden.py"), "set-feed", "--file", f,
                        "--company", "Acme", "--kind", kind, "--token", "acme")
                self.assertEqual(r.returncode, 0, kind + r.stderr)


if __name__ == "__main__":
    unittest.main()
