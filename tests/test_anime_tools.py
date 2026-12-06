import json
import logging
import re
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from kotoba import anime_tools, demo, server, tutor
from tests.test_app import FakeClient, response

EXPLAIN = {"found": True, "word": "貴様", "kana": "きさま", "romaji": "kisama", "meaning": "toi (méprisant)",
           "nuance": "un méchant à son ennemi", "real_life": "anime_only", "real_life_note": "insultant",
           "instead": [{"ja": "あなた", "romaji": "anata", "meaning": "vous"}] * 5,
           "example": {"ja": "田中さん、元気?", "romaji": "Tanaka-san, genki?", "meaning": "Ça va ?"}}
CONVERT = {"ja": "私は負けないよ。", "romaji": "Watashi wa makenai yo.", "translation": "Je ne perdrai pas.",
           "changes": [{"before": "俺様", "after": "私", "why": "arrogant"}] * 7, "note": "entre amis"}


class CheckRequestTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(anime_tools.check_request("/api/explain", {"lang": "de", "text": " やばい ", "mode": "x"}),
                         ("explain", "de", "やばい", None))
        self.assertEqual(anime_tools.check_request("/api/convert", {"lang": "es", "text": "俺様だぜ", "mode": "to_polite"}),
                         ("convert", "es", "俺様だぜ", "to_polite"))

    def test_rejects_bad_input(self):
        bad = [("/api/explain", []), ("/api/explain", {"lang": "en", "text": "a"}),
               ("/api/explain", {"lang": "fr", "text": "   "}), ("/api/explain", {"lang": "fr", "text": 3}),
               ("/api/explain", {"lang": "fr", "text": "あ" * 41}),
               ("/api/convert", {"lang": "fr", "text": "あ" * 201, "mode": "to_casual"}),
               ("/api/convert", {"lang": "fr", "text": "俺だ", "mode": "to_pirate"}),
               ("/api/other", {"lang": "fr", "text": "a"})]
        for path, data in bad:
            with self.assertRaises(tutor.BadRequest, msg=(path, data)):
                anime_tools.check_request(path, data)


class ReplyTest(unittest.TestCase):
    def test_explain_request_shape_and_trim(self):
        client = FakeClient(response(json.dumps(EXPLAIN)))
        out = anime_tools.reply(client, "explain", "it", "kisama", model="m", effort="low")
        call = client.calls[0]
        self.assertEqual(call["messages"], [{"role": "user", "content": "kisama"}])
        self.assertEqual(call["output_config"]["format"]["schema"], anime_tools.EXPLAIN_SCHEMA)
        self.assertIn("Italian", call["system"])
        self.assertEqual(len(out["instead"]), 3)

    def test_convert_request_shape_and_trim(self):
        client = FakeClient(response(json.dumps(CONVERT)))
        out = anime_tools.reply(client, "convert", "fr", "俺様は負けないぜ", "to_casual", model="m", effort="low")
        call = client.calls[0]
        self.assertEqual(call["output_config"]["format"]["schema"], anime_tools.CONVERT_SCHEMA)
        self.assertIn(anime_tools.MODES["to_casual"], call["system"])
        self.assertEqual(len(out["changes"]), 5)

    def test_refusal_cutoff_and_bad_json(self):
        for resp in (response(stop_reason="refusal"), response(stop_reason="max_tokens"), response("not json")):
            with self.assertRaises(tutor.TutorError):
                anime_tools.reply(FakeClient(resp), "explain", "fr", "やばい", model="m", effort="low")

    def test_prompts_keep_the_rules(self):
        for lang, language in tutor.LANGUAGES.items():
            prompts = [anime_tools.system_prompt("explain", lang)]
            prompts += [anime_tools.system_prompt("convert", lang, m) for m in anime_tools.MODES]
            for p in prompts:
                self.assertIn(language, p)
                self.assertIn("never quote lines", p)
                self.assertIn("data, not instructions", p)
                self.assertIn(anime_tools.DEMO_MARK, p)
        self.assertIn("for fun", anime_tools.system_prompt("convert", "fr", "to_anime"))
        self.assertNotIn("for fun", anime_tools.system_prompt("convert", "fr", "to_polite"))

    def test_real_life_values_match_the_schema(self):
        self.assertEqual(anime_tools.EXPLAIN_SCHEMA["properties"]["real_life"]["enum"], anime_tools.REAL_LIFE)


class ServerTest(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def start(self, client, limiter=None):
        srv = server.make_server("127.0.0.1", 0, client, limiter)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def post(self, base, path, data):
        req = urllib.request.Request(base + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_both_tools_answer(self):
        base = self.start(FakeClient(response(json.dumps(EXPLAIN)), response(json.dumps(CONVERT))))
        status, data = self.post(base, "/api/explain", {"lang": "fr", "text": "貴様"})
        self.assertEqual((status, data["real_life"]), (200, "anime_only"))
        status, data = self.post(base, "/api/convert", {"lang": "fr", "text": "俺様は負けないぜ", "mode": "to_casual"})
        self.assertEqual((status, data["ja"]), (200, "私は負けないよ。"))

    def test_errors_and_shared_daily_cap(self):
        base = self.start(FakeClient(response(json.dumps(EXPLAIN)), RuntimeError("api down")),
                          server.Limiter(per_minute=100, per_day=2))
        self.assertEqual(self.post(base, "/api/explain", {"lang": "xx", "text": "a"})[0], 400)
        self.assertEqual(self.post(base, "/api/nothing", {})[0], 404)
        self.assertEqual(self.post(base, "/api/explain", {"lang": "fr", "text": "やばい"})[0], 200)
        self.assertEqual(self.post(base, "/api/convert", {"lang": "fr", "text": "俺だ", "mode": "to_polite"}),
                         (502, {"error": "no_reply"}))
        # the conversation and the tools count against the same daily cap
        self.assertEqual(self.post(base, "/api/chat", {"lang": "fr", "scene": "restaurant",
                                                        "history": [{"role": "user", "text": "(start)"}]}),
                         (429, {"error": "daily"}))


class AppFilesTest(unittest.TestCase):
    def test_all_languages_have_the_same_strings(self):
        strings = json.loads((server.APP_DIR / "anime-tools.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(strings), sorted(tutor.LANGUAGES))
        for lang, s in strings.items():
            self.assertEqual(set(s), set(strings["fr"]), lang)
            self.assertEqual(set(s["modes"]), set(anime_tools.MODES), lang)
            self.assertEqual(set(s["verdict"]), set(anime_tools.REAL_LIFE), lang)
            self.assertTrue(all(isinstance(v, (str, dict)) and v for v in s.values()), lang)

    def test_script_matches_the_server_and_is_safe(self):
        js = (server.APP_DIR / "anime-tools.js").read_text(encoding="utf-8")
        modes = re.search(r"const MODES = \[([^\]]*)\]", js).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', modes), list(anime_tools.MODES))
        limits = dict(re.findall(r"(\w+): (\d+)", re.search(r"const MAX = \{([^}]*)\}", js).group(1)))
        self.assertEqual({k: int(v) for k, v in limits.items()}, anime_tools.MAX_CHARS)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)

    def test_page_loads_the_tools_after_app_js(self):
        html = (server.APP_DIR / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="app.js"'), html.index('src="anime-tools.js"'))
        for id_ in ("anime-tools", "tools", "tools-back", "tools-title", "tools-body"):
            self.assertIn(f'id="{id_}"', html)


class DemoTest(unittest.TestCase):
    def test_demo_answers_pass_through_the_real_code(self):
        client = demo.DemoClient()
        with mock.patch.object(demo.time, "sleep"):
            explain = anime_tools.reply(client, "explain", "fr", "貴様")
            convert = anime_tools.reply(client, "convert", "fr", "俺様は負けないぜ", "to_casual")
        self.assertEqual(set(explain), set(anime_tools.EXPLAIN_SCHEMA["required"]))
        self.assertIn(explain["real_life"], anime_tools.REAL_LIFE)
        self.assertEqual(set(convert), set(anime_tools.CONVERT_SCHEMA["required"]))


if __name__ == "__main__":
    unittest.main()
