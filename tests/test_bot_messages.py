import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("slack_handler", Path(__file__).parents[1] / "api" / "slack.py")
slack_handler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slack_handler)


class BotMessageTests(unittest.TestCase):
    def setUp(self):
        slack_handler._translator_bot_identity = {"B_TRANSLATOR", "U_TRANSLATOR"}

    def test_accepts_instinct_bot_in_brendy_group(self):
        event = {"subtype": "bot_message", "bot_id": "B_INSTINCT", "channel": "C0AAA695CKC"}
        self.assertTrue(slack_handler.should_translate_message(event))

    def test_rejects_translator_own_reply_to_prevent_loop(self):
        event = {"subtype": "bot_message", "bot_id": "B_TRANSLATOR", "channel": "C0AAA695CKC"}
        self.assertFalse(slack_handler.should_translate_message(event))

    def test_rejects_other_bot_outside_target_group(self):
        event = {"subtype": "bot_message", "bot_id": "B_INSTINCT", "channel": "C_OTHER"}
        self.assertFalse(slack_handler.should_translate_message(event))

    def test_human_and_human_file_share_still_work(self):
        self.assertTrue(slack_handler.should_translate_message({"channel": "C_OTHER"}))
        self.assertTrue(slack_handler.should_translate_message({"channel": "C_OTHER", "subtype": "file_share"}))

    @patch.object(slack_handler, "post_translation")
    @patch.object(slack_handler, "detect_and_translate")
    def test_handler_runs_usual_pipeline_for_instinct_bot(self, translate, post):
        translate.return_value = {"original_language": "en", "translation": "Limpia el cuarto"}
        event = {
            "subtype": "bot_message", "bot_id": "B_INSTINCT", "channel": "C0AAA695CKC",
            "ts": "2.0", "text": "Please clean the playroom",
        }
        slack_handler.handle_message_event(event)
        translate.assert_called_once_with("Please clean the playroom", thread_context=[])
        post.assert_called_once_with(
            channel="C0AAA695CKC", thread_ts="2.0", translation="Limpia el cuarto", original_lang="en"
        )


if __name__ == "__main__":
    unittest.main()
