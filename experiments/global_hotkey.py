from pynput import keyboard

pressed_keys = set()
combination_is_held = False

required_keys = {
    keyboard.Key.ctrl_l,
    keyboard.Key.alt_l,
    keyboard.Key.space,
}


def on_press(key, injected):
    global combination_is_held

    pressed_keys.add(key)

    if required_keys.issubset(pressed_keys) and not combination_is_held:
        combination_is_held = True
        print("Recording started")


def on_release(key, injected):
    global combination_is_held

    pressed_keys.discard(key)

    if not required_keys.issubset(pressed_keys) and combination_is_held:
        combination_is_held = False
        print("Recording stopped")

    elif key == keyboard.Key.esc:
        return False


with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
    listener.join()
