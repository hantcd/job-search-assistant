"""Which form questions only the person answers, and which field each saved answer may go in."""

import unittest

from _load import load

YOU = """Are you entitled to work in the UK?|Do you have permission to work in Ireland?
Are you legally allowed to work in the United States?|Work authorization status|Do you have the right to live and work in Ireland?
Do you now or will you in future require immigration support?|Are you a US citizen?|What type of employment permit do you hold?
What are your salary requirements?|Minimum salary|What is your desired compensation?|Remuneration expectations|Day rate
OTE expectations|What is your current base?|Are you Hispanic/Latino?|Do you identify as LGBTQ+?|Are you neurodivergent?
Do you have caring responsibilities?|What is your racial background?|Are you over 18?
Do you require any reasonable adjustments?|Do you need any accommodations for the interview?
Have you ever been dismissed from a job?|Are you subject to a non-compete agreement?|Do you have any conflicts of interest?
Do you have a family member working here?|Do you hold a security clearance?|PPS number|National Insurance number
Social Security Number|Passport number|Bank account details|I understand that my data will be stored""".replace("\n", "|").split("|")
NOT_YOU = """First name|Email|Phone|City|LinkedIn URL|University|Which languages do you speak?|Notice period
When can you start?|How did you hear about us?|Current company|Years of experience with SQL|Why Stripe?
Tell us about a project you are proud of|Describe your experience with accessibility|Languages
Do you have experience managing data pipelines?|Describe a time you managed a package of work
Tell us about your experience with payments and exchange rates|Percentage of quota achieved
Which stage are you at in your studies?|Tell us about a time you improved a health product
Message to the hiring manager|What marketing tools have you used?|Are you able to work from our Dublin office?|How many people have you managed?""".replace("\n", "|").split("|")


def rows(**kw):
    return [{"label": k.replace("_", " "), "answer": v} for k, v in kw.items()]


class Questions(unittest.TestCase):
    a = load("job-apply", "answers")

    def test_only_the_person_answers(self):
        for q in YOU:
            with self.subTest(q):
                self.assertEqual(self.a.classify(q), "YOU")

    def test_ordinary_questions_are_not_handed_back(self):
        for q in NOT_YOU:
            with self.subTest(q):
                self.assertNotEqual(self.a.classify(q), "YOU")

    def test_saved_answers(self):
        bank = [{"question": q, "answer": x, "reuse": True} for q, x in (
            ("What is your notice period?", "4 weeks"), ("What salary do you expect?", "40k"),
            ("Are you entitled to work in Ireland?", "Yes"), ("Name", "Aoife"), ("How did you hear about us?", "Website"))]
        got = lambda q: (self.a.bank_answer(q, bank) or {}).get("answer")  # noqa: E731
        self.assertEqual(got("Notice period"), "4 weeks")
        self.assertEqual(got("How did you hear about this job?"), "Website")
        for q in ("Are you entitled to work in the UK?", "Are you entitled to work in Ireland?", "Company name",
                  "Name of your referee", "Notice of data processing period"):
            with self.subTest(q):
                self.assertIsNone(got(q))

    def test_an_answer_not_marked_for_reuse_stays_private(self):
        q = "What is your notice period?"
        self.assertIsNone(self.a.bank_answer(q, [{"question": q, "answer": "4 weeks"}]))
        self.assertIsNone(self.a.bank_answer("Work arrangements", [{"question": "Work visa arrangements", "answer": "x", "reuse": True}]))

    def test_an_answer_that_exactly_fits_is_fine(self):
        fits = lambda n: self.a.lengths([{"label": "q", "answer": "x" * n, "max_length": 255}])  # noqa: E731
        self.assertEqual((fits(255), len(fits(256))), ([], 1))


class Fields(unittest.TestCase):
    f = load("job-apply", "apply_form")
    ANSWERS = rows(Name="Aoife Byrne", City="Dublin", Phone="+353 1", Email="a@b.ie", State="Leinster",
                   Website="aoife.ie", Location="Dublin", LinkedIn="in/aoife", Notice_period="4 weeks")

    def got(self, label, answers=None):
        return (self.f.match(label, answers or self.ANSWERS) or {}).get("answer")

    def test_same_question_other_words(self):
        for label, want in (("Email address *", "a@b.ie"), ("Phone (mobile)", "+353 1"), ("LinkedIn profile URL", "in/aoife"),
                            ("Location (City)", "Dublin"), ("What is your notice period?", "4 weeks")):
            with self.subTest(label):
                self.assertEqual(self.got(label), want)

    def test_someone_elses_details_stay_empty(self):
        for label in ("Current company name", "Name of referrer", "Username", "Ethnicity", "Capacity", "Personal statement",
                      "Manager's email address", "Preferred name", "Emergency contact name", "Relocation needed?",
                      "How did you hear about us (website, friend)?"):
            with self.subTest(label):
                self.assertIsNone(self.got(label))

    def test_sensitive_questions_need_the_exact_wording(self):
        saved = rows(**{"Are you authorised to work in Ireland?": "Yes"})
        self.assertEqual(self.got("Are you authorised to work in Ireland? *", saved), "Yes")
        self.assertIsNone(self.got("Are you authorised to work in Ireland without sponsorship?", saved))

    def test_two_different_near_answers_leave_it_empty(self):
        self.assertIsNone(self.got("Phone number", [{"label": "Phone (home)", "answer": "1"}, {"label": "Phone", "answer": "2"},
                                                    {"label": "number", "answer": "3"}]))


if __name__ == "__main__":
    unittest.main()
