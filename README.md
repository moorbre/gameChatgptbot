# Game Chatbot

## Install Python dependencies

The project uses `keyboard`, `pyautogui`, `SpeechRecognition`, and `PyAudio`.
`PyAudio` is needed for microphone input used by speech-to-text. From the
repository root, create and activate a virtual environment, then install them:

```powershell
cd .idea\code
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install keyboard pyautogui SpeechRecognition PyAudio
```

`tkinter` is used by the prompt editor and is included with standard Windows
Python installations. Ollama is installed separately, as described below.

## Set up the local Llama 3.2 model

This project uses Ollama to run Llama 3.2 locally. `ModelHandler` sends chat requests to Ollama at `http://localhost:11434` by default.

1. Install Ollama for Windows from [ollama.com/download](https://ollama.com/download).
2. Open PowerShell and download the model:

   ```powershell
   ollama pull llama3.2
   ```

3. Confirm the model is available and can respond:

   ```powershell
   ollama list
   ollama run llama3.2
   ```

   Type `/bye` to exit the interactive model prompt. Ollama must be running in the background while you use the project.

4. Run the project from its code directory using the Python environment with the project's dependencies installed:

   ```powershell
   cd .idea\code
   python Typer.py
   ```

   Press `Ctrl+F1` through `Ctrl+F12` to trigger the configured chat messages; press `End` to exit.

## Edit chat prompts

`autoTyper.py` opens the prompt editor automatically on startup. To run the editor
on its own, start it from the code directory:

```powershell
cd .idea\code
python PromptEditor.py
```

Select a prompt to edit its System and User messages in separate free-form boxes,
along with its optional random-choice list. Separate multiple messages within
each role with a blank line. Switch between prompts without saving, then click
**Save & Restart Bot** when ready. Put `{choice}` in a message to insert the
selected value there; if no placeholder is present, the selected value is added
as a separate user message. The editor validates the updated Python before
saving, then restarts the bot and reloads the updated prompts.
For prompts invoked by `autoTyper.py`, edit the game-scoped **Hotkey** field as
well (for example, `shift+equal` or `ctrl+f1`); changes are saved in
`hotkeys.json`. The same key may be assigned to prompts in different games.
`stt_message` has a Global hotkey (`ctrl+f10` by default) and sends to whichever
supported game is focused. Prompts without an `autoTyper.py` trigger are marked
as unbound. Closing the prompt editor also stops `autoTyper.py`.

## Automatic game detection

Run the detection scaffold from the same directory:

```powershell
cd .idea\code
python autoTyper.py
```

It detects Rocket League, Counter-Strike 2, and Dota 2 by their Windows process names. While Rocket League is the foreground window, press `+` when your team scores, `-` when the other team scores, `*` for a motivational message, `/` for a demotivational message, or `.` for a fake quick-chat message. On a US keyboard, `+` is `Shift` + `=` and `*` is `Shift` + `8`. The corresponding chat message is generated and typed. Score input is manual for now; automatic game-state reading for other event types is not implemented yet. Press `Ctrl+C` to stop it.

To test without opening a game, run `python autoTyper.py --debug` to simulate
Rocket League, or choose another profile with
`python autoTyper.py --debug "Counter-Strike 2"` or
`python autoTyper.py --debug "Dota 2"`. Press that game's configured hotkeys to
generate prompts; debug mode prints the messages instead of typing into the
active window.

If Ollama is listening on a different address, set `OLLAMA_HOST` to that base URL before starting the project:

```powershell
$env:OLLAMA_HOST = "http://your-ollama-host:11434"
cd .idea\code
python Typer.py
```

The configured model name is `llama3.2`. If you change it in `ModelHandler.py`, pull that model with `ollama pull <model-name>` first.
