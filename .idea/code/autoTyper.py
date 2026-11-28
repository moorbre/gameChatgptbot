import csv
import ctypes
import io
import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import keyboard
import pyautogui

from ModelHandler import ModelHandler


POLL_INTERVAL_SECONDS = 2
CHAT_INPUT_LIMIT = 120


@dataclass(frozen=True)
class GameProfile:
    name: str
    process_names: Tuple[str, ...]
    window_title: str
    chat_open_key: str
    event_generators: Dict[str, str]


GAME_PROFILES = (
    GameProfile(
        name="Rocket League",
        process_names=("rocketleague.exe",),
        window_title="rocket league",
        chat_open_key="t",
        event_generators={
            "goal": "rocketleague_scored",
            "goal_against": "rocketleague_scored_against",
            "motivational": "rocket_league_motivational_message",
            "demotivational": "rocket_league_demotivational_message",
            "fake_quick_chat": "rocket_league_fake_quick_chat_message",
        },
    ),
    GameProfile(
        name="Counter-Strike 2",
        process_names=("cs2.exe",),
        window_title="counter-strike 2",
        chat_open_key="y",
        event_generators={
            "death": "cs2_died_excuse",
            "round_survived": "cs2_survived_excuse",
        },
    ),
    GameProfile(
        name="Dota 2",
        process_names=("dota2.exe",),
        window_title="dota 2",
        chat_open_key="y",
        event_generators={"death": "dota2_died_excuse"},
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


def detect_running_games() -> List[GameProfile]:
    running_processes = get_running_process_names()
    return [
        profile
        for profile in GAME_PROFILES
        if any(name.casefold() in running_processes for name in profile.process_names)
    ]


def read_game_events(
    profile: GameProfile, event_queue: queue.Queue
) -> Optional[List[str]]:
    if profile.name != "Rocket League":
        return None

    events = []
    while True:
        try:
            events.append(event_queue.get_nowait())
        except queue.Empty:
            return events


def handle_manual_score_key(
    event,
    profile: GameProfile,
    event_queue: queue.Queue,
    last_event_times: Dict[str, float],
    typing_active: threading.Event,
) -> None:
    if typing_active.is_set() or event.event_type != keyboard.KEY_DOWN:
        return

    key_name = event.name.casefold()
    if key_name in {"+", "add", "plus"} or (
        key_name in {"=", "equal"} and keyboard.is_pressed("shift")
    ):
        game_event = "goal"
    elif key_name in {"-", "subtract"}:
        game_event = "goal_against"
    elif key_name in {"*", "multiply", "asterisk"} or (
        key_name == "8" and keyboard.is_pressed("shift")
    ):
        game_event = "motivational"
    elif key_name in {"/", "divide", "slash"}:
        game_event = "demotivational"
    elif key_name in {".", "decimal"}:
        game_event = "fake_quick_chat"
    else:
        return

    if not is_game_focused(profile):
        return

    now = time.monotonic()
    if now - last_event_times.get(game_event, 0) < 0.5:
        return

    last_event_times[game_event] = now
    event_queue.put(game_event)
    print(f"Queued Rocket League {game_event} event.")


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


def is_game_focused(profile: GameProfile) -> bool:
    if os.name != "nt":
        return False

    user32 = ctypes.windll.user32
    window = user32.GetForegroundWindow()
    title_length = user32.GetWindowTextLengthW(window)
    title = ctypes.create_unicode_buffer(title_length + 1)
    user32.GetWindowTextW(window, title, len(title))
    return profile.window_title in title.value.casefold()


def type_game_chat(
    profile: GameProfile, text: str, typing_active: threading.Event
) -> None:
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
) -> None:
    generator_name = profile.event_generators.get(event)
    if generator_name is None:
        raise ValueError(f"Unsupported {profile.name} event: {event}")

    message = getattr(model_handler, generator_name)()
    if message:
        type_game_chat(profile, message, typing_active)


def main() -> None:
    model_handler = ModelHandler()
    event_queue = queue.Queue()
    typing_active = threading.Event()
    last_event_times = {}
    detected_names = set()
    state_reader_notice_shown = set()
    rocket_league = next(
        profile for profile in GAME_PROFILES if profile.name == "Rocket League"
    )
    key_hook = keyboard.hook(
        lambda event: handle_manual_score_key(
            event, rocket_league, event_queue, last_event_times, typing_active
        )
    )

    print(
        "Monitoring supported game processes. In Rocket League, press + for a goal, "
        "- when scored on, * for motivation, / for demotivation, or . for a fake "
        "quick-chat message. "
        "Press Ctrl+C to stop."
    )

    try:
        while True:
            running_games = detect_running_games()
            current_names = {profile.name for profile in running_games}

            for name in current_names - detected_names:
                print(f"Detected {name}.")
            for name in detected_names - current_names:
                print(f"{name} is no longer running.")

            for profile in running_games:
                events = read_game_events(profile, event_queue)
                if events is None:
                    if profile.name not in state_reader_notice_shown:
                        print(
                            f"Automatic event detection for {profile.name} is not "
                            "configured yet."
                        )
                        state_reader_notice_shown.add(profile.name)
                    continue

                for event in events:
                    handle_game_event(profile, event, model_handler, typing_active)

            detected_names = current_names
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        keyboard.unhook(key_hook)


if __name__ == "__main__":
    main()
