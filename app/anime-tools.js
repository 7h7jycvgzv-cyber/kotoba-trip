"use strict";
// Anime & manga word tools: "What does this anime word mean?" and the anime-style <-> real-life converter.
// Uses the helpers of app.js (loaded first): $, el, speak, playButton, show, lang, S.
// All AI text is inserted with textContent.
(() => {
  const MODES = ["to_casual", "to_polite", "to_anime"];  // must match MODES in kotoba/anime_tools.py (a test checks it)
  const MAX = { explain: 40, convert: 200 };              // must match MAX_CHARS in kotoba/anime_tools.py
  const COMMON = ["やばい", "推し", "尊い", "お前", "貴様", "てめえ", "俺様", "〜だぜ", "〜でござる", "なるほど", "先輩", "よろしく"];
  const ICON = { explain: "🔎", convert: "🔄" };

  let T = null;        // strings of all languages (anime-tools.json)
  let waiting = null;  // track to render once the strings arrive
  let tool = null;
  let mode = MODES[0];
  let busy = false;
  const t = () => T[lang] || T.fr;

  function render(track) {
    const box = $("anime-tools");
    if (!box) return;
    box.replaceChildren();
    if (!T) { waiting = track; return; }
    box.hidden = track !== "anime";
    if (box.hidden) return;
    box.append(el("p", "purpose", t().section));
    const grid = el("div", "scenes");
    for (const id of ["explain", "convert"]) {
      const b = el("button", "scene tool");
      b.type = "button";
      b.append(el("span", "emoji", ICON[id]), el("b", null, t()[id + "_title"]), el("small", null, t()[id + "_hint"]));
      b.addEventListener("click", () => open(id));
      grid.append(b);
    }
    box.append(grid);
  }

  function screen(on) {
    $("tools").hidden = !on;
    if (on) { $("home").hidden = true; $("chat").hidden = true; } else { show("home"); }
  }

  function open(id) {
    tool = id;
    const s = t();
    $("tools-title").textContent = ICON[id] + " " + s[id + "_title"];
    $("tools-back").setAttribute("aria-label", s.back);
    const body = $("tools-body");
    body.replaceChildren();

    const form = el("form", "row");
    form.autocomplete = "off";
    const input = el("input");
    input.id = "tools-input";
    input.lang = "ja";
    input.maxLength = MAX[id];
    input.placeholder = s[id + "_placeholder"];
    input.setAttribute("aria-label", s[id + "_placeholder"]);
    const go = el("button", "btn", s[id + "_go"]);
    go.type = "submit";
    go.id = "tools-go";
    form.append(input, go);
    form.addEventListener("submit", (e) => { e.preventDefault(); ask(); });

    if (id === "convert") {
      const modes = el("div", "tracks");
      modes.setAttribute("role", "radiogroup");
      for (const m of MODES) {
        const b = el("button", "track", s.modes[m]);
        b.type = "button";
        b.setAttribute("role", "radio");
        b.setAttribute("aria-checked", String(m === mode));
        b.addEventListener("click", () => {
          mode = m;
          modes.querySelectorAll("button").forEach((x, i) => x.setAttribute("aria-checked", String(MODES[i] === m)));
        });
        modes.append(b);
      }
      body.append(modes);
    }
    body.append(form);
    if (id === "explain") {
      const chips = el("div", "suggest wrap");
      chips.append(el("span", "label", s.try_these));
      for (const w of COMMON) {
        const c = el("button", "chip");
        c.type = "button";
        c.lang = "ja";
        c.textContent = w;
        c.addEventListener("click", () => { input.value = w; ask(); });
        chips.append(c);
      }
      body.append(chips);
    }
    const out = el("div", "tool-out");
    out.id = "tools-out";
    out.setAttribute("aria-live", "polite");
    body.append(out);
    screen(true);
    input.focus();
  }

  async function ask() {
    const input = $("tools-input");
    const text = input.value.trim();
    if (!text || busy) return;
    busy = true;
    $("tools-go").disabled = true;
    const out = $("tools-out");
    out.replaceChildren(el("div", "typing", "•••"));
    try {
      const res = await fetch("api/" + tool, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lang, text, mode: tool === "convert" ? mode : undefined }),
      });
      const data = await res.json().catch(() => ({}));
      out.replaceChildren();
      if (!res.ok) return failed(data.error);
      (tool === "explain" ? showExplain : showConvert)(data);
    } catch {
      out.replaceChildren();
      failed("network");
    } finally {
      busy = false;
      $("tools-go").disabled = false;
    }
  }

  function failed(code) {
    const msg = code === "rate" ? S.err_rate : code === "daily" ? S.err_daily : S.err_generic;
    const n = el("div", "notice");
    n.append(el("b", null, msg));
    if (code !== "daily") {
      const b = el("button", "btn", S.retry);
      b.type = "button";
      b.addEventListener("click", ask);
      n.append(b);
    }
    $("tools-out").append(n);
  }

  function jaLine(cls, text) {
    const n = el("div", cls, text);
    n.lang = "ja";
    return n;
  }

  function phrase(p) {  // {ja, romaji, meaning}
    const row = el("div", "phrase");
    row.append(jaLine("j", p.ja), el("span", "m", p.romaji + " · " + p.meaning), playButton(p.ja));
    return row;
  }

  function section(title, ...nodes) {
    const sec = el("div", "tool-sec");
    sec.append(el("h3", null, title), ...nodes);
    return sec;
  }

  function showExplain(d) {
    const s = t();
    const card = el("div", "tool-card");
    $("tools-out").append(card);
    if (!d.found) { card.append(el("p", null, d.meaning)); return; }
    card.append(jaLine("ja", d.word), el("div", "romaji", d.kana + " · " + d.romaji), playButton(d.word));
    card.append(section(s.meaning, el("p", null, d.meaning)), section(s.nuance, el("p", null, d.nuance)));
    const verdict = el("p", "verdict v-" + (s.verdict[d.real_life] ? d.real_life : "casual"),
                       s.verdict[d.real_life] || s.verdict.casual);
    card.append(section(s.real_life, verdict, el("p", null, d.real_life_note)));
    if (d.instead && d.instead.length) card.append(section(s.instead, ...d.instead.map(phrase)));
    if (d.example && d.example.ja) card.append(section(s.example, phrase(d.example)));
    const words = window.KT && window.KT.words;
    if (words && typeof words.saveWord === "function") {
      const has = () => typeof words.hasWord === "function" && words.hasWord(d.word);
      const b = el("button", "btn ghost", has() ? s.saved : s.save);
      b.type = "button";
      b.disabled = has();
      b.addEventListener("click", () => {
        const now = new Date();
        const added = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((x) => String(x).padStart(2, "0")).join("-");
        words.saveWord({ ja: d.word, kana: d.kana, romaji: d.romaji, meaning: d.meaning, jlpt: null,
                         real_life: d.real_life, source: "lookup", added });
        b.textContent = s.saved;
        b.disabled = true;
      });
      card.append(b);
    }
  }

  function showConvert(d) {
    const s = t();
    const card = el("div", "tool-card");
    card.append(jaLine("ja", d.ja), el("div", "romaji", d.romaji), el("div", "tr", d.translation), playButton(d.ja));
    if (mode === "to_anime") card.append(el("p", "verdict v-anime_only", s.anime_warning));
    if (d.changes && d.changes.length) {
      const list = el("ul", "changes");
      for (const c of d.changes) {
        const li = el("li");
        li.append(jaLine("j", c.before + " → " + c.after), el("span", "m", c.why));
        list.append(li);
      }
      card.append(section(s.changes, list));
    } else {
      card.append(el("p", "verdict v-ok", s.unchanged));
    }
    if (d.note) card.append(el("p", "tr", d.note));
    $("tools-out").append(card);
  }

  $("tools-back").addEventListener("click", () => { if (window.speechSynthesis) speechSynthesis.cancel(); screen(false); });
  window.KT = window.KT || {};
  window.KT.animeTools = { render };
  fetch("anime-tools.json")
    .then((r) => r.json())
    .then((d) => { T = d; if (waiting) render(waiting); })
    .catch(() => { /* tools stay hidden; the conversation still works */ });
})();
