"""Checks for update_profile.py. Run with: python scripts/test_update_profile.py"""
import datetime as dt
import json
import re
import unittest
import xml.etree.ElementTree as ET

import update_profile as u

TODAY = dt.date(2026, 12, 26)
CFG = json.loads((u.ROOT / "profile.json").read_text(encoding="utf-8"))
ONE = {"username": "A", "chart_languages": ["Python"]}


def numbers(days, repos=()):
    return u.summarise({"days": days, "repos": list(repos), "repo_count": len(repos)}, ONE, TODAY)


class Numbers(unittest.TestCase):
    def test_streak_survives_a_day_that_is_not_over(self):
        s = numbers({"2026-12-25": 1, "2026-12-24": 2, "2026-01-01": 1})
        self.assertEqual((s["current"], s["longest"], s["all"]), (2, 2, 4))

    def test_future_days_are_ignored(self):
        self.assertEqual(numbers({"2026-12-27": 9})["all"], 0)

    def test_empty_account(self):
        s = numbers({})
        self.assertEqual((s["current"], s["longest"], s["langs"]), (0, 0, []))

    def test_profile_repository_is_left_out_of_languages(self):
        s = numbers({}, [{"name": "A", "stars": 0, "languages": {"Python": 999}},
                         {"name": "x", "stars": 0, "languages": {"Python": 30, "C": 10}}])
        self.assertEqual(s["langs"], [("Python", 75.0), ("Other", 25.0)])


class Images(unittest.TestCase):
    def test_every_image_is_valid_in_both_themes(self):
        busy = numbers({"2026-12-25": 40}, [{"name": "x", "stars": 0, "languages": {"Python": 1}}])
        for t in u.THEMES.values():
            made = [u.draw_header(CFG, t), u.draw_activity(busy, t, TODAY), u.draw_activity(numbers({}), t, TODAY)]
            for image in made + [u.CARDS[p["card"]](p, t) for p in CFG["projects"]]:
                ET.fromstring(image)

    def test_special_characters_are_escaped(self):
        ET.fromstring(u.draw_header({**CFG, "name": "A <b> & \"c\""}, u.THEMES["dark"]))


class Terminal(unittest.TestCase):
    def test_sessions_fit_and_end_with_the_answer(self):
        for run in json.loads((u.ROOT / "docs" / "terminal.json").read_text(encoding="utf-8"))["runs"]:
            lines = u.session(run)
            self.assertEqual((lines[0][0], lines[-1][0]), ("you", "answer"))
            self.assertLessEqual(max(len(text) for _, text in lines), 88)

    def test_no_api_key_is_published(self):
        key = re.compile(rb"AIza[\w-]{30}|\bAQ\.[\w-]{30}")
        for path in u.ROOT.rglob("*"):
            if path.is_file() and ".git" not in path.relative_to(u.ROOT).parts:
                self.assertIsNone(key.search(path.read_bytes()), path)


class Readme(unittest.TestCase):
    def feed(self, raw):
        keep, u.request = u.request, lambda *a, **k: raw
        try:
            return u.blog({"blog_feed": "https://example.com/feed"})
        finally:
            u.request = keep

    def test_feed_skips_unsafe_links(self):
        out = self.feed(b"<rss><item><title>Hi &lt;b&gt;</title><link>https://e.com/1</link></item>"
                        b"<item><title>bad</title><link>javascript:alert(1)</link></item></rss>")
        self.assertIn("Hi &lt;b&gt;", out)
        self.assertNotIn("javascript", out)

    def test_broken_feed_keeps_the_old_list(self):
        self.assertIsNone(self.feed(b"not a feed"))

    def test_blank_contacts_are_hidden(self):
        out = u.links({"website": "https://e.com", "contacts": [{"label": "Email", "url": ""}]})
        self.assertEqual(out, "[Portfolio](https://e.com)")

    def test_unsafe_contact_is_refused(self):
        with self.assertRaises(SystemExit):
            u.links({"website": "https://e.com", "contacts": [{"label": "X", "url": "javascript:1"}]})

    def test_activity_joins_events_and_pushes(self):
        event = {"type": "PushEvent", "repo": "A/x", "date": "2026-12-20", "action": ""}
        out = u.activity({"events": [event, event, {**event, "repo": "A/A"}],
                          "repos": [{"name": "x", "pushed": "2026-12-01"}, {"name": "z", "pushed": "2026-11-01"}]}, ONE)
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("Pushed to [x]", out)
        self.assertIn("Last pushed to [z]", out)

    def test_missing_marker_stops_the_run(self):
        with self.assertRaises(SystemExit):
            u.replace("no markers here", "TOP", "text")


if __name__ == "__main__":
    unittest.main()
