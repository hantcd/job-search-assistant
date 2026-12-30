"""Claims with no plain digit, or a digit borrowed from another fact, used to pass the truth check."""

import unittest

from _load import load

EVIDENCE = """# Evidence
- Connect 4 Payments, Sales Agent, Sept 2024 to present: signed 180 merchants, helped the team onboard taxi drivers
- Dojo: SDR internship, June 2025 to August 2025, 40 calls a day, ranked 3rd of 25
- BA Business, Trinity College Dublin, 2:1, 2025
- Basic SQL from a college module
- Revenue up 12% in the pilot area
"""


class TruthGaps(unittest.TestCase):
    t = load("job-cv", "truth_check")

    def check(self, draft):
        fails, warns = self.t.check(draft, [EVIDENCE])
        return fails, [w for w in warns if not w.startswith("new word")]

    def test_invented_numbers_and_ranks_fail(self):
        for d in ("Signed two hundred merchants at Connect 4 Payments.", "Led a team of twenty agents onboarding taxi drivers.",
                  "Ranked 1st of 25 at Dojo.", "Ranked first of 25 at Dojo.", "Revenue rose thirty per cent in the pilot area."):
            with self.subTest(d):
                self.assertTrue(self.check(d)[0])

    def test_stretched_claims_are_questioned(self):
        for d in ("Doubled revenue in the pilot area.", "Top performer at Dojo.", "Signed 180+ merchants.",
                  "Signed over 180 merchants.", "First-class degree in Business, Trinity College Dublin.", "Expert in SQL.",
                  "Generated €180 in revenue.", "Booked 25 meetings a week for the closers.", "Dozens of new clients at Dojo."):
            with self.subTest(d):
                self.assertTrue(self.check(d)[1])

    def test_true_statements_pass(self):
        for d in ("Signed one hundred and eighty merchants at Connect 4 Payments.", "Ranked third of 25 at Dojo.",
                  "Made forty calls a day at Dojo.", "Revenue rose twelve per cent in the pilot area.",
                  "One of the first things I learned was to listen for two minutes.",
                  "I'm in my second year of sales and want to work in Dublin.", "BA Business, Trinity College Dublin, 2025"):
            with self.subTest(d):
                self.assertEqual(self.check(d), ([], []))

    def test_edges(self):
        self.assertTrue(self.check("Led ten people at Dojo.")[0])
        self.assertEqual(self.check("Worked nine to five at Dojo.")[0], [])
        more = EVIDENCE.replace("signed 180", "signed over 180")
        self.assertFalse(any("not more" in w for w in self.t.check("Signed over 180 merchants.", [more])[1]))
        fixed = "Data Scientist -> Data Analyst"
        self.assertTrue(self.t.corrections_back("Data Scientist at Dojo", fixed))
        self.assertEqual(self.t.corrections_back("Basic SQL (advanced queries)", "SQL -> Basic SQL"), [])


if __name__ == "__main__":
    unittest.main()
