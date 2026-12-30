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


class ApprovedBatch(unittest.TestCase):
    """What the batch instructions have to keep saying."""

    def test_rules(self):
        with open(os.path.join(ROOT, "skills", "job-apply", "apply-run.md"), encoding="utf-8") as fh:
            text = " ".join(fh.read().split())
        for need in ("never applies to a scheduled task", "preflight.py check", "preflight.py receipt",
                     "second Submit risks a double application", "any emailed or texted code",
                     "Never try to look human"):
            self.assertIn(need, text)


if __name__ == "__main__":
    unittest.main()
