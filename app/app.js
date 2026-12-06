"use strict";
// Kotoba Trip: pick a purpose and a scene, talk with the AI in Japanese. All AI text is inserted with textContent.

// purpose -> scenes; must match TRACKS in kotoba/tutor.py (a test checks it)
const TRACKS = [
  ["travel", "✈️", [["restaurant", "🍜"], ["train", "🚆"], ["ryokan", "♨️"], ["shop", "🛍️"]]],
  ["anime", "🎌", [["fan_friend", "💬"], ["retro", "📺"], ["school", "🏫"], ["senpai", "🥋"], ["anime_shop", "📚"]]],
];
const LANGS = ["fr", "de", "it", "es"];
const $ = (id) => document.getElementById(id);
const store = { get: (k, d) => { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
                set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };

let S = {};            // UI strings for the current language
let all = {};          // all UI strings
let lang = "fr";
let scene = null;
let track = store.get("kt-track", "travel");
let history = [];      // [{role, text}] sent to the server; starts with "(start)"
let busy = false;
let sound = store.get("kt-sound", "1") === "1";

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

// ---------- speech ----------
function speak(text) {
  if (!("speechSynthesis" in window) || !text) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "ja-JP";
  u.rate = 0.9;
  const v = speechSynthesis.getVoices().find((x) => x.lang && x.lang.startsWith("ja"));
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}

function playButton(text) {
  const b = el("button", "play", "▶");
  b.type = "button";
  b.setAttribute("aria-label", "▶ " + text);
  b.addEventListener("click", () => speak(text));
  return b;
}

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
function toggleMic() {
  if (rec) { rec.stop(); return; }
  rec = new Recognition();
  rec.lang = "ja-JP";
  rec.interimResults = true;
  const input = $("input");
  input.placeholder = S.listening;
  $("mic").classList.add("on");
  rec.onresult = (e) => { input.value = Array.from(e.results).map((r) => r[0].transcript).join(""); };
  rec.onend = () => {
    rec = null;
    $("mic").classList.remove("on");
    input.placeholder = S.placeholder;
    input.focus();
  };
  rec.onerror = () => rec && rec.stop();
  rec.start();
}

// ---------- language ----------
function applyLang(code) {
  lang = LANGS.includes(code) ? code : "fr";
  S = all[lang];
  store.set("kt-lang", lang);
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((n) => { n.textContent = S[n.dataset.t]; });
  $("lang").value = lang;
  $("input").placeholder = S.placeholder;
  $("back").setAttribute("aria-label", S.back);
  $("restart").setAttribute("aria-label", S.restart);
  $("mic").setAttribute("aria-label", S.mic);
  $("send").setAttribute("aria-label", S.send);
  updateSound();
  renderHome();
  window.KT?.habits?.render({ S, lang, speak });  // level, word of the day, streak, my words, reminder (habits.js)
}

function renderHome() {
  if (!TRACKS.some(([id]) => id === track)) track = TRACKS[0][0];
  const tabs = $("tracks");
  tabs.replaceChildren();
  for (const [id, emoji] of TRACKS) {
    const t = el("button", "track", emoji + " " + S.tracks[id]);
    t.type = "button";
    t.setAttribute("role", "radio");
    t.setAttribute("aria-checked", String(id === track));
    t.addEventListener("click", () => { track = id; store.set("kt-track", id); renderHome(); });
    tabs.append(t);
  }
  const box = $("scenes");
  box.replaceChildren();
  for (const [id, emoji] of TRACKS.find(([t]) => t === track)[2]) {
    const b = el("button", "scene");
    b.type = "button";
    b.append(el("span", "emoji", emoji), el("b", null, S.scenes[id]), el("small", null, S.scene_hints[id]));
    b.addEventListener("click", () => start(id));
    box.append(b);
  }
}

function updateSound() {
  $("sound").textContent = sound ? "🔊" : "🔇";
  $("sound").setAttribute("aria-pressed", String(sound));
  $("sound").setAttribute("aria-label", sound ? S.sound_on : S.sound_off);
}

// ---------- conversation ----------
function show(screen) {
  $("home").hidden = screen !== "home";
  $("chat").hidden = screen !== "chat";
}

function start(id) {
  scene = id;
  history = [{ role: "user", text: "(start)" }];
  $("scene-title").textContent = S.scenes[id];
  $("log").replaceChildren();
  $("suggest").replaceChildren();
  show("chat");
  ask();
}

function scrollDown() { const log = $("log"); log.scrollTop = log.scrollHeight; }

function addMine(text) {
  const m = el("div", "msg me");
  m.append(el("div", null, text));
  $("log").append(m);
  scrollDown();
}

function addFeedback(fb) {
  if (!fb || (!fb.note && !fb.better_ja)) return;
  const box = el("div", "fb " + (fb.ok ? "ok" : "fix"), (fb.ok ? "✓ " : "✎ ") + fb.note);
  if (fb.better_ja) {
    const better = el("span", "better", S.better + " " + fb.better_ja + " ");
    better.lang = "ja";
    better.append(playButton(fb.better_ja));
    box.append(better);
  }
  $("log").append(box);
}

function addAi(r) {
  const m = el("div", "msg ai");
  const ja = el("div", "ja", r.ja);
  ja.lang = "ja";
  m.append(ja, el("div", "romaji", r.romaji), el("div", "tr", r.translation), playButton(r.ja));
  $("log").append(m);
  if (sound) speak(r.ja);
}

function setSuggestions(list) {
  const box = $("suggest");
  box.replaceChildren();
  if (!list || !list.length) return;
  box.append(el("span", "label", S.you_could_say));
  for (const s of list) {
    const c = el("button", "chip");
    c.type = "button";
    const j = el("span", "j", s.ja);
    j.lang = "ja";
    c.append(j, el("span", "m", s.romaji + " · " + s.meaning));
    c.addEventListener("click", () => { $("input").value = s.ja; speak(s.ja); $("input").focus(); });
    box.append(c);
  }
}

function notice(title, buttons) {
  const n = el("div", "notice");
  n.append(el("b", null, title));
  for (const [label, fn, ghost] of buttons) {
    const b = el("button", ghost ? "btn ghost" : "btn", label);
    b.type = "button";
    b.addEventListener("click", () => { n.remove(); fn(); });
    n.append(b);
  }
  $("log").append(n);
  scrollDown();
}

function setBusy(on) {
  busy = on;
  $("send").disabled = on;
  $("suggest").querySelectorAll("button").forEach((b) => { b.disabled = on; });
}

async function ask() {
  setBusy(true);
  const dots = el("div", "typing", "•••");
  $("log").append(dots);
  scrollDown();
  try {
    const res = await fetch("api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, scene, history, level: window.KT?.habits?.level() }),
    });
    const data = await res.json().catch(() => ({}));
    dots.remove();
    if (!res.ok) return failed(data.error, data.detail);
    if (history.length > 1) addFeedback(data.feedback);
    history.push({ role: "assistant", text: data.ja });
    addAi(data);
    if (data.done) {
      window.KT?.habits?.practiced();  // a finished scene counts for the streak
      setSuggestions([]);
      notice("🎉 " + S.done_title, [[S.restart, () => start(scene)], [S.other_scene, () => show("home"), true]]);
    } else {
      setSuggestions(data.suggestions);
    }
    scrollDown();
  } catch {
    dots.remove();
    failed("network");
  } finally {
    setBusy(false);
  }
}

function failed(code, detail) {
  if (code === "bad_request" && /too long/.test(detail || "")) {
    return notice(S.too_long, [[S.restart, () => start(scene)]]);
  }
  const msg = code === "rate" ? S.err_rate : code === "daily" ? S.err_daily : S.err_generic;
  const buttons = code === "daily" ? [] : [[S.retry, ask]];
  notice(msg, buttons);
}

function send(e) {
  e.preventDefault();
  const input = $("input");
  const text = input.value.trim();
  if (!text || busy) return;
  if (rec) rec.stop();
  if (history[history.length - 1].role !== "assistant") return;  // previous turn failed: use Retry
  input.value = "";
  history.push({ role: "user", text });
  addMine(text);
  ask();
}

// ---------- start-up ----------
async function init() {
  all = await (await fetch("strings.json")).json();
  const sel = $("lang");
  for (const code of LANGS) {
    const o = el("option", null, all[code].lang_name);
    o.value = code;
    sel.append(o);
  }
  const browser = (navigator.languages || [navigator.language || ""]).map((x) => String(x).slice(0, 2));
  applyLang(store.get("kt-lang", browser.find((x) => LANGS.includes(x)) || "fr"));
  sel.addEventListener("change", () => applyLang(sel.value));
  $("back").addEventListener("click", () => { speechSynthesis?.cancel(); show("home"); });
  $("restart").addEventListener("click", () => scene && start(scene));
  $("sound").addEventListener("click", () => { sound = !sound; store.set("kt-sound", sound ? "1" : "0"); updateSound(); });
  $("form").addEventListener("submit", send);
  if (Recognition) $("mic").addEventListener("click", toggleMic); else $("mic").hidden = true;
}

init();
