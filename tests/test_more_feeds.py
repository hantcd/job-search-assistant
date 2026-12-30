"""Workable, SmartRecruiters, Recruitee, Personio and Teamtailor. The Recruitee sample follows a live board read on
2026-12-29; the other four follow published field lists and still need a check against a live board."""

import datetime as dt
import json
import os
import tempfile
import unittest

from _load import ROOT, load
from test_v4 import run

SCRIPT = os.path.join(ROOT, "skills", "job-scout", "feeds.py")
FEEDS = {
    "workable": json.dumps({"name": "Acme", "jobs": [
        {"title": "Data Analyst", "shortcode": "A1B2C3", "url": "https://apply.workable.com/acme/j/A1B2C3", "city": "Dublin",
         "country": "Ireland", "telecommuting": False, "published_on": "2026-12-20", "description": "<p>SQL &amp; Python</p>"}]}),
    "smartrecruiters": json.dumps({"totalFound": 1, "content": [
        {"id": "744000012345678", "name": "Data Analyst", "company": {"identifier": "AcmeGroup", "name": "Acme"},
         "releasedDate": "2026-12-20T09:00:00.000Z", "location": {"city": "Dublin", "country": "ie", "remote": False}}]}),
    "recruitee": json.dumps({"offers": [
        {"id": 2867588, "slug": "data-analyst", "title": "Data Analyst", "company_name": "Acme", "location": "Dublin, Ireland",
         "careers_url": "https://careers.acme.com/o/data-analyst", "published_at": "2026-12-20 10:26:39 UTC", "remote": False,
         "description": "<p>SQL &amp; Python</p>", "requirements": "<ul><li>SQL</li></ul>",
         "salary": {"min": 40000, "max": 50000, "period": "year", "currency": "EUR"}}]}),
    "personio": """<?xml version="1.0" encoding="UTF-8"?><workzag-jobs><position><id>123456</id><office>Dublin</office>
        <additionalOffices><office>Cork</office></additionalOffices><name>Data Analyst</name><createdAt>2026-12-20T08:00:00+00:00
        </createdAt><jobDescriptions><jobDescription><name>You</name><value><![CDATA[<p>SQL & Python</p>]]></value>
        </jobDescription></jobDescriptions></position></workzag-jobs>""",
    "teamtailor": """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:tt="https://teamtailor.com/locations">
        <channel><title>Acme</title><item><title>Data Analyst</title><description>&lt;p&gt;SQL &amp;amp; Python&lt;/p&gt;</description>
        <pubDate>Sun, 20 Dec 2026 10:00:00 +0000</pubDate><link>https://acme.teamtailor.com/jobs/7000001-data-analyst</link>
        <remoteStatus>hybrid</remoteStatus><guid>abc-1</guid><tt:locations><tt:location><tt:name>HQ</tt:name><tt:city>Dublin</tt:city>
        <tt:country>Ireland</tt:country></tt:location></tt:locations></item></channel></rss>""",
}
LINKS = {
    "workable": ("https://apply.workable.com/acme/j/A1B2C3/", "acme", "A1B2C3"),
    "smartrecruiters": ("https://jobs.smartrecruiters.com/AcmeGroup/744000012345678-data-analyst", "AcmeGroup", "744000012345678"),
    "recruitee": ("https://acme.recruitee.com/o/data-analyst", "acme", "data-analyst"),
    "personio": ("https://acme.jobs.personio.de/job/123456?language=en", "acme", "123456"),
    "teamtailor": ("https://acme.teamtailor.com/jobs/7000001-data-analyst", "acme", "7000001"),
}


class MoreFeeds(unittest.TestCase):
    f = load("job-scout", "feeds")

    def test_every_feed_gives_the_same_row(self):
        for kind, text in FEEDS.items():
            with self.subTest(kind):
                (r,) = self.f.normalise(kind, self.f.parse(kind, text), "Acme", "acme")
                self.assertEqual((r["company"], r["title"], r["posted"], r["remote"]), ("Acme", "Data Analyst", "2026-12-20", False))
                self.assertIn("Dublin", r["location"])
                self.assertTrue(r["url"].startswith("https://"), r["url"])
                self.assertIn("SQL & Python" if kind != "smartrecruiters" else "", r["text"])
        self.assertEqual(self.f.normalise("recruitee", json.loads(FEEDS["recruitee"]))[0]["pay_text"], "EUR 40000-50000 a year")
        self.assertIn("/postings/744000012345678", self.f.normalise("smartrecruiters", json.loads(FEEDS["smartrecruiters"]))[0]["full_ad"])

    def test_links_are_recognised_and_checked(self):
        for kind, (url, token, job) in LINKS.items():
            with self.subTest(kind):
                self.assertEqual(self.f.detect(url), (kind, token))
                self.assertEqual(self.f.job_ref(url), (kind, token, job))
                data = self.f.parse(kind, FEEDS[kind])
                self.assertEqual(self.f.liveness(kind, 200, data, job)[0], "LIVE")
                if kind != "smartrecruiters":
                    self.assertEqual(self.f.liveness(kind, 200, data, "999999")[0], "CLOSED")
                    for empty in ({}, [], "", None, {"jobs": []}):
                        self.assertEqual(self.f.liveness(kind, 200, empty, job)[0], "UNKNOWN")
        com = self.f.job_ref("https://acme.jobs.personio.com/job/123456")
        self.assertEqual(com, ("personio", "acme.jobs.personio.com", "123456"))
        self.assertEqual(self.f.address(self.f.FEEDS, *com[:2]), "https://acme.jobs.personio.com/xml?language=en")
        self.assertEqual(self.f.detect("https://acme.na.teamtailor.com/jobs/1")[1], "acme.na")
        self.assertEqual(self.f.address(self.f.FEEDS, "teamtailor", "acme.na"), "https://acme.na.teamtailor.com/jobs.rss")

    def test_addresses(self):
        a = lambda k, t: self.f.address(self.f.FEEDS, k, t)  # noqa: E731
        self.assertEqual(a("recruitee", "acme"), "https://acme.recruitee.com/api/offers/")
        self.assertEqual(a("recruitee", "careers.acme.com"), "https://careers.acme.com/api/offers/")
        for bad in ("acme/../x", "a@b.com", "127.0.0.1", "", "x y", "acme?x=1", "host:80"):
            with self.subTest(bad), self.assertRaises(ValueError):
                a("recruitee", bad)

    def test_a_web_page_or_an_entity_trick_is_refused(self):
        for text in ('<!DOCTYPE html><html></html>', '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>', "not xml"):
            with self.subTest(text[:20]), self.assertRaises((ValueError, SyntaxError)):
                self.f.parse("personio", text)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as d:
            for kind, text in FEEDS.items():
                path = os.path.join(d, kind)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
                for cmd in ("fetch", "shortlist"):
                    with self.subTest(kind=kind, cmd=cmd):
                        code, out, err = run(SCRIPT, cmd, kind, "acme", "--company", "Acme Ltd", "--from-file", path,
                                             "--location", "dublin", "--days", "20", "--today", "2026-12-30")
                        self.assertEqual((code, err), (0, ""))
                        self.assertNotIn("Acme Ltd.", json.loads(out)[0]["url"])
                code, out, _ = run(SCRIPT, "live", LINKS[kind][0], "--from-file", path)
                self.assertEqual((code, json.loads(out)["status"]), (0, "LIVE"), kind)

    def test_smartrecruiters_pages(self):
        pages = [{"totalFound": 150, "content": [{"id": str(i)} for i in range(100)]}, {"content": [{"id": "x"}] * 50}]
        calls, real = [], self.f.get
        self.f.get = lambda url, kind="": calls.append(url) or pages[len(calls) - 1]
        try:
            data = self.f.fetch("smartrecruiters", "Acme")
        finally:
            self.f.get = real
        self.assertEqual((len(data["content"]), len(calls)), (150, 2))
        self.assertIsNone(self.f.cut_off(data))
        self.assertEqual(self.f.cut_off({"totalFound": 150, "content": [1]}), (1, 150))


if __name__ == "__main__":
    unittest.main()
