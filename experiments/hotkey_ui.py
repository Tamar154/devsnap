from pynput import keyboard
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QLabel

pressed_keys = set()
combination_is_held = False

required_keys = {
    keyboard.Key.ctrl_l,
    keyboard.Key.alt_l,
    keyboard.Key.space,
}


class HotKeySignals(QObject):
    status_changed = Signal(str)


app = QApplication([])

label = QLabel("🟢 Ready")
label.resize(200, 80)

signals = HotKeySignals()
signals.status_changed.connect(label.setText)


def on_press(key, injected):
    global combination_is_held

    pressed_keys.add(key)

    if required_keys.issubset(pressed_keys) and not combination_is_held:
        combination_is_held = True
        signals.status_changed.emit("🔴 Recording")


def on_release(key, injected):
    global combination_is_held

    pressed_keys.discard(key)

    if not required_keys.issubset(pressed_keys) and combination_is_held:
        combination_is_held = False
        signals.status_changed.emit("🟢 Ready")


listener = keyboard.Listener(on_press=on_press, on_release=on_release)

listener.start()

app.aboutToQuit.connect(listener.stop)

label.show()
app.exec()
