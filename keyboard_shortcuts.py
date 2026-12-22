"""Layout-independent Windows editing shortcuts for Tk input widgets."""
import sys

_KEYS = {65: "select_all", 67: "copy", 86: "paste", 88: "cut"}
_CYRILLIC = {
    "cyrillic_ef": "select_all",  # Ф, physical A
    "cyrillic_es": "copy",        # С, physical C
    "cyrillic_em": "paste",       # М, physical V
    "cyrillic_che": "cut",        # Ч, physical X
}
_EVENTS = {"copy": "<<Copy>>", "paste": "<<Paste>>", "cut": "<<Cut>>"}

def action_for(event):
    # Windows Tk keycodes are virtual-key codes; Cyrillic keysyms are a fallback.
    # Do not intercept Shift/Alt combinations (including AltGr).
    if getattr(event, "state", 0) & (0x1 | 0x8 | 0x20000):
        return None
    return _KEYS.get(getattr(event, "keycode", None)) or _CYRILLIC.get(
        str(getattr(event, "keysym", "")).lower()
    )

def handle_edit_shortcut(event):
    action = action_for(event)
    if action is None:
        return None
    widget = event.widget
    if action == "select_all":
        if widget.winfo_class() == "Text":
            widget.tag_add("sel", "1.0", "end-1c")
            widget.mark_set("insert", "end-1c")
        else:
            widget.selection_range(0, "end")
            widget.icursor("end")
    else:
        # Delegate clipboard operations to Tk; respect read-only/disabled states.
        widget.event_generate(_EVENTS[action])
    return "break"

def install_windows_shortcuts(root, platform=None):
    if (sys.platform if platform is None else platform) != "win32":
        return
    # Class bindings cover normal inputs and the entries created dynamically by
    # Tk's modal login/2FA dialogs. More-specific native Ctrl+C/V bindings still
    # take precedence on English layouts; other Ctrl+key combinations pass through.
    for widget_class in ("Entry", "TEntry", "Text"):
        root.bind_class(widget_class, "<Control-KeyPress>", handle_edit_shortcut, add="+")
