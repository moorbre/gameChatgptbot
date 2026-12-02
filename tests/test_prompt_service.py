"""Tests prompt service validation, persistence, filtering, and custom-hotkey dispatch without live external services."""

import json
import queue
import threading
import shutil
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


CODE_DIR = Path(__file__).resolve().parents[1] / ".idea" / "code"
sys.path.insert(0, str(CODE_DIR))

from PromptService import PromptService  # noqa: E402


def prompt(action="rocketleague_scored", name="Goal", game="Rocket League"):
    return {
        "action": action,
        "system": "Be concise",
        "user": "Say {choice}",
        "choices": ["hello"],
        "temperature": 1.2,
        "game": game,
        "name": name,
    }


class PromptServiceTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).with_name(".prompt-service-test-data")
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir()
        self.test_data_dir = directory
        self.prompt_path = directory / "prompts.json"
        self.hotkey_path = directory / "hotkeys.json"
        self.service = PromptService(self.prompt_path, self.hotkey_path)
        self.prompts = {
            "goal-id": prompt(),
            "global-id": prompt("stt_message", "Speech", "Any Game"),
        }
        self.service.save_prompts(self.prompts)

    def tearDown(self):
        shutil.rmtree(self.test_data_dir)

    def test_validation_rejects_duplicate_names_and_invalid_fields(self):
        duplicate = {
            "first": prompt(name="Same"),
            "second": prompt("custom", " same "),
        }
        with self.assertRaisesRegex(ValueError, "names must be unique"):
            self.service.validate_prompts(duplicate)

        invalid_temperature = {"bad": prompt()}
        invalid_temperature["bad"]["temperature"] = True
        with self.assertRaisesRegex(ValueError, "temperature"):
            self.service.validate_prompts(invalid_temperature)

    def test_edit_validation_and_persistence(self):
        drafts = {
            "goal-id": (
                "System",
                "Use {choice}",
                "('one', 'two')",
                "0.5",
                "Updated Goal",
                "Dota 2",
            )
        }
        updated = self.service.save_prompt_edits(
            self.prompts,
            {"goal-id": ("rocketleague_scored", "Goal")},
            drafts,
        )
        self.assertEqual(updated["goal-id"]["choices"], ["one", "two"])
        self.assertEqual(updated["goal-id"]["temperature"], 0.5)
        self.assertEqual(updated["goal-id"]["game"], "Dota 2")
        self.assertEqual(json.loads(self.prompt_path.read_text())["goal-id"], updated["goal-id"])

        invalid = dict(drafts)
        invalid["goal-id"] = ("", "", "None", "", "Updated Goal", "Dota 2")
        with self.assertRaisesRegex(ValueError, "at least one"):
            self.service.save_prompt_edits(
                updated,
                {"goal-id": ("rocketleague_scored", "Goal")},
                invalid,
            )

    def test_add_and_remove_custom_prompt_and_hotkey(self):
        hotkeys = self.service.load_hotkeys()
        hotkeys["Custom Prompts"]["goal-id"] = "ctrl+f11"
        self.service.save_hotkeys(hotkeys)
        added, prompt_id = self.service.add_prompt(self.prompts, "goal-id")
        self.assertTrue(prompt_id.startswith("custom-"))
        self.assertEqual(added[prompt_id]["action"], prompt_id)
        self.assertEqual(added[prompt_id]["game"], "Rocket League")
        self.assertEqual(added[prompt_id]["name"], "New Prompt")

        remaining, updated_hotkeys = self.service.remove_prompt(
            added, self.service.load_hotkeys(), "goal-id"
        )
        self.assertNotIn("goal-id", remaining)
        self.assertNotIn("goal-id", updated_hotkeys["Custom Prompts"])

    def test_removal_availability_allows_solo_custom_prompt(self):
        prompts = {
            "built-in": prompt("rocketleague_scored", "Goal"),
            "custom": prompt("custom-id", "Custom"),
        }
        self.assertFalse(self.service.can_remove_prompt(prompts, "built-in"))
        self.assertTrue(self.service.can_remove_prompt(prompts, "custom"))

        prompts["second-built-in"] = prompt("rocketleague_scored", "Second Goal")
        self.assertTrue(self.service.can_remove_prompt(prompts, "built-in"))

    def test_conflicting_external_prompt_change_is_detected(self):
        external = dict(self.prompts)
        external["external"] = prompt("other", "External")
        self.service.save_prompts(external)
        with self.assertRaisesRegex(RuntimeError, "changed outside"):
            self.service.add_prompt(self.prompts, "goal-id")

    def test_action_and_game_filtering_and_hotkey_isolation(self):
        prompts = {
            "built-in": prompt("rocketleague_scored", "Goal", "Rocket League"),
            "global": prompt("rocketleague_scored", "Global", "Any Game"),
            "custom": prompt("custom-id", "Custom", "Dota 2"),
        }
        self.assertEqual(
            {
                item["name"]
                for item in self.service.filter_prompts(
                    prompts, action="rocketleague_scored", game="Rocket League"
                )
            },
            {"Goal", "Global"},
        )
        self.assertEqual(
            {
                item["name"]
                for item in self.service.filter_prompts(
                    prompts, action="rocketleague_scored", game="Dota 2"
                )
            },
            {"Global"},
        )

        hotkeys = self.service.load_hotkeys()
        hotkeys["Rocket League"]["goal"] = "ctrl+f1"
        hotkeys["Custom Prompts"]["built-in"] = "ctrl+f12"
        hotkeys["Custom Prompts"]["custom-id"] = "ctrl+f11"
        self.service.save_hotkeys(hotkeys)
        saved = self.service.load_hotkeys()
        self.assertEqual(
            self.service.hotkey_for_prompt(saved, "rocketleague_scored", "built-in"),
            "ctrl+f1",
        )
        self.assertEqual(
            self.service.hotkey_for_prompt(saved, "custom-id", "custom-id"),
            "ctrl+f11",
        )
        self.assertEqual(
            self.service.hotkey_for_prompt(saved, "missing", "unknown"), ""
        )
        with self.assertRaisesRegex(ValueError, "must not overlap"):
            self.service.validate_hotkey_drafts(
                saved, {("Custom Prompts", "custom-id"): "ctrl+f1"}
            )

    def test_custom_hotkey_dispatch_filters_by_game(self):
        keyboard_stub = types.ModuleType("keyboard")
        keyboard_stub.is_pressed = lambda _modifier: True
        keyboard_stub.KEY_DOWN = "down"
        keyboard_stub.hook = lambda *_args, **_kwargs: None
        keyboard_stub.unhook = lambda *_args, **_kwargs: None
        pyautogui_stub = types.ModuleType("pyautogui")
        model_stub = types.ModuleType("ModelHandler")
        model_stub.ModelHandler = object
        model_stub.__file__ = str(CODE_DIR / "ModelHandler.py")
        with patch.dict(
            sys.modules,
            {
                "keyboard": keyboard_stub,
                "pyautogui": pyautogui_stub,
                "ModelHandler": model_stub,
            },
        ):
            self.addCleanup(sys.modules.pop, "autoTyper", None)
            import autoTyper

            event = types.SimpleNamespace(name="f11")
            event.event_type = "down"
            hotkeys = {
                "Rocket League": {},
                "Counter-Strike 2": {},
                "Dota 2": {},
                "Global": {},
                "Custom Prompts": {"custom-id": "ctrl+f11"},
            }
            prompts = {"custom-id": prompt("custom-id", "Custom", "Dota 2")}
            dota = next(
                profile for profile in autoTyper.GAME_PROFILES
                if profile.name == "Dota 2"
            )
            rocket_league = autoTyper.GAME_PROFILES[0]
            self.assertEqual(
                autoTyper.match_custom_prompt(event, dota, hotkeys, prompts),
                "custom-id",
            )
            self.assertIsNone(
                autoTyper.match_custom_prompt(
                    event, rocket_league, hotkeys, prompts
                )
            )
            event_queues = {
                profile.name: queue.Queue()
                for profile in autoTyper.GAME_PROFILES
            }
            autoTyper.handle_manual_score_key(
                event,
                event_queues,
                {},
                threading.Event(),
                hotkeys,
                debug_profile=dota,
                prompts=prompts,
            )
            self.assertEqual(
                event_queues["Dota 2"].get_nowait(),
                "custom_prompt:custom-id",
            )
            self.assertTrue(
                all(
                    event_queues[profile.name].empty()
                    for profile in autoTyper.GAME_PROFILES
                    if profile.name != "Dota 2"
                )
            )
            sys.modules.pop("autoTyper", None)


if __name__ == "__main__":
    unittest.main()
