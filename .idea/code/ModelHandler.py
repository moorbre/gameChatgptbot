import json
import os
import random
from urllib.request import Request, urlopen

import speech_recognition as sr


class ModelHandler:


    def __init__(self):
        self.ollama_url = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.default_model = "llama3.2"
        self.default_temperature = 1.2 # default is 1, setting too high can take too long. Effectively changes the randomness
        self.persona_list = ['someone who can only communicate in rhyme','a regular person', 'trump', 'an egirl', 'a really sarcastic person']

        # Initialize recognizer
        self.recognizer = sr.Recognizer()

    def refresh_client(self):
        self.ollama_url = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        print("Ollama endpoint refreshed")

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
    def cs2_died_excuse(self):
        blame_targets = ["my teammates","my marriage", "my son", "W.O.M.B.L.E", "womble", "my equipment", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "pay to win mechanics", "my upbringing", "the schools",
                         "my incredible ability to fumble in any situation", "boomers", "gen z", "literally anything unrelated to the game", "I thought I was playing valorant", "my low self esteem",
                         "the fragility of human life", "my ego", "lack of moral support", "capitalism", "being busy eating a random messy snack", "barry buying a scout"]
        response = self._chat([
                {"role": "system", "content": "limit your answers to a couple of sentences "}, # + "and answer in the persona of " + random.choice(self.persona_list)},
                {"role": "user", "content": "create a phrase that is an excuse on why you failed to win a 1v1 in counter strike, make it very obscure. Start the phrase with I only died because."},
                #{"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and blame {choice}"}
            ], choices=blame_targets)
        print(response)
        return self.clean_text(response)

    def cs2_survived_excuse(self):
        blame_targets = ["my teammates","my marriage", "my son", "my equipment", "the economy", "the enemy whilst complimenting them", "discord", "skype", "literally anything unrelated to the game", "moral support", "the enemy's incompetence", "pay to win mechanics"]
        response = self._chat([
                {"role": "system", "content": "limit your answers to a couple of sentences "}, # + "and answer in the persona of " + random.choice(self.persona_list)},
                {"role": "user", "content": "create a phrase that is a reason why you survied a round in counter strike, make it very obscure."},
               # {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and the reason I survived was because of {choice}"}
            ], choices=blame_targets)
        print(response)
        return self.clean_text(response)


    def dota2_died_excuse(self):
        blame_targets = ["my teammates","my marriage", "my son", "my equipment", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "my upbringing", "the schools",
                         "my incredible ability to fumble in any situation", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "I thought I was playing fifa", "my low self esteem",
                         "the fragility of human life", "lack of moral support", "capitalism", "being busy eating a random messy snack"]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 130 characters or less"},
                {"role": "user", "content": "create a phrase that is an excuse on why you died in a game of dota2, make it very obscure. Start the phrase with I only died because."},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and blame {choice}"}
            ], choices=blame_targets)
        print(response)
        return self.clean_text(response)


    def rocketleague_scored(self):
        despite_targets = ["my teammates","my marriage", "my son", "my equipment", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "my upbringing", "the schools",
                           "my incredible ability to fumble in any situation", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "I thought I was playing fifa", "my low self esteem",
                           "the fragility of human life", "lack of moral support", "capitalism", "being busy eating a random messy snack"]

        response = self._chat([
                {"role": "system", "content": "You can only respond in 100 characters or less"},
                {"role": "user", "content": "create a phrase explaining how we scored in rocket league in spite of something, do not comment on the score"},
               # {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and add in that is was despite {choice}, do not mention anything to do with physics"}
            ], choices=despite_targets)
        print(response)
        return self.clean_text(response)

    def rocketleague_scored_against(self):
        blame_targets = ["my teammates","my marriage", "my son", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "my upbringing", "the schools",
                         "my incredible ability to fumble in any situation", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "I thought I was playing fifa", "my low self esteem",
                         "the fragility of human life", "lack of moral support", "capitalism", "being busy eating a random messy snack"]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "create a phrase making an excuse of why we got scored on in rocket league"}#,
                #{"role": "user", "content": "make it even more obscure"},
                #{"role": "user", "content": "make it even more obscure and add in that is was despite " + random.choice(blame_targets) + ", do not mention anything to do with physics"}
            ], choices=None)
        print(response)
        return self.clean_text(response)


    def messy_phrase(self):
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "Whats the most digusting snack you could imagine eating, try combining multiple food items, start your answer with 'sorry I was busy eating' "},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ], choices=None)
        print(response)
        return self.clean_text(response)


    def pause_phrase(self):
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "create a message venting frustration of a game being paused"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ], choices=None)
        print(response)
        return self.clean_text(response)

    def funfact_phrase(self):
        response = self._chat([
                {"role": "system", "content": "You can only respond in 300 characters or less"},
                {"role": "user", "content": "give me a fun fact"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ], choices=None)
        print(response)
        return self.clean_text(response)

    def sponsorship_message(self):
        sponsor_list = ["BetterHelp", "Squarespace", "Audible", "NordVPN", "Skillshare", "ExpressVPN", "Manscaped", "Raycon", "HelloFresh", "Dollar Shave Club", "Surfshark", "Raid: Shadow Legends", "World of Tanks", ]
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 500 characters or less"},
                {"role": "user", "content": "write a short sponsorship message for the sponsor {choice}start the message with This counter strike clutch was brought to you by"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ], choices=sponsor_list)
        print(response)
        return self.clean_text(response)



    def stt_message(self):
        stt_text = self.speech_to_text()
        if not stt_text:
            return None

        response = self._chat([
    {"role": 'user', "content": 'rephrase this in a weird and obscure way but keep the message length roughly the same : ' + stt_text}
], choices=["test", "2", "3"])
        print(response)
        return self.clean_text(response)
    def rocket_league_motivational_message(self):
        motivational_list = ["anything unrelated to gaming", "you want to make daddy proud", "puppies"]
        response = self._chat([
    {"role": 'system', "content": 'You can only respond in 50 characters or less'},
    {"role": 'user', "content": 'write a short message that motivates a team in rocket league ensure to mention {choice}'}
], choices=motivational_list)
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
        demotivational_list = ["anything unrelated to gaming"]
        response = self._chat([
    {"role": 'system', "content": 'You can only respond in 10-150 characters'},
    {"role": 'user', "content": 'write a short message that demotivates a player in video game ensure to mention {choice}'},
    {"role": 'user', "content": 'make it even more obscure and harsh'}
], choices=demotivational_list, temperature=2)
        print(response)
        return self.clean_text(response)



    def rocket_league_fake_quick_chat_message(self):
        rocket_league_quick_chats = [
            # Information
            "I got it!",
            "Take the shot!",
            "Defending...",
            "Go for it!",
            "Centering!",
            "Need boost!",
            "All yours.",
            "Incoming!",

            # Compliments
            "Nice shot!",
            "Great pass!",
            "Thanks!",
            "What a save!",
            "Nice one!",
            "What a play!",
            "Great clear!",
            "Nice block!",

            # Reactions
            "OMG!",
            "Noooo!",
            "Wow!",
            "Close one!",
            "Savage!",
            "Okay.",
            "Whew.",
            "Toxicity detected.",

            # Apologies
            "Sorry!",
            "My bad...",
            "Oops!",
            "Whoops...",

            # Post-game
            "Good game!",
            "Well played.",
            "That was fun!",
            "Rematch!",

            # Team Chat
            "Faking.",
            "Bumping!",
            "On your left.",
            "On your right.",
            "Passing!",
            "In position.",
            "Incoming!",
            "Need boost!",

            # Tournament / Misc
            "GLHF!",
            "This is Rocket League!",
            "One. More. Game.",
        ]
        response = self._chat([
    {"role": 'user', "content": "respond with this statement :  '{choice}' but replace 1-3 of its words with synonyms. DO NOT RESPOND WITH ANY OTHER WORDS, JUST THE REPLACED STATEMENT"}
], choices=rocket_league_quick_chats)
        print(response)
        return self.clean_text(response)
    def clean_text(self, text):
        if text.startswith('"') and text.endswith('"'):
            return text[1:-1]
        elif text.startswith("'") and text.endswith("'"):
            return text[1:-1]
        else:
            return text

# Function to convert speech to text
    def speech_to_text(self):
        with sr.Microphone(device_index=None) as source:
            print("Listening...")
            #self.recognizer.adjust_for_ambient_noise(source, duration=0.2)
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
