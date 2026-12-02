import html
import re
import tempfile
import unittest
from pathlib import Path

import build

CONFIG = {"site_url": "https://example.github.io/kotoba-trip/", "tally_form_url": "https://tally.so/r/abc123",
          "contact_email": "hello@example.com", "operator": "Test Operator"}


class TextsTest(unittest.TestCase):
    def test_all_languages_have_the_same_shape(self):
        build.check_texts(build.load_texts(), build.load("phrases.json"))

    def test_missing_key_is_caught(self):
        texts = build.load_texts()
        del texts["de"]["faq_title"]
        with self.assertRaisesRegex(build.BuildError, "de.json"):
            build.check_texts(texts, build.load("phrases.json"))

    def test_list_length_mismatch_is_caught(self):
        texts = build.load_texts()
        texts["it"]["faq"] = texts["it"]["faq"][:-1]
        with self.assertRaisesRegex(build.BuildError, "'faq'"):
            build.check_texts(texts, build.load("phrases.json"))

    def test_pages_do_not_claim_the_app_exists(self):
        # AGENTS.md: never present the app, users or reviews as already existing.
        for lang, t in build.load_texts().items():
            joined = " ".join(str(v) for v in t.values()).lower()
            for word in ("download", "télécharg", "herunterlad", "scarica", "descarga", "★", "rating"):
                self.assertNotIn(word, joined, f"{lang}: {word}")


class ConfigTest(unittest.TestCase):
    def test_empty_config_is_refused(self):
        with self.assertRaises(build.BuildError) as ctx:
            build.check_config({"site_url": "https://x.io/", "tally_form_url": "", "contact_email": "", "operator": ""})
        for key in ("tally_form_url", "contact_email", "operator"):
            self.assertIn(key, str(ctx.exception))

    def test_non_tally_form_is_refused(self):
        with self.assertRaises(build.BuildError):
            build.check_config({**CONFIG, "tally_form_url": "https://evil.example/form"})

    def test_good_config_passes(self):
        build.check_config(CONFIG)


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.texts, self.phrases = build.load_texts(), build.load("phrases.json")
        self.template = (build.SITE / "template.html").read_text(encoding="utf-8")

    def page(self, lang, config=CONFIG, texts=None):
        return build.render_page(self.template, lang, texts or self.texts, self.phrases, config)

    def test_every_placeholder_is_filled(self):
        for lang in build.LANGS:
            out = self.page(lang)
            self.assertNotIn("{{", out)
            self.assertNotIn("{email}", out)
            self.assertIn(f'<html lang="{lang}">', out)

    def test_form_link_carries_the_language(self):
        out = self.page("de")
        self.assertIn('href="https://tally.so/r/abc123?lang=de"', out)
        self.assertEqual(out.count("https://tally.so/r/abc123?lang=de"), 3)

    def test_contact_and_privacy_are_shown(self):
        out = self.page("fr")
        self.assertIn("mailto:hello@example.com", out)
        self.assertIn("Test Operator", out)
        self.assertIn("tally.so", out)

    def test_language_menu_and_hreflang(self):
        out = self.page("it")
        self.assertIn('<a href="../it/" hreflang="it" lang="it" aria-current="page">Italiano</a>', out)
        self.assertEqual(out.count('aria-current="page"'), 1)
        for x in build.LANGS:
            self.assertIn(f'hreflang="{x}" href="https://example.github.io/kotoba-trip/{x}/"', out)

    def test_japanese_phrases_are_marked_for_speech(self):
        out = self.page("es")
        for p in self.phrases:
            self.assertIn(f'data-ja="{p["ja"]}"', out)
            self.assertIn(f'<div class="ja" lang="ja">{p["ja"]}</div>', out)

    def test_text_is_escaped(self):
        texts = build.load_texts()
        texts["fr"]["hero_title"] = '<img src=x onerror=alert(1)>'
        out = self.page("fr", texts=texts)
        self.assertNotIn("<img src=x", out)
        self.assertIn(html.escape('<img src=x onerror=alert(1)>'), out)

    def test_page_loads_nothing_from_other_sites(self):
        # No fonts, analytics or embeds: visitors' data goes nowhere until they choose to open the form.
        out = self.page("fr")
        self.assertIn("default-src 'none'", out)
        self.assertIsNone(re.search(r'<(script|link|img|iframe)[^>]+(src|href)="https?://(?!example\.github\.io)', out))


class BuildTest(unittest.TestCase):
    def test_preview_writes_every_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            written = build.build(Path(tmp), preview=True)
            names = sorted(str(p.relative_to(tmp)) for p in written)
            self.assertEqual(names, sorted([f"{x}/index.html" for x in build.LANGS]
                                           + ["index.html", "sitemap.xml", "robots.txt", ".nojekyll"]))
            root = (Path(tmp) / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="fr/"', root)
            self.assertIn('"fr", "de", "it", "es"', root)

    def test_publish_build_refuses_unfinished_config(self):
        if build.load("config.json").get("tally_form_url"):
            self.skipTest("config already filled in")
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(build.BuildError):
            build.build(Path(tmp))


if __name__ == "__main__":
    unittest.main()
