"""Physical driving input and menu bindings for keyboard, pointer and gamepads."""

from panda3d.core import InputDevice
from .physics import Controls


class Input:
    def __init__(self, app):
        self.app = app
        self.keys = set()
        self.pad = None
        b = app.base
        for key in (
            "w",
            "a",
            "s",
            "d",
            "arrow_up",
            "arrow_down",
            "arrow_left",
            "arrow_right",
            "space",
            "pad-face_a",
        ):
            b.accept(key, self.down, [key])
            b.accept(key + "-up", self.keys.discard, [key])
        for key in (
            "escape",
            "enter",
            "r",
            "c",
            "t",
            "g",
            "f",
            "p",
            "backspace",
            "delete",
            "tab",
            "f11",
        ):
            b.accept(key, app.key, [key])
        for key, bind in [
            ("start", "escape"),
            ("face_b", "escape"),
            ("face_y", "r"),
            ("face_x", "f"),
            ("dpad_left", "arrow_left"),
            ("dpad_right", "arrow_right"),
            ("dpad_up", "arrow_up"),
            ("dpad_down", "arrow_down"),
        ]:
            b.accept("pad-" + key, app.key, [bind])
        b.accept("mouse1", app.click)
        b.accept("wheel_up", app.key, ["arrow_up"])
        b.accept("wheel_down", app.key, ["arrow_down"])
        b.accept("connect-device", self.connect)
        b.accept("disconnect-device", self.disconnect)
        b.accept("keystroke", app.type_char)
        if b.buttonThrowers:
            b.buttonThrowers[0].node().setKeystrokeEvent("keystroke")
        for dev in b.devices.getDevices(InputDevice.DeviceClass.gamepad):
            self.connect(dev)

    def connect(self, dev):
        if self.pad is None and dev.device_class == InputDevice.DeviceClass.gamepad:
            self.pad = dev
            self.app.base.attachInputDevice(dev, prefix="pad")

    def disconnect(self, dev):
        if dev == self.pad:
            self.app.base.detachInputDevice(dev)
            self.pad = None
            self.keys.clear()

    def down(self, key):
        if self.app.screen != "race" or self.app.panel:
            if key == "pad-face_a" or key.startswith("arrow_"):
                self.app.key("enter" if key == "pad-face_a" else key)
                return
        self.keys.add(key)

    def read(self):
        def held(*args):
            return float(any(k in self.keys for k in args))

        steer = held("d", "arrow_right") - held("a", "arrow_left")
        gas = held("w", "arrow_up")
        brake = held("s", "arrow_down")
        drift = bool(held("space", "pad-face_a"))
        if self.pad is not None:
            axis = InputDevice.Axis
            stick = self.pad.findAxis(axis.left_x).value
            if abs(stick) > 0.12:
                steer = (abs(stick) - 0.12) / 0.88 * (1 if stick > 0 else -1)
            gas = max(gas, self.pad.findAxis(axis.right_trigger).value)
            brake = max(brake, self.pad.findAxis(axis.left_trigger).value)
        return Controls(steer, gas, brake, drift)
