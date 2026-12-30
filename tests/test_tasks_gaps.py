"""The one task list: what shows today, what expires, and what never disappears by accident."""

import datetime as dt
import unittest

from _load import load

TODAY = dt.date(2026, 12, 30)


def on(days):
    return (TODAY + dt.timedelta(days=days)).isoformat()


class Tasks(unittest.TestCase):
    t = load("job-tracker", "tasks")
    p = load("job-tracker", "pipeline")

    def data(self, **tables):
        return dict(self.p.empty(), **tables)

    def test_the_same_task_for_two_jobs_stays_one(self):
        d = self.data()
        self.t.add(d, TODAY, "answer", "Notice period?", None, "a")
        row, new = self.t.add(d, TODAY, "answer", "Notice period?", None, "b")
        self.t.add(d, TODAY, "answer", "Notice period?", None, "b")
        self.assertEqual((new, row["jobs"], row["minutes"], row["expires"]), (False, ["a", "b"], 1, on(7)))
        self.assertEqual(self.t.add(d, TODAY, "story", "Angry customer", 8)[0]["minutes"], 8)
        self.assertEqual(self.t.add(d, TODAY, "story", "Proudest win")[0]["expires"], "")

    def test_ten_minutes_most_useful_first(self):
        d = self.data()
        for kind, item in (("other", "Tidy"), ("proof", "Demo"), ("reply", "Orla"), ("answer", "Pay?"), ("story", "Win")):
            self.t.add(d, TODAY, kind, item)
        show, later, used = self.t.for_today(d, TODAY, 10)
        self.assertEqual([x["kind"] for x in show], ["reply", "answer", "story"])
        self.assertEqual((used, [x["kind"] for x in later]), (8, ["proof", "other"]))
        self.t.add(d, TODAY, "interview", "Acme prep", 45)
        self.assertEqual([x["kind"] for x in self.t.for_today(d, TODAY, 10)[0]], ["interview"])  # shown though it's long

    def test_a_task_longer_than_the_limit_still_comes_up(self):
        d = self.data()
        self.t.add(d, TODAY, "proof", "Demo")
        self.t.add(d, TODAY, "other", "Long tidy", 30)
        show, later, used = self.t.for_today(d, TODAY, 5)
        self.assertEqual(([x["item"] for x in show], len(later), used), (["Demo"], 1, 10))

    def test_what_is_due_or_holds_up_more_jobs_comes_first(self):
        a, b = ({"kind": "answer", "expires": on(5), "jobs": ["x"]}, {"kind": "answer", "expires": on(5), "jobs": ["x", "y"]})
        self.assertGreater(self.t.value(b, TODAY), self.t.value(a, TODAY))
        self.assertGreater(self.t.value(dict(a, expires=on(1)), TODAY), self.t.value(dict(a, expires=on(2)), TODAY))

    def test_sweep_ends_only_what_is_over(self):
        def task(i, **kw):
            return dict({"id": i, "kind": "answer", "item": i, "status": "open", "expires": on(3), "jobs": []}, **kw)
        d = self.data(jobs=[{"id": "gone", "status": "closed"}, {"id": "live", "status": "open"}],
                      tasks=[task("today", expires=on(0)), task("late", expires=on(-1)), task("gone", jobs=["gone"]),
                             task("half", jobs=["gone", "live"]), task("unknown", jobs=["nobody"]),
                             task("story", kind="story", expires="", jobs=["gone"]), task("done", status="done", expires=on(-9))])
        self.assertEqual(self.t.sweep(d, TODAY)["tasks expired"], 2)
        self.assertEqual({x["id"]: x["status"] for x in d["tasks"]},
                         {"today": "open", "late": "expired", "gone": "expired", "half": "open", "unknown": "open",
                          "story": "open", "done": "done"})

    def test_every_approval_ends(self):
        def ok(i, status, days, job="live"):
            return {"id": i, "status": status, "decided_at": on(-days), "job_id": job, "kind": "APPLY"}
        d = self.data(jobs=[{"id": "live", "status": "open"}, {"id": "sent", "status": "applied", "applied": on(-1)},
                            {"id": "shut", "status": "closed"}],
                      approvals=[ok("a2", "approved", 2), ok("a3", "approved", 3), ok("w7", "waiting", 7), ok("w8", "waiting", 8),
                                 ok("s", "approved", 1, "sent"), ok("c", "approved", 1, "shut")])
        self.t.sweep(d, TODAY)
        self.assertEqual({a["id"]: a["status"] for a in d["approvals"]},
                         {"a2": "approved", "a3": "expired", "w7": "waiting", "w8": "expired", "s": "done", "c": "failed"})

    def test_close_touches_one_open_task(self):
        d = self.data(tasks=[{"id": "a", "status": "done"}, {"id": "a", "status": "open"}, {"id": "b", "status": "open"}])
        self.t.close(d, "a", "dropped", TODAY)
        self.assertEqual([x["status"] for x in d["tasks"]], ["done", "dropped", "open"])
        with self.assertRaises(self.t.pipeline.PipelineError):
            self.t.close(d, "a", "done", TODAY)


if __name__ == "__main__":
    unittest.main()
