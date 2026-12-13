import json
import unittest

import test_checker  # noqa: F401  (puts src on the path)

from chemintel import store
from chemintel.ingest import gdelt


def reply(*titles, link="https://example.com/a"):
    return json.dumps({"articles": [
        {"title": t, "url": link, "seendate": "20261201T101500Z", "domain": "example.com"}
        for t in titles]}).encode()


class NewsTests(unittest.TestCase):
    def test_tags_explain_themselves(self):
        item = gdelt.parse(reply("Fire halts methanol plant in China"))[0]
        self.assertEqual(item["chemicals"], ["methanol"])
        self.assertEqual(item["countries"], ["China"])
        self.assertIn("supply disruption", item["events"])
        self.assertIn("fire", item["why"])

    def test_words_are_matched_whole(self):
        item = gdelt.parse(reply("Methanol warning issued by university"))[0]
        self.assertEqual((item["events"], item["relevance"]), ([], "uncertain"))

    def test_unrelated_duplicate_and_unsafe_items_are_dropped(self):
        self.assertEqual(gdelt.parse(reply("Oil rises")), [])
        self.assertEqual(len(gdelt.parse(reply("Soda ash prices up", "Soda ash: prices up!"))), 1)
        self.assertEqual(gdelt.parse(reply("Soda ash prices up", link="javascript:x")), [])

    def test_plain_text_error_is_reported(self):
        with self.assertRaises(ValueError):
            gdelt.parse(b"Please limit requests")

    def test_manual_headline_is_marked_and_validated(self):
        item = gdelt.manual_item("Plant shutdown in Oman", "https://example.com/x",
                                 "2026-12-01", "methanol", "Asha")
        self.assertEqual((item["chemicals"], item["entered_by"]), (["methanol"], "Asha"))
        self.assertEqual((item["events"], item["countries"]), (["supply disruption"], ["Oman"]))
        with self.assertRaises(ValueError):
            gdelt.manual_item("x", "example.com", "2026-12-01", "methanol", "Asha")

    def test_stored_once(self):
        db = store.connect(":memory:")
        self.addCleanup(db.close)
        items = gdelt.parse(reply("Soda ash prices up"))
        self.assertEqual((store.add_news(db, items), store.add_news(db, items)), (1, 0))
        self.assertEqual(len(store.news(db)), 1)
        db.verify()


if __name__ == "__main__":
    unittest.main()
