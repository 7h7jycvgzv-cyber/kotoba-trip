"""A scripted stand-in for Claude, to try the app's screens without an API key: python -m kotoba --demo"""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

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


class DemoClient:
    def __init__(self):
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, messages, **_):
        time.sleep(0.6)  # feel of a real reply
        ja, romaji, tr, fb, sug = _TURNS[min(len(messages) // 2, len(_TURNS) - 1)]
        data = {"ja": ja, "romaji": romaji, "translation": tr, "feedback": fb,
                "suggestions": [{"ja": a, "romaji": b, "meaning": c} for a, b, c in sug],
                "done": len(messages) // 2 >= len(_TURNS) - 1}
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(data, ensure_ascii=False))])
