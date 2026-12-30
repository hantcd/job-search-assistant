"""Rules in the application and contact limits that could be broken without a test noticing."""

import datetime as dt
import unittest

from _load import load
from test_names_and_gaps import SENT, job
from test_plugin import hook

TODAY = dt.date(2026, 12, 30)


def ago(days):
    return (TODAY - dt.timedelta(days=days)).isoformat()


class Limits(unittest.TestCase):
    p = load("job-tracker", "pipeline")

    def ask(self, *jobs, rules=None, **tables):
        return self.p.can_apply(dict(self.p.empty(), jobs=list(jobs), **tables), jobs[0]["id"], TODAY, 2, rules)

    def test_the_same_role_again_after_six_months(self):
        for days, want in ((182, "BLOCK"), (183, "OK")):
            self.assertEqual(self.ask(job("b", "Acme"), job("a", "Acme", status="rejected", applied=ago(days)))[0], want, days)
        self.assertEqual(self.ask(job("b", "Acme"), job("a", "Acme", status="interview", applied=ago(400)))[0], "BLOCK")

    def test_the_same_reference_under_another_title(self):
        a = job("a", "Acme", "Sales Rep", ref="R-9 ", **SENT)
        self.assertEqual(self.ask(job("b", "Acme", "Account Executive", ref="r-9"), a)[0], "BLOCK")
        self.assertEqual(self.ask(job("b", "Other", "Account Executive", ref="r-9"), a)[0], "OK")
        self.assertEqual(self.ask(job("b", "Acme", "Account Executive"), dict(a, ref=""))[0], "OK")

    def test_two_places_in_brackets_ask_unless_the_link_is_the_same(self):
        a = job("a", "Acme", "Analyst (Dublin)", url="https://x.ie/jobs/1111", **SENT)
        self.assertEqual(self.ask(job("b", "Acme", "Analyst (London)", url="https://x.ie/jobs/2222"), a)[0], "ASK")
        self.assertEqual(self.ask(job("b", "Acme", "Analyst (London)", url="https://x.ie/jobs/1111?utm_source=x"), a)[0], "BLOCK")
        self.assertEqual(self.ask(job("b", "Acme", "Analyst (Dublin)", url="https://x.ie/jobs/2222"), a)[0], "BLOCK")

    def test_a_company_marked_excluded_and_notes_that_mention_an_industry(self):
        row = {"company": "Acme Ltd", "excluded": True}
        self.assertEqual(self.ask(job("a", "Acme"), companies=[row])[0], "BLOCK")
        self.assertEqual(self.ask(job("a", "Beta"), companies=[row])[0], "OK")
        rules = {"industries": ["defense"]}
        self.assertEqual(self.ask(job("a", "Acme", industry="Defence"), rules=rules)[0], "BLOCK")
        self.assertEqual(self.ask(job("a", "Acme", notes="sells to defence firms"), rules=rules)[0], "ASK")
        self.assertEqual(self.ask(job("a", "Acme"), rules={"prose": "Never Acme, thanks"})[0], "ASK")

    def test_a_companys_own_limit_counts_only_its_window(self):
        row = {"company": "Acme", "limit_max": 1, "limit_window_days": 90}
        for days, want in ((89, "BLOCK"), (90, "ASK")):
            got = self.ask(job("b", "Acme", "Other role"), job("a", "Acme", status="rejected", applied=ago(days)), companies=[row])
            self.assertEqual(got[0], want, days)


class Filter(unittest.TestCase):
    t = load("job-scout", "triage")

    def kept(self, row, rules=None, seen=()):
        row = dict({"company": "Acme", "title": "Junior Data Analyst", "url": "https://x.ie/1"}, **row)
        return len(self.t.triage([row], rules or {}, seen, TODAY)["keep"])

    def test_age_and_place(self):
        self.assertEqual([self.kept({"posted": ago(n)}, {"days": 7}) for n in (7, 8)], [1, 0])
        self.assertEqual(self.kept({"posted": "soon"}, {"days": 7}), 1)  # an unreadable date never drops a job
        rules = {"locations": ["Dublin", "Remote"]}
        self.assertEqual([self.kept({"location": x}, rules) for x in ("Dublin 2", "Cork")], [1, 0])
        self.assertEqual(self.kept({"location": "Cork", "remote": True}, rules), 1)

    def test_known_jobs_by_link_or_reference(self):
        self.assertEqual(self.kept({}, seen={"https://x.ie/1"}), 0)
        self.assertEqual(self.kept({"ref": "R-9"}, seen={"r-9"}), 0)
        self.assertEqual(self.kept({"ref": "R-8"}, seen={"r-9"}), 1)

    def test_titles(self):
        self.assertEqual([self.kept({}, {"titles": [x]}) for x in ("data analyst", "nurse")], [1, 0])
        self.assertEqual(self.kept({}, {"exclude_titles": ["junior"]}), 0)


class Contacts(unittest.TestCase):
    p = load("job-tracker", "pipeline")

    def check(self, jobs=(), outreach=(), contacts=(), **me):
        c = dict({"id": "me", "name": "Orla", "company": "Acme", "role": "Recruiter", "employer_checked": "2026-12-01"}, **me)
        return self.p.contact_check(dict(self.p.empty(), jobs=list(jobs), outreach=list(outreach), contacts=[c] + list(contacts)),
                                    "me", TODAY)[0]

    def test_a_recruiter_where_you_were_rejected(self):
        def rejected(days, co="Acme"):
            return [job("a", co, status="rejected", rejected=ago(days))]
        self.assertEqual(self.check(rejected(180)), "CHECK")
        self.assertEqual(self.check(rejected(181)), "OK")
        self.assertEqual(self.check(rejected(10, "Beta")), "OK")
        self.assertEqual(self.check(rejected(10), role="Engineer"), "OK")

    def test_two_people_in_one_team_in_two_weeks(self):
        others = [{"id": "c%d" % i, "name": "P%d" % i, "company": "Acme", "role": "Recruiter"} for i in range(2)]

        def wrote(days, direction="out"):
            return [{"contact_id": c["id"], "messages": [{"date": ago(days), "direction": direction}]} for c in others]
        self.assertEqual(self.check(outreach=wrote(14), contacts=others), "CHECK")
        self.assertEqual(self.check(outreach=wrote(15), contacts=others), "OK")
        self.assertEqual(self.check(outreach=wrote(3, "in"), contacts=others), "OK")
        self.assertEqual(self.check(outreach=wrote(3), contacts=others, role="Engineer"), "OK")

    def test_never_contact_wins(self):
        self.assertEqual(self.check(do_not_contact=True), "STOP")


class Sending(unittest.TestCase):
    def test_a_draft_is_free_but_sending_one_is_not(self):
        ns = hook("no_send")
        for name, want in (("mcp__Gmail__create_reply_draft", None), ("mcp__Gmail__send_draft", "ask"), ("mcp__slack__slack", None),
                           ("mcp__LinkedIn__get_connection_status", None), ("mcp__LinkedIn__like", "deny")):
            with self.subTest(name):
                self.assertEqual(ns.decide({"tool_name": name}, {})[0], want)


if __name__ == "__main__":
    unittest.main()
