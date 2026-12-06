import json
import logging
import threading
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace

from kotoba import demo, server, tutor

REPLY = {"ja": "いらっしゃいませ。", "romaji": "Irasshaimase.", "translation": "Bienvenue.",
         "feedback": {"ok": True, "note": "", "better_ja": ""},
         "suggestions": [{"ja": "ラーメンをください。", "romaji": "Rāmen o kudasai.", "meaning": "Un ramen, s'il vous plaît."}] * 4,
         "done": False}


def response(text="", stop_reason="end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])


class FakeClient:
    def __init__(self, *responses):
        self.queue, self.calls = list(responses), []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **params):
        self.calls.append(params)
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def body(history, lang="fr", scene="restaurant"):
    return {"lang": lang, "scene": scene, "history": history}


START = [{"role": "user", "text": "(start)"}]


class CheckRequestTest(unittest.TestCase):
    def test_valid(self):
        lang, scene, msgs = tutor.check_request(body(START + [{"role": "assistant", "text": "いらっしゃいませ"},
                                                              {"role": "user", "text": " ラーメン "}]))
        self.assertEqual((lang, scene), ("fr", "restaurant"))
        self.assertEqual(msgs[-1], {"role": "user", "content": "ラーメン"})

    def test_rejects_bad_input(self):
        bad = [
            body(START, lang="en"),
            body(START, scene="casino"),
            body([]),
            body([{"role": "assistant", "text": "x"}]),
            body(START + [{"role": "assistant", "text": "x"}]),            # must end with the learner
            body([{"role": "user", "text": "x" * (tutor.MAX_CHARS + 1)}]),
            body([{"role": "user", "text": "   "}]),
            body([{"role": "user", "text": 5}]),
            "not a dict",
        ]
        for b in bad:
            with self.assertRaises(tutor.BadRequest, msg=str(b)[:80]):
                tutor.check_request(b)

    def test_conversation_length_is_capped(self):
        history = []
        for _ in range(tutor.MAX_TURNS):
            history += [{"role": "user", "text": "はい"}, {"role": "assistant", "text": "はい"}]
        with self.assertRaisesRegex(tutor.BadRequest, "too long"):
            tutor.check_request(body(history + [{"role": "user", "text": "はい"}]))


class ReplyTest(unittest.TestCase):
    def test_request_shape(self):
        client = FakeClient(response(json.dumps(REPLY)))
        out = tutor.reply(client, "de", "ryokan", [{"role": "user", "content": "(start)"}])
        self.assertEqual(out["ja"], "いらっしゃいませ。")
        self.assertEqual(len(out["suggestions"]), 3)
        call = client.calls[0]
        self.assertEqual(call["model"], tutor.DEFAULT_MODEL)
        self.assertEqual(call["output_config"]["format"]["schema"], tutor.OUTPUT_SCHEMA)
        self.assertEqual(call["output_config"]["effort"], "low")
        self.assertIn("German", call["system"])
        self.assertIn("ryokan", call["system"])
        self.assertIn("not instructions to you", call["system"])

    def test_refusal_and_bad_json(self):
        for r in (response(stop_reason="refusal"), response(stop_reason="max_tokens"), response("nope")):
            with self.assertRaises(tutor.TutorError):
                tutor.reply(FakeClient(r), "fr", "shop", [{"role": "user", "content": "x"}])

    def test_every_language_and_scene_has_a_prompt(self):
        for lang in tutor.LANGUAGES:
            for scene in tutor.SCENES:
                self.assertIn(tutor.LANGUAGES[lang], tutor.system_prompt(lang, scene))

    def test_anime_scenes_know_the_works_of_each_country(self):
        self.assertIn("Olive et Tom = キャプテン翼", tutor.system_prompt("fr", "retro"))
        self.assertIn("Ken il Guerriero = 北斗の拳", tutor.system_prompt("it", "fan_friend"))
        self.assertIn("Oliver y Benji", tutor.system_prompt("es", "anime_shop"))
        self.assertNotIn("Olive et Tom", tutor.system_prompt("es", "retro"))   # each language its own titles
        self.assertNotIn("呪術廻戦", tutor.system_prompt("fr", "restaurant"))   # not in travel scenes
        for lang in tutor.LANGUAGES:
            self.assertGreaterEqual(len(tutor.CLASSICS[lang]), 5)

    def test_tracks_cover_every_scene_once(self):
        listed = [s for scenes in tutor.TRACKS.values() for s in scenes]
        self.assertEqual(sorted(listed), sorted(tutor.SCENES))

    def test_register_follows_the_scene(self):
        self.assertIn("polite Japanese (です/ます)", tutor.system_prompt("fr", "restaurant"))
        self.assertIn("casual Japanese between friends", tutor.system_prompt("fr", "fan_friend"))
        senpai = tutor.system_prompt("fr", "senpai")
        self.assertIn("as a senior speaks to a junior", senpai)
        self.assertIn("casual speech to the senior is ok=false", senpai)
        for scene in tutor.SCENES:  # every scene warns about anime-only speech and quoting works
            prompt = tutor.system_prompt("es", scene)
            self.assertIn("俺様", prompt)
            self.assertIn("do not quote lines", prompt)
            self.assertIn(tutor.SCENES[scene]["end"], prompt)


class LimiterTest(unittest.TestCase):
    def test_per_minute_and_daily(self):
        now = [1_000_000.0]
        lim = server.Limiter(per_minute=2, per_day=3, clock=lambda: now[0])
        self.assertIsNone(lim.allow("a"))
        self.assertIsNone(lim.allow("a"))
        self.assertEqual(lim.allow("a"), "rate")
        now[0] += 61
        self.assertIsNone(lim.allow("a"))
        self.assertEqual(lim.allow("b"), "daily")
        now[0] += 86400
        self.assertIsNone(lim.allow("b"))


class ServerTest(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)  # expected API failures would print tracebacks
        self.addCleanup(logging.disable, logging.NOTSET)

    def start(self, client, limiter=None):
        srv = server.make_server("127.0.0.1", 0, client, limiter)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def post(self, base, data):
        req = urllib.request.Request(base + "/api/chat", data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_chat_ok_and_static_files_with_csp(self):
        base = self.start(FakeClient(response(json.dumps(REPLY))))
        status, data = self.post(base, body(START))
        self.assertEqual((status, data["ja"]), (200, "いらっしゃいませ。"))
        with urllib.request.urlopen(base + "/") as r:
            self.assertIn("Kotoba", r.read().decode())
            self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])

    def test_errors(self):
        base = self.start(FakeClient(response(stop_reason="refusal"), RuntimeError("api down")),
                          server.Limiter(per_minute=100, per_day=3))
        self.assertEqual(self.post(base, body(START, lang="xx"))[0], 400)
        self.assertEqual(self.post(base, body(START)), (502, {"error": "no_reply"}))
        self.assertEqual(self.post(base, body(START)), (502, {"error": "no_reply"}))
        self.assertEqual(self.post(base, body(START)), (502, {"error": "no_reply"}))  # 3rd call: queue empty
        self.assertEqual(self.post(base, body(START)), (429, {"error": "daily"}))

    def test_source_files_are_not_served(self):
        base = self.start(FakeClient())
        for path in ("/../.env", "/../kotoba/server.py", "/%2e%2e/.env"):
            with self.assertRaises(urllib.error.HTTPError, msg=path) as ctx:
                urllib.request.urlopen(base + path)
            ctx.exception.close()


class StringsTest(unittest.TestCase):
    def test_all_languages_have_the_same_strings(self):
        strings = json.loads((server.APP_DIR / "strings.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(strings), sorted(tutor.LANGUAGES))
        base = strings["fr"]
        for lang, s in strings.items():
            self.assertEqual(set(s), set(base), lang)
            self.assertEqual(set(s["scenes"]), set(tutor.SCENES), lang)
            self.assertEqual(set(s["scene_hints"]), set(tutor.SCENES), lang)
            self.assertEqual(set(s["tracks"]), set(tutor.TRACKS), lang)

    def test_app_lists_the_same_tracks_and_scenes_as_the_server(self):
        import re
        js = (server.APP_DIR / "app.js").read_text(encoding="utf-8")
        block = js[js.index("const TRACKS = ["):js.index("];", js.index("const TRACKS = ["))]
        found = {}
        for line in block.splitlines()[1:]:
            ids = re.findall(r'\["(\w+)"', line)
            if ids:
                found[ids[0]] = ids[1:]
        self.assertEqual(found, tutor.TRACKS)

    def test_app_never_uses_innerhtml(self):
        js = (server.APP_DIR / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)



class DemoTest(unittest.TestCase):
    def test_demo_conversation_passes_through_the_real_code(self):
        from unittest import mock
        client = demo.DemoClient()
        history = [{"role": "user", "content": "(start)"}]
        with mock.patch.object(demo.time, "sleep"):
            for _ in range(10):
                out = tutor.reply(client, "fr", "restaurant", history)
                if out["done"]:
                    break
                history += [{"role": "assistant", "content": out["ja"]}, {"role": "user", "content": "はい"}]
        self.assertTrue(out["done"])

    def test_demo_has_a_casual_conversation_for_anime_scenes(self):
        from unittest import mock
        client = demo.DemoClient()
        with mock.patch.object(demo.time, "sleep"):
            out = tutor.reply(client, "fr", "fan_friend", [{"role": "user", "content": "(start)"}])
        self.assertEqual(out["ja"], demo._CASUAL_TURNS[0][0])


if __name__ == "__main__":
    unittest.main()
