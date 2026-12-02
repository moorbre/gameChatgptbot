"""Defines built-in and custom prompt hotkeys, parses and validates bindings, and persists them to project JSON."""

import json
import re
from copy import deepcopy
from pathlib import Path


HOTKEYS_PATH = Path(__file__).resolve().parents[2] / "config" / "hotkeys.json"
DEFAULT_HOTKEYS = {
    "Rocket League": {
        "goal": "shift+equal",
        "goal_against": "minus",
        "motivational": "shift+8",
        "demotivational": "slash",
        "fake_quick_chat": "period",
    },
    "Counter-Strike 2": {
        "death": "ctrl+f8",
        "round_survived": "ctrl+f7",
    },
    "Dota 2": {
        "death": "ctrl+f6",
    },
    "Global": {
        "stt_message": "ctrl+f10",
    },
    "Custom Prompts": {},
}
HOTKEY_EVENTS_BY_METHOD = {
    "rocketleague_scored": ("Rocket League", "goal"),
    "rocketleague_scored_against": ("Rocket League", "goal_against"),
    "rocket_league_motivational_message": ("Rocket League", "motivational"),
    "rocket_league_demotivational_message": ("Rocket League", "demotivational"),
    "rocket_league_fake_quick_chat_message": ("Rocket League", "fake_quick_chat"),
    "cs2_died_excuse": ("Counter-Strike 2", "death"),
    "cs2_survived_excuse": ("Counter-Strike 2", "round_survived"),
    "dota2_died_excuse": ("Dota 2", "death"),
    "stt_message": ("Global", "stt_message"),
}
HOTKEY_MODIFIERS = {"ctrl", "shift", "alt"}
HOTKEY_SPECIAL_KEYS = {
    "backspace",
    "caps lock",
    "delete",
    "down",
    "end",
    "enter",
    "equal",
    "escape",
    "home",
    "insert",
    "left",
    "minus",
    "pagedown",
    "pageup",
    "period",
    "right",
    "slash",
    "space",
    "tab",
    "up",
}


def parse_hotkey(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Hotkeys must be non-empty strings.")
    parts = [part.strip().casefold() for part in value.split("+")]
    modifiers, key = parts[:-1], parts[-1]
    if (
        not key
        or len(set(modifiers)) != len(modifiers)
        or any(modifier not in HOTKEY_MODIFIERS for modifier in modifiers)
        or key in HOTKEY_MODIFIERS
    ):
        raise ValueError(f"Invalid hotkey: {value!r}")
    valid_key = (
        len(key) == 1 and key.isalnum()
        or key in HOTKEY_SPECIAL_KEYS
        or re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", key) is not None
    )
    if not valid_key:
        raise ValueError(f"Unsupported key in hotkey: {key!r}")
    return tuple(sorted(modifiers)), key


def validate_hotkeys(hotkeys):
    if not isinstance(hotkeys, dict):
        raise ValueError("Hotkey configuration must be a JSON object.")
    unknown_games = set(hotkeys) - set(DEFAULT_HOTKEYS)
    if unknown_games:
        raise ValueError(f"Unknown games: {', '.join(sorted(unknown_games))}")

    normalized = deepcopy(DEFAULT_HOTKEYS)
    for game, game_hotkeys in hotkeys.items():
        if not isinstance(game_hotkeys, dict):
            raise ValueError(f"Hotkeys for {game} must be a JSON object.")
        if game == "Custom Prompts":
            custom_hotkeys = {}
            for prompt_id, value in game_hotkeys.items():
                if not isinstance(prompt_id, str) or not prompt_id:
                    raise ValueError(
                        "Custom prompt hotkey IDs must be non-empty strings."
                    )
                modifiers, key = parse_hotkey(value)
                custom_hotkeys[prompt_id] = "+".join((*modifiers, key))
            parsed_custom_hotkeys = {
                prompt_id: parse_hotkey(value)
                for prompt_id, value in custom_hotkeys.items()
            }
            if len(set(parsed_custom_hotkeys.values())) != len(parsed_custom_hotkeys):
                raise ValueError("Each custom prompt must have a unique hotkey.")
            normalized[game] = custom_hotkeys
            continue
        unknown_events = set(game_hotkeys) - set(DEFAULT_HOTKEYS[game])
        if unknown_events:
            raise ValueError(
                f"Unknown {game} hotkey events: {', '.join(sorted(unknown_events))}"
            )
        for event, value in game_hotkeys.items():
            modifiers, key = parse_hotkey(value)
            normalized[game][event] = "+".join((*modifiers, key))

        parsed = {
            event: parse_hotkey(value)
            for event, value in normalized[game].items()
        }
        if len(set(parsed.values())) != len(parsed):
            raise ValueError(f"Each prompt in {game} must have a unique hotkey.")
    event_hotkeys = {
        parse_hotkey(value)
        for game, game_hotkeys in normalized.items()
        if game != "Custom Prompts"
        for value in game_hotkeys.values()
    }
    if any(
        parse_hotkey(value) in event_hotkeys
        for value in normalized["Custom Prompts"].values()
    ):
        raise ValueError("Custom prompt hotkeys must not overlap built-in hotkeys.")
    return normalized


def load_hotkeys(path=HOTKEYS_PATH):
    if not path.exists():
        return deepcopy(DEFAULT_HOTKEYS)
    with path.open("r", encoding="utf-8") as config_file:
        return validate_hotkeys(json.load(config_file))


def save_hotkeys(hotkeys, path=HOTKEYS_PATH):
    normalized = validate_hotkeys(hotkeys)
    with path.open("w", encoding="utf-8", newline="\n") as config_file:
        json.dump(normalized, config_file, indent=2)
        config_file.write("\n")
    return normalized
