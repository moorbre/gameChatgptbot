import ast
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from Hotkeys import (
    HOTKEY_EVENTS_BY_METHOD,
    load_hotkeys,
    save_hotkeys,
    validate_hotkeys,
)


MODEL_HANDLER_PATH = Path(__file__).with_name("ModelHandler.py")
RESTART_REQUEST_EXIT_CODE = 75
EDITOR_CLOSED_EXIT_CODE = 76


@dataclass
class ChatCall:
    kind: str
    method: str
    name: str
    index: int
    start: int
    end: int
    expression: str

    @property
    def label(self):
        suffix = f" ({self.index + 1})" if self.index else ""
        if self.kind == "chat":
            return f"{self.method} - _chat prompt{suffix}"
        return f"{self.method} - random.choice({self.name}){suffix}"


class ChatCallVisitor(ast.NodeVisitor):
    def __init__(self, source):
        self.source = source
        self.lines = source.splitlines(keepends=True)
        self.class_name = None
        self.method_name = None
        self.calls = []
        self.choice_names = {}
        self.list_assignments = []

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
        if (
            self.class_name == "ModelHandler"
            and self.method_name is not None
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "choice"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "random"
            and node.args
            and isinstance(node.args[0], ast.Name)
        ):
            self.choice_names.setdefault(self.method_name, set()).add(
                node.args[0].id
            )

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
            self.calls.append(
                ChatCall(
                    kind="chat",
                    method=self.method_name,
                    name="_chat prompt",
                    index=sum(call.method == self.method_name for call in self.calls),
                    start=start,
                    end=end,
                    expression=self.source[start:end],
                )
            )
        self.generic_visit(node)

    def visit_Assign(self, node):
        if (
            self.class_name == "ModelHandler"
            and self.method_name is not None
            and isinstance(node.value, (ast.List, ast.Tuple))
        ):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.list_assignments.append(
                        (self.method_name, target.id, node.value)
                    )
        self.generic_visit(node)

    def _offset(self, line_number, byte_column):
        line = self.lines[line_number - 1]
        character_column = len(line.encode("utf-8")[:byte_column].decode("utf-8"))
        return sum(len(line) for line in self.lines[:line_number - 1]) + character_column


def read_source(path):
    with path.open("r", encoding="utf-8", newline="") as source_file:
        return source_file.read()


def find_editable_expressions(source):
    tree = ast.parse(source)
    visitor = ChatCallVisitor(source)
    visitor.visit(tree)
    expressions = visitor.calls[:]
    choice_counts = {}
    for method, name, node in visitor.list_assignments:
        if name not in visitor.choice_names.get(method, set()):
            continue
        start = visitor._offset(node.lineno, node.col_offset)
        end = visitor._offset(node.end_lineno, node.end_col_offset)
        key = (method, name)
        index = choice_counts.get(key, 0)
        choice_counts[key] = index + 1
        expressions.append(
            ChatCall(
                kind="choice",
                method=method,
                name=name,
                index=index,
                start=start,
                end=end,
                expression=source[start:end],
            )
        )
    return sorted(expressions, key=lambda expression: expression.start)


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

        self.source = read_source(self.path)
        self.expressions = find_editable_expressions(self.source)
        self.hotkeys = load_hotkeys()
        self.selected_call = None
        self.selected_event = None
        self.selected_hotkey = ""

        self._build_ui()
        self._populate_calls()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        ttk.Label(
            self,
            text="Select a chat prompt or random-choice list, edit it, and save to ModelHandler.py.",
            padding=(12, 10),
        ).grid(row=0, column=0, sticky="w")

        panes = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        panes.grid(row=1, column=0, sticky="nsew", padx=12)

        call_frame = ttk.Frame(panes, padding=(0, 0, 8, 0))
        editor_frame = ttk.Frame(panes)
        panes.add(call_frame, weight=1)
        panes.add(editor_frame, weight=4)

        ttk.Label(call_frame, text="Chat calls").pack(anchor="w", pady=(0, 6))
        self.call_list = tk.Listbox(call_frame, exportselection=False)
        self.call_list.pack(fill="both", expand=True)
        self.call_list.bind("<<ListboxSelect>>", self._on_select)

        ttk.Label(
            editor_frame,
            text="Messages (Python expression)",
        ).pack(anchor="w", pady=(0, 6))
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
        text_frame = ttk.Frame(editor_frame)
        text_frame.pack(fill="both", expand=True)
        self.editor = tk.Text(text_frame, wrap="none", undo=True, font=("Consolas", 10))
        vertical_scroll = ttk.Scrollbar(
            text_frame, orient="vertical", command=self.editor.yview
        )
        horizontal_scroll = ttk.Scrollbar(
            text_frame, orient="horizontal", command=self.editor.xview
        )
        self.editor.configure(
            yscrollcommand=vertical_scroll.set,
            xscrollcommand=horizontal_scroll.set,
        )
        self.editor.grid(row=0, column=0, sticky="nsew")
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        text_frame.rowconfigure(0, weight=1)
        text_frame.columnconfigure(0, weight=1)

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

    def _populate_calls(self, selected_index=0):
        self.call_list.delete(0, tk.END)
        for expression in self.expressions:
            self.call_list.insert(tk.END, expression.label)
        if self.expressions:
            selected_index = min(selected_index, len(self.expressions) - 1)
            self.call_list.selection_set(selected_index)
            self.call_list.activate(selected_index)
            self._show_call(selected_index)

    def _editor_text(self):
        return self.editor.get("1.0", "end-1c")

    def _is_dirty(self):
        return self.selected_call is not None and (
            self._editor_text() != self.selected_call.expression
            or (
                self.selected_event is not None
                and self.hotkey_entry.get().strip() != self.selected_hotkey
            )
        )

    def _on_select(self, _event=None):
        selection = self.call_list.curselection()
        if not selection:
            return
        next_index = selection[0]
        if self._is_dirty():
            choice = messagebox.askyesnocancel(
                "Unsaved changes",
                "Save changes to this call before switching?",
                parent=self,
            )
            if choice is None:
                self._restore_selection()
                return
            if choice:
                if not self._save_and_restart_bot():
                    self._restore_selection()
                return
        self._show_call(next_index)

    def _restore_selection(self):
        if self.selected_call is None:
            return
        index = self.expressions.index(self.selected_call)
        self.call_list.selection_clear(0, tk.END)
        self.call_list.selection_set(index)
        self.call_list.activate(index)

    def _show_call(self, index):
        self.selected_call = self.expressions[index]
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", self.selected_call.expression)
        self.selected_event = HOTKEY_EVENTS_BY_METHOD.get(self.selected_call.method)
        self.hotkey_entry.configure(state="normal")
        self.hotkey_entry.delete(0, tk.END)
        if self.selected_event is None:
            self.hotkey_label.set("Hotkey")
            self.selected_hotkey = ""
            self.hotkey_entry.insert(0, "Not bound in autoTyper")
            self.hotkey_entry.configure(state="readonly")
        else:
            game, event = self.selected_event
            self.hotkey_label.set(f"Hotkey ({game})")
            self.selected_hotkey = self.hotkeys[game][event]
            self.hotkey_entry.insert(0, self.selected_hotkey)
        self.status.set(f"Editing {self.selected_call.label}")

    def _save(self):
        if self.selected_call is None:
            return False
        expression = self._editor_text().strip()
        if not expression:
            messagebox.showerror("Invalid prompt", "The message expression is empty.")
            return False
        try:
            parsed_expression = ast.parse(expression, mode="eval").body
            if self.selected_call.kind == "choice" and not isinstance(
                parsed_expression, (ast.List, ast.Tuple)
            ):
                raise SyntaxError("A random-choice source must remain a list or tuple.")
            disk_source = read_source(self.path)
            if disk_source != self.source:
                raise RuntimeError(
                    "ModelHandler.py changed outside this editor. Reload the file "
                    "before saving to avoid overwriting those changes."
                )
            updated_source = (
                self.source[: self.selected_call.start]
                + expression
                + self.source[self.selected_call.end :]
            )
            compile(updated_source, str(self.path), "exec")
            updated_expressions = find_editable_expressions(updated_source)
            selected_key = (
                self.selected_call.kind,
                self.selected_call.method,
                self.selected_call.name,
                self.selected_call.index,
            )
            new_index = next(
                index
                for index, editable_expression in enumerate(updated_expressions)
                if (
                    editable_expression.kind,
                    editable_expression.method,
                    editable_expression.name,
                    editable_expression.index,
                )
                == selected_key
            )
            with self.path.open("w", encoding="utf-8", newline="") as source_file:
                source_file.write(updated_source)
            self.source = updated_source
            self.expressions = updated_expressions
            self._populate_calls(new_index)
            self.status.set("Saved. Restart the bot to apply the prompt.")
            return True
        except (OSError, SyntaxError, RuntimeError, StopIteration) as error:
            messagebox.showerror("Could not save prompt", str(error))
            return False

    def _save_and_restart_bot(self):
        updated_hotkeys = dict(self.hotkeys)
        try:
            if self.selected_event is not None:
                game, event = self.selected_event
                updated_hotkeys[game] = dict(updated_hotkeys[game])
                updated_hotkeys[game][event] = self.hotkey_entry.get()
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
        if self.selected_event is not None:
            game, event = self.selected_event
            self.selected_hotkey = self.hotkeys[game][event]
            self.hotkey_entry.configure(state="normal")
            self.hotkey_entry.delete(0, tk.END)
            self.hotkey_entry.insert(0, self.selected_hotkey)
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
            self.source = read_source(self.path)
            self.expressions = find_editable_expressions(self.source)
            self.hotkeys = load_hotkeys()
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
