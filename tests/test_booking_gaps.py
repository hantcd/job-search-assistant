"""Replies read the wrong way, busy time offered as free, and messages sent with a gap in them."""

import datetime as dt
import unittest

from _load import load

NOW = dt.datetime(2026, 12, 30, 9, tzinfo=dt.timezone.utc)
MONDAY = dt.date(2027, 1, 4)


class Booking(unittest.TestCase):
    b = load("job-network", "booking")

    def first(self, events):
        return self.b.free_slots(events, MONDAY, now=NOW)[0].date()

    def test_google_events_block_their_time(self):
        event = {"start": {"dateTime": "2027-01-04T09:00:00Z"}, "end": {"dateTime": "2027-01-04T17:30:00Z"}}
        self.assertGreater(self.first([event]), MONDAY)
        self.assertGreater(self.first({"events": [event]}), MONDAY)
        self.assertGreater(self.first([{"start": {"date": "2027-01-04"}, "end": {"date": "2027-01-05"}}]), MONDAY)
        self.assertEqual(self.first([dict(event, status="cancelled")]), MONDAY)
        self.assertEqual(self.first([dict(event, transparency="transparent")]), MONDAY)

    def test_an_unreadable_event_is_an_error_not_free_time(self):
        for bad in ({"start": "soon", "end": "later"}, {"summary": "Dentist"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.first([bad])

    def test_what_a_reply_means(self):
        for text, want in (
                ("We'd like to move you forward to the next stage. Unfortunately Monday is a bank holiday, what is your "
                 "availability on Tuesday?", "INTERVIEW"),
                ("Unfortunately we've decided to move forward with other candidates.", "NO"),
                ("We regret to inform you that your application was not successful.", "NO"),
                ("We won\u2019t be progressing your application at this time.", "NO"),
                ("I'm not able to do this week but would love to chat in January.", "BOOK"),
                ("Unfortunately I'm too busy at the moment.", "NO")):
            with self.subTest(text):
                self.assertEqual(self.b.intent(text)[0], want)


class Messages(unittest.TestCase):
    o = load("job-connector", "outreach")

    def test_a_gap_stops_the_message(self):
        names = lambda t: [r[0] for r in self.o.check("linkedin", t) if r[1] == "FAIL"]  # noqa: E731
        for t in ("Hi [Name], one question about the team?", "Hi {first_name}, are you free?", "Hi <name>, are you free?"):
            with self.subTest(t):
                self.assertIn("gaps to fill", names(t))
        self.assertNotIn("gaps to fill", names("Hi Orla, here's [the demo](https://x.ie). Could I ask one question?"))


class Invites(unittest.TestCase):
    i = load("job-interview", "invite")

    def read(self, start, extra="", method="REQUEST"):
        return self.i.read("BEGIN:VCALENDAR\r\nMETHOD:%s\r\nBEGIN:VEVENT\r\n%s\r\nDURATION:PT45M\r\nSUMMARY:Interview\r\n%s"
                           "END:VEVENT\r\nEND:VCALENDAR" % (method, start, extra))

    def test_outlook_time_zones(self):
        out = self.read("DTSTART;TZID=GMT Standard Time:20270115T100000")
        self.assertIn("10:00", out["start_local"])
        self.assertIn("15:00", self.read('DTSTART;TZID="Eastern Standard Time":20270115T100000')["start_local"])
        self.assertEqual(out["minutes"], 45)
        self.assertNotIn("check_the_time", out)

    def test_an_unknown_zone_is_said_never_guessed(self):
        out = self.read('DTSTART;TZID="(UTC+04:00) Somewhere; Else":20270115T100000')
        self.assertNotIn("start_local", out)
        self.assertIn("check_the_time", out)

    def test_cancelled_and_names_with_punctuation(self):
        out = self.read("DTSTART:20270115T100000Z", 'ATTENDEE;CN="Kelly; Siobhan":mailto:s@acme.ie\r\n', "CANCEL")
        self.assertTrue(out["cancelled"])
        self.assertEqual(out["attendees"], ["Kelly; Siobhan"])


if __name__ == "__main__":
    unittest.main()
