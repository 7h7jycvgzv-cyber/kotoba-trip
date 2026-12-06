"""A scripted stand-in for Claude, to try the app's screens without an API key: python -m kotoba --demo"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

from . import anime_tools

_TURNS = [
    ("いらっしゃいませ。何名様ですか?", "Irasshaimase. Nanmei-sama desu ka?", "Bienvenue. Combien de personnes ?",
     {"ok": True, "note": "", "better_ja": ""},
     [("一人です。", "Hitori desu.", "Une personne."), ("二人です。", "Futari desu.", "Deux personnes."),
      ("メニューをください。", "Menyū o kudasai.", "Le menu, s'il vous plaît.")]),
    ("こちらへどうぞ。ご注文は?", "Kochira e dōzo. Go-chūmon wa?", "Par ici, je vous prie. Que désirez-vous ?",
     {"ok": True, "note": "Très bien ! « desu » rend la phrase polie.", "better_ja": ""},
     [("ラーメンをください。", "Rāmen o kudasai.", "Un ramen, s'il vous plaît."),
      ("おすすめは何ですか?", "Osusume wa nan desu ka?", "Que recommandez-vous ?"),
      ("水をください。", "Mizu o kudasai.", "De l'eau, s'il vous plaît.")]),
    ("かしこまりました。少々お待ちください。", "Kashikomarimashita. Shōshō omachi kudasai.",
     "Très bien. Un instant, s'il vous plaît.",
     {"ok": False, "note": "On comprend, mais ajoutez « o kudasai » pour demander poliment.", "better_ja": "ラーメンをください。"},
     [("ありがとうございます。", "Arigatō gozaimasu.", "Merci beaucoup."),
      ("お会計をお願いします。", "O-kaikei o onegai shimasu.", "L'addition, s'il vous plaît.")]),
    ("千円です。ありがとうございました!", "Sen-en desu. Arigatō gozaimashita!", "Ce sera 1 000 yens. Merci beaucoup !",
     {"ok": True, "note": "Parfait, très naturel !", "better_ja": ""}, []),
]


# Casual scenes (anime & manga): a fan chatting with a new friend.
_CASUAL_TURNS = [
    ("やあ!アニメ、好き?", "Yā! Anime, suki?", "Salut ! Tu aimes les animes ?",
     {"ok": True, "note": "", "better_ja": ""},
     [("うん、大好き!", "Un, daisuki!", "Oui, j'adore !"), ("ちょっと好き。", "Chotto suki.", "Un peu."),
      ("マンガのほうが好き。", "Manga no hō ga suki.", "Je préfère les mangas.")]),
    ("わかる!最近、何見てる?", "Wakaru! Saikin, nani miteru?", "Je comprends ! Tu regardes quoi en ce moment ?",
     {"ok": True, "note": "Parfait : entre amis, on dit « suki » sans « desu ».", "better_ja": ""},
     [("スポーツのアニメを見てる。", "Supōtsu no anime o miteru.", "Je regarde un anime de sport."),
      ("おすすめある?", "Osusume aru?", "Tu as une recommandation ?"),
      ("推しは誰?", "Oshi wa dare?", "C'est qui ton personnage préféré ?")]),
    ("いいね!私も見てるよ。", "Ii ne! Watashi mo miteru yo.", "Cool ! Moi aussi je le regarde.",
     {"ok": False, "note": "« ore-sama » fait très personnage d'anime : dans la vraie vie, ça sonne arrogant.",
      "better_ja": "私も見てるよ。"},
     [("また話そう!", "Mata hanasō!", "On en reparle !"), ("じゃあね!", "Jā ne!", "Salut !")]),
    ("うん、また話そう!じゃあね!", "Un, mata hanasō! Jā ne!", "Oui, on en reparle ! Salut !",
     {"ok": True, "note": "Très naturel !", "better_ja": ""}, []),
]


class DemoClient:
    def __init__(self):
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, messages, system="", **_):
        time.sleep(0.6)  # feel of a real reply
        if anime_tools.DEMO_MARK in system:  # word tools: one fixed answer each
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(
                type="text", text=json.dumps(anime_tools.demo_reply(system), ensure_ascii=False))])
        turns = _TURNS if "polite Japanese (です/ます)" in system else _CASUAL_TURNS
        ja, romaji, tr, fb, sug = turns[min(len(messages) // 2, len(turns) - 1)]
        data = {"ja": ja, "romaji": romaji, "translation": tr, "feedback": fb,
                "suggestions": [{"ja": a, "romaji": b, "meaning": c} for a, b, c in sug],
                "done": len(messages) // 2 >= len(turns) - 1}
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(data, ensure_ascii=False))])
