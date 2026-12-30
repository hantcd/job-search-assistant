"""The November features: the form-typing guard, the two direct routes, and approved batches."""

import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

from _load import ROOT, load

D = datetime.date
TODAY = D(2026, 12, 30)


def hook():
    spec = importlib.util.spec_from_file_location("no_leak", os.path.join(ROOT, "hooks", "no_leak.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Guard(unittest.TestCase):
    def setUp(self):
        self.h = hook()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.makedirs(os.path.join(self.tmp.name, "jobsearch"))
        self.env = {"CLAUDE_PROJECT_DIR": self.tmp.name}

    def put(self, name, text=""):
        with open(os.path.join(self.tmp.name, "jobsearch", name), "w", encoding="utf-8") as fh:
            fh.write(text)

    def typed(self, text, tool="mcp__claude-in-chrome__form_input", **env):
        return self.h.find({"tool_name": tool, "tool_input": {"value": text}}, dict(self.env, **env))

    LEAKS = ("As an AI language model, I can't", "This answer was written by Claude", "I'm an AI, so", "I am an AI",
             "As an AI I cannot say", "I'm an AI assistant created by a company", "As a large language model, I",
             "I am an AI without personal experiences")
    DRAFTING = ("Here's a draft of my answer: I", "Sure, I led the team", "I built it. (142 words)", "**Led** a team",
                "Dear [Company name],", "Here is the revised version", "```\ncode", "Feel free to adjust this")
    TRUE = ("I built a job tracker with Claude and Python.", "I'm an assistant manager at a hotel.",
            "As an AI engineer I shipped two models.", "I drafted the weekly report using ChatGPT, then checked it.",
            "Here's how I approached it: I rang every customer.", "Note: I am available from March.",
            "As an AI ethics researcher, I published two papers.", "I'm an AI and data science graduate.",
            "As an AI-first company, you'll like this.", "As an AI team lead I ran standups.",
            "I'm an AI assistant trainer.", "This application was built using Claude's API for a class.",
            "Let me know if Tuesday suits.", "I scored 5 * 3 and 2 ** 3", "C# and #1 in sales", "Certainly the hardest year")

    def test_text_that_calls_itself_an_ai_is_stopped_everywhere(self):
        for t in self.LEAKS:
            self.assertTrue(self.typed(t), t)

    def test_drafting_leftovers_are_stopped_only_in_an_apply_session(self):
        for t in self.DRAFTING:
            self.assertFalse(self.typed(t), "outside a session: " + t)
        self.put("apply-session")
        for t in self.DRAFTING:
            self.assertTrue(self.typed(t), "in a session: " + t)

    def test_true_statements_pass_even_in_a_session(self):
        self.put("apply-session")
        for t in self.TRUE:
            self.assertEqual(self.typed(t), [], t)

    def test_an_old_session_marker_is_ignored(self):
        self.put("apply-session")
        payload = {"tool_name": "mcp__claude-in-chrome__form_input", "tool_input": {"value": "Sure, I led it"}}
        self.assertTrue(self.h.find(payload, self.env))
        self.assertFalse(self.h.find(payload, self.env, now=time.time() + 4 * 3600))

    def test_trap_words(self):
        self.put("canary-words.txt", "# from the Acme ad\npineapple\nab\n")
        self.assertEqual(self.typed("I love Pineapple."), ["pineapple"])
        self.assertEqual(self.typed("I love pineapples. ab"), [])

    def test_other_tools_and_the_setting(self):
        self.assertFalse(self.typed(self.LEAKS[0], tool="mcp__Gmail__create_draft"))
        self.assertFalse(self.typed(self.LEAKS[0], tool="Write"))
        self.assertFalse(self.typed(self.LEAKS[0], CLAUDE_PLUGIN_OPTION_BLOCK_LEAKS="false"))
        for tool in ("mcp__remote-browser__browser_type", "mcp__remote-devices__Claude_Browser__computer"):
            self.assertTrue(self.h.find({"tool_name": tool, "tool_input": {"text": self.LEAKS[0]}}, self.env), tool)

    def test_every_field_of_a_batch_is_read(self):
        batch = {"actions": [{"name": "computer", "input": {"action": "type", "text": "fine"}},
                             {"name": "form_input", "input": {"value": self.LEAKS[1]}},
                             {"name": "computer", "input": {"action": "key", "text": "Enter"}}]}
        self.assertEqual(len(self.h.find({"tool_name": "mcp__claude-in-chrome__browser_batch", "tool_input": batch},
                                         self.env)), 1)

    def test_as_the_app_runs_it(self):
        for text, want in ((self.LEAKS[0], "deny"), ("I led a team of four.", None)):
            out = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "no_leak.py")], capture_output=True,
                                 text=True, cwd=self.tmp.name, env={"PATH": os.environ.get("PATH", "")},
                                 input=json.dumps({"tool_name": "mcp__claude-in-chrome__form_input",
                                                   "tool_input": {"value": text}}))
            self.assertEqual(out.returncode, 0, out.stderr)
            got = json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] if out.stdout else None
            self.assertEqual(got, want)
        bad = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", "no_leak.py")], input="{nope",
                             capture_output=True, text=True)
        self.assertEqual((bad.returncode, bad.stdout), (0, ""))

    def test_matcher_covers_typing_tools_only(self):
        with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as fh:
            groups = json.load(fh)["hooks"]["PreToolUse"]
        rx = re.compile(next(g["matcher"] for g in groups if "no_leak" in g["hooks"][0]["command"]))
        for t in ("mcp__claude-in-chrome__form_input", "mcp__claude-in-chrome__computer",
                  "mcp__remote-browser__browser_fill_form", "mcp__remote-devices__Claude_Browser__browser_batch"):
            self.assertTrue(rx.search(t), t)
        for t in ("mcp__claude-in-chrome__get_page_text", "mcp__Gmail__create_draft", "Write"):
            self.assertFalse(rx.search(t), t)


class Routes(unittest.TestCase):
    def setUp(self):
        self.n = load("job-connector", "network")

    def data(self, contacts=(), apps=(), **job):
        return {"jobs": [dict({"id": "a", "company": "Acme", "title": "SDR", "status": "open"}, **job)],
                "contacts": list(contacts), "applications": list(apps)}

    def route(self, *a, **kw):
        return self.n.route(self.data(*a, **kw), "a", TODAY)

    def test_fresh_post(self):
        r = self.route(source="fresh-post", posted_at="2026-12-30T08:10")
        self.assertEqual((r["route"], r["ask_on"]), ("DIRECT TO POSTER", "2026-12-30"))
        self.assertGreater(r["apply_by"], "2026-12-30")
        self.assertEqual(self.route(source="fresh-post", posted_at="2026-12-29")["route"], "DIRECT TO POSTER")

    def test_a_stale_undated_or_future_post_is_an_ordinary_job(self):
        for when in ("2026-12-28", "", None, "2027-01-05", "soon"):
            self.assertEqual(self.route(source="fresh-post", posted_at=when)["route"], "APPLY NOW + REACH OUT", when)

    def test_the_deadline_wins(self):
        self.assertEqual(self.route(source="fresh-post", posted_at="2026-12-30", deadline="2026-12-31")["apply_by"],
                         "2026-12-31")

    def test_funding(self):
        r = self.route(source="funding")
        self.assertEqual((r["route"], r["apply_by"]), ("FOUNDER NOTE", "2026-12-30"))

    def test_someone_they_know_comes_first(self):
        c = {"id": "s", "name": "Siobhan", "company": "Acme", "knows_work": True}
        for source in ("fresh-post", "funding"):
            self.assertEqual(self.route([c], source=source, posted_at="2026-12-30")["route"], "REFERRAL FIRST", source)

    def test_already_applied(self):
        apps = [{"job_id": "a", "submitted": "2026-12-29"}]
        self.assertEqual(self.route((), apps, source="fresh-post", posted_at="2026-12-30")["route"], "ALREADY APPLIED")

    def test_a_fresh_post_opens_the_day(self):
        t = load("job-followup", "today")
        jobs = [{"id": "x", "company": "Big", "title": "AE", "status": "open", "fit": 90, "apply_queue": {"added": "1"}},
                {"id": "y", "company": "New", "title": "SDR", "status": "open", "fit": 60, "source": "fresh-post",
                 "posted_at": "2026-12-30T07:00", "apply_queue": {"added": "1"}}]
        got = t.bundles({"jobs": jobs}, TODAY)
        self.assertEqual([b["job_id"] for b in got], ["y", "x"])
        self.assertIn("posted today", got[0]["label"])
        jobs[1]["posted_at"] = "2026-12-20"
        self.assertEqual([b["job_id"] for b in t.bundles({"jobs": jobs}, TODAY)], ["x", "y"])


class TheWeeksFive(unittest.TestCase):
    """The direct routes share the week's five messages instead of adding to them."""

    def setUp(self):
        self.f = load("job-connector", "focus")

    def job(self, i, **kw):
        return dict({"id": "j%s" % i, "company": "Co%s" % i, "title": "SDR", "status": "open", "fit": 60}, **kw)

    def test_a_fresh_post_comes_first_and_an_old_one_is_not_offered(self):
        data = {"jobs": [self.job(1, fit=95, applied="2026-12-29"), self.job(2, source="fresh-post", posted_at="2026-12-30"),
                         self.job(3, source="fresh-post", posted_at="2026-12-20"), self.job(4, source="funding"),
                         self.job(5)]}
        got = self.f.top(data, TODAY)["pick"]
        self.assertEqual([(p["job_id"], p["direct"]) for p in got],
                         [("j2", "DIRECT TO POSTER"), ("j1", None), ("j4", "FOUNDER NOTE")])

    def test_they_never_go_past_five(self):
        out = [{"route": "founder_note", "messages": [{"date": "2026-12-29", "direction": "out"}]}] * 2
        out += [{"route": "founder_note", "messages": [{"date": "2026-12-01", "direction": "out"}]}]
        out += [{"stage": "chat", "messages": [{"date": "2026-12-29", "direction": "out"}]}]  # the chats have their own limit
        data = {"jobs": [self.job(i, source="fresh-post", posted_at="2026-12-30") for i in range(8)], "outreach": out}
        got = self.f.top(data, TODAY)
        self.assertEqual((got["already_this_week"], len(got["pick"]), got["no_message"]), (2, 3, 5))


class EmailedCodes(unittest.TestCase):
    ON = "Emailed codes: Claude enters them"

    def setUp(self):
        self.c = load("job-apply", "codes")
        self.now = datetime.datetime(2026, 12, 30, 10, 6)

    def run_it(self, plan=ON, email=None, **kw):
        mail = dict({"from": "no-reply@ats.example", "subject": "Your code for Acme", "received": "2026-12-30T10:05",
                     "text": "Thanks for applying to Acme.\nYour verification code is 48213.\nIt expires in 10 minutes."},
                    **(email or {}))
        d = dict({"company": "Acme Ltd", "submitted_at": "2026-12-30T10:04", "approved": True,
                  "page": "We sent a code to your email. Enter it to confirm your email address.", "emails": [mail]}, **kw)
        return self.c.check(d, plan, self.now)

    def test_entered_only_when_the_person_chose_it(self):
        self.assertEqual(self.run_it()[::2], ("ENTER", "48213"))
        for plan in ("", "Emailed codes: I enter them", "Emailed codes: never Claude", "Emailed codes: Claude does not enter them",
                     "Emailed codes: off"):
            self.assertEqual(self.run_it(plan)[::2], ("PERSON", None), plan)

    def test_a_human_check_is_always_the_persons(self):
        for page in ("Enter the 8-character code to confirm you're a human.", "Prove you are not a robot: enter the code",
                     "This stops bots. Enter the code"):
            self.assertEqual(self.run_it(page=page)[::2], ("PERSON", None), page)
        self.assertEqual(self.run_it(email={"text": "Acme: your code is 48213. It shows a real person applied."})[0], "PERSON")

    def test_sign_in_phone_and_money_codes_are_the_persons(self):
        for page in ("Enter the code to sign in", "Reset your password with this code", "We sent a code by SMS",
                     "Enter the code sent to your phone", "Enter the code to approve the payment"):
            self.assertEqual(self.run_it(page=page)[0], "PERSON", page)

    def test_other_ways_of_saying_the_same_thing(self):
        for page in ("Complete the security check: enter the code", "Enter the code to verify it\u2019s you", "Log into your profile",
                     "Log on using the code", "Create your candidate profile: enter the code", "Confirm your identity",
                     "We sent a code by WhatsApp", "Enter the code we sent to +353 87 123 4567"):
            self.assertEqual(self.run_it(page=page)[::2], ("PERSON", None), page)
        self.assertEqual(self.run_it(email={"text": "Acme code 48213 to access your candidate profile"})[0], "PERSON")
        for page in ("Enter the code we sent to aoife@example.com to finish your application.",
                     "Enter the security code we emailed to submit your application."):
            self.assertEqual(self.run_it(page=page)[0], "ENTER", page)

    def test_the_time_limits(self):
        self.assertEqual(self.run_it(email={"received": "2026-12-30T10:03"})[0], "ENTER")  # clocks a minute apart
        self.assertEqual(self.run_it(email={"received": "2026-12-30T10:02"})[0], "WAIT")
        self.now = datetime.datetime(2026, 12, 30, 10, 20)
        self.assertEqual(self.run_it()[0], "ENTER")
        self.now = datetime.datetime(2026, 12, 30, 10, 21)
        self.assertEqual(self.run_it()[0], "PERSON")

    def test_only_this_applications_newest_email(self):
        self.assertEqual(self.run_it(emails=[])[0], "WAIT")
        self.assertEqual(self.run_it(email={"received": "2026-12-30T09:00"})[0], "WAIT")
        self.assertEqual(self.run_it(email={"subject": "Your code", "text": "Beta: your code is 48213"})[0], "WAIT")
        two = [{"subject": "Acme", "received": "2026-12-30T10:0%d" % m, "text": "Acme code: %s" % c}
               for m, c in ((5, "NEW123"), (4, "OLD123"))]
        self.assertEqual(self.run_it(emails=two)[2], "NEW123")
        self.now = datetime.datetime(2026, 12, 30, 11, 0)
        self.assertEqual(self.run_it()[0], "PERSON")

    def test_doubt_goes_to_the_person(self):
        self.assertEqual(self.run_it(page="Incorrect security code")[0], "PERSON")
        self.assertEqual(self.run_it(page="")[0], "PERSON")
        self.assertEqual(self.run_it(approved="yes")[0], "PERSON")
        self.assertEqual(self.run_it(submitted_at=None)[0], "PERSON")
        self.assertEqual(self.run_it(email={"text": "Acme code: 48213 or code 99887"})[0], "PERSON")
        self.assertEqual(self.run_it(email={"text": "Acme: enter your code to resubmit"})[0], "PERSON")
        self.assertEqual(self.run_it(submitted_at="2026-12-30T10:04+00:00")[0], "WAIT")

    def test_code_alone_on_its_line(self):
        self.assertEqual(self.run_it(email={"text": "Acme\nHere is your code:\n\nA7K2P9QX\n\nThanks, 2026"})[2], "A7K2P9QX")


class ApprovedBatch(unittest.TestCase):
    """What the batch instructions have to keep saying."""

    def test_rules(self):
        with open(os.path.join(ROOT, "skills", "job-apply", "apply-run.md"), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        for need in ("never applies to a scheduled task", "preflight.py check", "preflight.py receipt",
                     "second Submit risks a double application", "any texted code", "always theirs, whatever the setting",
                     "Never try to look human"):
            self.assertIn(need, text)


if __name__ == "__main__":
    unittest.main()
