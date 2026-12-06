"use strict";
// Kotoba Trip daily habits: level (CEFR / JLPT, indicative), word of the day, streak with a weekly rest day,
// "My words" (words.js) and one daily reminder as a calendar event (api/reminder.ics).
// Everything is kept on this device (localStorage). Text is inserted with textContent only.
(function (root) {
  // CEFR level -> JLPT level, following the Japan Foundation's JF Standard as a rough guide (not official).
  const LEVELS = [["A1", "N5"], ["A2", "N4"], ["B1", "N3"], ["B2", "N2"], ["C1", "N1"]];
  const JLPT_ORDER = ["N5", "N4", "N3", "N2", "N1"];
  const KEEP_DAYS = 400;

  // ---------- pure logic (tested with node in tests/test_habits.py) ----------
  const dayNumber = (key) => {
    const [y, m, d] = key.split("-").map(Number);
    return Math.round(Date.UTC(y, m - 1, d) / 86400000);
  };
  const keyOf = (n) => new Date(n * 86400000).toISOString().slice(0, 10);
  const weekday = (key) => new Date(dayNumber(key) * 86400000).getUTCDay();  // 0 = Sunday

  const jlptOf = (level) => (LEVELS.find(([c]) => c === level) || [])[1] || null;

  // Words for this level; levels without words of their own (N2, N1 for now) use the nearest easier level.
  function poolFor(words, level) {
    const want = JLPT_ORDER.indexOf(jlptOf(level) || "N5");
    for (let i = want; i >= 0; i--) {
      const pool = words.filter((w) => w.jlpt === JLPT_ORDER[i]);
      if (pool.length) return pool;
    }
    return words;
  }

  // Same word all day for everyone at the same level; a different word each day.
  function wordOfDay(words, level, today) {
    const pool = poolFor(words, level);
    if (!pool.length) return null;
    return pool[((dayNumber(today) % pool.length) + pool.length) % pool.length];
  }

  // Days in a row with practice, counting back from today. The weekly rest day never breaks the streak
  // (practice on it still counts). Today without practice yet does not break it either: the day is not over.
  function streak(days, restDay, today) {
    const done = new Set(days);
    let n = 0;
    for (let d = dayNumber(today), i = 0; i < 3700; d--, i++) {
      const key = keyOf(d);
      if (done.has(key)) n++;
      else if (key === today || weekday(key) === restDay) continue;
      else break;
    }
    return n;
  }

  function addDay(days, today) {
    const set = new Set(days.filter((k) => /^\d{4}-\d{2}-\d{2}$/.test(k)));
    set.add(today);
    return [...set].sort().slice(-KEEP_DAYS);
  }

  function reminderUrl({ time, restDay, lang, uid }) {
    const q = new URLSearchParams({ time, rest: String(restDay), lang, uid });
    return "api/reminder.ics?" + q.toString();
  }

  const core = { LEVELS, jlptOf, poolFor, wordOfDay, streak, addDay, reminderUrl, dayNumber, weekday };
  if (typeof module === "object" && module.exports) module.exports = core;
  if (typeof root.document !== "object") return;

  // ---------- browser ----------
  const W = () => root.KT && root.KT.words;
  const today = () => (W() ? W().localDay() : new Date().toISOString().slice(0, 10));
  const store = {
    get(k, d) { try { return root.localStorage.getItem(k) ?? d; } catch { return d; } },
    set(k, v) { try { root.localStorage.setItem(k, v); } catch { /* private mode */ } },
  };
  const readDays = () => { try { const d = JSON.parse(store.get("kt-days", "[]")); return Array.isArray(d) ? d : []; } catch { return []; } };
  const restDay = () => { const r = Number(store.get("kt-rest", "0")); return Number.isInteger(r) && r >= -1 && r <= 6 ? r : 0; };
  const level = () => { const l = store.get("kt-level", ""); return jlptOf(l) ? l : null; };
  function reminderId() {
    let id = store.get("kt-remind-id", "");
    if (!/^[a-z0-9-]{8,64}$/.test(id)) {
      id = (root.crypto && root.crypto.randomUUID) ? root.crypto.randomUUID() : String(Date.now()) + "-" + String(Math.random()).slice(2, 10);
      store.set("kt-remind-id", id);
    }
    return id;
  }

  let ctx = null;     // {S, lang, speak}
  let words = [];     // app/words.json
  let changingLevel = false;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function button(cls, text, fn) {
    const b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }
  const H = () => ctx.S.habits;

  function practiced() {
    store.set("kt-days", JSON.stringify(addDay(readDays(), today())));
    if (ctx) render(ctx);
  }

  function levelPicker() {
    const box = el("div", "hb-card hb-levels");
    box.append(el("b", null, H().level_title), el("p", "hb-note", H().level_note));
    const grid = el("div", "hb-level-grid");
    for (const [cefr, jlpt] of LEVELS) {
      const b = button("hb-level", "", () => { store.set("kt-level", cefr); changingLevel = false; render(ctx); });
      b.setAttribute("aria-pressed", String(level() === cefr));
      b.append(el("b", null, `${cefr} · JLPT ${jlpt}`), el("small", null, ctx.S.levels[cefr]));
      grid.append(b);
    }
    box.append(grid);
    return box;
  }

  function streakCard() {
    const days = readDays();
    const n = streak(days, restDay(), today());
    const box = el("div", "hb-card hb-streak");
    const big = el("div", "hb-big", "🔥 " + n);
    big.setAttribute("aria-label", n + " " + H().streak_label);
    box.append(big, el("div", null, H().streak_label));
    box.append(el("div", "hb-note", days.includes(today()) ? H().today_done : H().today_todo));
    const label = el("label", "hb-rest");
    label.append(el("span", null, H().rest_day + " "));
    const sel = el("select");
    const names = new Intl.DateTimeFormat(ctx.lang, { weekday: "long", timeZone: "UTC" });
    for (const d of [1, 2, 3, 4, 5, 6, 0]) {  // Monday first, as in Europe
      const o = el("option", null, names.format(new Date(Date.UTC(2023, 0, 1 + d))));  // 2023-01-01 was a Sunday
      o.value = String(d);
      sel.append(o);
    }
    const none = el("option", null, H().rest_none);
    none.value = "-1";
    sel.append(none);
    sel.value = String(restDay());
    sel.addEventListener("change", () => { store.set("kt-rest", sel.value); render(ctx); });
    label.append(sel);
    box.append(label, el("div", "hb-note", H().rest_hint));
    return box;
  }

  function wordCard() {
    const w = wordOfDay(words, level(), today());
    if (!w) return null;
    const box = el("div", "hb-card hb-word");
    box.append(el("div", "hb-label", H().wotd + (w.jlpt ? ` · JLPT ${w.jlpt}` : "")));
    const ja = el("div", "hb-ja", w.ja);
    ja.lang = "ja";
    const play = button("play", "▶", () => ctx.speak && ctx.speak(w.ja));
    play.setAttribute("aria-label", "▶ " + w.ja);
    const head = el("div", "hb-row");
    head.append(ja, play);
    const kana = el("span", null, w.kana === w.ja ? "" : w.kana + " · ");
    kana.lang = "ja";
    const read = el("div", "hb-read");
    read.append(kana, el("i", null, w.romaji));
    box.append(head, read, el("div", "hb-meaning", W() ? W().meaningIn(w, ctx.lang) : ""));
    const row = el("div", "hb-row");
    if (W()) {
      const saved = W().hasWord(w.ja);
      const save = button("btn ghost", saved ? "★ " + H().saved : "☆ " + H().save, () => {
        if (!W().hasWord(w.ja)) W().saveWord({ ...w, real_life: "ok", source: "daily" });
        render(ctx);
      });
      save.disabled = saved;
      row.append(save);
    }
    const learnedToday = store.get("kt-learned", "") === today();
    const learn = button("btn", learnedToday ? "✓ " + H().learned_done : H().learned, () => {
      store.set("kt-learned", today());
      practiced();
    });
    learn.disabled = learnedToday;
    row.append(learn);
    box.append(row);
    return box;
  }

  function myWords() {
    const box = el("details", "hb-card hb-words");
    const list = W() ? W().list() : [];
    box.append(el("summary", null, `📒 ${H().my_words} (${list.length})`));
    if (!list.length) box.append(el("p", "hb-note", H().empty));
    const ul = el("ul");
    for (const w of list) {
      const li = el("li");
      const ja = el("b", null, w.ja);
      ja.lang = "ja";
      const read = el("span", "hb-note", [w.kana !== w.ja ? w.kana : "", w.romaji].filter(Boolean).join(" · "));
      read.lang = "ja";
      const rm = button("hb-x", "✕", () => { W().remove(w.ja); render(ctx, { openWords: true }); });
      rm.setAttribute("aria-label", H().remove + " " + w.ja);
      const flag = w.real_life && w.real_life !== "ok" ? el("span", "hb-flag", ctx.S.real_life[w.real_life]) : null;
      li.append(ja, read, el("span", null, W().meaningIn(w, ctx.lang)));
      if (flag) li.append(flag);
      li.append(rm);
      ul.append(li);
    }
    box.append(ul);
    return box;
  }

  function reminderCard() {
    const box = el("details", "hb-card hb-remind");
    box.append(el("summary", null, "⏰ " + H().reminder));
    const label = el("label", "hb-row");
    label.append(el("span", null, H().reminder_time));
    const time = el("input");
    time.type = "time";
    time.value = /^\d{2}:\d{2}$/.test(store.get("kt-remind", "")) ? store.get("kt-remind", "") : "19:00";
    label.append(time);
    const link = el("a", "btn", "📅 " + H().add_calendar);
    const update = () => {
      link.href = reminderUrl({ time: time.value || "19:00", restDay: restDay(), lang: ctx.lang, uid: reminderId() });
    };
    time.addEventListener("change", () => { store.set("kt-remind", time.value); update(); });
    link.setAttribute("download", "kotoba-trip.ics");
    update();
    box.append(label, link, el("p", "hb-note", H().reminder_hint));
    return box;
  }

  function render(c, opts = {}) {
    ctx = c;
    const root_ = document.getElementById("habits");
    if (!root_ || !ctx || !ctx.S || !ctx.S.habits) return;
    const wasOpen = [...root_.querySelectorAll("details")].map((d) => d.open);
    root_.replaceChildren();
    root_.hidden = false;
    if (!level() || changingLevel) {
      root_.append(levelPicker());
      return;
    }
    const top = el("div", "hb-top");
    const lv = el("span", "hb-note", `${H().level_short} ${level()} · JLPT ${jlptOf(level())} (${H().indicative})`);
    top.append(lv, button("hb-link", H().change, () => { changingLevel = true; render(ctx); }));
    root_.append(top);
    const grid = el("div", "hb-grid");
    grid.append(streakCard());
    const wc = wordCard();
    if (wc) grid.append(wc);
    root_.append(grid);
    const mw = myWords();
    const rc = reminderCard();
    mw.open = Boolean(opts.openWords || wasOpen[0]);
    rc.open = Boolean(wasOpen[1]);
    root_.append(mw, rc);
  }

  async function load() {
    try {
      const res = await fetch("words.json");
      if (res.ok) words = await res.json();
    } catch { words = []; }
    if (ctx) render(ctx);
  }

  root.addEventListener("kt-words", () => { if (ctx) render(ctx); });
  root.KT = root.KT || {};
  root.KT.habits = { render, practiced, level, core };
  load();
})(typeof window !== "undefined" ? window : globalThis);
