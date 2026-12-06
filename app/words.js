"use strict";
// Kotoba Trip word collection ("My words"), shared by the word of the day and the anime word lookup.
// Stored only on this device (localStorage "kt-words"). Nothing is sent to the server.
//
// Word: {ja, kana, romaji, meaning, jlpt, real_life, source, added}
//   meaning:   a string, or {fr, de, it, es}
//   jlpt:      "N5".."N1" or null (indicative)
//   real_life: "ok" | "casual" | "anime_only" | null
//   source:    "daily" | "lookup"
//   added:     "YYYY-MM-DD"
// The key is `ja`: saving the same word again replaces it.
(function (root) {
  const KEY = "kt-words";
  const MAX_WORDS = 500;
  const JLPT = ["N5", "N4", "N3", "N2", "N1"];
  const REAL_LIFE = ["ok", "casual", "anime_only"];
  const SOURCES = ["daily", "lookup"];

  const str = (v, max) => (typeof v === "string" ? v.trim().slice(0, max) : "");

  function normalize(w, today) {
    if (!w || typeof w !== "object") return null;
    const ja = str(w.ja, 40);
    if (!ja) return null;
    let meaning = "";
    if (typeof w.meaning === "string") meaning = str(w.meaning, 200);
    else if (w.meaning && typeof w.meaning === "object") {
      meaning = {};
      for (const k of ["fr", "de", "it", "es"]) if (typeof w.meaning[k] === "string") meaning[k] = str(w.meaning[k], 200);
    }
    return {
      ja,
      kana: str(w.kana, 60),
      romaji: str(w.romaji, 80),
      meaning,
      jlpt: JLPT.includes(w.jlpt) ? w.jlpt : null,
      real_life: REAL_LIFE.includes(w.real_life) ? w.real_life : null,
      source: SOURCES.includes(w.source) ? w.source : "lookup",
      added: /^\d{4}-\d{2}-\d{2}$/.test(w.added || "") ? w.added : today,
    };
  }

  // The meaning to show in the learner's language.
  function meaningIn(w, lang) {
    if (!w || !w.meaning) return "";
    if (typeof w.meaning === "string") return w.meaning;
    return w.meaning[lang] || Object.values(w.meaning)[0] || "";
  }

  function makeStore(storage, todayFn) {
    function read() {
      try {
        const list = JSON.parse(storage.getItem(KEY) || "[]");
        return Array.isArray(list) ? list.map((w) => normalize(w, todayFn())).filter(Boolean) : [];
      } catch { return []; }
    }
    function write(list) {
      try { storage.setItem(KEY, JSON.stringify(list)); return true; } catch { return false; }
    }
    function changed() {
      if (typeof root.dispatchEvent === "function" && typeof root.CustomEvent === "function") {
        root.dispatchEvent(new root.CustomEvent("kt-words"));
      }
    }
    return {
      list: () => read().sort((a, b) => (a.added < b.added ? 1 : a.added > b.added ? -1 : 0)),
      hasWord: (ja) => read().some((w) => w.ja === str(ja, 40)),
      saveWord(word) {
        const w = normalize(word, todayFn());
        if (!w) return false;
        const list = read().filter((x) => x.ja !== w.ja);
        list.unshift(w);
        const ok = write(list.slice(0, MAX_WORDS));
        if (ok) changed();
        return ok;
      },
      remove(ja) {
        const list = read();
        const rest = list.filter((x) => x.ja !== ja);
        if (rest.length === list.length) return false;
        const ok = write(rest);
        if (ok) changed();
        return ok;
      },
    };
  }

  function localDay(d = new Date()) {
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }

  // localStorage that never throws (private mode, blocked storage): falls back to memory for this visit.
  function safeStorage() {
    const mem = {};
    const fallback = { getItem: (k) => mem[k] ?? null, setItem: (k, v) => { mem[k] = String(v); } };
    try {
      const s = root.localStorage;
      s.getItem(KEY);
      return s;
    } catch { return fallback; }
  }

  const api = { normalize, meaningIn, makeStore, localDay, safeStorage, KEY, MAX_WORDS };
  if (typeof module === "object" && module.exports) module.exports = api;
  if (typeof root.document === "object") {
    root.KT = root.KT || {};
    root.KT.words = Object.assign(makeStore(safeStorage(), () => localDay()), { meaningIn, localDay });
  }
})(typeof window !== "undefined" ? window : globalThis);
