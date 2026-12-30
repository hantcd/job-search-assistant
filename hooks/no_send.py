#!/usr/bin/env python3
"""PreToolUse hook: every send waits for the person's one-click yes.

Any MCP tool that sends, replies, forwards or posts (Gmail's send_message,
Slack's slack_send_message, Outlook's sendMail, a mail connector listed only by
an id...) is put to the person first: the app shows the exact message and they
approve or decline it, one click. In LinkedIn, Handshake, Reddit and X, posting,
commenting, messaging, connecting and reacting are refused outright: the person
does that there themselves. Reading and drafting tools (get_message,
create_draft, update_draft) are untouched. Calendar invitations to other people
also need the person's yes in the app. A call this hook can't read is asked
about, never let through.

It sees connector tools only: clicks in a browser and commands in a terminal
are covered by the skills' own rules, not by this hook.

Reads the hook payload on stdin and prints a decision as JSON. The plugin's
`block_sending` setting (default on) turns it off: CLAUDE_PLUGIN_OPTION_BLOCK_SENDING=false.

    echo '{"tool_name": "mcp__Gmail__send_message", "tool_input": {}}' | python3 no_send.py
"""

import json
import os
import re
import sys

SERVERS = re.compile(r"mail|outlook|slack|teams|whatsapp|telegram|discord|messenger|signal|imessage|sms|twilio|"
                     r"beeper|365|facebook|instagram|bluesky|mastodon", re.I)
NEVER = re.compile(r"linkedin|handshake|reddit|twitter|(?:^|[_\W])x(?:[_\W]|$)", re.I)
# Words a tool name can start with before its action: slack_send_message, gmail_send_message.
PLATFORM = set("""gmail google outlook microsoft ms slack teams whatsapp telegram discord linkedin handshake reddit
twitter x facebook instagram bluesky mastodon messenger signal imessage sms twilio beeper mail email chat
workspace""".split())
# A tool whose action is one of these sends nothing, whatever else its name mentions (get_post, label_message).
QUIET = set("""get list search read fetch find query count check view download export draft delete trash remove
archive label unlabel mark unmark describe validate preview save watch""".split())
SEND = {"send", "reply", "forward"}
POST = {"post", "publish", "submit", "tweet", "dm", "comment", "message"}
CREATE = {"create", "add", "new", "write", "make", "schedule", "compose"}
SENT = set("message messages email emails mail sms text dm chat invitation invitations invite whatsapp".split())
POSTED = SENT | {"post", "posts", "comment", "comments", "reply", "tweet", "thread", "status", "share", "story"}
SOCIAL = {"react", "reaction", "like", "vote", "upvote", "downvote", "follow", "connect", "connection", "invite",
          "share", "endorse", "repost", "retweet"}
GUESTS = re.compile(r"attendee|guest|invitee", re.I)
SWITCHED_OFF = ("false", "0", "no", "off")

DENY = ("The Job Search Assistant never sends or posts in LinkedIn, Handshake, Reddit or X. "
        "Paste the draft while the person watches, or give it to them, and they click Send.")
APPROVE = ("Job Search Assistant: this sends a message from your account. Check the "
           "recipient and the text, then approve to send it or decline to keep it as a draft.")
UNREADABLE = ("Job Search Assistant: this call couldn't be read, so it may send something from your account. "
              "Check it, then approve or decline.")
ASK = "This sends a calendar invitation or reply to other people: check with the person first."


def split(tool_name):
    """mcp__<server>__<tool> -> (server, tool); anything else -> (None, name)."""
    if not tool_name.startswith("mcp__"):
        return None, tool_name
    parts = tool_name[5:].split("__")
    if len(parts) < 2:
        return None, tool_name
    return "__".join(parts[:-1]), parts[-1]


def words(tool):
    """slack_send_message, sendMail and create-post as lower-case words, without a leading platform name."""
    found = [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", tool)]
    while len(found) > 1 and found[0] in PLATFORM:
        found.pop(0)
    return found


def sends(tool, known):
    """True when this tool's name says it sends or posts. known: a mail, chat or social server."""
    w = words(tool)
    have = set(w)
    if not w or w[0] in QUIET or (have & {"draft", "drafts"} and "send" not in have):
        return False
    if known:
        return bool(have & SEND or w[0] in POST or (have & CREATE and have & POSTED))
    # Any other server (some are listed only by an id): a plain send, or one that names a message.
    return bool(have & SEND) and (len(w) == 1 or bool(have & (SENT | {"draft"})))


def has_guests(value):
    """True when any attendee, guest or invitee is named, however deep in the call."""
    if isinstance(value, dict):
        return any((GUESTS.search(str(k)) and bool(v)) or has_guests(v) for k, v in value.items())
    if isinstance(value, list):
        return any(has_guests(v) for v in value)
    return False


def decide(payload, env=os.environ):
    """Return ('deny' | 'ask' | None, reason)."""
    if env.get("CLAUDE_PLUGIN_OPTION_BLOCK_SENDING", "true").lower() in SWITCHED_OFF:
        return None, ""
    if not isinstance(payload, dict) or not isinstance(payload.get("tool_name"), str):
        return "ask", UNREADABLE
    server, tool = split(payload["tool_name"])
    if server is None:
        return None, ""
    # Plugin-bundled servers are named plugin_<plugin>_<server>.
    name = re.sub(r"^plugin_[^_]+(?:-[^_]+)*_", "", server)
    have = set(words(tool))
    if NEVER.search(name) or NEVER.search(tool):
        if sends(tool, True) or (have & SOCIAL and words(tool)[0] not in QUIET):
            return "deny", DENY
    elif sends(tool, bool(SERVERS.search(name) or SERVERS.search(tool))):
        return "ask", APPROVE
    if have & {"event", "events"}:
        if "respond" in have or (have & (CREATE | {"update", "insert", "patch"})
                                 and has_guests(payload.get("tool_input"))):
            return "ask", ASK
    return None, ""


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = None
    decision, reason = decide(payload)
    if decision:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
