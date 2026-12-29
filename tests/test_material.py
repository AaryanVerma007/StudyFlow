import unittest

from studyflow.demo import sample_pdf
from studyflow.material import deadline, generate, read_pdf, suggestions


class MaterialTests(unittest.TestCase):
    def test_pdf_words_extracted_on_separate_lines(self):
        raw = "Cloud computing is the delivery of computing resources over a network ."
        doc = dict(_id="cloud", name="assignment.pdf", pages=["\n\n".join(raw.split())])
        items = generate([doc], "cloud computing")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["front"], "Cloud computing")
        self.assertEqual(items[0]["page"], 1)
        self.assertNotIn("\n", items[0]["answer"])

    def test_no_guesses(self):
        for text in ("Due Friday", "Essay due April 20", "Due 03/05/2028", "Quiz due 2028-02-31",
                     "Due 3 May 2028 or 5 May 2028", "Tentative: May 30, 2028"):
            with self.subTest(text=text):
                day, time, warning = deadline(text)
                self.assertFalse(day or time)
                self.assertTrue(warning)

    def test_dates_and_times(self):
        cases = {
            "Due August 4th, 2028 at 6:45 pm": ("2028-08-04", "18:45"),
            "Due 14/12/2029": ("2029-12-14", ""),
            "Due 2029-10-10 by 12 am": ("2029-10-10", "00:00"),
            "Due 23 Jun 2028 at 14:30": ("2028-06-23", "14:30"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(deadline(text)[:2], expected)

    def test_multiline_and_repeated_titles(self):
        rows = suggestions(["Project report\nDue July 20, 2030", "Project report - due July 22, 2030"])
        self.assertEqual([row["page"] for row in rows], [1, 2])
        self.assertTrue(all(row["warning"] and not row["due"] for row in rows))

    def test_sample_handout(self):
        pages = read_pdf(sample_pdf())
        proposals = suggestions(pages)
        self.assertEqual([p["title"] for p in proposals],
                         ["Graph Traversal Assignment", "Networks Quiz", "Routing Project"])
        self.assertEqual(proposals[0]["time"], "17:00")
        self.assertFalse(proposals[-1]["due"])
        doc = {"_id": "test", "name": "notes.pdf", "pages": pages}
        items = generate([doc], "")
        self.assertEqual(len(items), 5)
        self.assertEqual(items[0]["front"], "A graph")
        self.assertFalse(generate([doc], "music"))
        self.assertTrue(all(len(i["hints"]) == 2 for i in items))
        self.assertTrue(all(i["explanation"] in " ".join(pages[0].splitlines()) for i in items))

    def test_invalid_upload(self):
        for content in (b"", b"text"):
            with self.assertRaises(ValueError):
                read_pdf(content)
        with self.assertLogs("pypdf", level="WARNING"), self.assertRaises(ValueError):
            read_pdf(b"%PDF-1.7 broken")

    def test_glossary_and_release_date(self):
        doc = dict(_id="terms", name="glossary.pdf", pages=[
            "Refraction: A change in the direction of a wave\nFrequency: The number of cycles per second"])
        self.assertEqual([x["front"] for x in generate([doc], "")], ["Refraction", "Frequency"])
        self.assertEqual(deadline("Assignment posted 2028-11-01")[0], "")
        self.assertEqual(deadline("Due July 12, 2028 at 4 PM EST")[1], "")
