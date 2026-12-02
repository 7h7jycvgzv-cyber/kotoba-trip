"""Build the landing pages: site/ (text, template, settings) -> docs/<lang>/index.html.

    python build.py            # for publishing: needs the form URL, contact e-mail and operator
    python build.py --preview  # local check with placeholders, written to preview/ (not committed)

Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
LANGS = ["fr", "de", "it", "es"]  # order of the language menu
LIST_KEYS = {"scenes", "features", "steps", "faq"}
EMAIL = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[a-z]{2,}$", re.I)
PLACEHOLDER = re.compile(r"{{(\w+)}}")
CURRENT = ' aria-current="page"'


class BuildError(ValueError):
    """The site files are not ready to publish."""


def load(name: str):
    return json.loads((SITE / name).read_text(encoding="utf-8"))


def load_texts() -> dict[str, dict]:
    return {lang: load(f"i18n/{lang}.json") for lang in LANGS}


def check_texts(texts: dict[str, dict], phrases: list[dict]) -> None:
    """Every language has the same keys and the same number of list items."""
    base = texts[LANGS[0]]
    for lang, t in texts.items():
        if set(t) != set(base):
            raise BuildError(f"{lang}.json: keys differ from {LANGS[0]}.json: {sorted(set(t) ^ set(base))}")
        for key in LIST_KEYS:
            if len(t[key]) != len(base[key]):
                raise BuildError(f"{lang}.json: '{key}' has {len(t[key])} items, {LANGS[0]}.json has {len(base[key])}")
        if len(t["scenes"]) != len(phrases):
            raise BuildError(f"{lang}.json: 'scenes' must match phrases.json ({len(phrases)} items)")
        if "{email}" not in t["privacy_text"]:
            raise BuildError(f"{lang}.json: 'privacy_text' must contain {{email}}")


def check_config(config: dict) -> None:
    """Refuse to publish without a working sign-up form and a contact (required in the EU)."""
    problems = []
    if not config.get("tally_form_url", "").startswith("https://tally.so/"):
        problems.append("tally_form_url: Tally のフォームのURL(https://tally.so/r/...)を入れてください")
    if not EMAIL.match(config.get("contact_email", "")):
        problems.append("contact_email: 問い合わせ・削除依頼を受けるメールアドレスを入れてください")
    if not config.get("operator", "").strip():
        problems.append("operator: 運営者の名前(個人名または屋号)を入れてください")
    if not config.get("site_url", "").startswith("https://") or not config["site_url"].endswith("/"):
        problems.append("site_url: https:// で始まり / で終わるURLにしてください")
    if problems:
        raise BuildError("site/config.json が公開できる状態ではありません:\n  - " + "\n  - ".join(problems))


def preview_config(config: dict) -> dict:
    return {**config,
            "tally_form_url": config.get("tally_form_url") or "https://tally.so/r/PREVIEW",
            "contact_email": config.get("contact_email") or "hello@example.com",
            "operator": config.get("operator") or "(運営者名・未設定)",
            "site_url": config.get("site_url") or "https://example.com/"}


def form_url(config: dict, lang: str) -> str:
    """The Tally form, with the page language as a hidden field (?lang=fr)."""
    sep = "&" if "?" in config["tally_form_url"] else "?"
    return f"{config['tally_form_url']}{sep}lang={lang}"


def fill(template: str, values: dict[str, str]) -> str:
    def sub(m: re.Match) -> str:
        if m.group(1) not in values:
            raise BuildError(f"template.html: no value for {{{{{m.group(1)}}}}}")
        return values[m.group(1)]
    return PLACEHOLDER.sub(sub, template)


def render_page(template: str, lang: str, texts: dict[str, dict], phrases: list[dict], config: dict) -> str:
    t = texts[lang]
    e = html.escape  # every text from the JSON files is escaped; only this code writes markup
    page_url = f"{config['site_url']}{lang}/"
    values = {k: e(v) for k, v in t.items() if isinstance(v, str)}
    values["privacy_text"] = e(t["privacy_text"]).replace("{email}", e(config["contact_email"]))
    values.update(
        page_url=e(page_url),
        form_url=e(form_url(config, lang)),
        contact_email=e(config["contact_email"]),
        operator=e(config["operator"]),
        hreflang="\n".join(
            [f'<link rel="alternate" hreflang="{x}" href="{e(config["site_url"])}{x}/">' for x in LANGS]
            + [f'<link rel="alternate" hreflang="x-default" href="{e(config["site_url"])}">']),
        lang_links="".join(
            f'<a href="../{x}/" hreflang="{x}" lang="{x}"{CURRENT if x == lang else ""}>'
            f'{e(texts[x]["lang_name"])}</a>' for x in LANGS),
        phrase_cards="".join(
            f'<div class="card phrase"><div class="label">{e(s["label"])}</div>'
            f'<div class="ja" lang="ja">{e(p["ja"])}</div><div class="romaji">{e(p["romaji"])}</div>'
            f'<p class="tr">{e(s["tr"])}</p>'
            f'<button class="play" type="button" data-ja="{e(p["ja"])}">▶ {e(t["listen"])}</button></div>'
            for s, p in zip(t["scenes"], phrases)),
        feature_cards="".join(f'<div class="card"><h3>{e(f["t"])}</h3><p>{e(f["d"])}</p></div>' for f in t["features"]),
        step_items="".join(f"<li>{e(s)}</li>" for s in t["steps"]),
        faq_items="\n".join(f"<details><summary>{e(f['q'])}</summary><p>{e(f['a'])}</p></details>" for f in t["faq"]),
    )
    return fill(template, values)


def render_root(texts: dict[str, dict], config: dict) -> str:
    """Language chooser: sends visitors to their browser language, with plain links as fallback."""
    e = html.escape
    links = "".join(f'<li><a href="{x}/" hreflang="{x}" lang="{x}">{e(texts[x]["lang_name"])}</a></li>' for x in LANGS)
    alternates = "\n".join(f'<link rel="alternate" hreflang="{x}" href="{e(config["site_url"])}{x}/">' for x in LANGS)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Kotoba Trip</title>
<link rel="canonical" href="{e(config["site_url"])}">
{alternates}
<link rel="alternate" hreflang="x-default" href="{e(config["site_url"])}">
<style>body{{font-family:system-ui,sans-serif;background:#fbf8f3;color:#1d1d1f;display:grid;place-items:center;min-height:100vh;margin:0}}
ul{{list-style:none;padding:0;display:flex;gap:16px;flex-wrap:wrap;justify-content:center}}a{{color:#9d0c24;font-size:1.2rem}}</style>
<script>
(function () {{
  var langs = {json.dumps(LANGS)};
  var wanted = (navigator.languages || [navigator.language || ""]);
  for (var i = 0; i < wanted.length; i++) {{
    var code = String(wanted[i]).slice(0, 2).toLowerCase();
    if (langs.indexOf(code) !== -1) {{ location.replace(code + "/"); return; }}
  }}
}})();
</script>
</head>
<body><main><h1>Kotoba Trip</h1><ul>{links}</ul></main></body>
</html>
"""


def render_sitemap(config: dict) -> str:
    urls = "".join(f"<url><loc>{html.escape(config['site_url'])}{x}/</loc></url>" for x in LANGS)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'


def build(out: Path, preview: bool = False) -> list[Path]:
    texts, phrases, config = load_texts(), load("phrases.json"), load("config.json")
    check_texts(texts, phrases)
    if preview:
        config = preview_config(config)
    else:
        check_config(config)
    template = (SITE / "template.html").read_text(encoding="utf-8")
    written = []

    def write(rel: str, text: str) -> None:
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)

    for lang in LANGS:
        write(f"{lang}/index.html", render_page(template, lang, texts, phrases, config))
    write("index.html", render_root(texts, config))
    write("sitemap.xml", render_sitemap(config))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {config['site_url']}sitemap.xml\n")
    write(".nojekyll", "")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", action="store_true", help="仮の値で preview/ に書き出す(公開しない)")
    args = parser.parse_args(argv)
    try:
        written = build(ROOT / ("preview" if args.preview else "docs"), preview=args.preview)
    except BuildError as err:
        print(err, file=sys.stderr)
        return 1
    print(f"{len(written)} files -> {written[0].parent.parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
