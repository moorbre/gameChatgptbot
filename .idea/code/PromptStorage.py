"""Defines the project prompt JSON location, supported games, and prompt configuration validation and persistence."""

import json
from pathlib import Path


PROMPTS_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts.json"
PROMPT_GAMES = (
    "Any Game",
    "Rocket League",
    "Counter-Strike 2",
    "Dota 2",
)


def validate_prompts(prompts):
    if not isinstance(prompts, dict):
        raise ValueError("Prompt configuration must be a JSON object.")

    validated = {}
    prompt_names = set()
    for key, prompt in prompts.items():
        if not isinstance(key, str) or not key or not isinstance(prompt, dict):
            raise ValueError("Each prompt configuration must be a JSON object.")
        if set(prompt) != {
            "action",
            "system",
            "user",
            "choices",
            "temperature",
            "game",
            "name",
        }:
            raise ValueError(f"Invalid prompt configuration for {key}.")
        action = prompt["action"]
        if not isinstance(action, str) or not action.strip():
            raise ValueError(f"Prompt action for {key} must be a non-empty string.")
        name = prompt["name"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Prompt name for {key} must be a non-empty string.")
        normalized_name = name.strip().casefold()
        if normalized_name in prompt_names:
            raise ValueError(f"Prompt names must be unique: {name}.")
        prompt_names.add(normalized_name)
        if not isinstance(prompt["system"], str) or not isinstance(
            prompt["user"], str
        ):
            raise ValueError(f"Prompt messages for {key} must be strings.")
        choices = prompt["choices"]
        if choices is not None and not isinstance(choices, list):
            raise ValueError(f"Prompt choices for {key} must be a JSON array or null.")
        try:
            json.dumps(choices, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"Prompt choices for {key} must be JSON-compatible."
            ) from error
        temperature = prompt["temperature"]
        if temperature is not None and (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not 0 <= temperature <= 2
        ):
            raise ValueError(f"Prompt temperature for {key} must be from 0 to 2.")
        if prompt["game"] not in PROMPT_GAMES:
            raise ValueError(f"Prompt game for {key} must be one of {PROMPT_GAMES}.")
        validated[key] = dict(prompt)
    return validated


def load_prompts(path=PROMPTS_PATH):
    try:
        with path.open("r", encoding="utf-8") as prompts_file:
            prompts = json.load(prompts_file)
    except FileNotFoundError:
        return {}
    return validate_prompts(prompts)


def save_prompts(prompts, path=PROMPTS_PATH):
    validated = validate_prompts(prompts)
    with path.open("w", encoding="utf-8", newline="\n") as prompts_file:
        json.dump(validated, prompts_file, indent=2, ensure_ascii=False)
        prompts_file.write("\n")
    return validated
