import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import harvest_versions as v  # noqa: E402

TEXT = "The Council of the City of Philadelphia hereby ordains that the Code is amended. " * 3


def page(selected, versions=("0", "1"), text=TEXT):
    opts = "".join(f'<option {"selected=" + chr(34) + "selected" + chr(34) + " " if x == selected else ""}value="{x}">{x}</option>' for x in versions)
    return (f'<input type="hidden" name="__VIEWSTATE" value="a&amp;b"/><input type="text" name="q" value="x"/>'
            f'<select id="ctl00_ContentPlaceHolder1_lstVersion2">{opts}</select>'
            f'<div id="ctl00_ContentPlaceHolder1_divText"><p>{text} <i>new {selected}</i></p></div>')


def rec(**kw):
    return {"file_number": "260690-A", "url": "https://x", "source": "web_full_text", "version": "1", "versions": ["0", "1"], **kw}


class Versions(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        for m, k in ((v, "OUT_DIR"), (v.ht, "OUT_DIR")):
            p = mock.patch.object(m, k, Path(self.dir.name) / m.__name__)
            p.start()
            self.addCleanup(p.stop)
            getattr(m, k).mkdir()

    def test_wanted(self):
        self.assertEqual(v.wanted(rec()), ["0"])
        self.assertEqual(v.wanted(rec(versions=["0"], version="0")), [])
        # The certified copy was stored, so the page's own version is held nowhere.
        self.assertEqual(v.wanted(rec(source="certified_copy_pdf")), ["0", "1"])
        v.write({"file_number": "260690-A", "version": "0"})
        self.assertEqual(v.wanted(rec()), [])

    def test_hidden_fields_only(self):
        self.assertEqual(v.form_fields(page("1")), {"__VIEWSTATE": "a&b"})

    def test_record_keeps_markup_and_checks_the_version(self):
        r = v.to_record(rec(), "0", page("0"))
        self.assertIn("{+new 0+}", r["markup"])
        with self.assertRaises(ValueError):
            v.to_record(rec(), "0", page("1"))
        self.assertEqual(v.to_record(rec(), "0", page("0", text="none"))["markup"], "")

    def test_run_saves_once_newest_first_and_never_a_wrong_version(self):
        for r in (rec(), rec(file_number="250001")):
            v.ht.out_path(r["file_number"]).write_text(v.json.dumps(r))
        asked = []
        with mock.patch.object(v.ht, "fetch", side_effect=lambda u: page("1")), \
                mock.patch.object(v, "choose", side_effect=lambda u, f, x: asked.append(x) or page(x)):
            self.assertEqual(v.main(["--limit", "1"]), 0)
            self.assertEqual([p.name for p in v.OUT_DIR.iterdir()], ["260690-A.v0.json"])
            v.main(["--since", "2026"])
            self.assertEqual(asked, ["0"])
            v.main([])
            v.main([])
        self.assertEqual(asked, ["0", "0"])
        self.assertEqual(len(list(v.OUT_DIR.iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
