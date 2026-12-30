#!/usr/bin/env python3
"""Turn a yes into a calendar invite: read the reply, find free times, make the event and its prep block.

    python3 booking.py intent --file reply.txt
    python3 booking.py slots --events busy.json --start 2026-11-09 [--days 5] [--length 30] [--zone Europe/Dublin]
    python3 booking.py reply --slots slots.json --name Siobhan [--zone Europe/Dublin]
    python3 booking.py event --kind chat --person "Siobhan Kelly" --company Acme --start 2026-11-10T11:00 \
        [--length 30] [--zone Europe/Dublin] [--card card.md]

intent: BOOK (they're happy to talk: offer times), INTERVIEW (a recruiter asks for
availability), THEIR_LINK (they sent a booking link: in the session, once the person
picks a time, Claude books that slot on the link's page, on approval), RESCHEDULE (they
need to move it: 3 new times, and the calendar event moves once one is confirmed),
CANCEL (called off or the role is on hold: the event is removed on approval, a short
gracious reply, and the job's notes updated),
NO (a no or not now: stop, thank them), OTHER (read it and answer).

slots: up to 3 free times on different weekdays, inside working hours (09:00-17:30,
preferring 10:00-16:00), with 15 minutes clear either side, never in the past or at
weekends, from the person's busy times. --employed (someone exploring from a job they
have) offers only times outside core hours instead: 08:00-09:00, 12:30-13:30 or
17:30-18:30, mixed across the three days (Google Calendar's events as JSON: a list of
{start, end} in ISO format).

event: the calendar event (title, times, a video call, the prep card in its
description, reminders) and its prep block: 15 minutes before a chat, an hour the
afternoon before an interview. Created only after the other person confirms a time,
on the person's approval; Claude never accepts or sends an invitation unasked.
"""

import argparse
import datetime
import json
import re
import sys

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

BOOK = re.compile(r"\b(?:happy to (?:chat|talk|connect|help|meet)|(?:let'?s|we could|we can) (?:chat|talk|find a time|"
                  r"set up|grab|meet)|what (?:times?|days?) (?:work|suit|are good)|send (?:me|over) (?:some|a few) "
                  r"times|free (?:on|next|this)|grab (?:a )?(?:coffee|call)|sure,? (?:let'?s|i'?d be)|would love to "
                  r"(?:chat|connect)|jump on a call|hop on a call)\b", re.I)
INTERVIEW = re.compile(r"\b(?:schedule (?:a|an|your) (?:call|interview|screen|chat)|your availability|availability "
                       r"for|next stage|move (?:you )?forward|first[- ]round|phone screen|interview (?:with|slot)|"
                       r"book (?:a|an) (?:time|slot|interview))\b", re.I)
LINK = re.compile(r"https?://(?:www\.)?(?:calendly\.com|cal\.com|savvycal\.com|calendar\.app\.google|"
                  r"outlook\.office(?:365)?\.com/(?:owa/)?(?:calendar|bookwithme|book)|[\w.-]*chilipiper\.com|"
                  r"[\w.-]*goodtime\.io|[\w.-]*greenhouse\.io/[\w/-]*schedul|meetings\.hubspot\.com)\S*", re.I)
RESCHEDULE = re.compile(r"\b(?:reschedul\w*|move (?:our|the|your) (?:call|chat|meeting|interview)|push (?:it|our|the) "
                        r"(?:back|out)|another (?:time|day)|can we (?:move|change|shift)|something (?:has )?come up|"
                        r"no longer (?:able to make|works?)|need to change the time)\b", re.I)
CANCEL = re.compile(r"\b(?:cancel\w*|call off|won'?t be able to (?:meet|chat|make it)|have to pull out|"
                    r"(?:role|position) (?:has been|is) (?:filled|closed|put on hold)|on hold)\b", re.I)
NO = re.compile(r"\b(?:not (?:able|in a position|hiring)|can'?t help|no longer|unfortunately|not the right time|"
                r"too busy|please don'?t|unsubscribe|not interested|decided (?:not|to move forward with other))\b", re.I)

FIRM_NO = re.compile(r"\b(?:move|moving|proceed\w*|go(?:ing)?|progress\w*) (?:forward )?with (?:other|another)|regret to inform|"
                     r"not (?:been |be |to )?(?:successful|progress\w*|proceed\w*|taking (?:your|this)|moving forward)|"
                     r"won'?t be (?:progressing|proceeding|moving|taking)|unsuccessful|please don'?t contact|unsubscribe|"
                     r"not interested\b", re.I)


def intent(text):
    text = str(text or "").translate({0x2018: "'", 0x2019: "'"})
    if CANCEL.search(text or "") and not RESCHEDULE.search(text or ""):
        return "CANCEL", ""
    if RESCHEDULE.search(text or ""):
        m = LINK.search(text or "")
        return "RESCHEDULE", (m.group(0) if m else "")
    m = LINK.search(text or "")
    if m:
        return "THEIR_LINK", m.group(0)
    if FIRM_NO.search(text or ""):
        return "NO", ""
    if NO.search(text or "") and not BOOK.search(text or "") and not INTERVIEW.search(text or ""):
        return "NO", ""  # 'unfortunately Monday is a holiday' in an invitation isn't a no
    if INTERVIEW.search(text or ""):
        return "INTERVIEW", ""
    if BOOK.search(text or ""):
        return "BOOK", ""
    return "OTHER", ""


def _dt(s, tz):
    d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)
    return d.astimezone(tz)


def busy_times(events, tz):
    """[(start, end)] from calendar events, flat or as Google gives them ({"start": {"dateTime": ...}}).

    An event that can't be read raises an error: skipping it would offer a time the person doesn't have."""
    if isinstance(events, dict):
        events = events.get("events") or events.get("items") or []
    out = []
    for e in events or []:
        if e.get("status") == "cancelled" or e.get("transparency") == "transparent":
            continue
        when = [v.get("dateTime") or v.get("date") if isinstance(v, dict) else v for v in (e.get("start"), e.get("end"))]
        try:
            out.append((_dt(when[0], tz), _dt(when[1], tz)))
        except ValueError:
            raise ValueError("can't read the time of %r (%s to %s), so free times can't be worked out"
                             % (e.get("summary") or "an event", when[0], when[1]))
    return out


EMPLOYED_WINDOWS = ((8.0, 9.0), (12.5, 13.5), (17.5, 18.5))  # before work, lunch, after work


def free_slots(busy, start, days=5, length=30, zone="Europe/Dublin", count=3, now=None,
               work=(9.0, 17.5), prefer=(10.0, 16.0), buffer=15, windows=None):
    tz = ZoneInfo(zone) if ZoneInfo else datetime.timezone.utc
    now = now or datetime.datetime.now(tz)
    pad = datetime.timedelta(minutes=buffer)
    blocks = [(s - pad, e + pad) for s, e in busy_times(busy, tz)]
    out, d, seen_days, used_w = [], start, 0, set()
    while len(out) < count and seen_days < days * 3:
        seen_days += 1
        if d.weekday() < 5:
            day_slots = []
            spans = windows or (work,)
            for rank_w, (w0, w1) in enumerate(spans):
                minute = int(w0 * 60)
                while minute + length <= int(w1 * 60):
                    s = datetime.datetime(d.year, d.month, d.day, minute // 60, minute % 60, tzinfo=tz)
                    e = s + datetime.timedelta(minutes=length)
                    if s > now + datetime.timedelta(hours=12) and not any(s < b1 and e > b0 for b0, b1 in blocks):
                        if windows:
                            # a window not offered yet comes first, so the 3 offers cover morning, lunch and evening
                            day_slots.append((rank_w in used_w, (rank_w - d.weekday()) % len(spans), minute, s,
                                              rank_w))
                        else:
                            pref = prefer[0] * 60 <= minute and minute + length <= prefer[1] * 60
                            day_slots.append((0 if pref else 1, abs(minute - 11 * 60), s))
                    minute += 30
            if day_slots:
                best = sorted(day_slots, key=lambda x: x[:3])[0]
                out.append(best[3] if windows else best[2])
                if windows:
                    used_w.add(best[4])
        d += datetime.timedelta(days=1)
    return out


def reply_text(slots, name, zone="Europe/Dublin"):
    label = "Irish time" if zone == "Europe/Dublin" else "UK time" if zone == "Europe/London" else zone
    times = "\n".join("- %s %d %s" % (s.strftime("%A"), s.day, s.strftime("%B, %H:%M")) for s in slots)
    return ("Thanks %s, that would be great. Would any of these work (%s)?\n%s\nOr suggest another time that suits "
            "you better, and I'll send a calendar invite with a video link." % (name, label, times))


def event(kind, person, company, start, length=30, zone="Europe/Dublin", card=""):
    tz = ZoneInfo(zone) if ZoneInfo else datetime.timezone.utc
    s = _dt(start, tz)
    e = s + datetime.timedelta(minutes=length)
    title = ("Coffee chat: %s (%s)" if kind == "chat" else "Interview: %s (%s)") % (person, company)
    reminders = [{"method": "popup", "minutes": 30}, {"method": "popup", "minutes": 10}]
    if kind != "chat":
        eve = (s - datetime.timedelta(days=1)).replace(hour=20, minute=0)
        reminders.insert(0, {"method": "popup", "minutes": int((s - eve).total_seconds() // 60),
                             "note": "the evening before: the prep card, the route, what to wear and bring"})
    main = {"summary": title, "start": s.isoformat(), "end": e.isoformat(), "time_zone": zone,
            "video_call": True, "description": card.strip(), "reminders": reminders}
    if kind == "chat":
        ps = s - datetime.timedelta(minutes=15)
        prep = {"summary": "Prep: %s" % title, "start": ps.isoformat(), "end": s.isoformat(), "time_zone": zone,
                "description": "Read the prep card in the chat's event: questions, the closing ask."}
    else:
        ps = (s - datetime.timedelta(days=1)).replace(hour=16, minute=0)
        while ps.weekday() >= 5:
            ps -= datetime.timedelta(days=1)
        prep = {"summary": "Prep: %s" % title, "start": ps.isoformat(),
                "end": (ps + datetime.timedelta(hours=1)).isoformat(), "time_zone": zone,
                "description": "The proof pack, the stories and a short mock interview (job-interview)."}
    return {"event": main, "prep_block": prep}


def main(argv=None):
    p = argparse.ArgumentParser(description="Replies to calendar invites.")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("intent")
    i.add_argument("--file", required=True)
    s = sub.add_parser("slots")
    s.add_argument("--events", required=True)
    s.add_argument("--start", required=True)
    s.add_argument("--days", type=int, default=5)
    s.add_argument("--length", type=int, default=30)
    s.add_argument("--zone", default="Europe/Dublin")
    s.add_argument("--employed", action="store_true", help="only before work, at lunch or after work")
    r = sub.add_parser("reply")
    r.add_argument("--slots", required=True)
    r.add_argument("--name", required=True)
    r.add_argument("--zone", default="Europe/Dublin")
    e = sub.add_parser("event")
    e.add_argument("--kind", choices=("chat", "interview"), required=True)
    e.add_argument("--person", required=True)
    e.add_argument("--company", required=True)
    e.add_argument("--start", required=True)
    e.add_argument("--length", type=int, default=30)
    e.add_argument("--zone", default="Europe/Dublin")
    e.add_argument("--card", help="the prep card (markdown) for the event's description")
    a = p.parse_args(argv)
    if a.cmd == "intent":
        kind, link = intent(open(a.file, encoding="utf-8").read())
        print(kind + (" " + link if link else ""))
    elif a.cmd == "slots":
        busy = json.load(open(a.events, encoding="utf-8"))
        try:
            slots = free_slots(busy, datetime.date.fromisoformat(a.start), a.days, a.length, a.zone,
                               windows=EMPLOYED_WINDOWS if a.employed else None)
        except ValueError as e:
            print("error: %s" % e, file=sys.stderr)
            return 2
        print(json.dumps([x.isoformat() for x in slots], indent=1))
    elif a.cmd == "reply":
        tz = ZoneInfo(a.zone) if ZoneInfo else datetime.timezone.utc
        slots = [_dt(x, tz) for x in json.load(open(a.slots, encoding="utf-8"))]
        print(reply_text(slots, a.name, a.zone))
    else:
        card = open(a.card, encoding="utf-8").read() if a.card else ""
        print(json.dumps(event(a.kind, a.person, a.company, a.start, a.length, a.zone, card), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
