import unittest

from wq_alpha_agent.models import normalize_settings


class SettingsNormalizationTests(unittest.TestCase):
    def test_boolean_pasteurization_becomes_brain_choice(self):
        self.assertEqual(normalize_settings({"pasteurization": True})["pasteurization"], "ON")
        self.assertEqual(normalize_settings({"pasteurization": False})["pasteurization"], "OFF")

    def test_boolean_nan_handling_becomes_brain_choice(self):
        self.assertEqual(normalize_settings({"nanHandling": True})["nanHandling"], "ON")
        self.assertEqual(normalize_settings({"nanHandling": False})["nanHandling"], "OFF")

    def test_string_boolean_spellings_become_brain_choice(self):
        self.assertEqual(normalize_settings({"pasteurization": "True"})["pasteurization"], "ON")
        self.assertEqual(normalize_settings({"nanHandling": "false"})["nanHandling"], "OFF")

    def test_existing_enum_and_default_settings_are_preserved(self):
        result = normalize_settings({"neutralization": "sector"})
        self.assertEqual(result["neutralization"], "SECTOR")
        self.assertEqual(result["pasteurization"], "ON")
        self.assertIs(result["visualization"], False)


if __name__ == "__main__":
    unittest.main()
