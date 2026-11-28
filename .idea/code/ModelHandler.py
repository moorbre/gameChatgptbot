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

    def _chat(self, messages):
        request_body = json.dumps({
            "model": self.default_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.default_temperature},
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
                {"role": "user", "content": "make it even more obscure and blame " + random.choice(blame_targets)}
            ])
        print(response)
        return self.clean_text(response)

    def cs2_survived_excuse(self):
        blame_targets = ["my teammates","my marriage", "my son", "my equipment", "the economy", "the enemy whilst complimenting them", "discord", "skype", "literally anything unrelated to the game", "moral support", "the enemy's incompetence", "pay to win mechanics"]
        response = self._chat([
                {"role": "system", "content": "limit your answers to a couple of sentences "}, # + "and answer in the persona of " + random.choice(self.persona_list)},
                {"role": "user", "content": "create a phrase that is a reason why you survied a round in counter strike, make it very obscure."},
               # {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and the reason I survived was because of " + random.choice(blame_targets)}
            ])
        print(response)
        return self.clean_text(response)
    def cs2_sean_excuse2(self):
        blame_targets = ["his teammates","his relationship status", "W.O.M.B.L.E", "womble", "his equipment", "the economy", "the enemy whilst complimenting them", "pay to win mechanics", "his upbringing", "the schools",
                         "his incredible ability to fumble in any situation", "literally anything unrelated to the game", "He thought he was playing fall guys", "his low self esteem",
                         "the fragility of human life", "his ego", "lack of moral support", "capitalism", "being busy eating a random messy snack", "barry buying a scout", "he's too busy setting up his soundboard",
                         "what you see is what you get", "his obsession with butter chicken", "he forgot whether he is a shawn or a sean", "the IRA"]
        response = self._chat([
                {"role": "system", "content": "speak in uwu speak "}, # + "and answer in the persona of " + random.choice(self.persona_list)},
                {"role": "user", "content": "create a phrase that is a reason why sean wasn't performing in counter strike."},
                # {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and the reason sean couldn't perform was because of " + random.choice(blame_targets)}
            ])
        print(response)
        return self.clean_text(response)


    def cs2_sean_excuse(self):
        blame_targets = ["amazing","awful","mediocre","average"]
        response = self._chat([
                #{"role": "system", "content": "speak in uwu speak "}, # + "and answer in the persona of " + random.choice(self.persona_list)},
                {"role": "user", "content": "create an acronym with the letters S.E.A.N that is stands for " + random.choice(blame_targets) + " gaming skills, don't use the word nintendo, start the answer with Sean stands for :"},
                # {"role": "user", "content": "make itudw even more obscure"},
                #{"role": "user", "content": "make it even more obscure and the reason sean couldn't perform was because of " + random.choice(blame_targets)}
            ])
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
                {"role": "user", "content": "make it even more obscure and blame " + random.choice(blame_targets)}
            ])
        print(response)
        return self.clean_text(response)


    def rocketleague_scored(self):
        despite_targets = ["my teammates","my marriage", "my son", "my equipment", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "my upbringing", "the schools",
                           "my incredible ability to fumble in any situation", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "I thought I was playing fifa", "my low self esteem",
                           "the fragility of human life", "lack of moral support", "capitalism", "being busy eating a random messy snack"]

        response = self._chat([
                {"role": "system", "content": "You can only respond in 200 characters or less"},
                #{"role": "user", "content": "create a phrase celebrating our goal in rocket league"},
                {"role": "user", "content": "create a phrase explaining how we scored in rocket league"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and add in that is was despite " + random.choice(despite_targets) + ", do not mention anything to do with physics"}
            ])
        print(response)
        return self.clean_text(response)

    def rocketleague_scored_against(self):
        blame_targets = ["my teammates","my marriage", "my son", "the economy", "the enemy whilst complimenting them", "myself from wasting time writing up excuses", "my upbringing", "the schools",
                         "my incredible ability to fumble in any situation", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "literally anything unrelated to the game", "I thought I was playing fifa", "my low self esteem",
                         "the fragility of human life", "lack of moral support", "capitalism", "being busy eating a random messy snack"]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "create a phrase making an excuse of why we got scored on in rocket league"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure and add in that is was despite " + random.choice(blame_targets) + ", do not mention anything to do with physics"}
            ])
        print(response)
        return self.clean_text(response)

    def pickup_phrase(self):
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "create a short pick up line themed around rocket league"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)


    def messy_phrase(self):
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "Whats the most digusting snack you could imagine eating, try combining multiple food items, start your answer with 'sorry I was busy eating' "},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)


    def pause_phrase(self):
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 200 characters or less"},
                {"role": "user", "content": "create a message venting frustration of a game being paused"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)

    def funfact_phrase(self):
        response = self._chat([
                {"role": "system", "content": "You can only respond in 300 characters or less"},
                {"role": "user", "content": "give me a fun fact"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)
    def wife_message(self):
        response = self._chat([
                {"role": "system", "content": "You can only respond in 500 characters or less"},
                {"role": "user", "content": "write a message to my wife telling her how much I love her"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)

    def sponsorship_message(self):
        sponsor_list = ["BetterHelp", "Squarespace", "Audible", "NordVPN", "Skillshare", "ExpressVPN", "Manscaped", "Raycon", "HelloFresh", "Dollar Shave Club", "Surfshark", "Raid: Shadow Legends", "World of Tanks", ]
        response = self._chat([
                #{"role": "system", "content": "You can only respond in 500 characters or less"},
                {"role": "user", "content": "write a short sponsorship message for the sponsor " + random.choice(sponsor_list) + "start the message with This counter strike clutch was brought to you by"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)
    def kachow_message(self):
        #sponsor_list = ["BetterHelp", "Squarespace", "Audible", "NordVPN", "Skillshare", "ExpressVPN", "Manscaped", "Raycon", "HelloFresh", "Dollar Shave Club", "Surfshark", "Raid: Shadow Legends", "World of Tanks", ]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 300 characters or less"},
                {"role": "user", "content": "write a short goal celebration for rocket league but impersonating lighting mcqueen. Try to prefix words occasional with ka-"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)

    def kasad_message(self):
        #sponsor_list = ["BetterHelp", "Squarespace", "Audible", "NordVPN", "Skillshare", "ExpressVPN", "Manscaped", "Raycon", "HelloFresh", "Dollar Shave Club", "Surfshark", "Raid: Shadow Legends", "World of Tanks", ]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 300 characters or less"},
                {"role": "user", "content": "write a short message coming up with an excuse why we got scored on in rocket league but impersonating a very depressed lighting mcqueen. Try to prefix words occasional with ka-"},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)

    def stt_message(self):
        stt_text = self.speech_to_text()
        response = self._chat([
                {"role": "system", "content": "You can only respond in 200 characters or less"},
                #{"role": "user", "content": "write a short message that explains why we lost a round in counter strike, blaming " + stt_text},
                {"role": "user", "content": stt_text},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
        print(response)
        return self.clean_text(response)
    def motivational_message(self):
        motivational_list = ["anything unrelated to gaming", "you want to make daddy proud", "puppies"]
        response = self._chat([
                {"role": "system", "content": "You can only respond in 400 characters or less"},
                {"role": "user", "content": "write a short message that motivates a team of players in an online video game ensure to mention "+ random.choice(motivational_list)},
                {"role": "user", "content": "make it even more obscure"},
                {"role": "user", "content": "make it even more obscure"}
            ])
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
        with sr.Microphone(device_index=3) as source:
            print("Listening...")
            self.recognizer.adjust_for_ambient_noise(source)
            audio = self.recognizer.listen(source)

            try:
                print("Recognizing...")
                text = self.recognizer.recognize_google(audio)
                print("You said:", text)
                return text
            except sr.UnknownValueError:
                print("Could not understand audio")
            except sr.RequestError as e:
                print("Error fetching results; {0}".format(e))
