"""The send block against the tool names real connectors use, and against input it can't read."""

import json
import os
import re
import subprocess
import sys
import unittest

from _load import ROOT
from test_plugin import hook

CONFIG = json.load(open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8"))["hooks"]["PreToolUse"][0]
MATCHER = re.compile(CONFIG["matcher"])
GUEST = {"attendees": [{"email": "a@b.ie"}]}

ASK = """mcp__Gmail__send_message mcp__Gmail__reply mcp__Gmail__forward mcp__Gmail__send_draft
mcp__gmail__gmail_send_message mcp__Slack__slack_send_message mcp__Slack__slack_schedule_message
mcp__slack__conversations_add_message mcp__slack__chat_postMessage mcp__outlook__create_and_send
mcp__outlook__sendMail mcp__outlook__send-mail mcp__Microsoft_365__send_email
mcp__4cd117e2-0a08-46af-9fc7-2da86474c15b__send_message mcp__4cd117e2-0a08-46af-9fc7-2da86474c15b__reply
mcp__google-workspace__send_gmail_message mcp__beeper__send_message mcp__signal__send
mcp__twilio__create_message mcp__zapier__gmail_send_email""".split()
DENY = """mcp__LinkedIn__send_message mcp__LinkedIn__create_post mcp__LinkedIn__create_comment mcp__linkedin__react
mcp__linkedin__send_connection_request mcp__linkedin__connect_with_person mcp__X__post_tweet mcp__X__create_tweet
mcp__x-api__create_post mcp__reddit__submit_comment mcp__reddit__upvote mcp__twitter__like_tweet
mcp__zapier__linkedin_create_share_update mcp__plugin_job-search_linkedin__send_message""".split()
FREE = """mcp__Gmail__create_draft mcp__Gmail__update_draft mcp__Gmail__get_message mcp__Gmail__label_message
mcp__Gmail__update_message_labels mcp__Gmail__apply_sensitive_message_label mcp__Gmail__mark_message_spam
mcp__Slack__slack_read_thread mcp__LinkedIn__search_posts
mcp__LinkedIn__get_post mcp__reddit__get_comments mcp__Google_Drive__create_file mcp__Google_Drive__share_file
mcp__claude-artifacts__publish_version mcp__claude-artifacts__reply_comment mcp__claude-code-remote__send_later
mcp__Indeed__search_jobs mcp__box__create_file mcp__Google_Calendar__list_events""".split()


class SendBlock(unittest.TestCase):
    def setUp(self):
        self.ns = hook("no_send")

    def verdict(self, name, tool_input=None):
        return self.ns.decide({"tool_name": name, "tool_input": tool_input or {}}, {})[0]

    def test_sends_are_asked_about_and_reach_the_hook(self):
        for want, names in (("ask", ASK), ("deny", DENY)):
            for n in names:
                with self.subTest(n):
                    self.assertTrue(MATCHER.search(n), "hooks.json never runs the hook for this tool")
                    self.assertEqual(self.verdict(n), want)

    def test_reading_and_drafting_stay_free(self):
        for n in FREE:
            with self.subTest(n):
                self.assertIsNone(self.verdict(n))

    def test_invitations_however_the_guests_are_named(self):
        for n, i in (("mcp__Google_Calendar__create_event", GUEST), ("mcp__outlook__create-event", GUEST),
                     ("mcp__claude-device__event_create_v1", {"new_events": [GUEST]}),
                     ("mcp__cal__update_event", {"attendeesToAdd": ["a@b.ie"]}),
                     ("mcp__Google_Calendar__respond_to_event", {})):
            with self.subTest(n):
                self.assertTrue(MATCHER.search(n))
                self.assertEqual(self.verdict(n, i), "ask")
        self.assertIsNone(self.verdict("mcp__Google_Calendar__create_event", {"summary": "Prep", "attendees": []}))

    def run_command(self, text, **env):
        return subprocess.run(["sh", "-c", CONFIG["hooks"][0]["command"]], input=text, capture_output=True, text=True,
                              env=dict({"PATH": os.environ.get("PATH", ""), "CLAUDE_PLUGIN_ROOT": ROOT}, **env))

    @unittest.skipIf(sys.platform == "win32", "needs sh")
    def test_unreadable_calls_are_asked_about(self):
        for text in ("", "not json", "[]", "null", '{"tool_name": null}'):
            with self.subTest(text):
                out = self.run_command(text)
                self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")
        odd = '{"tool_name": "mcp__Google_Calendar__create_event", "tool_input": "text"}'
        self.assertEqual(self.run_command(odd).returncode, 0)

    @unittest.skipIf(sys.platform == "win32", "needs sh")
    def test_no_python_blocks_and_the_setting_turns_it_off(self):
        none = subprocess.run(["/bin/sh", "-c", CONFIG["hooks"][0]["command"]], input="{}", text=True,
                              capture_output=True, env={"PATH": "/nonexistent"})
        self.assertEqual(none.returncode, 2)
        self.assertEqual(self.run_command("", CLAUDE_PLUGIN_OPTION_BLOCK_SENDING="false").stdout, "")


if __name__ == "__main__":
    unittest.main()
