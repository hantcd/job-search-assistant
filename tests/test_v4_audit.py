"""Faults found auditing 4.0: each one gave a wrong answer, lost work or crashed."""

import datetime as dt
import os
import unittest

from _load import ROOT, load
from test_v4 import run

TODAY = dt.date(2026, 12, 30)


def settled(topic, answer, *scope):
    return {"topic": topic, "answer": answer, "confirmed": "2026-12-01", "scope": list(scope)}


class Standing(unittest.TestCase):
    a = load("job-apply", "answers")

    def got(self, q, *rows):
        return (self.a.standing_answer(q, rows, TODAY) or {}).get("answer")

    def test_right_to_work_never_answers_sponsorship(self):
        right, need = settled("right to work", "Yes", "Ireland", "UK"), settled("sponsorship", "No", "Ireland", "UK")
        for q in ("Do you require visa sponsorship to work in Ireland?", "Will you need sponsorship in the UK in future?"):
            with self.subTest(q):
                self.assertIsNone(self.got(q, right))
                self.assertEqual(self.got(q, right, need), "No")
        self.assertEqual(self.got("Are you entitled to work in the UK?", right, need), "Yes")
        self.assertIsNone(self.got("Are you authorised to work in Ireland without sponsorship?", right, need))
        self.assertIsNone(self.got("Are you authorised to work for us?", settled("right to work", "Yes", "US")))

    def test_an_answer_only_fits_its_own_question(self):
        rows = [settled("education", "Yes"), settled("marketing consent", "No"), settled("privacy notice", "Yes"),
                settled("diversity", "Male"), settled("ai use", "Yes")]
        for q in ("Highest level of education", "Describe your marketing experience", "Experience with GDPR and data protection?",
                  "What is your ethnicity?", "What did you like about our marketing?"):
            with self.subTest(q):
                self.assertIsNone(self.got(q, *rows))
        self.assertEqual(self.got("What is your ethnicity?", settled("diversity", "Prefer not to say")), "Prefer not to say")
        self.assertEqual(self.got("Can we contact you about future roles?", rows[1]), "No")


class Overnight(unittest.TestCase):
    o = load("job-apply", "overnight")

    def packs(self, q):
        return [{"job_id": i, "answers": [{"question": q, "answer": ""}]} for i in ("dublin", "new-york")]

    def test_questions_in_another_alphabet_stay_apart(self):
        packs = [{"job_id": "a", "answers": [{"question": "志望動機", "answer": ""}, {"question": "経験年数", "answer": ""}]}]
        self.assertEqual(self.o.put_answers(packs, [{"question": "志望動機", "answer": "x"}]), 1)
        self.assertEqual(packs[0]["answers"][1]["answer"], "")

    def test_right_to_work_is_asked_per_place(self):
        q = "Are you authorised to work where this job is based?"
        packs = self.packs(q)
        self.assertEqual(self.o.put_answers(packs, [{"question": q, "answer": "Yes"}]), 0)
        self.assertEqual(self.o.put_answers(packs, [{"question": q, "answer": "Yes", "job_ids": ["dublin"]}]), 1)
        self.assertEqual(packs[1]["answers"][0]["answer"], "")
        data = {"jobs": [{"id": "dublin", "location": "Dublin"}, {"id": "new-york", "location": "New York"}]}
        out = self.o.morning(data, packs, TODAY, lambda p: [("STOP", "your answers", "only you can answer: " + q)])
        self.assertEqual(sorted(x["location"] for x in out["questions"]), ["Dublin", "New York"])

    def test_other_questions_are_still_asked_once(self):
        packs = self.packs("What is your notice period?")
        self.assertEqual(self.o.put_answers(packs, [{"question": "What is your notice period?", "answer": "4 weeks"}]), 2)


class Uploads(unittest.TestCase):
    def test_the_cv_goes_only_where_a_cv_is_asked_for(self):
        f = load("job-apply", "apply_form")
        labels = ["Resume/CV *", "Attach", "Upload file", "Cover letter", "Academic transcript", "Proof of right to work", "Photo",
                  "Portfolio"]

        class Page:
            sent = []

            def evaluate(self, _):
                return [{"type": "file", "label": x, "sel": x, "required": False} for x in labels]

            def set_input_files(self, sel, path):
                self.sent.append((sel, path))

            def wait_for_timeout(self, _):
                pass
        report, _ = f.fill(Page(), [], "cv.pdf", "letter.pdf")
        self.assertEqual(Page.sent, [("Resume/CV *", "cv.pdf"), ("Attach", "cv.pdf"), ("Upload file", "cv.pdf"),
                                     ("Cover letter", "letter.pdf")])
        self.assertEqual([r[1] for r in report if r[0] == "BY HAND"], labels[4:])


class Facts(unittest.TestCase):
    def test_one_topic_however_it_is_typed(self):
        f, facts = load("job-cv", "facts"), []
        f.add(facts, "merchants signed", "Signed 180 merchants", "export", "2026-12-30")
        f.add(facts, "Merchants  Signed", "Signed 190 merchants", "memory", "2026-12-30")
        f.add(facts, "\u5546\u4eba", "5 shops", "memory", "2026-12-30")
        self.assertEqual([x["topic"] for x in facts], ["merchants signed", "merchants signed", "\u5546\u4eba"])
        self.assertEqual(len(f.problems(facts)), 1)


class Others(unittest.TestCase):
    def test_two_long_tasks_stay_two(self):
        t, p = load("job-tracker", "tasks"), load("job-tracker", "pipeline")
        data, long = p.empty(), "A story about the time you had to deal with a very angry customer in "
        for item in (long + "Dublin", long + "London", "最初の話", "二番目の話"):
            self.assertTrue(t.add(data, TODAY, "story", item)[1], item)
        self.assertFalse(t.add(data, TODAY, "story", long + "Dublin")[1])

    def test_after_rejection_runs(self):
        code, out, err = run(os.path.join(ROOT, "skills", "job-followup", "followup.py"), "--file",
                             os.path.join(ROOT, "tests", "fixtures", "pipeline.json"), "after-rejection",
                             "acme-junior-data-analyst")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("SAY NOTHING", out)

    def test_right_to_work_in_any_one_of_the_places(self):
        g = load("job-scout", "gates")
        may = g.work_places("Ireland,EU")
        for text, want in (("the UK or Ireland", "PASS"), ("the UK/EU", "PASS"), ("the UK, Switzerland, or Germany", "PASS"),
                           ("the UK", "FAIL"), ("the UK. We have offices in Ireland", "FAIL")):
            with self.subTest(text):
                rows, skip = g.blockers("You need the right to work in %s." % text, may)
                self.assertEqual((rows[0]["verdict"], bool(skip)), (want, want == "FAIL"))


if __name__ == "__main__":
    unittest.main()
