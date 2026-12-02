"""Detects supported games, queues built-in and custom hotkey events, dispatches prompts, and types responses into game chat."""

import argparse
import csv
import ctypes
import io
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import keyboard
import pyautogui

from Hotkeys import load_hotkeys, parse_hotkey
import ModelHandler as model_handler_module
from ModelHandler import ModelHandler
from PromptStorage import load_prompts


POLL_INTERVAL_SECONDS = 2
CHAT_INPUT_LIMIT = 120
RESTART_REQUEST_EXIT_CODE = 75
EDITOR_CLOSED_EXIT_CODE = 76
HOTKEY_KEY_ALIASES = {
    "equal": {"=", "equal", "plus", "add"},
    "minus": {"-", "minus", "subtract"},
    "slash": {"/", "slash", "divide"},
    "period": {".", "period", "decimal"},
    "asterix": {"*", "asterix", "star"},
}


def open_prompt_editor() -> subprocess.Popen:
    editor_path = Path(__file__).with_name("PromptEditor.py")
    return subprocess.Popen(
        [sys.executable, str(editor_path), "--managed-by-autotyper"],
        cwd=editor_path.parent,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def reload_model_handler():
    source_path = Path(model_handler_module.__file__)
    module_code = compile(source_path.read_bytes(), str(source_path), "exec")
    exec(module_code, model_handler_module.__dict__)
    return model_handler_module.ModelHandler


@dataclass(frozen=True)
class GameProfile:
    name: str
    process_names: Tuple[str, ...]
    window_title: str
    chat_open_key: str
    event_prompts: Dict[str, str]


GAME_PROFILES = (
    GameProfile(
        name="Rocket League",
        process_names=("rocketleague.exe",),
        window_title="rocket league",
        chat_open_key="t",
        event_prompts={
            "goal": "rocketleague_scored",
            "goal_against": "rocketleague_scored_against",
            "motivational": "rocket_league_motivational_message",
            "demotivational": "rocket_league_demotivational_message",
            "fake_quick_chat": "rocket_league_fake_quick_chat_message",
            "stt_message": "stt_message",
        },
    ),
    GameProfile(
        name="Counter-Strike 2",
        process_names=("cs2.exe",),
        window_title="counter-strike 2",
        chat_open_key="y",
        event_prompts={
            "death": "cs2_died_excuse",
            "round_survived": "cs2_survived_excuse",
            "stt_message": "stt_message",
        },
    ),
    GameProfile(
        name="Dota 2",
        process_names=("dota2.exe",),
        window_title="dota 2",
        chat_open_key="y",
        event_prompts={
            "death": "dota2_died_excuse",
            "stt_message": "stt_message",
        },
    ),
)


def get_running_process_names() -> set:
    if os.name != "nt":
        raise OSError("Automatic game detection currently requires Windows.")

    result = subprocess.run(
        ["tasklist", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        check=True,
    )
    return {
        row[0].casefold()
        for row in csv.reader(io.StringIO(result.stdout))
        if row
    }


def detect_running_games(
    debug_profile: Optional[GameProfile] = None,
) -> List[GameProfile]:
    if debug_profile is not None:
        return [debug_profile]

    running_processes = get_running_process_names()
    return [
        profile
        for profile in GAME_PROFILES
        if any(name.casefold() in running_processes for name in profile.process_names)
    ]


def read_game_events(
    profile: GameProfile, event_queues: Dict[str, queue.Queue]
) -> List[str]:
    event_queue = event_queues[profile.name]
    events = []
    while True:
        try:
            events.append(event_queue.get_nowait())
        except queue.Empty:
            return events


def match_hotkey_event(
    event, profile: GameProfile, hotkeys: Dict[str, Dict[str, str]]
) -> Optional[str]:
    for game_event, hotkey in hotkeys[profile.name].items():
        if hotkey_matches(event, hotkey):
            return game_event
    return None


def hotkey_matches(event, hotkey: str) -> bool:
    key_name = event.name.casefold()
    modifiers, key = parse_hotkey(hotkey)
    accepted_names = HOTKEY_KEY_ALIASES.get(key, {key})
    return key_name in accepted_names and all(
        keyboard.is_pressed(modifier) for modifier in modifiers
    )


def match_custom_prompt(
    event,
    profile: GameProfile,
    hotkeys: Dict[str, Dict[str, str]],
    prompts: Dict[str, Dict],
) -> Optional[str]:
    for prompt_id, hotkey in hotkeys.get("Custom Prompts", {}).items():
        prompt = prompts.get(prompt_id)
        if (
            prompt is not None
            and prompt["game"] in ("Any Game", profile.name)
            and hotkey_matches(event, hotkey)
        ):
            return prompt_id
    return None


def handle_manual_score_key(
    event,
    event_queues: Dict[str, queue.Queue],
    last_event_times: Dict[Tuple[str, str], float],
    typing_active: threading.Event,
    hotkeys: Dict[str, Dict[str, str]],
    debug_profile: Optional[GameProfile] = None,
    prompts: Optional[Dict[str, Dict]] = None,
) -> None:
    if typing_active.is_set() or event.event_type != keyboard.KEY_DOWN:
        return

    for profile in GAME_PROFILES:
        game_event = match_hotkey_event(event, profile, hotkeys)
        if game_event is None:
            game_event = next(
                (
                    global_event
                    for global_event, hotkey in hotkeys["Global"].items()
                    if hotkey_matches(event, hotkey)
                ),
                None,
            )
        custom_prompt_id = (
            match_custom_prompt(event, profile, hotkeys, prompts)
            if prompts is not None
            else None
        )
        if game_event is None and custom_prompt_id is None:
            continue
        if not is_game_focused(profile, debug_profile):
            continue

        queued_event = (
            f"custom_prompt:{custom_prompt_id}"
            if custom_prompt_id is not None
            else game_event
        )
        debounce_key = (profile.name, queued_event)
        now = time.monotonic()
        if now - last_event_times.get(debounce_key, 0) < 0.5:
            return

        last_event_times[debounce_key] = now
        event_queues[profile.name].put(queued_event)
        print(f"Queued {profile.name} {queued_event} event.")
        return


def split_text(text: str, max_length: int = CHAT_INPUT_LIMIT) -> List[str]:
    if max_length <= 0:
        raise ValueError("max_length must be greater than zero")

    chunks = []
    current = ""
    for word in text.split():
        while len(word) > max_length:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(word[:max_length])
            word = word[max_length:]

        candidate = f"{current} {word}".strip()
        if len(candidate) > max_length:
            chunks.append(current)
            current = word
        else:
            current = candidate

    if current:
        chunks.append(current)
    return chunks


def is_game_focused(
    profile: GameProfile, debug_profile: Optional[GameProfile] = None
) -> bool:
    if debug_profile is not None:
        return profile == debug_profile

    if os.name != "nt":
        return False

    user32 = ctypes.windll.user32
    window = user32.GetForegroundWindow()
    title_length = user32.GetWindowTextLengthW(window)
    title = ctypes.create_unicode_buffer(title_length + 1)
    user32.GetWindowTextW(window, title, len(title))
    return profile.window_title in title.value.casefold()


def type_game_chat(
    profile: GameProfile,
    text: str,
    typing_active: threading.Event,
    debug_profile: Optional[GameProfile] = None,
) -> None:
    if debug_profile is not None:
        print(f"[DEBUG] Would type in {profile.name}: {text}")
        return

    if not is_game_focused(profile):
        print(f"Skipping chat: {profile.name} is not the foreground window.")
        return

    typing_active.set()
    try:
        for chunk in split_text(text):
            pyautogui.press(profile.chat_open_key)
            pyautogui.write(chunk, interval=0.005)
            pyautogui.press("enter")
            time.sleep(0.2)
    finally:
        typing_active.clear()


def handle_game_event(
    profile: GameProfile,
    event: str,
    model_handler: ModelHandler,
    typing_active: threading.Event,
    debug_profile: Optional[GameProfile] = None,
) -> None:
    prompt_action = profile.event_prompts.get(event)
    if prompt_action is None:
        raise ValueError(f"Unsupported {profile.name} event: {event}")

    message = model_handler.generate_prompt(prompt_action, profile.name)
    if message:
        type_game_chat(profile, message, typing_active, debug_profile)


def handle_custom_prompt(
    profile: GameProfile,
    prompt_id: str,
    model_handler: ModelHandler,
    typing_active: threading.Event,
    debug_profile: Optional[GameProfile] = None,
) -> None:
    prompt = model_handler.prompt_overrides.get(prompt_id)
    if prompt is None:
        raise ValueError(f"Unknown custom prompt: {prompt_id}")
    message = model_handler.generate_prompt(prompt["action"], profile.name)
    if message:
        type_game_chat(profile, message, typing_active, debug_profile)


def _run_monitoring_session(
    debug_profile: Optional[GameProfile] = None,
) -> bool:
    model_handler = ModelHandler()
    event_queues = {profile.name: queue.Queue() for profile in GAME_PROFILES}
    typing_active = threading.Event()
    last_event_times = {}
    detected_names = set()
    hotkeys = load_hotkeys()
    prompts = load_prompts()
    key_hook = keyboard.hook(
        lambda event: handle_manual_score_key(
            event,
            event_queues,
            last_event_times,
            typing_active,
            hotkeys,
            debug_profile,
            prompts,
        )
    )
    prompt_editor_process = open_prompt_editor()

    print(
        "Monitoring supported game processes. In Rocket League, press + for a goal, "
        "- when scored on, * for motivation, / for demotivation, or . for a fake "
        "quick-chat message. "
        "Press Ctrl+C to stop."
    )
    print("Opened the chat prompt editor.")
    if debug_profile is not None:
        print(
            f"[DEBUG] Simulating {debug_profile.name}; use its configured hotkeys. "
            "Generated messages will be printed, not typed."
        )

    restart_requested = False
    try:
        while True:
            editor_exit_code = prompt_editor_process.poll()
            if editor_exit_code == RESTART_REQUEST_EXIT_CODE:
                restart_requested = True
                break
            if editor_exit_code == EDITOR_CLOSED_EXIT_CODE:
                break

            running_games = detect_running_games(debug_profile)
            current_names = {profile.name for profile in running_games}

            for name in current_names - detected_names:
                print(f"Detected {name}.")
            for name in detected_names - current_names:
                print(f"{name} is no longer running.")

            for profile in running_games:
                events = read_game_events(profile, event_queues)
                for event in events:
                    if event.startswith("custom_prompt:"):
                        handle_custom_prompt(
                            profile,
                            event.partition(":")[2],
                            model_handler,
                            typing_active,
                            debug_profile,
                        )
                    else:
                        handle_game_event(
                            profile,
                            event,
                            model_handler,
                            typing_active,
                            debug_profile,
                        )

            detected_names = current_names
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        keyboard.unhook(key_hook)
        if prompt_editor_process.poll() is None:
            prompt_editor_process.terminate()
    return restart_requested


def main(argv=None) -> None:
    global ModelHandler
    parser = argparse.ArgumentParser(description="Run the game chat bot.")
    parser.add_argument(
        "--debug",
        nargs="?",
        const=GAME_PROFILES[0].name,
        choices=[profile.name for profile in GAME_PROFILES],
        metavar="GAME",
        help=(
            "simulate a running game without opening it; optionally choose "
            "Rocket League, Counter-Strike 2, or Dota 2"
        ),
    )
    args = parser.parse_args(argv)
    debug_profile = next(
        (profile for profile in GAME_PROFILES if profile.name == args.debug),
        None,
    )

    while _run_monitoring_session(debug_profile):
        ModelHandler = reload_model_handler()


if __name__ == "__main__":
    main()
