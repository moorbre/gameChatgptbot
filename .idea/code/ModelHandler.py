import inspect
import json
import os
import random
from urllib.request import Request, urlopen

import speech_recognition as sr

from PromptStorage import load_prompts


class ModelHandler:


    def __init__(self):
        self.ollama_url = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.default_model = "llama3.2"
        self.default_temperature = 1.2 # default is 1, setting too high can take too long. Effectively changes the randomness
        self.prompt_overrides = load_prompts()
        self.current_game = None

        # Initialize recognizer
        self.recognizer = sr.Recognizer()

    def refresh_client(self):
        self.ollama_url = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        print("Ollama endpoint refreshed")

    def _chat(self, messages, choices=None, temperature=None):
        caller_frame = inspect.currentframe().f_back
        if caller_frame is not None:
            method = caller_frame.f_code.co_name
            prefix = f"{method}:"
            prompt_variants = [
                (
                    int(key[len(prefix) :]),
                    prompt,
                )
                for key, prompt in self.prompt_overrides.items()
                if key.startswith(prefix) and key[len(prefix) :].isdigit()
            ]
            prompt_variants.sort(key=lambda variant: variant[0])
            current_game = getattr(self, "current_game", None)
            if current_game is None:
                default_prompt = self.prompt_overrides.get(f"{method}:0")
                if default_prompt is not None:
                    current_game = default_prompt["game"]
            if current_game not in (None, "Any Game"):
                prompt_variants = [
                    variant
                    for variant in prompt_variants
                    if variant[1]["game"] in ("Any Game", current_game)
                ]
                if not prompt_variants:
                    raise ValueError(
                        f"No prompt for {method} applies to {current_game}."
                    )
            if prompt_variants:
                _, prompt = random.choice(prompt_variants)
                stt_text = caller_frame.f_locals.get("stt_text")
                messages = []
                for role, text in (
                    ("system", prompt["system"]),
                    ("user", prompt["user"]),
                ):
                    if not text:
                        continue
                    for content in text.split("\n\n"):
                        if "{stt_text}" in content:
                            if not isinstance(stt_text, str):
                                raise ValueError(
                                    "This prompt requires recognized speech text."
                                )
                            content = content.replace("{stt_text}", stt_text)
                        messages.append({"role": role, "content": content})
                choices = prompt["choices"]
                temperature = prompt["temperature"]

        if not messages:
            raise ValueError("This prompt has no configured messages.")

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
    def cs2_died_excuse(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def cs2_survived_excuse(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def dota2_died_excuse(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def rocketleague_scored(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def rocketleague_scored_against(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)


    def messy_phrase(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)


    def pause_phrase(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def funfact_phrase(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def sponsorship_message(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)



    def stt_message(self):
        stt_text = self.speech_to_text()
        if not stt_text:
            return None

        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def rocket_league_motivational_message(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)

    def clean_text(self, text):
        if text.startswith('"') and text.endswith('"'):
            return text[1:-1]
        elif text.startswith("'") and text.endswith("'"):
            return text[1:-1]
        else:
            return text

    def rocket_league_demotivational_message(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)



    def rocket_league_fake_quick_chat_message(self):
        response = self._chat([], choices=None)
        print(response)
        return self.clean_text(response)
# Function to convert speech to text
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
            except sr.RequestError as e:
                print("Error fetching results; {0}".format(e))
                return None
