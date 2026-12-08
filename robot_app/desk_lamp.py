"""Two-channel desk lamp control for the DOFBOT application."""

import atexit
import os
from threading import Lock


MODES = {
    "off": (False, False),
    "white": (True, False),
    "warm": (False, True),
    "bright": (True, True),
}
COMMANDS = {
    "关灯": "off", "关闭台灯": "off",
    "开灯": "white", "白光": "white", "把灯换成白光": "white",
    "暖光": "warm", "把灯换成暖光": "warm",
    "高亮": "bright", "打开高亮": "bright",
}


class DeskLamp:
    def __init__(self, gpio, white_pin, warm_pin, active_low=False):
        if white_pin == warm_pin:
            raise ValueError("Lamp channels must use distinct BOARD pins")
        self._gpio = gpio
        self._pins = (white_pin, warm_pin)
        self._off = gpio.HIGH if active_low else gpio.LOW
        self._on = gpio.LOW if active_low else gpio.HIGH
        self._lock = Lock()
        gpio.setmode(gpio.BOARD)
        configured = []
        try:
            for pin in self._pins:
                gpio.setup(pin, gpio.OUT, initial=self._off)
                configured.append(pin)
        except Exception:
            if configured:
                gpio.cleanup(configured)
            raise
        self._mode = "off"
        atexit.register(self.close)

    @property
    def mode(self):
        with self._lock:
            return self._mode

    def set_command(self, command):
        command = command.strip().rstrip("。！？!?").strip()
        mode = COMMANDS.get(command, command)
        if mode not in MODES:
            raise ValueError("Unknown lamp command")
        with self._lock:
            if self._mode is None:
                raise RuntimeError("Lamp controller is closed")
            for pin in self._pins:
                self._gpio.output(pin, self._off)
            self._mode = "off"
            try:
                for pin, enabled in zip(self._pins, MODES[mode]):
                    if enabled:
                        self._gpio.output(pin, self._on)
            except Exception:
                self._mode = "unknown"
                raise
            self._mode = mode
            return mode

    def close(self):
        with self._lock:
            if self._mode is None:
                return
            try:
                for pin in self._pins:
                    self._gpio.output(pin, self._off)
            finally:
                self._mode = None
                self._gpio.cleanup(self._pins)


def lamp_from_environment():
    white = os.getenv("DESK_LAMP_WHITE_PIN")
    warm = os.getenv("DESK_LAMP_WARM_PIN")
    if white is None and warm is None:
        return None
    if white is None or warm is None:
        raise ValueError("Configure both DESK_LAMP_WHITE_PIN and DESK_LAMP_WARM_PIN")
    backend = os.getenv("DESK_LAMP_GPIO", "jetson")
    polarity = os.getenv("DESK_LAMP_ACTIVE_LOW", "0")
    if polarity not in ("0", "1"):
        raise ValueError("DESK_LAMP_ACTIVE_LOW must be 0 or 1")
    if backend == "jetson":
        import Jetson.GPIO as gpio
    elif backend == "rpi":
        import RPi.GPIO as gpio
    else:
        raise ValueError("DESK_LAMP_GPIO must be jetson or rpi")
    return DeskLamp(gpio, int(white), int(warm), active_low=polarity == "1")


def register_lamp_routes(app, lamp):
    from flask import jsonify, request

    @app.route("/api/lamp", methods=["GET", "POST"])
    def desk_lamp_api():
        if lamp is None:
            return jsonify(error="Lamp GPIO is not configured"), 503
        if request.method == "GET":
            return jsonify(mode=lamp.mode)
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not isinstance(payload.get("command"), str):
            return jsonify(error="Expected a JSON command string"), 400
        try:
            return jsonify(mode=lamp.set_command(payload["command"]))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except (OSError, RuntimeError):
            app.logger.exception("Desk lamp GPIO operation failed")
            return jsonify(error="Lamp GPIO operation failed"), 503
