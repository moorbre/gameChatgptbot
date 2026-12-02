"""Coordinates prompt CRUD, validation, filtering, persistence, and hotkey updates independently of the editor UI."""

import ast
from copy import deepcopy
from uuid import uuid4

from Hotkeys import (
    HOTKEY_EVENTS_BY_METHOD,
    HOTKEYS_PATH,
    load_hotkeys,
    save_hotkeys,
    validate_hotkeys,
)
from PromptStorage import (
    PROMPT_GAMES,
    PROMPTS_PATH,
    load_prompts,
    save_prompts,
    validate_prompts,
)


class PromptService:
    def __init__(self, prompts_path=PROMPTS_PATH, hotkeys_path=HOTKEYS_PATH):
        self.prompts_path = prompts_path
        self.hotkeys_path = hotkeys_path

    def validate_prompts(self, prompts):
        return validate_prompts(prompts)

    def load_prompts(self):
        return load_prompts(self.prompts_path)

    def save_prompts(self, prompts):
        return save_prompts(prompts, self.prompts_path)

    def load_hotkeys(self):
        return load_hotkeys(self.hotkeys_path)

    def save_hotkeys(self, hotkeys):
        return save_hotkeys(hotkeys, self.hotkeys_path)

    @staticmethod
    def filter_prompts(prompts, action=None, game=None):
        prompt_values = prompts.values() if isinstance(prompts, dict) else prompts
        return [
            prompt
            for prompt in prompt_values
            if (action is None or prompt["action"] == action)
            and (
                game in (None, "Any Game")
                or prompt["game"] in ("Any Game", game)
            )
        ]

    @staticmethod
    def hotkey_for_prompt(hotkeys, action, prompt_id):
        event = HOTKEY_EVENTS_BY_METHOD.get(action)
        if event is not None:
            game, event_name = event
            return hotkeys[game][event_name]
        return hotkeys.get("Custom Prompts", {}).get(prompt_id, "")

    def save_prompt_edits(self, current_prompts, prompt_actions, drafts):
        if not drafts:
            return current_prompts
        self._assert_prompts_current(current_prompts, "saving")
        updated_prompts = dict(current_prompts)
        for prompt_id, (
            system_text,
            user_text,
            choices_expression,
            temperature_text,
            name,
            game,
        ) in drafts.items():
            action, original_name = prompt_actions[prompt_id]
            choices_expression = choices_expression.strip()
            if not choices_expression:
                raise ValueError(f"{original_name}: enter a choices list/tuple or None.")
            if not system_text.strip() and not user_text.strip():
                raise ValueError(
                    f"{original_name}: enter at least one system or user message."
                )
            try:
                parsed_choices = ast.literal_eval(choices_expression)
            except (SyntaxError, ValueError) as error:
                raise ValueError(
                    f"{original_name}: choices must be a literal list, tuple, or None."
                ) from error
            if parsed_choices is not None and not isinstance(
                parsed_choices, (list, tuple)
            ):
                raise ValueError(
                    f"{original_name}: choices must be a literal list, tuple, or None."
                )
            if (
                ("{choice}" in system_text or "{choice}" in user_text)
                and not parsed_choices
            ):
                raise ValueError(
                    f"{original_name}: this prompt uses {{choice}}; add at least "
                    "one choice value."
                )

            temperature_text = temperature_text.strip()
            if temperature_text:
                try:
                    temperature = ast.literal_eval(temperature_text)
                except (SyntaxError, ValueError) as error:
                    raise ValueError(
                        f"{original_name}: temperature must be a number from 0 to 2."
                    ) from error
                if (
                    isinstance(temperature, bool)
                    or not isinstance(temperature, (int, float))
                    or not 0 <= temperature <= 2
                ):
                    raise ValueError(
                        f"{original_name}: temperature must be a number from 0 to 2."
                    )
            else:
                temperature = None

            name = name.strip()
            if not name:
                raise ValueError("Enter a prompt name.")
            if game not in PROMPT_GAMES:
                raise ValueError(f"{name}: select a valid game.")
            updated_prompts[prompt_id] = {
                "action": action,
                "system": system_text,
                "user": user_text,
                "choices": (
                    list(parsed_choices)
                    if isinstance(parsed_choices, tuple)
                    else parsed_choices
                ),
                "temperature": temperature,
                "game": game,
                "name": name,
            }
        return self.save_prompts(updated_prompts)

    def add_prompt(self, current_prompts, source_prompt_id):
        self._assert_prompts_current(current_prompts, "adding a prompt")
        source_prompt = current_prompts[source_prompt_id]
        prompt_id = f"custom-{uuid4().hex}"
        existing_names = {
            prompt["name"].strip().casefold()
            for prompt in current_prompts.values()
        }
        name = "New Prompt"
        suffix = 2
        while name.casefold() in existing_names:
            name = f"New Prompt {suffix}"
            suffix += 1
        updated_prompts = dict(current_prompts)
        updated_prompts[prompt_id] = {
            "action": prompt_id,
            "system": "",
            "user": "",
            "choices": None,
            "temperature": None,
            "game": source_prompt["game"],
            "name": name,
        }
        return self.save_prompts(updated_prompts), prompt_id

    @staticmethod
    def can_remove_prompt(prompts, prompt_id):
        action = prompts[prompt_id]["action"]
        if action not in HOTKEY_EVENTS_BY_METHOD:
            return True
        return sum(
            prompt["action"] == action for prompt in prompts.values()
        ) > 1

    def remove_prompt(self, current_prompts, current_hotkeys, prompt_id):
        self._assert_prompts_current(current_prompts, "removing a prompt")
        if self.load_hotkeys() != current_hotkeys:
            raise RuntimeError(
                "Hotkey settings changed outside this editor. Reload before "
                "removing a prompt."
            )
        updated_prompts = dict(current_prompts)
        updated_prompts.pop(prompt_id)
        updated_hotkeys = deepcopy(current_hotkeys)
        updated_hotkeys["Custom Prompts"].pop(prompt_id, None)
        saved_hotkeys = self.save_hotkeys(updated_hotkeys)
        saved_prompts = self.save_prompts(updated_prompts)
        return saved_prompts, saved_hotkeys

    def validate_hotkey_drafts(self, current_hotkeys, drafts):
        updated_hotkeys = deepcopy(current_hotkeys)
        for (game, event), hotkey in drafts.items():
            if game == "Custom Prompts" and not hotkey.strip():
                updated_hotkeys[game].pop(event, None)
            else:
                updated_hotkeys[game][event] = hotkey
        return validate_hotkeys(updated_hotkeys)

    def assert_hotkeys_current(self, current_hotkeys):
        if self.load_hotkeys() != current_hotkeys:
            raise RuntimeError(
                "Hotkey settings changed outside this editor. Reload the "
                "file before saving."
            )

    def _assert_prompts_current(self, current_prompts, operation):
        if self.load_prompts() != current_prompts:
            if operation == "saving":
                raise RuntimeError(
                    "Prompt settings changed outside this editor. Reload before "
                    "saving to avoid overwriting those changes."
                )
            raise RuntimeError(
                f"Prompt settings changed outside this editor. Reload before "
                f"{operation}."
            )
