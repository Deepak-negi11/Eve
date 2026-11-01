import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.keyboard_shortcuts import ShortcutDispatcher, shortcut_key


def key(name=None, char=None, vk=None):
    return SimpleNamespace(name=name, char=char, vk=vk)


class KeyboardShortcutTests(unittest.TestCase):
    def test_mac_option_symbols_and_dead_keys_match_physical_keys(self):
        for char, vk, expected in [('œ', 12, 'q'), (None, 14, 'e'), ('“', 33, '['), ('¡', 18, '1')]:
            with self.subTest(expected=expected):
                callback = Mock(return_value=False)
                dispatcher = ShortcutDispatcher({f'<alt>+{expected}': callback}, is_macos=True)
                dispatcher.press(key(name='alt_r'))
                self.assertIsNone(dispatcher.press(key(char=char, vk=vk)))
                callback.assert_called_once_with()

    def test_windows_uses_character_instead_of_mac_virtual_code(self):
        self.assertEqual(shortcut_key(key(char='Q', vk=81)), 'q')
        self.assertEqual(shortcut_key(key(char='M', vk=46)), 'm')

    def test_repeat_does_not_toggle_twice_and_release_allows_next_press(self):
        callback = Mock()
        dispatcher = ShortcutDispatcher({'<alt>+m': callback}, is_macos=True)
        dispatcher.press(key(name='alt_l'))
        dispatcher.press(key(char='µ', vk=46))
        dispatcher.press(key(char='µ', vk=46))
        callback.assert_called_once()
        dispatcher.release(key(char='m', vk=46))
        dispatcher.press(key(char='µ', vk=46))
        self.assertEqual(callback.call_count, 2)

    def test_shift_shortcut_does_not_also_capture_screenshot(self):
        screenshot, stealth = Mock(), Mock()
        dispatcher = ShortcutDispatcher({'<alt>+s': screenshot, '<alt>+<shift>+s': stealth})
        dispatcher.press(key(name='alt_l'))
        dispatcher.press(key(name='shift_r'))
        dispatcher.press(key(char='S'))
        screenshot.assert_not_called()
        stealth.assert_called_once()

    def test_command_option_does_not_trigger_plain_option_shortcut(self):
        callback = Mock()
        dispatcher = ShortcutDispatcher({'<alt>+q': callback}, is_macos=True)
        for event in [key(name='cmd_l'), key(name='alt_l'), key(char='œ', vk=12)]:
            dispatcher.press(event)
        callback.assert_not_called()

    def test_release_notifies_scroll_handler_when_option_released_first(self):
        on_release = Mock()
        callback = Mock()
        dispatcher = ShortcutDispatcher({'<alt>+<up>': callback}, on_release=on_release)
        dispatcher.press(key(name='alt_r'))
        dispatcher.press(key(name='up'))
        dispatcher.release(key(name='alt_r'))
        callback.assert_called_once()
        on_release.assert_called_once_with('alt')
        self.assertNotIn('alt', dispatcher.pressed)

    def test_unknown_key_does_not_stop_listener(self):
        dispatcher = ShortcutDispatcher({})
        self.assertIsNone(dispatcher.press(None))
        self.assertIsNone(dispatcher.release(None))


if __name__ == '__main__':
    unittest.main()
