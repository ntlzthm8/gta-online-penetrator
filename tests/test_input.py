"""Verify input control without sending real keyboard events."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import PenetratorBot as bot


class InputTests(unittest.TestCase):
    def test_key_duration_starts_after_capture_and_dispatch(self):
        state=SimpleNamespace(active=True,hwnd=123,pressed=None,key_up_at=0.)
        with patch.object(bot,"foreground",return_value=(123,"GTA")), \
             patch.object(bot,"send_key") as send, \
             patch.object(bot.time,"monotonic",return_value=100.25):
            self.assertTrue(bot.App.press(state,"SPACE",100.,45))
            self.assertAlmostEqual(state.key_up_at,100.295)
            send.assert_called_once_with("SPACE")

    def test_no_input_if_focus_changed(self):
        state=SimpleNamespace(active=True,hwnd=123,pressed=None,key_up_at=0.)
        with patch.object(bot,"foreground",return_value=(456,"Other")), \
             patch.object(bot,"send_key") as send:
            self.assertFalse(bot.App.press(state,"A",100.,52))
            send.assert_not_called()

    def test_release_pressed_key(self):
        state=SimpleNamespace(pressed="D")
        with patch.object(bot,"send_key") as send:
            bot.App.release(state)
            self.assertIsNone(state.pressed)
            send.assert_called_once_with("D",True)


if __name__=="__main__":
    unittest.main()
