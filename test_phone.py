import datetime as dt
import os
import tempfile
import unittest

os.environ.setdefault("ANDROID_PRIVATE", tempfile.mkdtemp())
import phone
import reach

NOW = dt.datetime(2027, 1, 2, 12, 0)  # a Saturday


class Phone(unittest.TestCase):
    def test_dates(self):
        when, what = phone.parse_when("tomorrow at 7 pm to study", NOW)
        self.assertEqual((when, what), (dt.datetime(2027, 1, 3, 19, 0), "study"))
        self.assertEqual(phone.parse_when("to call Ram on monday at 9:30 am", NOW),
                         (dt.datetime(2027, 1, 4, 9, 30), "call Ram"))
        self.assertEqual(phone.parse_when("on 1 january at 18:00", NOW)[0].year, 2028)
        for bad in ("tomorrow at 7", "on 30 february at 5 pm", "at 5 pm", "today at 25:00"):
            self.assertIsNone(phone.parse_when(bad, NOW), bad)

    def test_routing(self):
        self.assertEqual(phone.handle("search momo recipe")[0], "ai")
        self.assertEqual(phone.handle("convert 100 usd to npr")[0], "job")
        for other in ("search chats for momo", "convert 10 km to miles", "remind me at 7 pm to study",
                      "torch on", "what is the news value of x", "call Ram"):
            self.assertIsNone(phone.handle(other), other)

    def test_today_reminder_unchanged(self):
        self.assertIsNone(phone.handle("remind me today at 7 pm to study"))

    def test_backup_ai(self):
        import io, urllib.error
        from unittest import mock
        import ai, providers
        from settings import set_setting
        set_setting("gemini_api_key", "x")
        set_setting("anthropic_api_key", "y")

        def fake(name, path, body):
            if name == "gemini":
                raise urllib.error.HTTPError("u", 429, "limit", {}, io.BytesIO())
            return {"content": [{"type": "text", "text": "hello"}]}

        with mock.patch.object(providers, "request", fake):
            self.assertEqual(ai.think("hi"), "hello (backup: anthropic)")
        set_setting("gemini_api_key", "")
        set_setting("anthropic_api_key", "")

    def test_events(self):
        self.assertEqual(phone.events((21, False, False), (20, False, True)), ["low battery", "headphones"])
        self.assertEqual(phone.events((20, False, False), (19, False, False)), [])

    def test_parsers(self):
        raw = 'data: {"result": {"content": [{"type": "text", "text": "hi"}]}}'
        self.assertEqual(reach.parse_exa(raw), "hi")
        self.assertRaises(ValueError, reach.parse_exa, '{"error": {}}')
        self.assertEqual(reach.parse_news("<r><item><title>A</title></item></r>"), ["A"])
        self.assertRaises(ValueError, reach.read_page, "http://192.168.1.1/")

    def test_nepali(self):
        self.assertEqual(phone.nepali("टर्च बाल"), "torch on")
        self.assertEqual(phone.nepali("hello"), "hello")


if __name__ == "__main__":
    unittest.main()
