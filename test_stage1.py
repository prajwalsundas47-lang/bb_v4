import os, tempfile, unittest
os.environ["ANDROID_PRIVATE"] = tempfile.mkdtemp()
import storage
from calculator import calculate
from nlp import get_intent
from settings import set_setting, get_setting, SETTINGS_FILE


class Stage1(unittest.TestCase):
    def test_damaged_settings_recover(self):
        set_setting("a", "1"); set_setting("b", "2")
        open(SETTINGS_FILE, "w").write("{broken")
        self.assertEqual(get_setting("a"), "1")

    def test_calculator(self):
        self.assertEqual(calculate("2x(3+4)"), "14")
        self.assertEqual(calculate("9**9**9**9"), "Invalid calculation.")

    def test_intents(self):
        for text in ("what is the world record", "open times of india", "my commute"):
            self.assertNotIn(get_intent(text), ("start_recording", "time", "mute"), text)
        for text, want in (("record my screen", "start_recording"), ("start screen recording", "start_recording"),
                           ("stop recording", "stop_recording"), ("what time is it", "time"), ("hey", "greeting")):
            self.assertEqual(get_intent(text), want, text)


if __name__ == "__main__":
    unittest.main()
