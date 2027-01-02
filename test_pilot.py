import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("ANDROID_PRIVATE", tempfile.mkdtemp())
import pilot


class Pilot(unittest.TestCase):
    def test_guards(self):
        for name in ("com.f1soft.esewa", "Nabil Bank", "com.android.settings", "com.khalti"):
            self.assertTrue(pilot.blocked(name), name)
        self.assertFalse(pilot.blocked("com.google.android.youtube"))
        for label in ("Send", "Delete chat", "Pay now", "पठाउनुहोस्"):
            self.assertTrue(pilot.RISKY.search(label), label)
        self.assertFalse(pilot.RISKY.search("Search"))

    def test_risky_tap_waits(self):
        with mock.patch.object(pilot, "_tap") as tap:
            question = pilot._step({"do": "tap", "n": 0}, [("Send", "Button", 1, 1)])
        tap.assert_not_called()
        self.assertIn("Send", question)
        self.assertEqual(pilot.handle("no"), "Stopped.")

    def test_ask_uses_selected_model(self):
        with mock.patch.object(pilot.providers, "active", return_value=("gemini", "m1")), \
                mock.patch.object(pilot.providers, "request", return_value={
                    "choices": [{"message": {"content": "ok"}}]}) as request:
            self.assertEqual(pilot._ask("hi"), "ok")
        self.assertEqual(request.call_args[0][2]["model"], "m1")

    def test_background_threads_detach(self):
        import sys
        from bb_notify import in_background
        fake = mock.Mock()

        def fail():
            raise ValueError("x")

        with mock.patch.dict(sys.modules, {"jnius": fake}), mock.patch("threading.excepthook"):
            for job in (lambda: None, fail):
                in_background(job).join()
        self.assertEqual(fake.detach.call_count, 2)

    def test_actions(self):
        self.assertEqual(pilot.parse_action('```json\n{"do":"back"}\n```'), {"do": "back"})
        self.assertRaises(ValueError, pilot.parse_action, '{"do":"shell"}')
        for other in ("yes", "stop", "open youtube", "do not disturb on"):
            self.assertIsNone(pilot.handle(other), other)

    def test_whole_task(self):
        replies = iter(['{"do":"tap","n":0}', '{"do":"done","say":"finished"}'])
        said = []
        with mock.patch.object(pilot, "_service") as service, \
                mock.patch.object(pilot, "_screen", return_value=[("Search", "Button", 5, 6)]), \
                mock.patch.object(pilot, "_ask", lambda p: next(replies)), \
                mock.patch.object(pilot.time, "sleep"), \
                mock.patch.object(pilot, "notify", said.append):
            service.return_value.currentApp.return_value = "com.example"
            pilot._job.update(on=True, history=[], task="x")
            pilot._loop(pilot._job["run"])
        service.return_value.tapAt.assert_called_once_with(5, 6)
        self.assertEqual(said, ["finished"])


if __name__ == "__main__":
    unittest.main()
