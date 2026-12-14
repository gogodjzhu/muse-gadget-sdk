# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Static contract for the status-light takeover commands (led.set and friends).

The commands are advertised in link.register and handled in on_ws_command, so
both places must exist under the same Kconfig gate and use the same names.
"""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP_C = ROOT / "main" / "app.c"
NOISE_CONTROL_CPP = ROOT / "main" / "noise_control.cpp"
LED_STATUS_C = ROOT / "main" / "led_status.c"
LED_STATUS_H = ROOT / "main" / "led_status.h"
KCONFIG = ROOT / "main" / "Kconfig.projbuild"
COMMANDS = ("led.set", "led.clear", "led.status")


def _function_body(source: str, signature: str) -> str:
    start = source.index(signature)
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[brace + 1 : i]
    raise AssertionError(f"could not find end of {signature}")


class LedOverrideContractTest(unittest.TestCase):
    def test_register_advertises_the_commands(self) -> None:
        register = _function_body(NOISE_CONTROL_CPP.read_text(),
                                  "static char *build_register_json(")
        self.assertIn("#if CONFIG_HOMEHUB_LED_COMMANDS", register)
        for command in COMMANDS:
            self.assertIn(f'add_command(commands, "{command}"', register)

    def test_handler_answers_the_same_names(self) -> None:
        handler = _function_body(APP_C.read_text(), "static cJSON *on_ws_command(")
        self.assertIn("#if CONFIG_HOMEHUB_LED_COMMANDS", handler)
        for command in COMMANDS:
            self.assertIn(f'strcmp(command, "{command}")', handler)

    def test_handler_only_paints_while_connected(self) -> None:
        # The refusal lives in the LED module, not in the command handler, so
        # every caller gets the same rule.
        body = LED_STATUS_C.read_text()
        set_override = _function_body(body, "bool led_status_set_override(")
        self.assertIn("s_state == LED_STATE_WS_CONNECTED", set_override)
        self.assertIn("return connected;", set_override)

    def test_state_change_takes_the_light_back(self) -> None:
        body = LED_STATUS_C.read_text()
        set_state = _function_body(body, "void led_status_set_state(")
        self.assertIn("if (state != LED_STATE_WS_CONNECTED) s_override.active = false",
                      set_state)
        render = _function_body(body, "static bool override_render(")
        self.assertIn("state != LED_STATE_WS_CONNECTED || prompting", render)

    def test_override_is_drawn_by_the_status_task(self) -> None:
        body = LED_STATUS_C.read_text()
        task = _function_body(body, "static void led_task(")
        self.assertIn("override_render(state, prompting)", task)

    def test_default_status_brightness_is_low(self) -> None:
        kconfig = KCONFIG.read_text()
        brightness = kconfig[kconfig.index("config HOMEHUB_LED_BRIGHTNESS"):
                             kconfig.index("config HOMEHUB_LED_COMMANDS")]
        self.assertIn("default 1", brightness)
        self.assertIn("depends on HOMEHUB_LED_BACKEND_DEVKIT_GPIO27", brightness)
        self.assertIn("STATUS_LEVEL(", LED_STATUS_C.read_text())

    def test_public_api_is_declared(self) -> None:
        header = LED_STATUS_H.read_text()
        for symbol in ("led_status_set_override", "led_status_clear_override",
                       "led_status_override_info", "led_status_get_state"):
            self.assertIn(symbol, header)


if __name__ == "__main__":
    unittest.main()
