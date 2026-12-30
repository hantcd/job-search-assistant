"""The faults found in the 30 December 2026 review, each replayed. Names are invented."""

import contextlib
import copy
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from _load import ROOT, load

D = dt.date
S = lambda *p: os.path.join(ROOT, "skills", *p)  # noqa: E731


def run(*args):
    r = subprocess.run([sys.executable] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def as_sessions_write_it(n=6, per_company=2):
    """A job list the way real sessions wrote it: status applied, and the date only on the application."""
    jobs, apps = [], []
    for i in range(n):
        for k in range(per_company):
            jid = "co%d-role%d" % (i, k)
            jobs.append({"id": jid, "company": "Company %d" % i, "title": "Role %d" % k, "status": "applied",
                         "url": "https://jobs.lever.co/co%d/%08d" % (i, k)})
            apps.append({"job_id": jid, "submitted": "2026-12-%d" % (29 + k), "answers": [{"q": "a"}],
                         "confirmation": "page"})
        jobs.append({"id": "co%d-new" % i, "company": "Company %d" % i, "title": "New role", "status": "open"})
    return {"jobs": jobs, "applications": apps, "contacts": [], "outreach": [], "run_log": []}


class GatesCommand(unittest.TestCase):
    def test_years_have_prints_a_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            ad = os.path.join(d, "ad.txt")
            with open(ad, "w", encoding="utf-8") as fh:
                fh.write("Account Executive. You must have at least 8 years of experience in sales.")
            code, out, err = run(S("job-scout", "gates.py"), ad, "--years-have", "2")
            self.assertEqual((code, err), (1, ""))
            self.assertIn("YEARS_FIT", out)
            self.assertEqual(run(S("job-scout", "gates.py"), ad, "--years-have", "5")[0], 0)


class SentApplicationsCount(unittest.TestCase):
    pl = load("job-tracker", "pipeline")

    def test_every_report_sees_them(self):
        data = as_sessions_write_it()
        self.assertEqual(load("job-weekly", "funnel").report(copy.deepcopy(data))["applications"]["total"], 12)
        self.assertEqual(load("job-scout", "learn").patterns(copy.deepcopy(data))["applications"], 12)
        st = load("job-followup", "streak")
        s = st.status(copy.deepcopy(data), st.read_plan(""), D(2026, 12, 30))
        self.assertEqual(s["week"]["applications"], 12)
        self.assertIn("12 applications", self.pl.summary(data, D(2026, 12, 30))[1])

    def test_a_third_application_is_blocked_everywhere(self):
        data = as_sessions_write_it()
        for i in range(6):
            verdict, why = self.pl.can_apply(data, "co%d-new" % i, D(2027, 1, 5))
            self.assertEqual(verdict, "BLOCK", why)
            self.assertIn("cap is 2", " ".join(why))

    def test_missing_date_is_an_error_and_fix_dates_fills_it(self):
        data = as_sessions_write_it(1)
        errs, _ = self.pl.validate(data)
        self.assertEqual(sum("fix-dates" in e for e in errs), 2)
        self.assertEqual(len(self.pl.fix_dates(data)), 2)
        self.assertEqual(data["jobs"][0]["applied"], "2026-12-29")
        self.assertEqual(self.pl.validate(data)[0], [])
        self.assertEqual(self.pl.fix_dates(data), [])

    def test_no_record_no_guess(self):
        data = as_sessions_write_it(1)
        data["applications"] = []
        self.assertEqual(self.pl.fix_dates(data), [])
        self.assertTrue(any("ask the person when" in e for e in self.pl.validate(data)[0]))
        self.assertEqual(self.pl.can_apply(data, "co0-new", D(2027, 1, 5))[0], "BLOCK")  # still counted

    def test_submitted_but_still_open_is_an_error(self):
        data = as_sessions_write_it(1)
        data["jobs"][0]["status"] = "open"
        self.assertTrue(any("status is still open" in e for e in self.pl.validate(data)[0]))


class SameJobTwice(unittest.TestCase):
    pl = load("job-tracker", "pipeline")

    def check(self, first, second, today=D(2026, 12, 30)):
        base = {"company": "Harbour Software", "title": "Sales Development Representative"}
        data = {"jobs": [dict(base, id="a", status="applied", applied="2026-12-29") | first,
                         dict(base, id="b", status="open", **{}) | second]}
        return self.pl.can_apply(data, "b", today)

    def test_same_title_under_another_id(self):
        self.assertEqual(self.check({}, {})[0], "BLOCK")
        self.assertEqual(self.check({}, {}, D(2027, 9, 1))[0], "OK")  # after six months

    def test_same_link_with_tracking_and_another_name(self):
        v, why = self.check({"url": "https://jobs.lever.co/harbour/1234567?utm_source=x"},
                            {"url": "https://jobs.lever.co/harbour/1234567/apply", "company": "Harbour", "title": "SDR"})
        self.assertEqual(v, "BLOCK", why)

    def test_a_shared_careers_page_only_asks(self):
        v, _ = self.check({"url": "https://harbour.example/careers"},
                          {"url": "https://harbour.example/careers/", "title": "Account Executive"})
        self.assertEqual(v, "ASK")

    def test_two_roles_that_differ_only_in_brackets_ask(self):
        a = {"url": "https://jobs.lever.co/harbour/1111111", "title": "Account Executive (Spend)"}
        b = {"url": "https://jobs.lever.co/harbour/2222222", "title": "Account Executive (Billing)"}
        self.assertEqual(self.check(a, b)[0], "ASK")
        self.assertEqual(self.check(a, dict(a, title="Account Executive (Dublin)"))[0], "BLOCK")
        data = {"jobs": [dict(a, id="a", company="Harbour", status="open")]}
        self.assertTrue(self.pl.add_job(data, D(2026, 12, 30), "Harbour", b["title"], b["url"])[1])

    def test_odd_links_never_crash_the_check(self):
        self.assertEqual(self.check({"url": "['a']", "other_links": "https://x/1"}, {"url": None, "title": "AE"})[0], "OK")

    def test_ids_in_the_query_are_kept_apart(self):
        v, _ = self.check({"url": "https://harbour.example/careers?gh_jid=1234567"},
                          {"url": "https://harbour.example/careers?gh_jid=7654321", "title": "Account Executive"})
        self.assertEqual(v, "OK")


class Corrections(unittest.TestCase):
    t = load("job-cv", "truth_check")

    def back(self, draft, corrections):
        return self.t.corrections_back(draft, corrections)

    def test_labels_quotes_and_several_wrong_versions(self):
        c = ('- Merchants: "closed 200+ merchants", "signed 200 merchants" -> "sourced 200+ merchants"\n'
             '- **Onboarding**: \u201c2-5 minute onboarding\u201d \u2192 \u201csame-day onboarding\u201d (confirmed)\n'
             'Job title: Data Scientist -> Data Analyst\n')
        self.assertEqual(len(self.back("I closed 200+ merchants. I signed 200 merchants.", c)), 2)
        self.assertTrue(self.back("Built a 2-5 minute onboarding flow", c))
        self.assertTrue(self.back("Data Scientist at Acme", c))
        self.assertEqual(self.back("I sourced 200+ merchants as a Data Analyst with same-day onboarding", c), [])

    def test_right_wording_containing_the_wrong_one(self):
        c = '"SQL" -> "SQL (basic)"'
        self.assertEqual(self.back("Skills: SQL (basic)", c), [])
        self.assertTrue(self.back("Skills: SQL", c))

    def test_never_say_list(self):
        c = '# Never say\n- "graduated"\n# Other\nNever say: "fluent Irish"\nNever say expert\n'
        self.assertEqual(len(self.back("I graduated, speak fluent Irish and am an expert", c)), 3)
        self.assertEqual(self.back("I was an undergraduate", c), [])

    def test_unreadable_file_is_said(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in (("d.md", "Hello there"), ("e.md", "Hello there"), ("c.md", "Use my real title.")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                    fh.write(text)
            p = lambda n: os.path.join(d, n)  # noqa: E731
            self.assertIn("no corrections could be read", run(S("job-cv", "truth_check.py"), p("d.md"), "--source",
                                                              p("e.md"), "--corrections", p("c.md"))[1])


class Superseded(unittest.TestCase):
    t = load("job-cv", "truth_check")
    EV = ("# Sales\n- SUPERSEDED: Sourced and closed 350 merchants across Leinster\n  worth 40% of revenue\n"
          "- Sourced 200 merchants across Leinster, closed by colleagues' manager\n")

    def test_withdrawn_numbers_are_not_evidence(self):
        fails, _ = self.t.check("Sourced 350 merchants, 40% of revenue", [self.EV])
        self.assertEqual(sum("not in your sources" in f for f in fails), 2)
        self.assertEqual(self.t.check("Sourced 200 merchants across Leinster", [self.EV])[0], [])

    def test_withdrawn_claim_without_a_number(self):
        ev = ("- Sourced and closed merchants across Leinster (SUPERSEDED)\n- Sourced merchants across Leinster\n")
        self.assertTrue(any("withdrawn fact" in f for f in
                            self.t.check("Sourced and closed merchants across Leinster", [ev])[0]))
        self.assertEqual(self.t.check("Sourced merchants across Leinster", [ev])[0], [])

    def test_section_and_strikethrough(self):
        ev = "# Old CV (superseded)\n- Won 12 awards\n## More\n- Won 13 awards\n# Now\n- Won 2 awards, ~~14 prizes~~\n"
        for n, bad in ((12, 1), (13, 1), (14, 1), (2, 0)):
            self.assertEqual(len(self.t.check("Won %d awards" % n, [ev])[0]), bad, n)


class WeeklyPace(unittest.TestCase):
    st = load("job-followup", "streak")

    def test_weekly_line_is_read(self):
        p = self.st.read_plan("Session days: Mon, Wed, Fri at 09:00\n- **Applications a week:** 5-10\n")
        self.assertEqual((p["per_week_min"], p["per_week"], p["per_day_min"], p["per_day"]), (5, 10, 1, 4))
        s = self.st.status({"jobs": []}, p, D(2026, 12, 30))
        self.assertEqual(s["week"]["goal"], 5)

    def test_daily_line_still_sets_the_day(self):
        p = self.st.read_plan("Applications a day: 3\nApplications a week: 5-10\n")
        self.assertEqual((p["per_day"], p["per_week"]), (3, 10))


class Exclusions(unittest.TestCase):
    pl = load("job-tracker", "pipeline")
    tr = load("job-scout", "triage")
    PREFS = ('## Excluded\nGambling firms; Quiet Harbour.\n\n```json\n{"triage": {"exclude_companies": ["Castle Data"],'
             ' "exclude_industries": ["defence"]}}\n```\n')

    def verdict(self, **job):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.PREFS)
            rules = self.pl.read_exclusions(path)
        job = dict({"id": "x", "title": "Analyst", "status": "open"}, **job)
        return self.pl.can_apply({"jobs": [job]}, "x", D(2026, 12, 30), exclusions=rules)[0]

    def test_checked_again_before_applying(self):
        self.assertEqual(self.verdict(company="Castle Data Technologies Ltd"), "BLOCK")
        self.assertEqual(self.verdict(company="Northwall", industry="Defense"), "BLOCK")
        self.assertEqual(self.verdict(company="Northwall", notes="sells to defence ministries"), "ASK")
        self.assertEqual(self.verdict(company="Quiet Harbour"), "ASK")
        self.assertEqual(self.verdict(company="Castleknock Foods"), "OK")

    def test_unchecked_is_never_ok(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "pipeline.json")
            with open(f, "w", encoding="utf-8") as fh:
                json.dump({"jobs": [{"id": "x", "company": "Northwall", "title": "Analyst", "status": "open"}]}, fh)
            base = [S("job-tracker", "pipeline.py"), "--file", f, "can-apply", "x", "--prefs"]
            code, out, _ = run(*base, os.path.join(d, "none.md"))
            self.assertEqual(code, 3)
            self.assertIn("exclusions weren't fully checked", out)
            self.assertEqual(run(*base, os.path.join(ROOT, "examples", "PREFERENCES_AND_SCORING.example.md"))[0], 0)

    def test_triage_drops_industries_and_says_when_it_has_no_rules(self):
        out = self.tr.triage([{"company": "Northwall Defence", "title": "Analyst"}], {"exclude_industries": ["defense"]})
        self.assertEqual(out["dropped"], {"excluded industry": 1})
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "rows.json")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("[]")
            self.assertIn("nothing was filtered", run(S("job-scout", "triage.py"), "--rows", f)[2])

    def test_the_example_block_has_triage_settings(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            load("job-scout", "score").main(["example-prefs"])
        self.assertIn('"exclude_companies"', out.getvalue())


class Package(unittest.TestCase):
    def test_zips_match_their_source(self):
        code, out, _ = run(os.path.join(ROOT, "tools", "build_zips.py"), "--check")
        self.assertEqual(code, 0, out)

    def test_versions_agree(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            v = json.load(fh)["version"]
        with open(os.path.join(ROOT, "updates.json"), encoding="utf-8") as fh:
            u = json.load(fh)
        with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as fh:
            self.assertIn("## %s (" % v, fh.read())
        self.assertEqual({v}, {u["latest"], u["versions"][0]["version"], load("job-weekly", "update_check").PACK_VERSION})


if __name__ == "__main__":
    unittest.main()
