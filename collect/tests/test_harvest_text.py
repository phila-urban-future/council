"""Which items are read from an attached PDF, and which PDF."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import harvest_text as h  # noqa: E402


class PdfFallback(unittest.TestCase):
    def test_placeholders_are_not_text(self):
        for junk in ("", "0608410.doc", "Title\n\nSuper test title\n\nBody\n\nTest o the body",
                     ".;;;.;;;.;;;", "<!--\nspan.st1 { font-family: Times New Roman; }\n-->\n"):
            self.assertTrue(h.is_placeholder(junk), junk)

    def test_a_one_sentence_resolution_is_text(self):
        self.assertFalse(h.is_placeholder(
            "Title\n\nAppointing Paul Levy to the Board of Directors of the Center City District.\n\nBody\n\n"
            "RESOLVED, THAT THE COUNCIL OF THE CITY OF PHILADELPHIA, Does hereby appoint Paul Levy to the "
            "Board of Directors of the Center City District."))

    def test_best_pdf_prefers_certified_then_signed_then_filed(self):
        filed, signed, cert, other = ({"name": n, "url": n} for n in (
            "Bill No. 06085400.pdf", "Signature17005800.pdf", "CertifiedCopy06085400.pdf", "Exhibit A.pdf"))
        self.assertIs(h._best_pdf([filed, other, signed, cert]), cert)
        self.assertIs(h._best_pdf([other, filed, signed]), signed)
        self.assertIs(h._best_pdf([other, filed]), filed)
        self.assertIs(h._best_pdf([other]), None)


if __name__ == "__main__":
    unittest.main()
