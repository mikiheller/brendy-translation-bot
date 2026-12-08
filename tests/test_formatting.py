"""Formatting regressions; no credentials, model calls or Slack sends."""

import json
import sys
import types
import unittest
from unittest.mock import Mock, patch

from api import slack


class TranslationFormattingTests(unittest.TestCase):
    def translate(self, source, translations, language="en"):
        client = Mock()
        client.chat.completions.create.return_value.choices = [
            types.SimpleNamespace(message=types.SimpleNamespace(content=json.dumps({
                "original_language": language, "translations": translations,
            })))
        ]
        with patch.object(slack, "get_openai_client", return_value=client):
            result = slack.detect_and_translate(source)
        self.assertEqual(client.chat.completions.create.call_count, 1)
        payload = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
        return result, json.loads(payload)["lines"]

    def test_paragraphs_and_repeated_blank_lines(self):
        result, lines = self.translate("First paragraph.\n\nSecond paragraph.\n\n\nLast.",
                                       ["Primer párrafo.", "Segundo párrafo.", "Último."])
        self.assertEqual(lines, ["First paragraph.", "Second paragraph.", "Last."])
        self.assertEqual(result["translation"], "Primer párrafo.\n\nSegundo párrafo.\n\n\nÚltimo.")

    def test_seven_bullets_keep_seven_lines_in_slack_payload(self):
        source = "\n".join(f"• Task {i}." for i in range(1, 8))
        result, lines = self.translate(source, [f"Tarea {i}." for i in range(1, 8)])
        self.assertEqual(lines, [f"Task {i}." for i in range(1, 8)])
        expected = "\n".join(f"• Tarea {i}." for i in range(1, 8))
        client = Mock()
        errors = types.ModuleType("slack_sdk.errors")
        errors.SlackApiError = type("SlackApiError", (Exception,), {})
        with patch.dict(sys.modules, {"slack_sdk.errors": errors}), \
             patch.object(slack, "get_slack_client", return_value=client):
            slack.post_translation("test-channel", "123.456", result["translation"], "en")
        client.chat_postMessage.assert_called_once_with(
            channel="test-channel", thread_ts="123.456", text="✨ " + expected)

    def test_mixed_list_markers_indent_and_spacing(self):
        source = "Instructions:\n\n  - First  \n\t• Second\n3. Third\n4) Fourth\n+ Fifth"
        result, lines = self.translate(source, ["Instrucciones:", "Uno", "Dos", "Tres", "Cuatro", "Cinco"])
        self.assertEqual(lines, ["Instructions:", "First", "Second", "Third", "Fourth", "Fifth"])
        self.assertEqual(result["translation"], "Instrucciones:\n\n  - Uno  \n\t• Dos\n3. Tres\n4) Cuatro\n+ Cinco")

    def test_crlf_blank_space_and_trailing_newline(self):
        result, _ = self.translate("\r\nHello\r\n \t\r\nBye\r\n", ["Hola", "Adiós"])
        self.assertEqual(result["translation"], "\r\nHola\r\n \t\r\nAdiós\r\n")

    def test_spanish_to_english_and_inline_content(self):
        result, _ = self.translate("*Hola* <@U123>\n<https://example.com|Lee aquí> 🙂",
                                   ["*Hello* <@U123>", "<https://example.com|Read here> 🙂"], "es")
        self.assertEqual(result, {"original_language": "es", "translation":
                                 "*Hello* <@U123>\n<https://example.com|Read here> 🙂"})

    def test_emoji_line_in_translatable_message(self):
        result, _ = self.translate("Hello\n\n🙂\n!", ["Hola", "🙂", "!"])
        self.assertEqual(result["translation"], "Hola\n\n🙂\n!")

    def test_unknown_message_skips_translation(self):
        result, _ = self.translate("🙂\n!", None, "unknown")
        self.assertIsNone(result["translation"])

    def test_blank_message_does_not_call_model(self):
        with patch.object(slack, "get_openai_client") as client:
            self.assertIsNone(slack.detect_and_translate(" \n\t\n")["translation"])
        client.assert_not_called()

    def test_single_line_still_translates(self):
        result, _ = self.translate("Hello there!", ["¡Hola!"])
        self.assertEqual(result["translation"], "¡Hola!")

    def test_malformed_or_flattened_output_is_rejected(self):
        for output in (["Uno y dos"], ["Uno", None], ["Uno", ""],
                       ["Uno\nDos", "Tres"], ["Uno", "Dos\rTres"], "Uno Dos"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                self.translate("One\nTwo", output)

    def test_handler_does_not_post_invalid_output(self):
        with patch.object(slack, "detect_and_translate", side_effect=ValueError("Invalid layout")), \
             patch.object(slack, "post_translation") as post, patch("builtins.print"):
            slack.handle_message_event({"text": "One\nTwo", "channel": "test", "ts": "123.456"})
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
