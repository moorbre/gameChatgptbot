import ast
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk
from uuid import uuid4

from Hotkeys import (
    HOTKEY_EVENTS_BY_METHOD,
    load_hotkeys,
    save_hotkeys,
    validate_hotkeys,
)
from PromptStorage import PROMPT_GAMES, load_prompts, save_prompts


EDITOR_SETTINGS_PATH = Path.home() / ".gamechatbot_prompt_editor.json"
RESTART_REQUEST_EXIT_CODE = 75
EDITOR_CLOSED_EXIT_CODE = 76


@dataclass
class PromptEntry:
    prompt_id: str
    action: str
    name: str

    @property
    def label(self):
        return self.name


def prompt_entries(prompts):
    return sorted(
        (
            PromptEntry(prompt_id=key, action=prompt["action"], name=prompt["name"])
            for key, prompt in prompts.items()
        ),
        key=lambda entry: entry.name.casefold(),
    )


class PromptEditor(tk.Tk):
    def __init__(self, managed_by_autotyper=False):
        super().__init__()
        self.managed_by_autotyper = managed_by_autotyper
        self.restart_requested = False
        self.close_requested = False
        self.title("Game Chat Prompt Editor")
        self.geometry("1000x700")
        self.minsize(720, 480)
        self.protocol("WM_DELETE_WINDOW", self._close_editor)
        self.style = ttk.Style(self)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")
        self.dark_theme = tk.BooleanVar(value=self._load_dark_theme())
        self.saved_dark_theme = self.dark_theme.get()

        self.prompt_overrides = load_prompts()
        self.calls = prompt_entries(self.prompt_overrides)
        self.hotkeys = load_hotkeys()
        self.prompt_drafts = {}
        self.hotkey_drafts = {}
        self.selected_call = None
        self.selected_event = None

        self._build_ui()
        self._apply_theme()
        self._populate_calls()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        ttk.Label(
            self,
            text=(
                "Each prompt has its own name and content. New prompts use the "
                "selected prompt's AutoTyper action."
            ),
            padding=(12, 10),
        ).grid(row=0, column=0, sticky="w")

        panes = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        panes.grid(row=1, column=0, sticky="nsew", padx=12)

        call_frame = ttk.Frame(panes, padding=(0, 0, 8, 0))
        editor_frame = ttk.Frame(panes)
        panes.add(call_frame, weight=1)
        panes.add(editor_frame, weight=4)

        ttk.Label(call_frame, text="Prompts").pack(anchor="w", pady=(0, 6))
        self.call_list = tk.Listbox(call_frame, exportselection=False)
        self.call_list.pack(fill="both", expand=True)
        self.call_list.bind("<<ListboxSelect>>", self._on_select)
        prompt_buttons = ttk.Frame(call_frame)
        prompt_buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(
            prompt_buttons, text="Add prompt", command=self._add_prompt
        ).pack(side="left", fill="x", expand=True)
        self.remove_prompt_button = ttk.Button(
            prompt_buttons, text="Remove prompt", command=self._remove_prompt
        )
        self.remove_prompt_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        hotkey_frame = ttk.Frame(editor_frame)
        hotkey_frame.pack(fill="x", pady=(0, 8))
        self.hotkey_label = tk.StringVar(value="Hotkey")
        ttk.Label(hotkey_frame, textvariable=self.hotkey_label).pack(side="left")
        self.hotkey_entry = ttk.Entry(hotkey_frame)
        self.hotkey_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ttk.Label(
            hotkey_frame,
            text="Examples: shift+equal, minus, ctrl+f1",
        ).pack(side="left", padx=(8, 0))

        temperature_frame = ttk.Frame(editor_frame)
        temperature_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(temperature_frame, text="Temperature (0-2)").pack(side="left")
        self.temperature_entry = ttk.Entry(temperature_frame, width=8)
        self.temperature_entry.pack(side="left", padx=(8, 0))
        ttk.Label(
            temperature_frame,
            text="Blank uses the model default (1.2).",
        ).pack(side="left", padx=(8, 0))

        name_frame = ttk.Frame(editor_frame)
        name_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(name_frame, text="Prompt name").pack(side="left")
        self.prompt_name = tk.StringVar()
        self.prompt_name_entry = ttk.Entry(
            name_frame, textvariable=self.prompt_name, width=32
        )
        self.prompt_name_entry.pack(side="left", padx=(8, 0))

        game_frame = ttk.Frame(editor_frame)
        game_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(game_frame, text="Applies to").pack(side="left")
        self.game_var = tk.StringVar(value="Any Game")
        self.game_selector = ttk.Combobox(
            game_frame,
            textvariable=self.game_var,
            values=PROMPT_GAMES,
            state="readonly",
            width=24,
        )
        self.game_selector.pack(side="left", padx=(8, 0))

        ttk.Label(
            editor_frame,
            text="System messages (separate multiple messages with a blank line)",
        ).pack(anchor="w", pady=(0, 4))
        system_frame = ttk.Frame(editor_frame)
        system_frame.pack(fill="both", expand=True)
        self.system_editor = tk.Text(
            system_frame, wrap="word", undo=True, font=("Consolas", 10), height=7
        )
        system_scroll = ttk.Scrollbar(
            system_frame, orient="vertical", command=self.system_editor.yview
        )
        self.system_editor.configure(yscrollcommand=system_scroll.set)
        self.system_editor.grid(row=0, column=0, sticky="nsew")
        system_scroll.grid(row=0, column=1, sticky="ns")
        system_frame.rowconfigure(0, weight=1)
        system_frame.columnconfigure(0, weight=1)

        ttk.Label(
            editor_frame,
            text="User messages (use {stt_text} to insert recognized speech)",
        ).pack(anchor="w", pady=(8, 4))
        user_frame = ttk.Frame(editor_frame)
        user_frame.pack(fill="both", expand=True)
        self.user_editor = tk.Text(
            user_frame, wrap="word", undo=True, font=("Consolas", 10), height=11
        )
        user_scroll = ttk.Scrollbar(
            user_frame, orient="vertical", command=self.user_editor.yview
        )
        self.user_editor.configure(yscrollcommand=user_scroll.set)
        self.user_editor.grid(row=0, column=0, sticky="nsew")
        user_scroll.grid(row=0, column=1, sticky="ns")
        user_frame.rowconfigure(0, weight=1)
        user_frame.columnconfigure(0, weight=1)

        ttk.Label(
            editor_frame,
            text=(
                "Random choices (Python list/tuple or None; use {choice} in a "
                "message, or the choice is added as a user message)"
            ),
        ).pack(anchor="w", pady=(8, 6))
        choices_frame = ttk.Frame(editor_frame)
        choices_frame.pack(fill="both", expand=True)
        self.choices_editor = tk.Text(
            choices_frame, wrap="word", undo=True, font=("Consolas", 10), height=7
        )
        choices_scroll = ttk.Scrollbar(
            choices_frame, orient="vertical", command=self.choices_editor.yview
        )
        self.choices_editor.configure(yscrollcommand=choices_scroll.set)
        self.choices_editor.grid(row=0, column=0, sticky="nsew")
        choices_scroll.grid(row=0, column=1, sticky="ns")
        choices_frame.rowconfigure(0, weight=1)
        choices_frame.columnconfigure(0, weight=1)

        buttons = ttk.Frame(self, padding=12)
        buttons.grid(row=2, column=0, sticky="ew")
        ttk.Button(
            buttons,
            text="Save & Restart Bot",
            command=self._save_and_restart_bot,
        ).pack(
            side="left"
        )
        ttk.Button(buttons, text="Reload prompts", command=self._reload).pack(
            side="left", padx=(8, 0)
        )
        self.status = tk.StringVar(value="Editing project prompt settings")
        ttk.Label(buttons, textvariable=self.status).pack(side="right")
        ttk.Checkbutton(
            buttons,
            text="Dark theme",
            variable=self.dark_theme,
            command=self._on_theme_toggle,
        ).pack(side="left", padx=(12, 0))

    def _load_dark_theme(self):
        try:
            settings = json.loads(EDITOR_SETTINGS_PATH.read_text(encoding="utf-8"))
            if not isinstance(settings, dict) or not isinstance(
                settings.get("dark_theme"), bool
            ):
                raise ValueError("The saved dark theme setting must be a boolean.")
            return settings["dark_theme"]
        except FileNotFoundError:
            return False
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
            messagebox.showerror(
                "Could not load editor settings",
                f"Using the light theme. {error}",
                parent=self,
            )
            return False

    def _on_theme_toggle(self):
        selected_theme = self.dark_theme.get()
        try:
            EDITOR_SETTINGS_PATH.write_text(
                json.dumps({"dark_theme": selected_theme}, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            messagebox.showerror(
                "Could not save editor settings",
                str(error),
                parent=self,
            )
            self.dark_theme.set(self.saved_dark_theme)
            return

        self.saved_dark_theme = selected_theme
        self._apply_theme()

    def _apply_theme(self):
        if self.dark_theme.get():
            colors = {
                "background": "#202124",
                "surface": "#292a2d",
                "field": "#17181a",
                "foreground": "#e8eaed",
                "muted": "#bdc1c6",
                "border": "#5f6368",
                "selection": "#3c5a78",
                "active": "#3c4043",
            }
        else:
            colors = {
                "background": "#f0f0f0",
                "surface": "#f0f0f0",
                "field": "#ffffff",
                "foreground": "#202124",
                "muted": "#5f6368",
                "border": "#bdbdbd",
                "selection": "#cce8ff",
                "active": "#e5e5e5",
            }

        self.configure(background=colors["background"])
        self.style.configure(
            ".",
            background=colors["background"],
            foreground=colors["foreground"],
            fieldbackground=colors["field"],
            bordercolor=colors["border"],
            lightcolor=colors["border"],
            darkcolor=colors["border"],
            troughcolor=colors["surface"],
        )
        self.style.configure(
            "TLabel",
            background=colors["background"],
            foreground=colors["foreground"],
        )
        self.style.configure(
            "TFrame",
            background=colors["background"],
        )
        self.style.configure(
            "TPanedwindow",
            background=colors["background"],
        )
        self.style.configure(
            "TButton",
            background=colors["surface"],
            foreground=colors["foreground"],
        )
        self.style.map(
            "TButton",
            background=[("active", colors["active"])],
            foreground=[("disabled", colors["muted"])],
        )
        self.style.configure(
            "TCheckbutton",
            background=colors["background"],
            foreground=colors["foreground"],
        )
        self.style.map(
            "TCheckbutton",
            background=[("active", colors["active"])],
            foreground=[("disabled", colors["muted"])],
        )
        self.style.configure(
            "TEntry",
            fieldbackground=colors["field"],
            foreground=colors["foreground"],
        )
        self.style.configure(
            "TCombobox",
            background=colors["surface"],
            fieldbackground=colors["field"],
            foreground=colors["foreground"],
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", colors["field"])],
            foreground=[("readonly", colors["foreground"])],
        )
        self.option_add("*TCombobox*Listbox*Background", colors["field"])
        self.option_add("*TCombobox*Listbox*Foreground", colors["foreground"])
        self.option_add(
            "*TCombobox*Listbox*selectBackground", colors["selection"]
        )
        self.option_add(
            "*TCombobox*Listbox*selectForeground", colors["foreground"]
        )
        self.call_list.configure(
            background=colors["field"],
            foreground=colors["foreground"],
            selectbackground=colors["selection"],
            selectforeground=colors["foreground"],
            highlightbackground=colors["border"],
            highlightcolor=colors["selection"],
        )
        for widget in (self.system_editor, self.user_editor, self.choices_editor):
            widget.configure(
                background=colors["field"],
                foreground=colors["foreground"],
                insertbackground=colors["foreground"],
                selectbackground=colors["selection"],
                selectforeground=colors["foreground"],
                highlightbackground=colors["border"],
                highlightcolor=colors["selection"],
            )

    def _populate_calls(self, selected_index=0):
        self.call_list.delete(0, tk.END)
        for call in self.calls:
            self.call_list.insert(tk.END, call.label)
        if self.calls:
            selected_index = min(selected_index, len(self.calls) - 1)
            self.call_list.selection_set(selected_index)
            self.call_list.activate(selected_index)
            self._show_call(selected_index)

    def _system_text(self):
        return self.system_editor.get("1.0", "end-1c")

    def _user_text(self):
        return self.user_editor.get("1.0", "end-1c")

    def _choices_text(self):
        return self.choices_editor.get("1.0", "end-1c")

    def _capture_current_draft(self):
        if self.selected_call is None:
            return
        key = self.selected_call.prompt_id
        system_text = self._system_text()
        user_text = self._user_text()
        choices = self._choices_text()
        temperature = self.temperature_entry.get().strip()
        name = self.prompt_name.get().strip()
        game = self.game_var.get()
        (
            original_system,
            original_user,
            original_choices,
            original_temperature,
            original_name,
            original_game,
        ) = self._prompt_values(self.selected_call)
        if (
            system_text != original_system
            or user_text != original_user
            or choices != original_choices
            or temperature != original_temperature
            or name != original_name
            or game != original_game
        ):
            self.prompt_drafts[key] = (
                system_text,
                user_text,
                choices,
                temperature,
                name,
                game,
            )
        else:
            self.prompt_drafts.pop(key, None)

        if self.selected_event is not None:
            game, event = self.selected_event
            hotkey = self.hotkey_entry.get().strip()
            original_hotkey = self.hotkeys[game].get(event, "")
            if hotkey != original_hotkey:
                self.hotkey_drafts[self.selected_event] = hotkey
            else:
                self.hotkey_drafts.pop(self.selected_event, None)

    def _prompt_values(self, call):
        prompt = self.prompt_overrides.get(call.prompt_id)
        if prompt is None:
            raise ValueError(f"No saved prompt exists for {call.prompt_id}.")
        return (
            prompt["system"],
            prompt["user"],
            repr(prompt["choices"]),
            "" if prompt["temperature"] is None else str(prompt["temperature"]),
            prompt["name"],
            prompt["game"],
        )

    def _is_dirty(self):
        self._capture_current_draft()
        return bool(self.prompt_drafts or self.hotkey_drafts)

    def _on_select(self, _event=None):
        selection = self.call_list.curselection()
        if not selection:
            return
        self._capture_current_draft()
        self._show_call(selection[0])

    def _show_call(self, index):
        self.selected_call = self.calls[index]
        call_key = self.selected_call.prompt_id
        values = self._prompt_values(self.selected_call)
        system_text, user_text, choices, temperature, name, game = (
            self.prompt_drafts.get(call_key, values)
        )
        self.system_editor.delete("1.0", tk.END)
        self.system_editor.insert("1.0", system_text)
        self.user_editor.delete("1.0", tk.END)
        self.user_editor.insert("1.0", user_text)
        self.choices_editor.delete("1.0", tk.END)
        self.choices_editor.insert("1.0", choices)
        self.temperature_entry.delete(0, tk.END)
        self.temperature_entry.insert(0, temperature)
        self.prompt_name.set(name)
        self.prompt_name_entry.configure(state="normal")
        self.game_var.set(game)
        mapped_event = HOTKEY_EVENTS_BY_METHOD.get(self.selected_call.action)
        self.hotkey_entry.configure(state="normal")
        self.hotkey_entry.delete(0, tk.END)
        if mapped_event is None:
            self.selected_event = ("Custom Prompts", self.selected_call.prompt_id)
            self.hotkey_label.set("Prompt hotkey")
            hotkey = self.hotkeys["Custom Prompts"].get(
                self.selected_call.prompt_id, ""
            )
            self.hotkey_entry.insert(
                0, self.hotkey_drafts.get(self.selected_event, hotkey)
            )
        else:
            self.selected_event = mapped_event
            game, event = mapped_event
            self.hotkey_label.set(f"Hotkey ({game})")
            self.hotkey_entry.insert(
                0,
                self.hotkey_drafts.get(
                    self.selected_event, self.hotkeys[game][event]
                ),
            )
        has_hotkey_draft = (
            self.selected_event is not None
            and self.selected_event in self.hotkey_drafts
        )
        suffix = (
            " (unsaved)"
            if call_key in self.prompt_drafts or has_hotkey_draft
            else ""
        )
        self.status.set(f"Editing {self.selected_call.label}{suffix}")
        self.remove_prompt_button.configure(
            state=(
                "normal"
                if sum(
                    call.action == self.selected_call.action for call in self.calls
                )
                > 1
                else "disabled"
            )
        )

    def _add_prompt(self):
        if self.selected_call is None:
            return
        self._capture_current_draft()
        if not self._save():
            return
        try:
            if load_prompts() != self.prompt_overrides:
                raise RuntimeError(
                    "Prompt settings changed outside this editor. Reload before "
                    "adding a prompt."
                )
            source_prompt = self.prompt_overrides[self.selected_call.prompt_id]
            prompt_id = f"custom-{uuid4().hex}"
            existing_names = {
                prompt["name"].strip().casefold()
                for prompt in self.prompt_overrides.values()
            }
            prompt_name = "New Prompt"
            suffix = 2
            while prompt_name.casefold() in existing_names:
                prompt_name = f"New Prompt {suffix}"
                suffix += 1
            updated_prompts = dict(self.prompt_overrides)
            updated_prompts[prompt_id] = {
                "action": prompt_id,
                "system": "",
                "user": "",
                "choices": None,
                "temperature": None,
                "game": source_prompt["game"],
                "name": prompt_name,
            }
            self.prompt_overrides = save_prompts(updated_prompts)
            entry = PromptEntry(
                prompt_id=prompt_id,
                action=prompt_id,
                name=prompt_name,
            )
            self.calls.append(entry)
            self._populate_calls(self.calls.index(entry))
            self.status.set("Added a blank prompt. Edit it, then save to apply.")
        except (OSError, RuntimeError, ValueError) as error:
            messagebox.showerror("Could not add prompt", str(error), parent=self)

    def _remove_prompt(self):
        if self.selected_call is None:
            return
        if (
            self.selected_call.action in HOTKEY_EVENTS_BY_METHOD
            and sum(
                call.action == self.selected_call.action for call in self.calls
            ) <= 1
        ):
            messagebox.showwarning(
                "Keep one prompt",
                "Each AutoTyper action must keep at least one prompt.",
                parent=self,
            )
            return
        self._capture_current_draft()
        call_key = self.selected_call.prompt_id
        if not messagebox.askyesno(
            "Remove prompt",
            f"Remove {self.selected_call.label} and discard its unsaved edits?",
            parent=self,
        ):
            return
        try:
            if load_prompts() != self.prompt_overrides:
                raise RuntimeError(
                    "Prompt settings changed outside this editor. Reload before "
                    "removing a prompt."
                )
            updated_prompts = dict(self.prompt_overrides)
            updated_prompts.pop(call_key)
            if load_hotkeys() != self.hotkeys:
                raise RuntimeError(
                    "Hotkey settings changed outside this editor. Reload before "
                    "removing a prompt."
                )
            updated_hotkeys = {
                game: dict(game_hotkeys)
                for game, game_hotkeys in self.hotkeys.items()
            }
            updated_hotkeys["Custom Prompts"].pop(call_key, None)
            self.hotkeys = save_hotkeys(updated_hotkeys)
            self.prompt_overrides = save_prompts(updated_prompts)
            selected_index = self.calls.index(self.selected_call)
            self.calls.remove(self.selected_call)
            self.prompt_drafts.pop(call_key, None)
            self.hotkey_drafts.pop(("Custom Prompts", call_key), None)
            if self.calls:
                self._populate_calls(min(selected_index, len(self.calls) - 1))
            else:
                self.selected_call = None
            self.status.set("Removed prompt. Restart the bot to apply.")
        except (OSError, RuntimeError, ValueError) as error:
            messagebox.showerror("Could not remove prompt", str(error), parent=self)

    def _save(self):
        self._capture_current_draft()
        if not self.prompt_drafts:
            return True
        try:
            if load_prompts() != self.prompt_overrides:
                raise RuntimeError(
                    "Prompt settings changed outside this editor. Reload before "
                    "saving to avoid overwriting those changes."
                )
            updated_prompts = dict(self.prompt_overrides)
            name_updates = []
            for call_key, (
                system_text,
                user_text,
                choices_expression,
                temperature_text,
                name,
                game,
            ) in self.prompt_drafts.items():
                call = next(
                    call
                    for call in self.calls
                    if call.prompt_id == call_key
                )
                choices_expression = choices_expression.strip()
                if not choices_expression:
                    raise ValueError(
                        f"{call.name}: enter a choices list/tuple or None."
                    )
                if not system_text.strip() and not user_text.strip():
                    raise ValueError(
                        f"{call.name}: enter at least one system or user message."
                    )
                try:
                    parsed_choices = ast.literal_eval(choices_expression)
                except (SyntaxError, ValueError) as error:
                    raise ValueError(
                        f"{call.name}: choices must be a literal list, tuple, or None."
                    ) from error
                if parsed_choices is not None and not isinstance(
                    parsed_choices, (list, tuple)
                ):
                    raise ValueError(
                        f"{call.name}: choices must be a literal list, tuple, or None."
                    )
                choices_are_none = parsed_choices is None
                has_choice_placeholder = (
                    "{choice}" in system_text or "{choice}" in user_text
                )
                if has_choice_placeholder and (
                    choices_are_none or not parsed_choices
                ):
                    raise ValueError(
                        f"{call.name}: this prompt uses {{choice}}; add at least "
                        "one choice value."
                    )

                temperature_text = temperature_text.strip()
                if temperature_text:
                    try:
                        temperature = ast.literal_eval(temperature_text)
                    except (SyntaxError, ValueError) as error:
                        raise ValueError(
                            f"{call.name}: temperature must be a number from 0 to 2."
                        ) from error
                    if (
                        isinstance(temperature, bool)
                        or not isinstance(temperature, (int, float))
                        or not 0 <= temperature <= 2
                    ):
                        raise ValueError(
                            f"{call.name}: temperature must be a number from 0 to 2."
                        )
                else:
                    temperature = None
                name = name.strip()
                if not name:
                    raise ValueError("Enter a prompt name.")
                if game not in PROMPT_GAMES:
                    raise ValueError(f"{name}: select a valid game.")

                updated_prompts[call.prompt_id] = {
                    "action": call.action,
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
                name_updates.append((call, name))

            selected_key = (
                self.selected_call.prompt_id
                if self.selected_call is not None
                else None
            )
            new_index = next(
                index for index, call in enumerate(self.calls)
                if selected_key == call.prompt_id
            )
            self.prompt_overrides = save_prompts(updated_prompts)
            for call, name in name_updates:
                call.name = name
            self.prompt_drafts.clear()
            self._populate_calls(new_index)
            self.status.set(
                "Saved to project prompt settings. Restart the bot to apply."
            )
            return True
        except (
            OSError,
            RuntimeError,
            StopIteration,
            SyntaxError,
            ValueError,
        ) as error:
            messagebox.showerror("Could not save prompt", str(error))
            return False

    def _save_and_restart_bot(self):
        self._capture_current_draft()
        updated_hotkeys = {
            game: dict(game_hotkeys)
            for game, game_hotkeys in self.hotkeys.items()
        }
        try:
            for (game, event), hotkey in self.hotkey_drafts.items():
                if game == "Custom Prompts" and not hotkey.strip():
                    updated_hotkeys[game].pop(event, None)
                else:
                    updated_hotkeys[game][event] = hotkey
            updated_hotkeys = validate_hotkeys(updated_hotkeys)
            if load_hotkeys() != self.hotkeys:
                raise RuntimeError(
                    "Hotkey settings changed outside this editor. Reload the "
                    "file before saving."
                )
        except (OSError, ValueError, RuntimeError) as error:
            messagebox.showerror("Invalid hotkey", str(error))
            return False
        if not self._save():
            return False
        try:
            self.hotkeys = save_hotkeys(updated_hotkeys)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not save hotkey", str(error))
            return False
        self.hotkey_drafts.clear()
        if self.selected_event is not None:
            game, event = self.selected_event
            self.hotkey_entry.configure(state="normal")
            self.hotkey_entry.delete(0, tk.END)
            self.hotkey_entry.insert(0, self.hotkeys[game].get(event, ""))
        if not self.managed_by_autotyper:
            bot_path = Path(__file__).with_name("autoTyper.py")
            try:
                subprocess.Popen(
                    [sys.executable, str(bot_path)],
                    cwd=bot_path.parent,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as error:
                messagebox.showerror("Could not restart bot", str(error))
                return False
        self.restart_requested = True
        self.destroy()
        return True

    def _close_editor(self):
        self.close_requested = True
        self.destroy()

    def _reload(self):
        if self._is_dirty() and not messagebox.askyesno(
            "Discard changes?",
            "Reloading will discard your unsaved edits.",
            parent=self,
        ):
            return
        try:
            prompts = load_prompts()
            calls = prompt_entries(prompts)
            hotkeys = load_hotkeys()
            self.prompt_drafts.clear()
            self.hotkey_drafts.clear()
            self.calls = calls
            self.prompt_overrides = prompts
            self.hotkeys = hotkeys
            self._populate_calls()
            self.status.set("Reloaded project prompt settings")
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not reload prompts", str(error))


if __name__ == "__main__":
    managed = "--managed-by-autotyper" in sys.argv[1:]
    editor = PromptEditor(managed_by_autotyper=managed)
    editor.mainloop()
    if editor.restart_requested and managed:
        raise SystemExit(RESTART_REQUEST_EXIT_CODE)
    if editor.close_requested and managed:
        raise SystemExit(EDITOR_CLOSED_EXIT_CODE)
