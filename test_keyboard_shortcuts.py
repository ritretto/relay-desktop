import unittest
from types import SimpleNamespace as Event
from unittest.mock import Mock
from keyboard_shortcuts import action_for, handle_edit_shortcut, install_windows_shortcuts

class ShortcutTests(unittest.TestCase):
    def test_windows_keycodes_ignore_current_layout(self):
        for code, keysym, action, virtual in (
            (67, "Cyrillic_es", "copy", "<<Copy>>"),
            (86, "Cyrillic_em", "paste", "<<Paste>>"),
            (88, "Cyrillic_che", "cut", "<<Cut>>"),
        ):
            widget = Mock()
            event = Event(keycode=code, keysym=keysym, state=4, widget=widget)
            self.assertEqual(action_for(event), action)
            self.assertEqual(handle_edit_shortcut(event), "break")
            widget.event_generate.assert_called_once_with(virtual)

    def test_cyrillic_keysym_fallback(self):
        for keysym, action in (("Cyrillic_ES", "copy"), ("Cyrillic_EM", "paste"),
                               ("Cyrillic_CHE", "cut"), ("Cyrillic_EF", "select_all")):
            self.assertEqual(action_for(Event(keycode=0, keysym=keysym, state=4)), action)

    def test_select_all_for_entry_and_log(self):
        for cls in ("Entry", "TEntry", "Text"):
            widget = Mock()
            widget.winfo_class.return_value = cls
            evt = Event(keycode=65, keysym="Cyrillic_ef", state=4, widget=widget)
            self.assertEqual(handle_edit_shortcut(evt), "break")
            if cls == "Text":
                widget.tag_add.assert_called_once_with("sel", "1.0", "end-1c")
            else:
                widget.selection_range.assert_called_once_with(0, "end")

    def test_unrelated_shortcuts_are_not_consumed(self):
        for keycode, keysym, state in ((70, "f", 4), (67, "c", 5), (86, "v", 0x20004)):
            widget = Mock()
            self.assertIsNone(handle_edit_shortcut(Event(keycode=keycode, keysym=keysym,
                                                       state=state, widget=widget)))
            self.assertEqual(widget.mock_calls, [])

    def test_class_bindings_cover_modal_entries(self):
        root = Mock()
        install_windows_shortcuts(root, "win32")
        self.assertEqual([call.args[0] for call in root.bind_class.call_args_list],
                         ["Entry", "TEntry", "Text"])
        root.reset_mock()
        install_windows_shortcuts(root, "linux")
        root.bind_class.assert_not_called()
