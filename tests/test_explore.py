"""job-explore: a shortlist can't reach the person without their own reasons, sources, dates and three kinds of option."""

import contextlib
import copy
import datetime
import io
import json
import os
import re
import tempfile
import unittest

from _load import ROOT, fixture, load

D = datetime.date
TODAY = D(2026, 12, 30)


def read(name):
    with open(fixture("explore", name), encoding="utf-8") as fh:
        return fh.read()


class Explore(unittest.TestCase):
    def setUp(self):
        self.x = load("job-explore", "explore")
        self.data = json.loads(read("ciara.json"))
        self.evidence = read("ciara_evidence.md")

    def fails(self, data, evidence=None):
        return [m for s, m in self.x.check(data, self.evidence if evidence is None else evidence, TODAY) if s == "FAIL"]

    def warns(self, data):
        return [m for s, m in self.x.check(data, self.evidence, TODAY) if s == "WARN"]

    def changed(self, **kw):
        d = copy.deepcopy(self.data)
        d["fields"][0].update(kw)
        return d

    def test_a_good_shortlist_passes(self):
        self.assertEqual(self.fails(self.data), [])

    def test_a_graduate_with_real_irish_figures(self):
        """Figures and links looked up on 30 December 2026, including two that weren't found."""
        res = self.x.check(json.loads(read("tomas.json")), read("tomas_evidence.md"), TODAY)
        self.assertEqual([m for s, m in res if s != "PASS"], [])
        page = self.x.page(json.loads(read("tomas.json")), "family")
        self.assertNotIn("owes", page)
        self.assertIn("Not found in the summary", page)

    def test_no_cv_or_evidence_file_is_fine_when_reasons_quote_what_they_said(self):
        d = copy.deepcopy(self.data)
        d["fields"][1]["why"] = [{"says": "You plan", "evidence": "planning the club's blitz day"}]
        self.assertEqual(self.fails(d, ""), [])

    def test_safe_stretch_and_surprise_are_all_needed(self):
        for kind in ("safe", "stretch", "surprise"):
            d = copy.deepcopy(self.data)
            d["fields"] = [f for f in d["fields"] if f["kind"] != kind]
            self.assertTrue(any("no %s option" % kind in m for m in self.fails(d)), kind)

    def test_invented_guessed_and_withdrawn_reasons_fail(self):
        for quote in ("Won a national sales award", "Good at spreadsheets", "Raised €500 at a bake sale", ""):
            self.assertTrue(self.fails(self.changed(why=[{"says": "x", "evidence": quote}])), quote)
        self.assertTrue(self.fails(self.changed(why=[])))
        self.assertTrue(self.fails(self.changed(why=["just a string"])))

    def test_a_changed_number_isnt_support(self):
        self.assertTrue(self.fails(self.changed(why=[{"says": "x", "evidence":
                                                     "Trained about 40 under-10s most Saturdays for a year"}])))

    def test_pay_and_demand_need_a_link_and_a_recent_date(self):
        ok = {"says": "EUR 30k", "source": "https://hea.ie/x", "date": "2026-10"}
        for bad in (None, {}, dict(ok, source=""), dict(ok, source="salary guide"), dict(ok, date=""),
                    dict(ok, date="2022-01"), dict(ok, date="last year"), dict(ok, date="2028-01")):
            self.assertTrue(self.fails(self.changed(pay=bad)), bad)
            self.assertTrue(self.fails(self.changed(demand=bad)), bad)
        self.assertEqual(self.fails(self.changed(pay=ok)), [])
        self.assertEqual(self.fails(self.changed(pay=dict(ok, date="2026"))), [])
        self.assertTrue(any("over 18 months old" in m for m in self.warns(self.changed(pay=dict(ok, date="2025-03")))))

    def test_pay_says_whose_it_is(self):
        pay = {"says": "EUR 33-38k", "source": "https://example.org", "date": "2026-10"}
        self.assertTrue(any("who the pay is for" in m for m in self.warns(self.changed(pay=pay))))
        pay["says"] = "EUR 33-38k with a year's experience"
        self.assertFalse(any("who the pay is for" in m for m in self.warns(self.changed(pay=pay))))

    def test_promises_fail(self):
        for text in ("This is perfect for you", "A guaranteed job", "You'll love it", "It's recession-proof"):
            self.assertTrue(any("promise" in m for m in self.fails(self.changed(day=text))), text)

    def test_saying_hours_arent_guaranteed_is_honest_not_a_promise(self):
        for text in ("Zero hours: no guaranteed shifts", "Hours aren't guaranteed", "Extra shifts are not guaranteed",
                     "Hours aren\u2019t guaranteed in winter", "Banded contracts give guaranteed hours"):
            self.assertEqual(self.fails(self.changed(downside=text)), [], text)
        for text in ("A job is guaranteed", "Guaranteed work after the course", "We guarantee an interview"):
            self.assertTrue(self.fails(self.changed(way_in=text)), text)

    def test_a_missing_evidence_file_doesnt_stop_a_first_chat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "fields.json")
            d = copy.deepcopy(self.data)
            d["fields"][1]["why"] = [{"says": "You plan", "evidence": "planning the club's blitz day"}]
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = self.x.main(["check", path, "--evidence", os.path.join(tmp, "none.md"), "--today", "2026-12-30"])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("checked against what the person said", out.getvalue())

    def test_clash_with_a_dealbreaker_is_said(self):
        self.assertTrue(any("Events crew clashes" in m for m in self.warns(self.data)))
        d = copy.deepcopy(self.data)
        del d["fields"][0]["conflicts"]
        self.assertTrue(any("not checked against the dealbreakers" in m for m in self.warns(d)))

    def test_one_main_field(self):
        d = copy.deepcopy(self.data)
        d["fields"][0]["decision"] = d["fields"][2]["decision"] = "main"
        self.assertTrue(any("main fields" in m for m in self.fails(d)))

    def test_next_suggests_from_what_was_tried(self):
        out = "\n".join(self.x.next_steps(self.data, TODAY))
        self.assertIn("Childcare: PARK", out)
        self.assertIn("Events crew: KEEP", out)
        self.assertIn("It's your call", out)
        self.assertNotIn("Hotel reception", out)

    def test_nothing_tried_means_keep_testing(self):
        s, _, left = self.x.suggest({"name": "Nursing"})
        self.assertEqual(s, "KEEP TESTING")
        self.assertEqual(len(left), 3)
        s, _, _ = self.x.suggest({"tests": {"chat": {"energy": 5}}})
        self.assertEqual(s, "KEEP TESTING")

    def test_liked_but_far_away_suggests_a_bridge(self):
        s, _, _ = self.x.suggest({"tests": {"ads_read": 5, "must_haves": 6, "must_haves_met": 1,
                                            "chat": {"energy": 5}, "task": {"energy": 4}}})
        self.assertEqual(s, "KEEP, WITH A BRIDGE")

    def test_all_parked_is_a_useful_result(self):
        d = {"fields": [dict(self.data["fields"][0])]}
        self.assertIn("useful result", "\n".join(self.x.next_steps(d, TODAY)))

    def test_pages_leave_private_things_out(self):
        d = copy.deepcopy(self.data)
        d["fields"][0]["downside"] = "Mam is not well at the moment, call 087 123 4567 or ciara@example.com"
        for reader in ("adviser", "family"):
            page = self.x.page(d, reader)
            for leak in ("Mam is not well", "087 123", "@example.com"):
                self.assertNotIn(leak, page)
            self.assertIn("Events crew", page)
            self.assertIn("(https://example.org/pay)", page)
        self.assertNotIn("What drains me", self.x.page(d, "family"))

    def test_pay_ranges_arent_mistaken_for_phone_numbers(self):
        for pay in ("30000-36000 a year", "EUR 30 000 - 36 000", "30,000-36,000 in 2025-2026"):
            d = self.changed(pay={"says": pay, "source": "https://hea.ie", "date": "2026-10"}, day="Shifts 09-17, 2026-2027")
            page = self.x.page(d, "adviser")
            self.assertIn(pay, page)
            self.assertIn("2026-2027", page)

    def test_page_leaves_out_parked_fields_and_puts_the_choice_first(self):
        d = copy.deepcopy(self.data)
        d["fields"][0]["decision"] = "parked"
        d["fields"][2]["decision"] = "main"
        page = self.x.page(d, "adviser")
        self.assertNotIn("Childcare", page)
        self.assertLess(page.index("Events crew (my first choice so far)"), page.index("Youth work"))

    def jobs(self, n, **kw):
        return [dict({"id": "j%d" % i, "role_family": "Marketing", "status": "applied", "applied": "2026-12-01"}, **kw)
                for i in range(n)]

    def test_revisit_after_thirty_quiet_applications(self):
        self.assertEqual(len(self.x.revisit({"jobs": self.jobs(30)}, TODAY)), 1)
        self.assertEqual(self.x.revisit({"jobs": self.jobs(29)}, TODAY), [])
        self.assertEqual(self.x.revisit({"jobs": self.jobs(200, applied="2026-12-29")}, TODAY), [], "too soon to judge")
        one = self.jobs(40)
        one[0]["status"] = "interview"
        self.assertEqual(self.x.revisit({"jobs": one}, TODAY), [])

    def test_revisit_counts_applications_dated_only_on_their_record(self):
        jobs = self.jobs(30, applied="")
        apps = [{"job_id": j["id"], "submitted": "2026-12-01T10:00"} for j in jobs]
        self.assertEqual(len(self.x.revisit({"jobs": jobs, "applications": apps}, TODAY)), 1)

    def test_revisit_when_they_keep_not_wanting_the_job(self):
        jobs = self.jobs(3, status="interview")
        for j, w in zip(jobs, ("no", False, "yes")):
            j["interviews"] = [{"date": "2026-12-10", "wants_job": w}]
        found = self.x.revisit({"jobs": jobs}, TODAY)
        self.assertEqual(len(found), 1)
        self.assertIn("2 of 3", found[0][1])
        jobs[0]["interviews"][0]["wants_job"] = "yes"
        self.assertEqual(self.x.revisit({"jobs": jobs}, TODAY), [])

    def test_half_filled_files_never_crash(self):
        for d in ({}, {"fields": None}, {"fields": [None, "x", {}]}, {"person": "me", "fields": [{"why": "x", "pay": 5,
                  "tests": [], "decision": ["main"], "conflicts": "no car"}]}):
            self.x.check(d, "", TODAY)
            self.x.next_steps(d, TODAY)
            self.x.page(d, "adviser")
        self.x.revisit({"jobs": [None, {"id": [], "role_family": "X"}], "applications": "x"}, TODAY)

    def test_one_private_thing_saved_as_plain_text(self):
        d = copy.deepcopy(self.data)
        d["person"]["private"] = "Mam is not well"
        d["fields"][0]["day"] = "Busy, and Mam is not well"
        self.assertIn("Busy, and [left out]", self.x.page(d, "family"))

    def test_command_line(self):
        path, ev = fixture("explore", "ciara.json"), fixture("explore", "ciara_evidence.md")
        for argv, want in ((["check", path, "--evidence", ev, "--today", "2026-12-30"], "PASS"),
                           (["next", path], "KEEP"), (["page", path, "--for", "family"], "# Career options")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.x.main(argv), 0)
            self.assertIn(want, out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.x.main(["next", "missing.json"]), 1)


class Everyday(unittest.TestCase):
    """The experience interview, for someone who has never had a formal job."""

    def test_asks_about_real_life_not_managers(self):
        d = load("job-cv", "depth")
        got = d.questions(read("ciara_evidence.md"), "camogie", [], [], TODAY)
        self.assertEqual(got["families"][0], "everyday")
        text = " ".join(q["ask"] for q in got["questions"])
        for wrong in ("hired to do", "promotion", "your manager", "against target"):
            self.assertNotIn(wrong, text)
        self.assertIn("counting on you", text)

    def test_formal_jobs_are_unchanged(self):
        d = load("job-cv", "depth")
        got = d.questions("## Account Executive, Acme (Jan 2025 - present)\n- sold things\n", "Acme", [], [], TODAY)
        self.assertIn("hired to do", got["questions"][0]["ask"])

    def test_debrief_reads_whether_they_want_the_job(self):
        b = load("job-interview", "debrief")
        base = {"date": "2026-12-01", "job": "x", "stage": "final", "interviewers": [{"role": "Manager"}], "promised": [],
                "questions": [{"q": "a", "went": "good"}] * 3}
        self.assertFalse([r for r in b.check(dict(base, wants_job="no")) if r[0] == "FAIL"])
        self.assertTrue([r for r in b.check(dict(base, wants_job="maybe later")) if r[0] == "FAIL"])


class QuietSearch(unittest.TestCase):
    """Someone in work: nothing reaches their employer, its group, or an agency hiring for it."""

    PREFS = {"current_job": {"career_value": 60, "employer": "Northlight Payments Ltd", "group": ["Eastwind Holdings"]},
             "triage": {"titles": ["analyst"], "exclude_companies": ["Acme"], "exclude_industries": []}}

    def setUp(self):
        self.p = load("job-tracker", "pipeline")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "PREFERENCES_AND_SCORING.md")

    def verdict(self, prefs=None, **job):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("# Prefs\n\n```json\n%s\n```\n" % json.dumps(prefs or self.PREFS))
        data = {"jobs": [dict({"id": "a", "title": "Analyst", "status": "open"}, **job)]}
        return self.p.can_apply(data, "a", TODAY, exclusions=self.p.read_exclusions(self.path))

    def test_own_employer_and_group_are_blocked(self):
        for co in ("Northlight Payments", "Northlight Payments Ireland", "Northlight", "Eastwind Holdings", "Eastwind"):
            self.assertEqual(self.verdict(company=co)[0], "BLOCK", co)
        for co in ("Northern Light", "East Wind Energy", "Brightwater"):
            self.assertEqual(self.verdict(company=co)[0], "OK", co)

    def test_a_colleague_is_flagged_before_any_message(self):
        self.verdict(company="x")  # writes the preferences
        own = self.p.read_exclusions(self.path)["own"]
        data = dict(self.p.empty(), contacts=[
            {"id": "c1", "name": "Aoife", "company": "Northlight Payments", "employer_checked": True},
            {"id": "c2", "name": "Bea", "company": "Brightwater", "employer_checked": True}])
        v, why = self.p.contact_check(data, "c1", TODAY, own=own)
        self.assertEqual(v, "CHECK")
        self.assertIn("could tell their employer", why[0])
        self.assertEqual(self.p.contact_check(data, "c2", TODAY, own=own)[0], "OK")
        self.assertEqual(self.p.contact_check(data, "c1", TODAY)[0], "OK")

    def test_an_agency_is_asked_who_it_is_for(self):
        v, why = self.verdict(company="Hays", route="agency")
        self.assertEqual(v, "ASK")
        self.assertIn("which company", why[0])

    def test_nothing_changes_for_someone_not_in_work(self):
        prefs = {"triage": self.PREFS["triage"]}
        self.assertEqual(self.verdict(prefs, company="Northlight Payments")[0], "OK")
        self.assertEqual(self.verdict(prefs, company="Hays", route="agency")[0], "OK")
        self.assertEqual(self.verdict(dict(prefs, current_job="yes"), company="Hays")[0], "OK")

    def test_the_first_filter_drops_them_too(self):
        t = load("job-scout", "triage")
        self.verdict(company="x")
        rows = [{"title": "Analyst", "company": c, "url": "https://x.example/%d" % i} for i, c in
                enumerate(("Northlight Payments", "Eastwind Holdings", "Acme", "Brightwater"))]
        out = t.triage(rows, t.rules_from(self.path), (), TODAY)
        kept = json.dumps(out["keep"] if isinstance(out, dict) else out[0])
        self.assertIn("Brightwater", kept)
        for gone in ("Northlight", "Eastwind", "Acme"):
            self.assertNotIn(gone, kept)
        self.verdict({"current_job": self.PREFS["current_job"]}, company="x")  # no triage block yet
        kept = json.dumps(t.triage(rows, t.rules_from(self.path), (), TODAY)["keep"])
        self.assertNotIn("Northlight", kept)
        self.assertIn("Acme", kept)


class Apostrophes(unittest.TestCase):
    """O'Brien and Supermac's: a PDF or an editor curls the quote, and the checks still have to match."""

    def test_cv_name_and_headings(self):
        c = load("job-cv", "parse_check")
        text = "Aoife O\u2019Brien\naoife@example.com\n" + "word " * 60 + "What I\u2019ve done\nEducation"
        res = {n: st for n, st, _ in c.check(text, name="Aoife O'Brien", headings=["What I've done", "Education"])}
        self.assertEqual((res["name at the top"], res["headings in order"]), ("PASS", "PASS"))

    def test_letter_company(self):
        lc = load("job-cover", "letter_check")
        letter = "Dear team,\n\nI want to work at Supermac\u2019s because of the 3 kitchens I ran."
        res = {n: st for n, st, _ in lc.check(letter, "Supermac's", others=["Eddie Rocket's"])}
        self.assertEqual((res["company named"], res["other companies"]), ("PASS", "PASS"))
        wrong = letter + " Eddie Rocket\u2019s is great."
        self.assertEqual({n: st for n, st, _ in lc.check(wrong, "Supermac's", others=["Eddie Rocket's"])}
                         ["other companies"], "FAIL")


class UsefulSteps(unittest.TestCase):
    """The streak can count any useful step, only when the plan says so."""

    DATA = {"jobs": [{"id": "a", "applied": "2026-12-28"}, {"id": "b", "interviews": [{"date": "2026-12-29"}]}],
            "outreach": [], "tasks": [{"id": "t", "kind": "story", "status": "done", "closed": "2026-12-30"},
                                      {"id": "u", "kind": "other", "status": "done", "closed": "2026-12-30"}]}

    def run_with(self, line, data=None):
        s = load("job-followup", "streak")
        plan = s.read_plan("Session days: Mon, Tue, Wed, Thu, Fri at 08:30\n" + line)
        return s, s.status(copy.deepcopy(data or self.DATA), plan, TODAY)

    def test_default_is_unchanged(self):
        s, got = self.run_with("")
        self.assertEqual((got["today"], got["unit"]), ("at risk", "applications"))
        self.assertIn("One application keeps it", s.welcome(got))

    def test_any_useful_step(self):
        s, got = self.run_with("Streak counts: any useful step")
        self.assertEqual((got["streak"], got["today"], got["freezes"]), (3, "done", 2))
        self.assertEqual((got["applied_today"], got["steps_today"]), (0, 1))
        self.assertEqual(got["week"]["applications"], 1)

    def test_how_the_line_can_be_written(self):
        read = load("job-followup", "streak").read_plan
        for line, want in (("Streak counts: any useful step", "steps"), ("- **Streak counts**: useful steps", "steps"),
                           ("Streak counts: applications (not any useful step)", "applications"),
                           ("Streak counts: applications", "applications"), ("", "applications")):
            self.assertEqual(read(line)["counts"], want, line)

    def test_no_application_bar_until_a_number_is_chosen(self):
        for line, shown in (("Streak counts: any useful step", False), ("", True),
                            ("Streak counts: any useful step\nApplications a week: 3", True)):
            s, got = self.run_with(line)
            self.assertEqual("This week:" in s.welcome(got), shown, line)

    def test_winning_back_a_missed_day_with_steps(self):
        data = {"jobs": [], "outreach": [{"messages": [{"date": "2026-12-%d" % d, "direction": "out"}
                                                     for d in (22, 23)]}]}
        s, _ = self.run_with("")
        plan = s.read_plan("Streak counts: any useful step\nStreak start: 2026-12-22")
        got = s.status(copy.deepcopy(data), plan, datetime.date(2026, 12, 29))
        self.assertIn("Do 2 useful steps today to win back your 2-day streak", s.welcome(got))
        data["outreach"][0]["messages"] += [{"date": "2026-12-29", "direction": "out"}] * 2
        got = s.status(data, plan, datetime.date(2026, 12, 29))
        self.assertEqual((got["today"], got["streak"]), ("done", 3))

    def test_words_match_what_counts(self):
        data = {"jobs": [{"id": "a", "applied": "2026-12-29"}]}
        s, got = self.run_with("Streak counts: any useful step", data)
        self.assertIn("One useful step keeps it", s.welcome(got))
        s, got = self.run_with("Streak counts: any useful step", {"jobs": []})
        self.assertIn("Day 1 starts with one useful step.", s.welcome(got))

    def test_a_message_counts_and_a_reply_from_them_does_not(self):
        for direction, want in (("out", "done"), ("in", "start")):
            data = {"jobs": [], "outreach": [{"messages": [{"date": "2026-12-30T10:00", "direction": direction}]}]}
            self.assertEqual(self.run_with("Streak counts: any useful step", data)[1]["today"], want)


class EvalCases(unittest.TestCase):
    def test_every_header_line_loads(self):
        """An unquoted ': ' inside a value stops the whole case from loading, with only a warning."""
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        seen = 0
        for folder, _, files in os.walk(os.path.join(here, "evals")):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    text = fh.read()
                if not name.endswith(".md") or not text.startswith("---\n"):
                    continue
                seen += 1
                for line in text.split("---\n")[1].splitlines():
                    value = line.partition(": ")[2]
                    if value[:1] not in "\"'[{":
                        self.assertNotIn(": ", value, "%s/%s: %s" % (folder, name, line))
        self.assertGreater(seen, 30)


class Words(unittest.TestCase):
    """What the instructions have to keep saying."""

    def test_age_and_free_help(self):
        with open(os.path.join(ROOT, "skills", "job-explore", "routes.md"), encoding="utf-8") as fh:
            routes = fh.read()
        self.assertIn("aged 18 or over", routes)
        self.assertTrue(re.search(r"0818 07 4000", routes) and re.search(r"0800 100 900", routes))


class References(unittest.TestCase):
    def test_reference_files_named_in_these_skills_exist(self):
        for skill in ("job-explore", "job-interview", "job-offer"):
            folder = os.path.join(ROOT, "skills", skill)
            with open(os.path.join(folder, "SKILL.md"), encoding="utf-8") as fh:
                text = fh.read()
            for name in ("figures.md", "formats.md", "first-interview.md", "adjustments.md", "first-job.md", "conversation.md",
                         "routes.md"):
                if "`%s`" % name in text:
                    self.assertTrue(os.path.exists(os.path.join(folder, name)), "%s: %s" % (skill, name))
            for name in os.listdir(folder):
                if name.endswith(".md") and name != "SKILL.md":
                    self.assertIn(name, text, "%s is never mentioned in %s" % (name, skill))

    def test_adjustments_never_disclose(self):
        with open(os.path.join(ROOT, "skills", "job-interview", "adjustments.md"), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        self.assertIn("Never put a condition in a CV, letter, form or message unless they ask", text)


if __name__ == "__main__":
    unittest.main()
