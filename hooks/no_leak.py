#!/usr/bin/env python3
# Idea adapted from please-hire-me (MIT, Alex Wang), .claude/hooks/block-ai-leaks.py.
"""PreToolUse hook: no text that speaks as the tool goes into an application form.

Runs before Claude types or sets a value on a web page. In any session it stops
text that calls its own writer an AI ("as an AI language model", "this answer
was written by Claude") and any trap word a posting asked AI readers to include
(jobsearch/canary-words.txt, one per line). During an apply session, marked by
jobsearch/apply-session (job-apply creates it at the start and removes it at the
end; older than 3 hours is ignored), it also stops leftovers of drafting: "Here's
a draft", "Sure,", a word count, markdown. True statements about the person's
own work with AI ("I built a tracker with Claude", "I'm an assistant manager")
pass. The plugin's `block_leaks` setting (default on) turns it off:
CLAUDE_PLUGIN_OPTION_BLOCK_LEAKS=false.

    echo '{"tool_name": "mcp__claude-in-chrome__form_input", "tool_input": {"value": "As an AI model, I"}}' | python3 no_leak.py
"""

import json
import os
import re
import sys
import time

TYPES = re.compile(r"chrome|browser|playwright", re.I)
AI = r"(?:an? )?(?:ai|a\.i\.|chatgpt|gpt[\w.-]*|claude|gemini|copilot|llm|language model|ai (?:assistant|tool|model))"
ALWAYS = [re.compile(p, re.I) for p in (
    # "As an AI, I" and "I'm an AI model", but never "as an AI ethics researcher" or "an AI-first company"
    r"\b(?:as|i am|i'm) an? (?:(?:ai|artificial intelligence)(?: (?:language model|assistant|model|chatbot|system|agent))?|"
    r"(?:large )?language model|llm)(?=\s*(?:[,.;:!?)]|$)|\s+(?:i|i'm|my|so|and i|but i|without|created|made|developed|"
    r"trained|built|designed)\b)",
    r"\bthis (?:answer|response|letter|text|statement|cover letter) (?:was|is|has been) "
    r"(?:written|generated|drafted|created|produced|composed) (?:by|with|using) " + AI + r"\b",
    r"^\W*(?:ai|chatgpt|claude)[- ]generated\b",
)]
SESSION = [re.compile(p, re.I | re.M) for p in (
    r"\bhere(?:'s| is) (?:a|the|my|your) (?:(?:revised|updated|short|tailored|possible|suggested|first) )*"
    r"(?:draft|answer|response|version|cover letter|reply|rewrite)\b",
    r"\A\s*(?:sure|certainly|of course|absolutely)[,!.:]",
    r"\bi hope this (?:helps|works)\b",
    r"\blet me know if you(?:'d| would)? (?:like|want|need)\b.{0,40}\b(?:chang|adjust|edit|shorter|longer|version)",
    r"\bfeel free to (?:adjust|edit|tweak|change)\b",
    r"\bword count\b|\(\s*\d+ words?\s*\)",
    r"\[(?:insert|your|company|name|add)\b[^\]]*\]",
    r"\*\*[^*\n]+\*\*|^\s*#{1,6} \S|^\s*```",
)]
TEXT_KEYS = ("text", "value", "content")
CODE_KEYS = ("code", "script", "function", "expression")
SESSION_HOURS = 3


def strings(node, key=None):
    """(kind, text) for everything that would be typed. Key presses and page code are told apart from text."""
    if isinstance(node, dict):
        if str(node.get("action", "")).lower() in ("key", "screenshot", "scroll", "wait"):
            return
        for k, v in node.items():
            yield from strings(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v, key)
    elif isinstance(node, str) and key in TEXT_KEYS:
        yield "text", node
    elif isinstance(node, str) and key in CODE_KEYS:
        yield "code", node


def folders(env):
    return [os.path.join(b, "jobsearch") for b in dict.fromkeys((os.getcwd(), env.get("CLAUDE_PROJECT_DIR", ""))) if b]


def trap_words(env):
    for d in folders(env):
        try:
            with open(os.path.join(d, "canary-words.txt"), encoding="utf-8", errors="replace") as fh:
                return [w.strip() for w in fh if len(w.strip()) > 2 and not w.startswith("#")]
        except OSError:
            continue
    return []


def in_session(env, now=None):
    for d in folders(env):
        try:
            return (now or time.time()) - os.path.getmtime(os.path.join(d, "apply-session")) < SESSION_HOURS * 3600
        except OSError:
            continue
    return False


def find(payload, env=os.environ, now=None):
    """What makes this text unfit to type, or []."""
    if env.get("CLAUDE_PLUGIN_OPTION_BLOCK_LEAKS", "true").lower() in ("false", "0", "no", "off"):
        return []
    name = payload.get("tool_name", "")
    if not name.startswith("mcp__") or not TYPES.search(name):
        return []
    words, session, hits = trap_words(env), in_session(env, now), []
    for kind, s in strings(payload.get("tool_input") or {}):
        s = s.translate({0x2018: "'", 0x2019: "'"})
        for rx in ALWAYS + (SESSION if session and kind == "text" else []):
            m = rx.search(s)
            if m:
                hits.append(" ".join(m.group(0).split())[:60])
        hits += [w for w in words if re.search(r"(?<!\w)%s(?!\w)" % re.escape(w), s, re.I)]
    return list(dict.fromkeys(hits))


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    hits = find(payload)
    if hits:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Job Search Assistant: this reads as the assistant, not the person, or carries "
            "a posting's trap word, so it wasn't typed: %s. Put it in the person's own plain words, or leave the field "
            "for them." % ", ".join('"%s"' % h for h in hits[:5])}}))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
