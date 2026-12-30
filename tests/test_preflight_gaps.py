"""Safety checks in preflight.py that could be broken without any test noticing (found by breaking each one)."""

import os
import unittest

import test_v4 as base
from _load import load


class Gaps(unittest.TestCase):
    setUp, approve, rows, names = (getattr(base.Preflight, n) for n in ("setUp", "approve", "rows", "names"))
    pf = load("job-apply", "preflight")

    def details(self, level, name, **kw):
        return " ".join(d for l, n, d in self.rows(**kw) if (l, n) == (level, name))

    def test_a_company_limit_is_a_stop_not_a_question(self):
        self.approve()
        limits = [l for l, n, _ in self.rows(exclusions={"companies": ["Northwall"], "industries": []}) if n == "company limits"]
        self.assertEqual(set(limits), {"STOP"})

    def test_what_could_not_be_checked_is_a_stop(self):
        self.approve()
        rows = self.pf.check(self.data, self.pack, base.TODAY, "", None, [base.EVIDENCE], "", None)
        self.assertIn(("STOP", "exclusions"), [r[:2] for r in rows])
        self.assertEqual(self.pf.verdict_of(rows), "STOP")
        rows = self.pf.check(self.data, dict(self.pack, job_id="nobody"), base.TODAY)
        self.assertEqual([r[:2] for r in rows], [("STOP", "job")])

    def test_a_missing_file_or_ad_is_a_stop(self):
        self.pack["files"].append(os.path.join(self.dir.name, "letter.pdf"))
        self.pack["posting_text"] = "  "
        self.approve()
        self.assertIn("letter.pdf", self.details("STOP", "files"))
        self.assertIn("ad text", self.names("STOP"))

    def test_a_false_claim_inside_the_cv_file_is_a_stop(self):
        with open(self.cv, "a", encoding="utf-8") as fh:
            fh.write("Signed 900 shops in 6 months\n")
        self.approve()
        self.assertIn("900", self.details("STOP", "claims"))

    def test_only_people_really_known_count(self):
        def known(**kw):
            self.data["contacts"] = [dict({"id": "o", "name": "Orla", "company": "Northwall"}, **kw)]
            return self.pf.known_people(self.data, self.data["jobs"][0])
        self.assertEqual(known(), [])
        self.assertEqual(known(tie_strength="unknown"), [])
        self.assertEqual(known(tie_strength="close"), ["Orla"])
        self.assertEqual(known(knows_work=True), ["Orla"])
        self.assertEqual(known(knows_work=True, do_not_contact=True), [])

    def test_the_week_counts_monday_to_today(self):
        plan = "Applications a week: 1-2"
        for i, day in enumerate(("2026-12-27", "2026-12-28", "2026-12-31")):  # Sunday, this Monday, tomorrow
            self.data["jobs"].append({"id": "o%d" % i, "company": "Other %d" % i, "title": "SDR", "status": "applied",
                                      "applied": day})
        self.approve()
        self.assertNotIn("weekly pace", self.names("ASK", plan=plan))
        self.data["jobs"][-1]["applied"] = "2026-12-30"
        self.assertIn("weekly pace", self.names("ASK", plan=plan))

    def test_an_open_receipt_blocks_other_jobs_only(self):
        self.approve()
        self.data["receipts"] = [{"job_id": "other", "status": "complete"}, {"job_id": "nw", "status": "open"}]
        self.assertNotIn("last receipt", self.names("STOP"))
        self.data["receipts"].append({"job_id": "other", "status": "open"})
        self.assertIn("last receipt", self.names("STOP"))

    def test_the_receipt_keeps_everything_and_touches_nothing_else(self):
        self.approve()
        self.data["receipts"] = [{"job_id": "old", "status": "complete", "sent": "2026-12-01"}]
        self.data["applications"] = [{"job_id": "old", "submitted": "2026-12-01", "answers": ["kept"]}]
        self.data["approvals"].append({"job_id": "nw", "version": "another", "status": "waiting"})
        self.pf.open_receipt(self.data, self.pack, "2026-12-30T10:00")
        self.pf.open_receipt(self.data, self.pack, "2026-12-30T10:05")  # checked twice: still one open receipt
        self.assertEqual([r["status"] for r in self.data["receipts"]], ["complete", "open"])
        self.pf.complete(self.data, self.pack, "the confirmation page", "2026-12-30T10:10")
        r, row = self.data["receipts"][1], self.data["applications"][1]
        self.assertEqual((r["status"], len(r["files"]), len(r["answers"]), r["declarations"]),
                         ("complete", 1, 2, ["The information is true"]))
        self.assertEqual((row["job_id"], row["submitted"], len(row["answers"]), row["documents"]),
                         ("nw", "2026-12-30", 2, ["cv.md"]))
        self.assertEqual(self.data["applications"][0]["answers"], ["kept"])
        self.assertEqual([a["status"] for a in self.data["approvals"]], ["done", "waiting"])



class Overnight(unittest.TestCase):
    o = load("job-apply", "overnight")
    p = load("job-tracker", "pipeline")

    def plan(self, *jobs, top=5, overnight=0, **tables):
        rows = [dict({"id": "j%d" % i, "company": "Firm %d" % i, "title": "SDR", "status": "open", "fit": 70}, **j)
                for i, j in enumerate(jobs)]
        return self.o.plan(dict(self.p.empty(), jobs=rows, **tables), base.TODAY, {"top": top, "overnight": overnight})

    def test_a_job_closing_today_is_still_in(self):
        out = self.plan({"deadline": "2026-12-29"}, {"deadline": "2026-12-30"})
        self.assertEqual([r["job_id"] for r in out["top"]], ["j1"])

    def test_better_fit_first_then_the_nearer_deadline(self):
        out = self.plan({"fit": 65}, {"fit": 75}, {"fit": 65, "deadline": "2027-01-02"})
        self.assertEqual([r["job_id"] for r in out["top"]], ["j1", "j2", "j0"])

    def test_a_job_sent_before_is_never_picked(self):
        sent = {"company": "Firm 1", "status": "applied", "applied": "2026-12-01"}
        self.assertEqual([r["job_id"] for r in self.plan(sent, {"company": "Firm 1"}, {})["top"]], ["j2"])

    def test_old_packs_are_checked_again(self):
        for added, want in (("2026-12-16", False), ("2026-12-15", True)):
            self.assertEqual(self.o.stale_pack({"apply_queue": {"added": added}}, base.TODAY), want, added)
        self.assertFalse(self.o.stale_pack({"apply_queue": True}, base.TODAY))

    def test_stories_and_proof_come_before_a_big_batch_only(self):
        self.assertNotIn("before_a_big_batch", self.plan({}, overnight=10))
        self.assertEqual(len(self.plan({}, overnight=11)["before_a_big_batch"]), 2)
        ready = self.plan({}, overnight=11, story_grid=[{}] * 6, proof=[{"name": "demo"}])
        self.assertNotIn("before_a_big_batch", ready)

    def test_only_the_person_submits_where_the_employer_says_no_ai(self):
        data = {"jobs": [{"id": "a", "company": "A", "title": "T", "ai_opt_out": True}, {"id": "b", "company": "B", "title": "T"}]}
        rule = [("ASK", "employer AI rule", "x")]
        out = self.o.morning(data, [{"job_id": "a"}, {"job_id": "b"}], base.TODAY, lambda p: rule if p["job_id"] == "a" else [])
        self.assertEqual([[x["job_id"] for x in out[k]] for k in ("you_submit", "ready", "settle")], [["a"], ["b"], []])
        self.assertEqual({a["job_id"]: a["person_submits"] for a in out["approvals"]}, {"a": True, "b": False})


if __name__ == "__main__":
    unittest.main()
