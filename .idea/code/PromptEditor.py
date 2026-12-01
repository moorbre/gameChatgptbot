import ast
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional, Tuple

from Hotkeys import (
    HOTKEY_EVENTS_BY_METHOD,
    load_hotkeys,
    save_hotkeys,
    validate_hotkeys,
)


MODEL_HANDLER_PATH = Path(__file__).with_name("ModelHandler.py")
EDITOR_SETTINGS_PATH = Path.home() / ".gamechatbot_prompt_editor.json"
RESTART_REQUEST_EXIT_CODE = 75
EDITOR_CLOSED_EXIT_CODE = 76


@dataclass
class ChatCall:
    method: str
    index: int
    start: int
    end: int
    expression: str
    choices_start: int
    choices_end: int
    choices_expression: str
    temperature_range: Optional[Tuple[int, int]]
    temperature_expression: Optional[str]
    temperature_insert: int

    @property
    def label(self):
        suffix = f" ({self.index + 1})" if self.index else ""
        return f"{self.method}{suffix}"


class ChatCallVisitor(ast.NodeVisitor):
    def __init__(self, source):
        self.source = source
        self.lines = source.splitlines(keepends=True)
        self.class_name = None
        self.method_name = None
        self.calls = []
        self.assignments = {}

    def visit_ClassDef(self, node):
        previous_class = self.class_name
        self.class_name = node.name
        self.generic_visit(node)
        self.class_name = previous_class

    def visit_FunctionDef(self, node):
        previous_method = self.method_name
        self.method_name = node.name
        self.generic_visit(node)
        self.method_name = previous_method

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        is_chat_call = (
            self.class_name == "ModelHandler"
            and self.method_name is not None
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_chat"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        )
        if is_chat_call and node.args:
            expression = node.args[0]
            start = self._offset(expression.lineno, expression.col_offset)
            end = self._offset(expression.end_lineno, expression.end_col_offset)
            choices_keyword = next(
                (keyword for keyword in node.keywords if keyword.arg == "choices"),
                None,
            )
            if choices_keyword is None:
                raise ValueError(
                    f"{self.method_name} must pass choices= to self._chat."
                )
            choices_expression = choices_keyword.value
            if isinstance(choices_expression, ast.Name):
                choices_expression = self.assignments.get(
                    (self.method_name, choices_expression.id), choices_expression
                )
            choices_start = self._offset(
                choices_expression.lineno, choices_expression.col_offset
            )
            choices_end = self._offset(
                choices_expression.end_lineno, choices_expression.end_col_offset
            )
            temperature_keyword = next(
                (keyword for keyword in node.keywords if keyword.arg == "temperature"),
                None,
            )
            if temperature_keyword is None:
                temperature_range = None
                temperature_expression = None
            else:
                temperature_node = temperature_keyword.value
                temperature_range = (
                    self._offset(
                        temperature_node.lineno, temperature_node.col_offset
                    ),
                    self._offset(
                        temperature_node.end_lineno,
                        temperature_node.end_col_offset,
                    ),
                )
                temperature_expression = self.source[
                    temperature_range[0] : temperature_range[1]
                ]
            choices_argument = choices_keyword.value
            temperature_insert = self._offset(
                choices_argument.end_lineno, choices_argument.end_col_offset
            )
            self.calls.append(
                ChatCall(
                    method=self.method_name,
                    index=sum(call.method == self.method_name for call in self.calls),
                    start=start,
                    end=end,
                    expression=self.source[start:end],
                    choices_start=choices_start,
                    choices_end=choices_end,
                    choices_expression=self.source[choices_start:choices_end],
                    temperature_range=temperature_range,
                    temperature_expression=temperature_expression,
                    temperature_insert=temperature_insert,
                )
            )
        self.generic_visit(node)

    def visit_Assign(self, node):
        if self.class_name == "ModelHandler" and self.method_name is not None:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.assignments[
                        (self.method_name, target.id)
                    ] = node.value
        self.generic_visit(node)

    def _offset(self, line_number, byte_column):
        line = self.lines[line_number - 1]
        character_column = len(line.encode("utf-8")[:byte_column].decode("utf-8"))
        return sum(len(line) for line in self.lines[:line_number - 1]) + character_column


def read_source(path):
    with path.open("r", encoding="utf-8", newline="") as source_file:
        return source_file.read()


def find_prompt_calls(source):
    tree = ast.parse(source)
    visitor = ChatCallVisitor(source)
    visitor.visit(tree)
    return sorted(visitor.calls, key=lambda call: call.start)


def messages_to_text(expression):
    message_list = ast.parse(expression, mode="eval").body
    if not isinstance(message_list, (ast.List, ast.Tuple)):
        raise ValueError("Prompt messages must be a list or tuple.")
    messages = {"system": [], "user": []}
    for message in message_list.elts:
        if not isinstance(message, ast.Dict):
            raise ValueError("Each prompt message must be a dictionary.")
        values = {
            key.value: value
            for key, value in zip(message.keys, message.values)
            if isinstance(key, ast.Constant) and isinstance(key.value, str)
        }
        role_node = values.get("role")
        content_node = values.get("content")
        if (
            not isinstance(role_node, ast.Constant)
            or role_node.value not in messages
            or content_node is None
        ):
            raise ValueError("Prompt messages must have a system or user role.")
        if isinstance(content_node, ast.Constant) and isinstance(
            content_node.value, str
        ):
            content = content_node.value
        elif (
            isinstance(content_node, ast.Name)
            and content_node.id == "stt_text"
        ):
            content = "{stt_text}"
        elif (
            isinstance(content_node, ast.BinOp)
            and isinstance(content_node.op, ast.Add)
        ):
            content = expression_to_content(content_node)
        else:
            raise ValueError("This prompt has an unsupported dynamic message value.")
        messages[role_node.value].append(content)
    return (
        "\n\n".join(messages["system"]),
        "\n\n".join(messages["user"]),
    )


def expression_to_content(expression):
    if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
        return expression.value
    if isinstance(expression, ast.Name) and expression.id == "stt_text":
        return "{stt_text}"
    if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Add):
        return expression_to_content(expression.left) + expression_to_content(
            expression.right
        )
    raise ValueError("This prompt has an unsupported dynamic message value.")


def content_to_expression(content):
    parts = content.split("{stt_text}")
    expressions = []
    for index, part in enumerate(parts):
        if part:
            expressions.append(repr(part))
        if index < len(parts) - 1:
            expressions.append("stt_text")
    return " + ".join(expressions) if expressions else "''"


def messages_from_text(system_text, user_text):
    messages = []
    for role, text in (("system", system_text), ("user", user_text)):
        if not text.strip():
            continue
        for content in text.split("\n\n"):
            content_expression = content_to_expression(content)
            messages.append(
                f'{{"role": {role!r}, "content": {content_expression}}}'
            )
    return "[\n" + ",\n".join(f"    {message}" for message in messages) + "\n]"


class PromptEditor(tk.Tk):
    def __init__(self, path=MODEL_HANDLER_PATH, managed_by_autotyper=False):
        super().__init__()
        self.path = path
        self.managed_by_autotyper = managed_by_autotyper
        self.restart_requested = False
        self.close_requested = False
        self.title("ModelHandler Chat Prompt Editor")
        self.geometry("1000x700")
        self.minsize(720, 480)
        self.protocol("WM_DELETE_WINDOW", self._close_editor)
        self.style = ttk.Style(self)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")
        self.dark_theme = tk.BooleanVar(value=self._load_dark_theme())
        self.saved_dark_theme = self.dark_theme.get()

        self.source = read_source(self.path)
        self.calls = find_prompt_calls(self.source)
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
            text="Select a prompt, edit its message and optional choices, then save.",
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
        ttk.Button(buttons, text="Reload file", command=self._reload).pack(
            side="left", padx=(8, 0)
        )
        self.status = tk.StringVar(value=f"Editing {self.path}")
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

    def _source_line_endings(self, text):
        newline = "\r\n" if "\r\n" in self.source else "\n"
        return text.replace("\r\n", "\n").replace("\n", newline)

    def _capture_current_draft(self):
        if self.selected_call is None:
            return
        key = (self.selected_call.method, self.selected_call.index)
        system_text = self._system_text()
        user_text = self._user_text()
        choices = self._choices_text()
        temperature = self.temperature_entry.get().strip()
        original_system, original_user = messages_to_text(
            self.selected_call.expression
        )
        original_choices = self.selected_call.choices_expression.replace(
            "\r\n", "\n"
        )
        original_temperature = self.selected_call.temperature_expression
        if original_temperature in (None, "None"):
            original_temperature = ""
        if (
            system_text != original_system
            or user_text != original_user
            or choices != original_choices
            or temperature != original_temperature
        ):
            self.prompt_drafts[key] = (
                system_text,
                user_text,
                choices,
                temperature,
            )
        else:
            self.prompt_drafts.pop(key, None)

        if self.selected_event is not None:
            game, event = self.selected_event
            hotkey = self.hotkey_entry.get().strip()
            original_hotkey = self.hotkeys[game][event]
            if hotkey != original_hotkey:
                self.hotkey_drafts[self.selected_event] = hotkey
            else:
                self.hotkey_drafts.pop(self.selected_event, None)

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
        call_key = (self.selected_call.method, self.selected_call.index)
        system_text, user_text = messages_to_text(self.selected_call.expression)
        system_text, user_text, choices, temperature = self.prompt_drafts.get(
            call_key,
            (
                system_text,
                user_text,
                self.selected_call.choices_expression.replace("\r\n", "\n"),
                (
                    ""
                    if self.selected_call.temperature_expression in (None, "None")
                    else self.selected_call.temperature_expression
                ),
            ),
        )
        self.system_editor.delete("1.0", tk.END)
        self.system_editor.insert("1.0", system_text)
        self.user_editor.delete("1.0", tk.END)
        self.user_editor.insert("1.0", user_text)
        self.choices_editor.delete("1.0", tk.END)
        self.choices_editor.insert("1.0", choices)
        self.temperature_entry.delete(0, tk.END)
        self.temperature_entry.insert(0, temperature)
        self.selected_event = HOTKEY_EVENTS_BY_METHOD.get(self.selected_call.method)
        self.hotkey_entry.configure(state="normal")
        self.hotkey_entry.delete(0, tk.END)
        if self.selected_event is None:
            self.hotkey_label.set("Hotkey")
            self.hotkey_entry.insert(0, "Not bound in autoTyper")
            self.hotkey_entry.configure(state="readonly")
        else:
            game, event = self.selected_event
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

    def _save(self):
        self._capture_current_draft()
        if not self.prompt_drafts:
            return True
        try:
            disk_source = read_source(self.path)
            if disk_source != self.source:
                raise RuntimeError(
                    "ModelHandler.py changed outside this editor. Reload the file "
                    "before saving to avoid overwriting those changes."
                )
            replacements = {}
            for call_key, (
                system_text,
                user_text,
                choices_expression,
                temperature_text,
            ) in self.prompt_drafts.items():
                call = next(
                    call
                    for call in self.calls
                    if (call.method, call.index) == call_key
                )
                expression = messages_from_text(system_text, user_text)
                choices_expression = choices_expression.strip()
                if not choices_expression:
                    raise ValueError(
                        f"{call.method}: enter a choices list/tuple or None."
                    )

                parsed_expression = ast.parse(expression, mode="eval").body
                parsed_choices = ast.parse(choices_expression, mode="eval").body
                if (
                    not isinstance(parsed_expression, (ast.List, ast.Tuple))
                    or not parsed_expression.elts
                ):
                    raise ValueError(
                        f"{call.method}: enter at least one system or user message."
                    )
                choices_are_none = (
                    isinstance(parsed_choices, ast.Constant)
                    and parsed_choices.value is None
                )
                if not choices_are_none and not isinstance(
                    parsed_choices, (ast.List, ast.Tuple)
                ):
                    raise ValueError(
                        f"{call.method}: choices must be a Python list, tuple, or None."
                    )
                has_choice_placeholder = any(
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and "{choice}" in node.value
                    for node in ast.walk(parsed_expression)
                )
                if has_choice_placeholder and (
                    choices_are_none or not parsed_choices.elts
                ):
                    raise ValueError(
                        f"{call.method}: this prompt uses {{choice}}; add at least "
                        "one choice value."
                    )

                temperature_text = temperature_text.strip()
                if temperature_text:
                    try:
                        temperature = ast.literal_eval(temperature_text)
                    except (SyntaxError, ValueError) as error:
                        raise ValueError(
                            f"{call.method}: temperature must be a number from 0 to 2."
                        ) from error
                    if (
                        isinstance(temperature, bool)
                        or not isinstance(temperature, (int, float))
                        or not 0 <= temperature <= 2
                    ):
                        raise ValueError(
                            f"{call.method}: temperature must be a number from 0 to 2."
                        )
                    temperature_expression = repr(temperature)
                else:
                    temperature_expression = "None"

                replacements[(call.start, call.end)] = self._source_line_endings(
                    expression
                )
                choices_range = (call.choices_start, call.choices_end)
                replacement = self._source_line_endings(choices_expression)
                previous = replacements.get(choices_range)
                if previous is not None and previous != replacement:
                    raise ValueError(
                        "Multiple prompts share one choices list; give them the "
                        "same list before saving."
                    )
                replacements[choices_range] = replacement
                if call.temperature_range is None:
                    replacements[
                        (call.temperature_insert, call.temperature_insert)
                    ] = f", temperature={temperature_expression}"
                else:
                    replacements[call.temperature_range] = temperature_expression

            ranges = sorted(replacements)
            for previous, current in zip(ranges, ranges[1:]):
                if current[0] < previous[1]:
                    raise ValueError("Prompt edits overlap in ModelHandler.py.")

            updated_source = self.source
            for (start, end), replacement in sorted(
                replacements.items(), reverse=True
            ):
                updated_source = (
                    updated_source[:start] + replacement + updated_source[end:]
                )
            compile(updated_source, str(self.path), "exec")
            updated_calls = find_prompt_calls(updated_source)
            selected_key = (
                (self.selected_call.method, self.selected_call.index)
                if self.selected_call is not None
                else None
            )
            new_index = next(
                index
                for index, call in enumerate(updated_calls)
                if selected_key == (call.method, call.index)
            )
            if updated_source != self.source:
                with self.path.open("w", encoding="utf-8", newline="") as source_file:
                    source_file.write(updated_source)
            self.source = updated_source
            self.calls = updated_calls
            self.prompt_drafts.clear()
            self._populate_calls(new_index)
            self.status.set("Saved. Restart the bot to apply the prompt.")
            return True
        except (OSError, SyntaxError, RuntimeError, StopIteration, ValueError) as error:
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
            self.hotkey_entry.insert(0, self.hotkeys[game][event])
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
            source = read_source(self.path)
            calls = find_prompt_calls(source)
            hotkeys = load_hotkeys()
            self.prompt_drafts.clear()
            self.hotkey_drafts.clear()
            self.source = source
            self.calls = calls
            self.hotkeys = hotkeys
            self._populate_calls()
            self.status.set("Reloaded from ModelHandler.py")
        except (OSError, SyntaxError) as error:
            messagebox.showerror("Could not reload file", str(error))


if __name__ == "__main__":
    managed = "--managed-by-autotyper" in sys.argv[1:]
    editor = PromptEditor(managed_by_autotyper=managed)
    editor.mainloop()
    if editor.restart_requested and managed:
        raise SystemExit(RESTART_REQUEST_EXIT_CODE)
    if editor.close_requested and managed:
        raise SystemExit(EDITOR_CLOSED_EXIT_CODE)
