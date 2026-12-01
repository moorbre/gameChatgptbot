# Game Chatbot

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

## Automatic game detection

Run the detection scaffold from the same directory:

```powershell
cd .idea\code
python autoTyper.py
```

It detects Rocket League, Counter-Strike 2, and Dota 2 by their Windows process names. While Rocket League is the foreground window, press `+` when your team scores, `-` when the other team scores, `*` for a motivational message, `/` for a demotivational message, or `.` for a fake quick-chat message. On a US keyboard, `+` is `Shift` + `=` and `*` is `Shift` + `8`. The corresponding chat message is generated and typed. Score input is manual for now; automatic game-state reading for other event types is not implemented yet. Press `Ctrl+C` to stop it.

If Ollama is listening on a different address, set `OLLAMA_HOST` to that base URL before starting the project:

```powershell
$env:OLLAMA_HOST = "http://your-ollama-host:11434"
cd .idea\code
python Typer.py
```

The configured model name is `llama3.2`. If you change it in `ModelHandler.py`, pull that model with `ollama pull <model-name>` first.
