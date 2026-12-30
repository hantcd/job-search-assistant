"""Faults found on 2026-12-30 by running the pack end to end for an invented job seeker on live job boards."""

import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from _load import ROOT, load

TODAY = datetime.date(2026, 12, 30)


class Feeds(unittest.TestCase):
    f = load("job-scout", "feeds")

    def rows(self, *jobs):
        return self.f.normalise("greenhouse", {"jobs": [{"title": t, "requisition_id": r, "absolute_url": "https://x.ie/%d" % i}
                                                        for i, (t, r) in enumerate(jobs)]}, "Stripe")

    def test_only_a_jobs_own_reference_counts(self):
        got = [r["ref"] for r in self.rows(("AE", "See Opening ID"), ("SDR", "See Opening ID"), ("CSM", "R-83"), ("TAM", "R-83"),
                                           ("BDR", "R-84"), ("BDR", "R-84"), ("PM", "TEMP"))]
        self.assertEqual(got, ["", "", "", "", "R-84", "R-84", ""])

    def test_one_saved_job_does_not_hide_the_rest(self):
        p, d = load("job-tracker", "pipeline"), {"jobs": []}
        for n, title in enumerate(("Account Executive", "Sales Development Representative")):
            self.assertTrue(p.add_job(d, TODAY, "Stripe", title, "https://x.ie/%d" % n, "See Opening ID")[1])
        self.assertNotIn("see opening id", self.f.seen_keys(d))
        self.assertIn("r-84", self.f.seen_keys({"jobs": [{"ref": "R-84"}]}))

    def test_commas_separate_titles(self):
        self.assertEqual(self.f.words(["sales, account executive", "bdr"]), ["sales", "account executive", "bdr"])
        self.assertEqual((self.f.board_name("stripe"), self.f.board_name("nobody")), ("Stripe", "nobody"))


class Languages(unittest.TestCase):
    g = load("job-scout", "gates")

    def got(self, text, mine, title=""):
        return [(x["language"], x["verdict"]) for x in self.g.languages(text, self.g.parse_languages(mine), title)]

    def test_any_one_of_the_choices_is_enough(self):
        for text, mine in (("Fluency in Polish or Romanian", "Romanian:C2"), ("German or French required", "German:C2"),
                           ("Fluency in Spanish and/or Italian", "Italian:C1")):
            self.assertEqual([v for _, v in self.got(text, mine)], ["PASS"], text)
        self.assertEqual(self.got("Fluency in Polish or Romanian", "English:C2"), [("Polish or Romanian", "FAIL")])

    def test_each_of_several_is_needed(self):
        self.assertEqual(self.got("Fluent in English and German/French", "English:C2"),
                         [("English", "PASS"), ("German or French", "FAIL")])

    def test_wordings_from_live_ads(self):
        for text in ("Bilingual in French and English", "Fluent in written and spoken French", "native-level French",
                     "Fluency in a French and English"):
            self.assertIn(("French", "FAIL"), self.got(text, "English:C2"), text)

    def test_a_language_only_the_title_names(self):
        self.assertEqual(self.got("", "English:C2", "Account Executive - French Speaking"), [("French", "FAIL")])
        self.assertEqual(self.got("", "English:C2", "Account Executive - French"), [("French", "FLAG")])
        self.assertEqual(self.got("", "English:C2", "Account Executive, Irish Market"), [])
        self.assertEqual(self.got("", "English:C2", "Account Executive, German market"), [])

    def test_no_sponsorship_is_not_a_welcome(self):
        kinds = lambda t: [e["kind"][:8] for e in self.g.scan(t)[0]["ELIGIBILITY"]]  # noqa: E731
        self.assertNotIn("welcomes", kinds("No sponsorship is available."))
        self.assertIn("welcomes", kinds("Visa sponsorship is available."))


class Writing(unittest.TestCase):
    def test_asking_for_a_call_is_not_a_claim(self):
        t, l = load("job-cv", "truth_check"), load("job-cover", "letter_check")
        self.assertEqual(t.check("Could we talk for 15 minutes?", ["Booked meetings."])[0], [])
        self.assertTrue(t.check("I cut calls to 15 minutes.", ["Booked meetings."])[0])
        self.assertEqual(l.numbers("Could we talk for 15 minutes?"), set())
        self.assertEqual(l.numbers("Cut it to 15 minutes, saving 2m"), {"15", "2m"})

    def test_or_means_one_is_enough_but_only_for_what_it_joins(self):
        k, terms = load("job-cv", "keywords"), load("job-cv", "cvtext").load_terms()
        self.assertEqual(k.compare("Fluency in Spanish and/or Italian", "Spanish", terms)["missing"], [])
        self.assertEqual(k.compare("SQL; Power BI or Tableau; Python", "SQL, Power BI", terms)["missing"], ["Python"])
        self.assertIn("MEDDIC", k.compare("Cold calling and MEDDIC", "Cold calls", terms)["missing"])

    def test_ote_includes_the_base(self):
        o = load("job-offer", "offer")
        year = lambda **k: o.years_table(dict({"base": 42000}, **k), 1)[0]["total_if_targets_met"]  # noqa: E731
        self.assertEqual((year(ote=70000), year(commission_ote=28000)), (70000, 70000))
        with self.assertRaises(ValueError):
            year(ote=30000)

    @unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "needs LaTeX and pdftotext")
    def test_every_preset_font_reads_cleanly(self):
        tex = open(os.path.join(ROOT, "skills", "job-cv", "jakes-resume.tex"), encoding="utf-8").read()
        read = load("job-cv", "cvtext").pdftotext
        with tempfile.TemporaryDirectory() as d:
            for font in ("charter", "mathptmx", "mathpazo"):
                body = tex.replace("\\begin{document}", "\\usepackage{%s}\n\\AtBeginDocument{\\let\\scshape\\relax}\n\\begin{document}"
                                   % font, 1)
                with open(os.path.join(d, "a.tex"), "w", encoding="utf-8") as fh:
                    fh.write(body)
                subprocess.run(["pdflatex", "-interaction=nonstopmode", "a.tex"], cwd=d, capture_output=True, timeout=90)
                self.assertRegex(read(os.path.join(d, "a.pdf")), r"(?m)^Experience$", font)


class Answers(unittest.TestCase):
    a = load("job-apply", "answers")
    Q = "Will you now or in the future require Acme to sponsor an immigration case in order to employ you?"

    def got(self, where, scope):
        rows = [{"topic": "sponsorship", "answer": "No", "confirmed": "2026-12-30", "scope": scope}]
        return (self.a.standing_answer(self.Q, rows, TODAY, where) or {}).get("answer")

    def test_a_question_with_no_country_is_about_the_jobs_own(self):
        self.assertEqual(self.got("Dublin, Ireland", ["Ireland"]), "No")
        self.assertEqual(self.got("Dublin, Ireland", "Ireland, UK"), "No")
        for where in ("", "Remote", "New York, United States", "Dublin, Ireland; London, United Kingdom"):
            self.assertIsNone(self.got(where, ["Ireland"]), where)

    def test_no_receipt_without_real_proof(self):
        pf = load("job-apply", "preflight")
        with self.assertRaises(ValueError):
            pf.complete({"jobs": []}, {"job_id": "x"}, "missing-shot.png", "2026-12-30T10:00")


class SmallTools(unittest.TestCase):
    def out(self, skill, name, *args):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "skills", skill, name + ".py"), *args],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.stderr, "")
        return r.stdout

    def test_weekly_targets_follow_the_plan(self):
        with tempfile.TemporaryDirectory() as d:
            jobs, plan = os.path.join(d, "p.json"), os.path.join(d, "plan.md")
            for text, want in (("Top jobs a day: 2-3", "capacity is 15"), ("Applications a week: 5-10", "capacity is 10"),
                               ("Weekly targets: 2 interviews, 6 applications\nTop jobs a day: 3", "capacity is 6"),
                               ("Minutes a day: 10", "capacity is 5")):
                with open(jobs, "w", encoding="utf-8") as fh:
                    fh.write('{"jobs": []}')
                with open(plan, "w", encoding="utf-8") as fh:
                    fh.write(text)
                self.assertIn(want, self.out("job-weekly", "funnel", "--file", jobs, "targets", "--plan", plan), text)

    def test_a_plain_text_reddit_reply_is_checked(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "r.txt")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("I'm job hunting in Dublin, DM me if you are hiring!")
            self.assertIn("FAIL", self.out("job-reddit", "reddit_check", "check", f))


FORM = """<div><label>Location*</label><div><input role="combobox" placeholder="Start typing..."></div></div>
<div><label for="u">Will you need sponsorship?*</label><div class="_yesno"><button>Yes</button><button>No</button>
<input type="checkbox" id="u" name="u"></div></div>
<form><label>Can you travel?</label><div><button>Yes</button><button>No</button></div></form>
<fieldset><label>How did you hear about us?</label><div><input type="checkbox" id="c1"><label for="c1">LinkedIn</label></div>
<div><input type="checkbox" id="c2"><label for="c2">A friend</label></div></fieldset>
<script>document.querySelectorAll('._yesno button').forEach(b => b.onclick = () => { b.className = '_option _active_1'; });
document.querySelector('form').onsubmit = () => { document.title = 'SENT'; return false; };</script>"""


class ButtonForms(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import sync_playwright
            self.pw = sync_playwright().start()
            self.addCleanup(self.pw.stop)
            browser = self.pw.chromium.launch()
        except Exception as e:  # not installed here
            self.skipTest("no browser: %s" % type(e).__name__)
        self.page = browser.new_page()
        self.page.set_content(FORM)
        self.f = load("job-apply", "apply_form")

    def test_every_question_is_listed_and_filled_and_nothing_is_sent(self):
        rows = {r["label"]: r for r in self.f.scan(self.page)[1]}
        self.assertEqual({k: v["type"] for k, v in rows.items()},
                         {"Will you need sponsorship?*": "yesno", "Can you travel?": "yesno", "Location*": "text",
                          "How did you hear about us?": "checkboxes"})
        self.assertTrue(rows["Will you need sponsorship?*"]["required"])
        report, back = self.f.fill(self.page, [{"label": "Will you need sponsorship?", "answer": "No", "from_person": True},
                                               {"label": "Can you travel?", "answer": "Yes", "from_person": True},
                                               {"label": "How did you hear about us?", "answer": "A friend"}])
        back = {r["label"]: r["answer"] for r in back}
        self.assertEqual((back["Will you need sponsorship?*"], back["How did you hear about us?"]), ("No", "A friend"))
        self.assertIn(("BY HAND", "Can you travel?"), [r[:2] for r in report])  # its button would send the form
        self.assertNotEqual(self.page.title(), "SENT")

    def test_an_unanswered_button_question_is_reported(self):
        back = self.f.read_back(self.page)
        self.assertIn("required and empty: Will you need sponsorship?*", self.f.problems(back, []))


if __name__ == "__main__":
    unittest.main()
