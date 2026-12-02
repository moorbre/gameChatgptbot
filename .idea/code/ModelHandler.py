"""Loads prompts, selects them by action and game, formats choices and speech input, and sends chat requests to local Ollama."""

import json
import os
import random
from urllib.request import Request, urlopen

import speech_recognition as sr

from PromptService import PromptService
from PromptStorage import load_prompts


class ModelHandler:
    def __init__(self):
        self.ollama_url = os.environ.get(
            "OLLAMA_HOST", "http://localhost:11434"
        ).rstrip("/")
        self.default_model = "llama3.2"
        self.default_temperature = 1.2
        self.prompt_overrides = load_prompts()
        self.recognizer = sr.Recognizer()

    def refresh_client(self):
        self.ollama_url = os.environ.get(
            "OLLAMA_HOST", "http://localhost:11434"
        ).rstrip("/")
        print("Ollama endpoint refreshed")

    def generate_prompt(self, action, game=None):
        prompts = PromptService.filter_prompts(self.prompt_overrides, action=action)
        if game is None:
            default_prompt = next(iter(prompts), None)
            if default_prompt is not None:
                game = default_prompt["game"]
        if game not in (None, "Any Game"):
            prompts = PromptService.filter_prompts(prompts, game=game)
        if not prompts:
            raise ValueError(f"No prompt configured for {action} in {game or 'Any Game'}.")

        prompt = random.choice(prompts)
        prompt_text = f"{prompt['system']}\n{prompt['user']}"
        stt_text = None
        if "{stt_text}" in prompt_text:
            stt_text = self.speech_to_text()
            if not stt_text:
                return None

        messages = []
        for role, text in (
            ("system", prompt["system"]),
            ("user", prompt["user"]),
        ):
            if not text:
                continue
            for content in text.split("\n\n"):
                if "{stt_text}" in content:
                    content = content.replace("{stt_text}", stt_text)
                messages.append({"role": role, "content": content})

        response = self._chat(
            messages,
            choices=prompt["choices"],
            temperature=prompt["temperature"],
        )
        print(response)
        return self.clean_text(response)

    def _chat(self, messages, choices=None, temperature=None):
        if temperature is None:
            temperature = self.default_temperature
        elif (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not 0 <= temperature <= 2
        ):
            raise ValueError("Temperature must be a number from 0 to 2.")

        selected_choice = random.choice(choices) if choices else None
        formatted_messages = []
        choice_used = False
        for message in messages:
            content = message["content"]
            if selected_choice is not None and "{choice}" in content:
                content = content.replace("{choice}", str(selected_choice))
                choice_used = True
            formatted_messages.append({**message, "content": content})

        if selected_choice is not None and not choice_used:
            formatted_messages.append(
                {
                    "role": "user",
                    "content": f"Include one of these options: {selected_choice}",
                }
            )
        elif selected_choice is None and any(
            "{choice}" in message["content"] for message in messages
        ):
            raise ValueError("A prompt using {choice} must provide a choices list.")

        request_body = json.dumps({
            "model": self.default_model,
            "messages": formatted_messages,
            "stream": False,
            "options": {"temperature": temperature},
        }).encode("utf-8")
        request = Request(
            f"{self.ollama_url}/api/chat",
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=120) as response:
            result = json.load(response)
        return result["message"]["content"]

    def clean_text(self, text):
        if text.startswith('"') and text.endswith('"'):
            return text[1:-1]
        if text.startswith("'") and text.endswith("'"):
            return text[1:-1]
        return text

    def speech_to_text(self):
        with sr.Microphone(device_index=None) as source:
            print("Listening...")
            audio = self.recognizer.listen(source)

            try:
                print("Recognizing...")
                text = self.recognizer.recognize_google(audio)
                print(
                    f"Recognized speech from the default microphone: {text!r}",
                    flush=True,
                )
                return text
            except sr.UnknownValueError:
                print("Could not understand audio")
                return None
            except sr.RequestError as error:
                print(f"Error fetching results: {error}")
                return None
