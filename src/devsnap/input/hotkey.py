from pynput import keyboard
from PySide6.QtCore import QObject, Signal

REQUIRED_KEYS = {
    keyboard.Key.ctrl_l,
    keyboard.Key.alt_l,
    keyboard.Key.space,
}


class HotKeyListener(QObject):
    pressed = Signal()
    released = Signal()

    def __init__(self) -> None:
        super().__init__()

        self._pressed_keys = set()
        self._combination_is_held = False

        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )

    def _on_press(self, key, _injected):
        self._pressed_keys.add(key)

        if REQUIRED_KEYS.issubset(self._pressed_keys) and not self._combination_is_held:
            self._combination_is_held = True
            self.pressed.emit()

    def _on_release(self, key, _injected):
        self._pressed_keys.discard(key)

        if not REQUIRED_KEYS.issubset(self._pressed_keys) and self._combination_is_held:
            self._combination_is_held = False
            self.released.emit()

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        self._listener.stop()
