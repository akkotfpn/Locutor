"use strict";
// ======================================================================== base
const pageOpened = Date.now();
const params = new URLSearchParams(location.search);
const TOKEN = params.get("t") || sessionStorage.getItem("locutor-token") || "";
sessionStorage.setItem("locutor-token", TOKEN);
if (params.has("t")) history.replaceState(null, "", "/");

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

async function api(path, body) {
  const opt = { headers: { "X-Locutor-Token": TOKEN } };
  if (body !== undefined) {
    opt.method = "POST";
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  const r = await fetch(path, opt);
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try { msg = (await r.json()).error || msg; } catch (_) { /* sem corpo */ }
    throw new Error(msg);
  }
  const type = r.headers.get("Content-Type") || "";
  return type.includes("json") ? r.json() : r.blob();
}

function toast(msg, isError = false, ms = 3200) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("error", isError);
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

const fmtDur = (s) => s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}min ${String(Math.round(s % 60)).padStart(2, "0")}s`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ============================================================ idioma do texto
const STOP = {
  en: "the and you your is are to of this that it on for with what how just now right be can".split(" "),
  p: "de que não você para com uma os as do da em é seu sua isso mais mas está como aqui agora".split(" "),
  e: "el la que de y los las tu para con es una por más del pero está como aquí ahora".split(" "),
  f: "le la les et vous de des est pour une pas que dans votre ce qui sur avec mais".split(" "),
  i: "il la che di e per una non sono del della questo tuo con ma come qui ora".split(" "),
};
const FAMILY = { a: "en", b: "en" };
const famOf = (lang) => FAMILY[lang] || lang;

function scriptCounts(t) {
  return {
    kana: (t.match(/[\u3040-\u30ff]/g) || []).length,
    han: (t.match(/[\u4e00-\u9fff]/g) || []).length,
    deva: (t.match(/[\u0900-\u097f]/g) || []).length,
    letters: (t.match(/\p{L}/gu) || []).length || 1,
  };
}
function detectLang(t) {
  const s = t.slice(0, 3000);
  if (s.trim().length < 12) return null;
  const c = scriptCounts(s);
  if (c.kana > 3 || (c.kana > 0 && c.han > 0)) return "j";
  if (c.han / c.letters > 0.3) return "z";
  if (c.deva / c.letters > 0.3) return "h";
  const words = s.toLowerCase().match(/\p{L}+/gu) || [];
  let best = null; let bestScore = 1;
  for (const [lang, list] of Object.entries(STOP)) {
    const set = new Set(list);
    const score = words.filter((w) => set.has(w)).length;
    if (score > bestScore) { best = lang; bestScore = score; }
  }
  return best;
}
const LANG_NAMES = { en: "inglês", p: "português", e: "espanhol", f: "francês", i: "italiano", h: "hindi", j: "japonês", z: "chinês" };

function voiceForLang(fam) {
  // voz atual se já for do idioma; senão a última usada nele; senão uma favorita; senão a primeira
  if (famOf(state.config.voice[0]) === fam) return state.config.voice;
  const remembered = state.config.lang_voices || {};
  const langs = fam === "en" ? ["b", "a"] : [fam];
  for (const l of langs) if (remembered[l] && voiceById(remembered[l])) return remembered[l];
  const favs = (state.config.favorites || []).filter((id) => langs.includes(id[0]));
  if (favs.length) return favs[0];
  const any = state.voices.find((v) => langs.includes(v.lang));
  return any ? any.id : state.config.voice;
}

function textMetrics(t) {
  const c = scriptCounts(t);
  const cjk = c.kana + c.han;
  const latinWords = (t.replace(/[\u3040-\u30ff\u4e00-\u9fff]/g, " ").match(/\S+/g) || []).length;
  // ~2.5 palavras/s em línguas ocidentais; ~7 caracteres/s em japonês e chinês
  return { cjk, words: latinWords, seconds: latinWords / 2.5 + cjk / 7 };
}

// ======================================================================= estado
const state = { config: {}, voices: [], languages: {}, player: new Audio(), watching: new Set() };

function voiceById(id) { return state.voices.find((v) => v.id === id); }
function voiceLabel(id) {
  const v = voiceById(id);
  return v ? `${v.name} (${v.code})` : id;
}

let saveTimer;
function saveConfig(patch) {
  Object.assign(state.config, patch);
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => api("/api/config", patch).catch((e) => toast(e.message, true)), 250);
}

// ======================================================================== abas
$$(".tab").forEach((b) => b.addEventListener("click", () => {
  $$(".tab").forEach((x) => x.classList.toggle("active", x === b));
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === `tab-${b.dataset.tab}`));
  if (b.dataset.tab === "historico") loadHistory();
  if (b.dataset.tab === "pronuncia") loadDict();
}));

// ====================================================================== editor
const text = $("#text");
text.value = localStorage.getItem("locutor-draft") || "";
function updateStats() {
  const t = text.value.trim();
  const m = textMetrics(t);
  const speed = parseFloat(state.config.speed || 1);
  $("#stat-words").textContent = m.cjk > m.words ? `${m.cjk} ideogramas/kana` : `${m.words} palavra${m.words === 1 ? "" : "s"}`;
  $("#stat-chars").textContent = `${t.length} caracteres`;
  const pauses = [...t.matchAll(/\[\s*(?:pausa|pause)(?:\s+([\d.,]+)\s*s?)?\s*\]/gi)].reduce((acc, x) => acc + (x[1] ? parseFloat(x[1].replace(",", ".")) || 0.8 : 0.8), 0);
  $("#stat-dur").textContent = `~${fmtDur(m.seconds / speed + pauses)}`;
  updateWelcome();
  localStorage.setItem("locutor-draft", text.value);
  checkLangMismatch();
}

const SPELL_LANG = { en: "en", p: "pt-BR", e: "es", f: "fr", i: "it", h: "hi", j: "ja", z: "zh" };
function checkLangMismatch() {
  const bar = $("#lang-warn");
  if (!bar || !state.voices.length) return;
  const fam = detectLang(text.value);
  text.lang = SPELL_LANG[fam] || "pt-BR";
  const vfam = famOf((state.config.voice || "a")[0]);
  if (!fam || fam === vfam || dismissedLang === fam) { bar.classList.add("hidden"); return; }
  const suggestion = voiceForLang(fam);
  const v = voiceById(state.config.voice);
  $("#lang-warn-text").innerHTML = `🌐 O texto parece estar em <b>${LANG_NAMES[fam]}</b>, mas a voz <b>${esc(v ? v.name : "")}</b> fala ${LANG_NAMES[vfam]}.`;
  const btn = $("#btn-lang-switch");
  btn.textContent = `Usar ${voiceLabel(suggestion)}`;
  btn.dataset.voice = suggestion;
  bar.classList.remove("hidden");
}
let dismissedLang = null;
text.addEventListener("input", updateStats);
$("#btn-clear").onclick = () => { text.value = ""; updateStats(); text.focus(); };
$("#btn-pause").onclick = () => {
  const s = text.selectionStart ?? text.value.length;
  const before = text.value.slice(0, s);
  const ins = `${/\s$/.test(before) || !before ? "" : " "}[pausa 1s] `;
  text.setRangeText(ins, s, text.selectionEnd ?? s, "end");
  text.focus();
  updateStats();
  toast("Pausa inserida — mude o número para ajustar (ex.: [pausa 2.5s]).");
};
["dragenter", "dragover"].forEach((ev) => text.addEventListener(ev, (e) => {
  if ([...(e.dataTransfer?.items || [])].some((i) => i.kind === "file")) { e.preventDefault(); text.classList.add("dragover"); }
}));
["dragleave", "drop"].forEach((ev) => text.addEventListener(ev, () => text.classList.remove("dragover")));
text.addEventListener("drop", async (e) => {
  const f = [...(e.dataTransfer?.files || [])].find((x) => /\.txt$/i.test(x.name) || x.type === "text/plain");
  if (!f) return;
  e.preventDefault();
  text.value = await f.text();
  if (!$("#name").value) $("#name").value = f.name.replace(/\.txt$/i, "");
  updateStats();
  toast(`Texto de "${f.name}" carregado.`);
});
$("#btn-open-txt").onclick = () => $("#txt-input").click();
$("#txt-input").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  text.value = await f.text();
  if (!$("#name").value) $("#name").value = f.name.replace(/\.txt$/i, "");
  updateStats();
  e.target.value = "";
};

// ======================================================================= vozes
function renderLangFilter() {
  const sel = $("#lang-filter");
  sel.innerHTML = `<option value="all">🌐 Todos os idiomas</option><option value="fav">⭐ Favoritas</option>` +
    Object.entries(state.languages).map(([k, l]) => `<option value="${k}">${l.code} · ${l.label}</option>`).join("");
  sel.value = state.config.lang_filter || "all";
  sel.onchange = () => { saveConfig({ lang_filter: sel.value }); renderVoices(); };
}

function renderVoices() {
  const list = $("#voice-list");
  const q = $("#voice-search").value.trim().toLowerCase();
  const filter = $("#lang-filter").value;
  const favs = new Set(state.config.favorites || []);
  let items = state.voices.filter((v) =>
    (filter === "all" || (filter === "fav" ? favs.has(v.id) : v.lang === filter)) &&
    (!q || v.name.toLowerCase().includes(q) || v.id.includes(q) || v.lang_label.toLowerCase().includes(q)));
  items.sort((a, b) => (favs.has(b.id) - favs.has(a.id)));
  let html = "";
  let lastGroup = null;
  for (const v of items) {
    const group = favs.has(v.id) ? "⭐ Favoritas" : `<span class="lc">${v.code}</span> ${v.lang_label}`;
    if (group !== lastGroup) { html += `<div class="group-title">${group}</div>`; lastGroup = group; }
    html += `<div class="voice ${v.id === state.config.voice ? "selected" : ""}" data-id="${v.id}">
      <div class="avatar">${v.gender === "f" ? "👩" : "👨"}</div>
      <div class="info"><div class="vname">${esc(v.name)}${v.extra && !langInstalled(v.extra) ? '<span class="tag">pacote extra</span>' : ""}</div><div class="vsub"><span class="lc">${v.code}</span> ${esc(v.lang_label)} · ${v.gender === "f" ? "feminina" : "masculina"}</div></div>
      <button class="star ${favs.has(v.id) ? "on" : ""}" title="Favoritar">${favs.has(v.id) ? "★" : "☆"}</button>
      <button class="play" title="Ouvir prévia">▶</button>
    </div>`;
  }
  list.innerHTML = html || `<div class="empty">Nenhuma voz encontrada.</div>`;
  $("#current-voice").textContent = voiceLabel(state.config.voice);
  renderLangPack();
}

// ============================================================ pacotes de idioma
function langInstalled(pack) {
  const p = state.langs && state.langs.packs && state.langs.packs[pack];
  return !p || p.installed;
}
function packNeededFor(voiceId) {
  const v = voiceById(voiceId);
  return v && v.extra && !langInstalled(v.extra) ? v.extra : null;
}
function renderLangPack() {
  const box = $("#lang-pack");
  const inst = state.langs && state.langs.install;
  const running = inst && inst.state === "running";
  const pack = running ? inst.pack : packNeededFor(state.config.voice);
  if (!pack && !(inst && inst.state === "error")) { box.classList.add("hidden"); return; }
  const shown = pack || inst.pack;
  const label = state.langs.packs[shown].label;
  box.classList.remove("hidden");
  const logEl = $("#lang-pack-log");
  if (running) {
    $("#lang-pack-text").innerHTML = `⏳ Instalando o suporte a <b>${label}</b>… isso pode levar alguns minutos.`;
    $("#btn-lang-install").classList.add("hidden");
  } else if (inst && inst.state === "error" && inst.pack === shown) {
    $("#lang-pack-text").innerHTML = `⚠️ A instalação do ${label} falhou. Veja o log abaixo — dá para tentar de novo.`;
    $("#btn-lang-install").classList.remove("hidden");
  } else {
    $("#lang-pack-text").innerHTML = `🧪 As vozes em <b>${label}</b> são experimentais e precisam de um pacote extra (instalado uma vez só).`;
    $("#btn-lang-install").classList.remove("hidden");
  }
  $("#btn-lang-install").dataset.pack = shown;
  $("#btn-lang-install").textContent = `⬇️ Instalar suporte a ${label}`;
  const lines = (inst && inst.pack === shown && inst.log) || [];
  logEl.classList.toggle("hidden", !lines.length);
  logEl.textContent = lines.join("\n");
  logEl.scrollTop = logEl.scrollHeight;
}
async function refreshLangs() {
  try { state.langs = await api("/api/langs"); } catch (_) { return; }
  const inst = state.langs.install;
  renderVoices();
  renderBatch();
  if (inst.state === "running") setTimeout(refreshLangs, 1000);
  else if (inst.state === "done" && refreshLangs.wasRunning) toast(`Suporte a ${state.langs.packs[inst.pack].label} instalado! ✅`);
  refreshLangs.wasRunning = inst.state === "running";
}
$("#btn-lang-install").onclick = (e) => installPack(e.target.dataset.pack);
async function installPack(pack) {
  try {
    state.langs = await api("/api/install-lang", { pack });
    refreshLangs.wasRunning = true;
    renderLangPack();
    setTimeout(refreshLangs, 800);
    setTimeout(pollTasks, 300);
    renderBatch();
    toast(`Instalando o suporte a ${state.langs.packs[pack].label}… acompanhe na aba Narrar.`, false, 5000);
  } catch (err) { toast(err.message, true); }
}

$("#voice-list").addEventListener("click", (e) => {
  const row = e.target.closest(".voice");
  if (!row) return;
  const id = row.dataset.id;
  if (e.target.closest(".star")) {
    const favs = new Set(state.config.favorites || []);
    favs.has(id) ? favs.delete(id) : favs.add(id);
    saveConfig({ favorites: [...favs] });
    renderVoices();
    return;
  }
  if (e.target.closest(".play")) {
    previewVoice(id, e.target.closest(".play"));
    return;
  }
  selectVoice(id);
});

function selectVoice(id) {
  const lv = { ...(state.config.lang_voices || {}), [id[0]]: id };
  saveConfig({ voice: id, lang_voices: lv });
  renderVoices();
  renderMixSelect();
  checkLangMismatch();
}
$("#voice-search").addEventListener("input", renderVoices);

async function playBlob(blob) {
  state.player.pause();
  if (state.player.src) URL.revokeObjectURL(state.player.src);
  state.player.src = URL.createObjectURL(blob);
  await state.player.play();
}

async function previewVoice(id, btn, extra = "") {
  if (packNeededFor(id)) {
    selectVoice(id);
    toast("Essa voz precisa de um pacote extra — instale pelo aviso acima da lista.", true, 5000);
    return;
  }
  if (btn) btn.classList.add("busy");
  try {
    const sp = parseFloat(state.config.speed || 1).toFixed(2);
    const blob = await api(`/api/preview/${id}?speed=${sp}${extra}`);
    await playBlob(blob);
  } catch (e) {
    toast(e.message, true);
  } finally {
    if (btn) btn.classList.remove("busy");
  }
}

// ====================================================================== ajustes
function bindRange(id, fmt) {
  const el = $(`#${id}`);
  const out = () => {
    if (id === "speed") $("#speed-val").textContent = `${parseFloat(el.value).toFixed(2)}x`;
    if (id === "pause_ms") $("#pause-val").textContent = `${el.value} ms`;
    if (id === "mix_weight") updateMixLabel();
  };
  el.value = state.config[id];
  out();
  el.addEventListener("input", () => { out(); saveConfig({ [id]: fmt(el.value) }); updateStats(); });
}

function bindCheck(id) {
  const el = $(`#${id}`);
  el.checked = !!state.config[id];
  el.addEventListener("change", () => {
    saveConfig({ [id]: el.checked });
    if (id === "mix_enabled") $("#mix-box").classList.toggle("hidden", !el.checked);
  });
}

function renderMixSelect() {
  const sel = $("#mix_voice");
  const main = voiceById(state.config.voice);
  sel.innerHTML = state.voices.filter((v) => v.id !== state.config.voice)
    .map((v) => `<option value="${v.id}">${v.code} · ${esc(v.name)} — ${esc(v.lang_label)}</option>`).join("");
  sel.value = state.config.mix_voice;
  if (!sel.value) { sel.selectedIndex = 0; saveConfig({ mix_voice: sel.value }); }
  updateMixLabel();
  return main;
}
function updateMixLabel() {
  const w = parseInt($("#mix_weight").value || 70, 10);
  $("#mix-label").textContent = `${w}% ${voiceLabel(state.config.voice)}  ·  ${100 - w}% ${voiceLabel(state.config.mix_voice)}`;
}
$("#mix_voice").addEventListener("change", (e) => { saveConfig({ mix_voice: e.target.value }); updateMixLabel(); });
$("#btn-mix-preview").onclick = (e) => previewVoice(state.config.voice, e.target,
  `&mix=${state.config.mix_voice}&w=${state.config.mix_weight}`);

// ====================================================================== geração
function generationParams(extra = {}) {
  const c = state.config;
  return {
    text: text.value, name: $("#name").value.trim(), voice: c.voice,
    mix_enabled: c.mix_enabled, mix_voice: c.mix_voice, mix_weight: c.mix_weight,
    speed: parseFloat(c.speed), pause_ms: parseInt(c.pause_ms, 10), format: c.format,
    srt: c.srt, words_json: c.words_json, normalize: c.normalize, ...extra,
  };
}

let mainJob = null;
const jobStart = {};
async function generate() {
  askNotifyPermission();
  if (!text.value.trim()) { toast("Escreva o texto da narração primeiro.", true); text.focus(); return; }
  if (packNeededFor(state.config.voice)) { toast("Instale o pacote de idioma dessa voz primeiro (aviso na lista de vozes).", true, 5000); return; }
  try {
    const { job } = await api("/api/generate", generationParams());
    mainJob = job.id;
    state.watching.add(job.id);
    $("#btn-generate").disabled = true;
    $("#progress-wrap").classList.remove("hidden");
    $("#result").classList.add("hidden");
    setProgress(0, "Na fila…");
    pollJobs();
  } catch (e) { toast(e.message, true); }
}
$("#btn-generate").onclick = generate;

function firstSnippet(t, max = 220) {
  const clean = t.trim().replace(/\s+/g, " ");
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max);
  const end = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "), cut.lastIndexOf("? "), cut.lastIndexOf("。"));
  return end > 40 ? cut.slice(0, end + 1) : cut.slice(0, cut.lastIndexOf(" ")) + "…";
}
$("#btn-test-snippet").onclick = async (e) => {
  const btn = e.currentTarget;
  if (!text.value.trim()) { toast("Escreva algo no texto para testar.", true); return; }
  if (packNeededFor(state.config.voice)) { toast("Instale o pacote de idioma dessa voz primeiro.", true); return; }
  const c = state.config;
  btn.disabled = true; btn.textContent = "⏳ Gerando…";
  try {
    const blob = await api("/api/speak", {
      text: firstSnippet(text.value), voice: c.voice, speed: c.speed,
      mix_voice: c.mix_enabled ? c.mix_voice : null, mix_weight: c.mix_enabled ? c.mix_weight : 100,
    });
    await playBlob(blob);
  } catch (err) { toast(err.message, true, 6000); }
  btn.disabled = false; btn.textContent = "🔊 Testar trecho";
};
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && (e.key === "s" || e.key === "S")) {
    e.preventDefault();
    if (lastResultId) saveAs(lastResultId); else toast("Gere uma narração primeiro.");
  }
  if (e.key === "Escape") $$(".modal").forEach((m) => m.classList.add("hidden"));
  if (e.ctrlKey && e.key === "Enter" && $("#tab-narrar").classList.contains("active")) { e.preventDefault(); generate(); }
});
$("#btn-cancel").onclick = () => mainJob && api(`/api/jobs/${mainJob}/cancel`, {});

function setProgress(p, label) {
  document.title = p > 0 && p < 1 ? `${Math.round(p * 100)}% · Locutor` : "Locutor";
  $("#progress-bar").style.width = `${Math.round(p * 100)}%`;
  $("#progress-text").textContent = label;
}

function showResult(entry) {
  $("#result").classList.remove("hidden");
  $("#result-audio").src = `/media/${entry.id}?t=${encodeURIComponent(TOKEN)}&v=${Date.now()}`;
  $("#result-audio").play().catch(() => {});
  const extras = [entry.srt ? "legenda .srt" : "", entry.words ? "tempos .json" : ""].filter(Boolean).join(" + ");
  $("#result-meta").textContent = `${fmtDur(entry.duration)} · ${voiceLabel(entry.voice)}${entry.mix_voice ? ` + ${voiceLabel(entry.mix_voice)}` : ""}${extras ? ` · ${extras}` : ""}`;
  $("#result-file").textContent = entry.file;
  $("#btn-result-folder").onclick = () => api("/api/open", { id: entry.id });
  $("#btn-result-save").onclick = () => saveAs(entry.id);
  $("#btn-result-copy").onclick = async () => {
    try { await navigator.clipboard.writeText($("#result-file").textContent); toast("Caminho copiado!"); } catch (_) { toast("Não deu para copiar.", true); }
  };
  loadKaraoke(entry);
}

// ============================================================ leitura sincronizada
let karaokeWords = [];
async function loadKaraoke(entry) {
  const box = $("#karaoke");
  karaokeWords = [];
  box.classList.add("hidden");
  if (!entry.has_timings) return;
  try {
    const { words } = await api(`/api/timings/${entry.id}`);
    karaokeWords = words || [];
  } catch (_) { return; }
  if (!karaokeWords.length) return;
  box.innerHTML = karaokeWords.map((w, i) => `<span data-i="${i}">${esc(w.w)}</span>`).join(" ");
  box.classList.remove("hidden");
}
$("#karaoke").addEventListener("click", (e) => {
  const sp = e.target.closest("span[data-i]");
  if (!sp) return;
  const a = $("#result-audio");
  a.currentTime = karaokeWords[+sp.dataset.i].s;
  a.play();
});
let karaokeLast = -1;
function karaokeTick() {
  const a = $("#result-audio");
  if (karaokeWords.length && !$("#karaoke").classList.contains("hidden")) {
    const t = a.currentTime;
    let idx = -1;
    for (let i = 0; i < karaokeWords.length; i++) { if (karaokeWords[i].s <= t + 0.03) idx = i; else break; }
    if (idx !== karaokeLast) {
      const spans = $$("#karaoke span");
      spans.forEach((s, i) => { s.classList.toggle("past", i < idx); s.classList.toggle("now", i === idx); });
      const cur = spans[idx];
      if (cur) {
        const box = $("#karaoke");
        const top = cur.offsetTop - box.offsetTop;
        if (top < box.scrollTop || top > box.scrollTop + box.clientHeight - 40) box.scrollTop = top - 40;
      }
      karaokeLast = idx;
    }
  }
  if (!a.paused) requestAnimationFrame(karaokeTick);
}
$("#result-audio").addEventListener("play", () => requestAnimationFrame(karaokeTick));
$("#result-audio").addEventListener("seeked", () => { karaokeLast = -2; requestAnimationFrame(karaokeTick); });

// ============================================================ notificações
function notify(title, body) {
  if (document.hasFocus() || !("Notification" in window)) return;
  try {
    if (Notification.permission === "granted") new Notification(title, { body, icon: "icon.png" });
  } catch (_) { /* sem notificações */ }
}
function askNotifyPermission() {
  try { if ("Notification" in window && Notification.permission === "default") Notification.requestPermission(); } catch (_) { /* ok */ }
}

async function saveAs(id) {
  toast("Escolha onde salvar na janela que abriu…", false, 60000);
  try {
    const r = await api("/api/save-as", { id });
    if (r.cancelled) { toast(`Mantido em: ${r.entry.file}`, false, 4000); return r.entry; }
    toast("Salvo! ✅");
    if (!$("#result").classList.contains("hidden") && $("#result-file").textContent && r.entry.id === lastResultId) {
      $("#result-file").textContent = r.entry.file;
    }
    if ($("#tab-historico").classList.contains("active")) loadHistory();
    return r.entry;
  } catch (e) { toast(e.message, true, 6000); return null; }
}
let lastResultId = null;

let pollTimer = null;
async function pollJobs() {
  clearTimeout(pollTimer);
  let jobs = [];
  try { ({ jobs } = await api("/api/jobs")); } catch (_) { pollTimer = setTimeout(pollJobs, 1500); return; }
  const active = jobs.filter((j) => ["queued", "running"].includes(j.status));
  // fila flutuante
  const q = $("#queue");
  const shown = jobs.filter((j) => state.watching.has(j.id)).slice(0, 6);
  q.classList.toggle("hidden", !active.length);
  q.innerHTML = shown.map((j) => `<div class="qitem"><span>${j.status === "done" ? "✅" : j.status === "error" ? "⚠️" : j.status === "cancelled" ? "⏹️" : "⏳"}</span>
    <span style="width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(j.name || "Narração")}</span>
    <div class="qbar"><div style="width:${Math.round(j.progress * 100)}%"></div></div></div>`).join("");
  // job principal
  const mj = jobs.find((j) => j.id === mainJob);
  if (mj) {
    if (mj.status === "queued") setProgress(0, "Na fila…");
    if (mj.status === "running") {
      if (!jobStart[mj.id] && mj.progress > 0) jobStart[mj.id] = { t: Date.now(), p: mj.progress };
      let eta = "";
      const js = jobStart[mj.id];
      if (js && mj.progress > js.p + 0.02 && mj.progress < 1) {
        const rate = (mj.progress - js.p) / ((Date.now() - js.t) / 1000);
        eta = ` · ~${fmtDur(Math.max(1, (1 - mj.progress) / rate))} restantes`;
      }
      setProgress(mj.progress, state.engineState === "loading" ? "Carregando modelo…" : `Gerando… ${Math.round(mj.progress * 100)}%${eta}`);
    }
    if (["done", "error", "cancelled"].includes(mj.status)) {
      $("#btn-generate").disabled = false;
      $("#progress-wrap").classList.add("hidden");
      document.title = mj.status === "done" ? "✅ Pronto · Locutor" : "Locutor";
      setTimeout(() => { if (!mainJob) document.title = "Locutor"; }, 8000);
      if (mj.status === "done") {
        showResult(mj.result);
        notify("Narração pronta! 🎙️", `${mj.result.name} · ${fmtDur(mj.result.duration)}`);
        lastResultId = mj.result.id;
        if (state.config.ask_save) saveAs(mj.result.id); else toast("Narração pronta! 🎉");
      }
      if (mj.status === "error") toast(mj.error || "Falha na geração", true, 6000);
      if (mj.status === "cancelled") toast("Geração cancelada.");
      mainJob = null;
    }
  }
  updateBatchStatus(jobs);
  if (active.length || mainJob) pollTimer = setTimeout(pollJobs, 600);
}

// ========================================================================= lote
const batch = [];
function batchStatusHTML(b) {
  if (b.status === "needpack" && !b.job) {
    const pack = voiceById(b.voice).extra;
    const inst = state.langs && state.langs.install;
    if (inst && inst.state === "running" && inst.pack === pack) return `<span class="bstatus">⏳ instalando ${state.langs.packs[pack].label}…</span>`;
    return `<button class="ghost small b-install" data-pack="${pack}">⬇️ Instalar ${state.langs.packs[pack].label}</button>`;
  }
  return `<span class="bstatus ${b.status}">${b.label || "aguardando"}</span>`;
}
function renderBatch() {
  refreshBatchPacks();
  $("#batch-list").innerHTML = batch.map((b, i) => `<div class="batch-item">
    <span>📄</span><span class="bname">${esc(b.name)}</span>
    <span class="muted">${b.metrics.cjk > b.metrics.words ? `${b.metrics.cjk} caracteres` : `${b.metrics.words} palavras`} · ~${fmtDur(b.metrics.seconds)}</span>
    <select class="bvoice" data-i="${i}" ${b.job ? "disabled" : ""}>${voiceOptions(b.voice)}</select>
    ${batchStatusHTML(b)}
    ${b.entry ? `<button class="ghost small" data-open="${b.entry.id}">📁</button>` : `<button class="ghost small" data-rm="${i}">✕</button>`}
  </div>`).join("");
  $("#btn-batch-run").disabled = !batch.some((b) => !b.job) || batchRunning;
  const done = batch.filter((b) => b.entry).length;
  $("#batch-summary").textContent = batch.length ? `${done}/${batch.length} prontos` : "";
  $("#btn-batch-folder").classList.toggle("hidden", !done);
}
let batchRunning = false;
let batchFolder = null;
function refreshBatchPacks() {
  for (const b of batch) {
    if (b.job) continue;
    const need = packNeededFor(b.voice);
    if (need && b.status !== "needpack") { b.status = "needpack"; }
    if (!need && b.status === "needpack") { b.status = ""; b.label = "aguardando"; }
  }
}
function voiceOptions(selected) {
  return state.voices.map((v) => `<option value="${v.id}" ${v.id === selected ? "selected" : ""}>${v.code} · ${esc(v.name)}</option>`).join("");
}
async function addBatchFiles(files) {
  for (const f of files) {
    if (!/\.txt$/i.test(f.name) && f.type !== "text/plain") continue;
    const t = await f.text();
    const fam = detectLang(t);
    batch.push({ name: f.name.replace(/\.txt$/i, ""), text: t, status: "", metrics: textMetrics(t),
      voice: fam ? voiceForLang(fam) : state.config.voice });
  }
  renderBatch();
}
$("#batch-list").addEventListener("change", (e) => {
  const sel = e.target.closest(".bvoice");
  if (sel) { batch[parseInt(sel.dataset.i, 10)].voice = sel.value; renderBatch(); }
});
$("#btn-pick-batch").onclick = () => $("#batch-input").click();
$("#batch-input").onchange = async (e) => { const files = [...e.target.files]; e.target.value = ""; await addBatchFiles(files); };
const dz = $("#dropzone");
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("over"); }));
dz.addEventListener("drop", (e) => addBatchFiles([...e.dataTransfer.files]));
$("#batch-list").addEventListener("click", (e) => {
  const rm = e.target.closest("[data-rm]");
  if (rm) { batch.splice(parseInt(rm.dataset.rm, 10), 1); renderBatch(); }
  const op = e.target.closest("[data-open]");
  if (op) api("/api/open", { id: op.dataset.open });
  const ins = e.target.closest(".b-install");
  if (ins) installPack(ins.dataset.pack);
});
$("#btn-batch-folder").onclick = () => {
  const first = batch.find((b) => b.entry);
  if (first) api("/api/open", { id: first.entry.id });
};
$("#btn-batch-clear").onclick = () => { batch.length = 0; renderBatch(); };
$("#btn-batch-run").onclick = async () => {
  askNotifyPermission();
  const pending = batch.filter((b) => !b.job && !packNeededFor(b.voice));
  if (!pending.length) { toast("Instale os pacotes de idioma pendentes primeiro.", true); return; }
  let outDir = null;
  if (state.config.ask_save) {
    toast("Escolha a pasta onde salvar o lote…", false, 60000);
    try {
      const r = await api("/api/pick-folder", { remember: false, title: "Onde salvar as narrações do lote?", initial: batchFolder || state.config.last_save_dir || state.config.output_dir });
      if (!r.folder) { toast("Lote cancelado."); return; }
      outDir = r.folder; batchFolder = r.folder;
      api("/api/config", { last_save_dir: r.folder });
      toast(`Salvando em: ${r.folder}`);
    } catch (e) { toast(e.message, true); return; }
  }
  batchRunning = true;
  for (const b of batch) {
    if (b.job) continue;
    try {
      if (packNeededFor(b.voice)) continue;
      const extra = { text: b.text, name: b.name, voice: b.voice };
      if (b.voice !== state.config.voice) extra.mix_enabled = false; // mistura só vale para a voz principal
      if (outDir) extra.output_dir = outDir;
      const { job } = await api("/api/generate", generationParams(extra));
      b.job = job.id; b.status = ""; b.label = "na fila";
      state.watching.add(job.id);
    } catch (e) { b.status = "error"; b.label = e.message; }
  }
  renderBatch();
  pollJobs();
};
function updateBatchStatus(jobs) {
  let changed = false;
  for (const b of batch) {
    const j = b.job && jobs.find((x) => x.id === b.job);
    if (!j) continue;
    const label = { queued: "na fila", running: `gerando ${Math.round(j.progress * 100)}%`, done: "✅ pronto", error: `⚠️ ${j.error}`, cancelled: "cancelado" }[j.status];
    if (label !== b.label) {
      b.label = label; b.status = j.status === "done" ? "done" : j.status === "error" ? "error" : "";
      if (j.status === "done") b.entry = j.result;
      changed = true;
    }
  }
  const running = batch.some((b) => b.job && !["done", "error", "cancelled"].includes(jobs.find((x) => x.id === b.job)?.status));
  if (batchRunning && !running) { batchRunning = false; changed = true; if (batch.some((b) => b.entry)) { toast("Lote concluído! 🎉"); notify("Lote concluído! 🎉", `${batch.filter((b) => b.entry).length} narrações prontas`); } }
  if (changed) renderBatch();
}

// ==================================================================== pronúncia
function dictRow(e = { word: "", say: "" }) {
  const tr = document.createElement("tr");
  tr.innerHTML = `<td><input type="text" class="d-word" value="${esc(e.word)}" placeholder="ex.: btop"></td>
    <td><input type="text" class="d-say" value="${esc(e.say)}" placeholder="ex.: bee top"></td>
    <td><button class="ghost small d-test" title="Ouvir">▶</button> <button class="ghost small danger d-del" title="Remover">✕</button></td>`;
  return tr;
}
async function loadDict() {
  const { entries } = await api("/api/dict");
  const body = $("#dict-body");
  body.innerHTML = "";
  entries.forEach((e) => body.appendChild(dictRow(e)));
  if (!entries.length) body.appendChild(dictRow());
}
$("#btn-dict-add").onclick = () => { const r = dictRow(); $("#dict-body").appendChild(r); $(".d-word", r).focus(); };
$("#dict-body").addEventListener("click", async (e) => {
  const tr = e.target.closest("tr");
  if (e.target.closest(".d-del")) { tr.remove(); return; }
  if (e.target.closest(".d-test")) {
    const say = $(".d-say", tr).value.trim();
    if (!say) return;
    const btn = e.target.closest(".d-test");
    btn.classList.add("busy");
    try { await playBlob(await api("/api/speak", { text: say, voice: state.config.voice, speed: state.config.speed })); } catch (err) { toast(err.message, true); }
    btn.classList.remove("busy");
  }
});
$("#btn-dict-save").onclick = async () => {
  const entries = $$("#dict-body tr").map((tr) => ({ word: $(".d-word", tr).value, say: $(".d-say", tr).value }));
  const r = await api("/api/dict", { entries });
  $("#dict-status").textContent = `✅ ${r.entries.length} palavra(s) salvas`;
  setTimeout(() => ($("#dict-status").textContent = ""), 3000);
};

// ==================================================================== histórico
async function loadHistory() {
  let { items } = await api("/api/history");
  const list = $("#history-list");
  const q = ($("#history-search").value || "").trim().toLowerCase();
  if (q) items = items.filter((h) => `${h.name} ${h.text} ${h.voice}`.toLowerCase().includes(q));
  if (!items.length && q) { list.innerHTML = `<div class="empty">Nada encontrado para "${esc(q)}".</div>`; return; }
  if (!items.length) { list.innerHTML = `<div class="empty">Nenhuma narração ainda. Gere a primeira na aba Narrar! 🎙️</div>`; return; }
  list.innerHTML = items.map((h) => `<div class="hist-item" data-id="${h.id}">
    <div class="hist-top">
      <span class="hname">${esc(h.name)}</span>
      <span class="muted">${new Date(h.created * 1000).toLocaleString("pt-BR")}</span>
    </div>
    <div class="muted">${voiceLabel(h.voice)}${h.mix_voice ? ` + ${voiceLabel(h.mix_voice)} (${h.mix_weight}%)` : ""} · ${fmtDur(h.duration)} · ${String(h.format).toUpperCase()} · ${h.speed}x${h.srt ? " · SRT" : ""}</div>
    <div class="hist-text">${esc(h.text)}</div>
    <div class="hist-actions">
      ${h.exists ? `<button class="ghost small h-play">▶ Ouvir</button><button class="ghost small h-save">💾 Salvar como…</button><button class="ghost small h-open">📁 Mostrar na pasta</button>` : `<span class="muted">⚠️ arquivo não encontrado</span>`}
      <button class="ghost small h-reuse">✏️ Reusar texto</button>
      <button class="ghost small danger h-del">🗑️ Remover</button>
    </div>
  </div>`).join("");
  list.dataset.items = JSON.stringify(items.map((h) => ({ id: h.id, text: h.text, voice: h.voice, name: h.name })));
}
$("#history-list").addEventListener("click", async (e) => {
  const item = e.target.closest(".hist-item");
  if (!item) return;
  const id = item.dataset.id;
  const data = JSON.parse($("#history-list").dataset.items || "[]").find((x) => x.id === id) || {};
  if (e.target.closest(".h-play")) {
    let audio = $("audio", item);
    if (!audio) {
      audio = document.createElement("audio");
      audio.controls = true;
      audio.src = `/media/${id}?t=${encodeURIComponent(TOKEN)}`;
      item.appendChild(audio);
    }
    audio.play();
  }
  if (e.target.closest(".h-open")) api("/api/open", { id });
  if (e.target.closest(".h-save")) { await saveAs(id); loadHistory(); }
  if (e.target.closest(".h-reuse")) {
    text.value = data.text || "";
    updateStats();
    $(".tab[data-tab=narrar]").click();
    toast("Texto copiado para o editor.");
  }
  if (e.target.closest(".h-del")) {
    const delFiles = confirm("Remover do histórico.\n\nOK = apagar também o arquivo de áudio\nCancelar = manter o arquivo no disco");
    await api("/api/history/delete", { id, delete_files: delFiles });
    loadHistory();
  }
});
$("#btn-open-out").onclick = () => api("/api/open", {});
let histTimer;
$("#history-search").addEventListener("input", () => { clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 200); });

// =============================================================== configurações
$("#btn-settings").onclick = () => { $("#output_dir").value = state.config.output_dir; $("#settings").classList.remove("hidden"); loadGpu(); };

// ============================================================ CPU ou placa de vídeo
async function loadGpu(refresh = false) {
  let g;
  try { g = await api(`/api/gpu${refresh ? "?refresh=1" : ""}`); } catch (e) { $$(".gpu-box").forEach((b) => (b.textContent = e.message)); return; }
  const running = g.setup.state === "running";
  const onGpu = g.device === "cuda";
  const nv = g.nvidia;
  let note = "";
  if (!nv && g.amd) note = "⚠️ Placas AMD Radeon ainda não são suportadas pelo motor de voz no Windows. O Locutor usa o processador — e o modelo é leve, gera mais rápido que o tempo real.";
  else if (!nv) note = "Nenhuma placa NVIDIA encontrada: o Locutor usa o processador.";
  else if (g.amd) note = "Placa AMD também encontrada — só a NVIDIA pode acelerar o motor de voz.";
  const html = `
    <div>Agora: <b>${onGpu ? "🎮 Placa de vídeo (CUDA)" : "🧠 Processador (CPU)"}</b>${g.torch ? ` <span class="muted">· PyTorch ${esc(g.torch.version)}${g.torch.cuda ? ` + CUDA ${esc(g.torch.cuda)}` : ""}</span>` : ""}</div>
    <div class="muted">Placas: ${esc((g.gpus || []).join(", ") || "não identificadas")}</div>
    <div class="gpu-modes">
      <button class="gpu-mode ${!onGpu ? "active" : ""}" data-target="cpu" ${running ? "disabled" : ""}><b>🧠 Processador (CPU)</b><small>Funciona em qualquer PC</small></button>
      <button class="gpu-mode ${onGpu ? "active" : ""}" data-target="cuda" ${!nv || running ? "disabled" : ""}><b>🎮 Placa de vídeo NVIDIA</b><small>${nv ? esc(nv.name) + " · download de ~3 GB na 1ª vez" : "Nenhuma NVIDIA encontrada"}</small></button>
    </div>
    ${note ? `<div class="gpu-note">${note}</div>` : ""}
    ${running ? `<div>⏳ Instalando… pode levar vários minutos.</div>` : ""}
    ${g.setup.state === "done" ? (g.device === (g.setup.target === "cuda" ? "cuda" : "cpu") ? `<div>✅ ${esc(g.setup.result)}</div>` : `<div>✅ ${esc(g.setup.result)} <button class="primary small-btn" id="btn-gpu-restart">🔄 Reiniciar o Locutor</button></div>`) : ""}
    ${g.setup.state === "error" ? `<div class="gpu-note">❌ ${esc(g.setup.result)}</div>` : ""}`;
  $$(".gpu-box").forEach((b) => (b.innerHTML = html));
  $$(".gpu-log").forEach((log) => {
    log.classList.toggle("hidden", !g.setup.log.length);
    log.textContent = g.setup.log.join("\n");
    log.scrollTop = log.scrollHeight;
  });
  if (running) setTimeout(loadGpu, 1500);
}
$$(".gpu-box").forEach((box) => box.addEventListener("click", onGpuClick));
async function onGpuClick(e) {
  if (e.target.closest("#btn-gpu-restart")) { restartApp(); return; }
  const btn = e.target.closest(".gpu-mode");
  if (!btn || btn.disabled || btn.classList.contains("active")) return;
  const target = btn.dataset.target;
  if (target === "cuda" && !confirm("Ativar a placa de vídeo NVIDIA?\n\nNa primeira vez o Locutor baixa o PyTorch com CUDA (~3 GB). Você pode continuar usando o app enquanto isso.")) return;
  const r = await api("/api/gpu/setup", { target });
  if (r.switched) { toast(target === "cpu" ? "Usando o processador." : "Usando a placa de vídeo."); setTimeout(() => { loadGpu(); refreshState(); }, 1200); return; }
  if (r.restart) {
    toast("O Locutor vai reiniciar e instalar o suporte à placa de vídeo. Acompanhe em ⚙️ Configurações.", false, 8000);
    sessionStorage.setItem("locutor-open-settings", "1");
    restartApp();
  }
}
$("#btn-settings-close").onclick = () => $("#settings").classList.add("hidden");
$("#settings").addEventListener("click", (e) => { if (e.target.id === "settings") $("#settings").classList.add("hidden"); });
$("#output_dir").addEventListener("change", (e) => saveConfig({ output_dir: e.target.value.trim() }));
$("#btn-pick-folder").onclick = async () => {
  toast("Escolha a pasta na janela que abriu…");
  const { folder } = await api("/api/pick-folder", {});
  if (folder) { state.config.output_dir = folder; $("#output_dir").value = folder; toast("Pasta atualizada!"); }
};
$("#btn-shortcut").onclick = async () => {
  const r = await api("/api/shortcuts", {});
  toast(r.ok ? "Atalho criado na Área de Trabalho! 🖥️" : "Não consegui criar o atalho.", !r.ok);
};
$("#btn-open-folder").onclick = () => api("/api/open", { path: $("#output_dir").value });

// ================================================================= diagnóstico
async function openDiag() {
  $("#diag").classList.remove("hidden");
  $("#selftest-result").textContent = "";
  const d = await api("/api/diag");
  const e = d.engine;
  const st = $("#diag-status");
  st.className = `diag-status ${e.state}`;
  st.textContent = { ready: "✅ Motor pronto", loading: "⏳ Carregando o modelo…", idle: "⏸️ Motor ainda não carregado", error: "❌ Erro no motor" }[e.state] + (e.message ? `\n${e.message}` : "");
  const rows = [
    ["Locutor", d.version],
    ["Python", d.python], ["Kokoro", d.kokoro || "não instalado"], ["Misaki", d.misaki || "—"],
    ["PyTorch", d.torch || "não instalado"], ["SoundFile", d.soundfile || "—"], ["Dados", d.data_dir],
  ];
  loadGpu();
  $("#diag-body").innerHTML = rows.map(([k, v]) => `<tr><td>${k}</td><td>${esc(v)}</td></tr>`).join("");
}
$("#engine-pill").onclick = openDiag;
$("#btn-diag-close").onclick = () => $("#diag").classList.add("hidden");
$("#diag").addEventListener("click", (e) => { if (e.target.id === "diag") $("#diag").classList.add("hidden"); });
$("#btn-open-log").onclick = () => api("/api/open-log", {});
$("#btn-reload").onclick = async () => {
  await api("/api/engine/reload", {});
  toast("Recarregando o motor…");
  refreshState();
  setTimeout(openDiag, 1500);
};
$("#btn-selftest").onclick = async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  $("#selftest-result").textContent = "⏳ Gerando uma frase de teste com a voz atual…";
  try {
    const r = await api("/api/selftest", { voice: state.config.voice });
    if (r.ok) {
      $("#selftest-result").textContent = `✅ Funcionando! Gerou ${r.audio_seconds}s de áudio em ${r.seconds}s (${r.speed}x tempo real, ${r.device.toUpperCase()}).`;
      const blob = await fetch(`/api/selftest.wav?t=${encodeURIComponent(TOKEN)}&v=${Date.now()}`).then((x) => x.blob());
      await playBlob(blob);
    } else {
      $("#selftest-result").textContent = `❌ Falhou: ${r.error}`;
    }
  } catch (err) { $("#selftest-result").textContent = `❌ Falhou: ${err.message}`; }
  btn.disabled = false;
  refreshState();
};

// ====================================================================== status
async function refreshState() {
  try {
    const s = await api("/api/state");
    const e = s.engine;
    state.engineState = e.state;
    const pill = $("#engine-pill");
    pill.className = `pill ${e.state}`;
    const dev = e.short_name || e.device.toUpperCase();
    pill.textContent = { ready: `● Pronto · ${e.device === "cuda" ? "🎮 " : "🧠 "}${dev}`, loading: "● Carregando modelo…", error: "● Erro no motor", idle: "● Iniciando…" }[e.state] + (e.fake ? " (teste)" : "");
    pill.title = e.message || "";
    $("#engine-info").textContent = `${e.device.toUpperCase()}${e.fake ? " (modo de teste)" : ""}`;
    $("#app-version").textContent = s.version;
    if (e.state !== "ready" && e.state !== "error") setTimeout(refreshState, 1500);
  } catch (_) { setTimeout(refreshState, 3000); }
}
setInterval(() => api("/api/heartbeat", {}).catch(() => {}), 15000);

// ===================================================================== aviso de idioma
$("#btn-lang-switch").onclick = (e) => { selectVoice(e.target.dataset.voice); toast(`Voz trocada para ${voiceLabel(e.target.dataset.voice)}.`); };
$("#btn-lang-dismiss").onclick = () => { dismissedLang = detectLang(text.value); $("#lang-warn").classList.add("hidden"); };

// ====================================================================== atualização
async function checkUpdate(force = false) {
  try {
    const u = await api(`/api/update${force ? "?force=1" : ""}`);
    const chip = $("#update-chip");
    if (u.state === "running") { chip.textContent = "⏳ Atualizando…"; chip.classList.remove("hidden"); setTimeout(checkUpdate, 1500); return u; }
    if (u.state === "restart") { chip.textContent = "🔄 Reiniciar para concluir"; chip.dataset.mode = "restart"; chip.classList.remove("hidden"); return u; }
    if (u.state === "error") { toast(u.message, true, 8000); }
    if (u.available) { chip.textContent = `⬆️ Versão ${u.latest} disponível`; chip.dataset.mode = "update"; chip.classList.remove("hidden"); }
    else chip.classList.add("hidden");
    return u;
  } catch (_) { return null; }
}
$("#update-chip").onclick = async (e) => {
  const chip = e.currentTarget;
  if (chip.dataset.mode === "restart") return restartApp();
  if (!confirm("Baixar e instalar a versão nova do Locutor agora?\n\nSuas configurações, histórico e narrações são mantidos.")) return;
  await api("/api/update/apply", {});
  setTimeout(pollTasks, 300);
  chip.textContent = "⏳ Atualizando…";
  setTimeout(checkUpdate, 1500);
};
async function restartApp() {
  try { await api("/api/restart", {}); } catch (err) { toast(err.message, true); return; }
  toast("Reiniciando o Locutor…", false, 20000);
  const old = $("#app-version").textContent;
  const t0 = Date.now();
  let wentDown = false;
  const wait = async () => {
    try {
      const s = await api("/api/state");
      if (wentDown || s.version !== old || Date.now() - t0 > 20000) { location.reload(); return; }
    } catch (_) { wentDown = true; /* ainda reiniciando */ }
    setTimeout(wait, 700);
  };
  setTimeout(wait, 300);
}
$("#btn-check-update").onclick = async () => {
  const u = await checkUpdate(true);
  if (!u) toast("Não consegui verificar agora.", true);
  else if (!u.available && u.state === "idle") toast(u.latest ? `Você já está na versão mais recente (${u.current}).` : "Sem acesso ao GitHub agora.");
};

// ======================================================================= predefinições
const PRESET_KEYS = ["voice", "speed", "pause_ms", "mix_enabled", "mix_voice", "mix_weight"];
function renderPresets(selected = "") {
  const sel = $("#preset");
  const list = state.config.presets || [];
  sel.innerHTML = `<option value="">⭐ Predefinições (${list.length})</option>` +
    list.map((p, i) => `<option value="${i}">${esc(p.name)} — ${esc(voiceLabel(p.voice))} · ${p.speed}x</option>`).join("");
  sel.value = selected;
}
$("#preset").addEventListener("change", (e) => {
  const p = (state.config.presets || [])[+e.target.value];
  if (!p) return;
  const patch = {};
  PRESET_KEYS.forEach((k) => { if (p[k] !== undefined) patch[k] = p[k]; });
  saveConfig(patch);
  ["speed", "pause_ms", "mix_weight"].forEach((id) => { $(`#${id}`).value = state.config[id]; $(`#${id}`).dispatchEvent(new Event("input")); });
  $("#mix_enabled").checked = !!state.config.mix_enabled;
  $("#mix-box").classList.toggle("hidden", !state.config.mix_enabled);
  selectVoice(p.voice);
  toast(`Predefinição "${p.name}" aplicada.`);
});
$("#btn-preset-save").onclick = () => {
  const name = prompt("Nome da predefinição:", voiceLabel(state.config.voice));
  if (!name) return;
  const list = (state.config.presets || []).filter((p) => p.name !== name);
  const p = { name };
  PRESET_KEYS.forEach((k) => (p[k] = state.config[k]));
  list.push(p);
  saveConfig({ presets: list });
  renderPresets(String(list.length - 1));
  toast("Predefinição salva! ⭐");
};
$("#btn-preset-del").onclick = () => {
  const i = $("#preset").value;
  if (i === "") { toast("Escolha uma predefinição na lista primeiro."); return; }
  const list = [...(state.config.presets || [])];
  const [gone] = list.splice(+i, 1);
  if (!confirm(`Apagar a predefinição "${gone.name}"?`)) return;
  saveConfig({ presets: list });
  renderPresets();
};

// ======================================================================= boas-vindas
const SAMPLES = {
  en: "Your phone has a secret button on the back. [pausa 0.5s] On iPhone, go to Settings, Accessibility, Touch, Back Tap. Now just tap the back of your phone twice. No buttons needed!",
  p: "Você sabia que o seu celular tem um botão secreto na parte de trás? [pausa 0.5s] É só ativar o toque duplo nas configurações. Pronto: sem precisar de botão nenhum!",
  e: "¿Sabías que tu teléfono tiene un botón secreto en la parte de atrás? [pausa 0.5s] Solo activa el doble toque en los ajustes. ¡Listo, sin botones!",
  f: "Savais-tu que ton téléphone cache un bouton secret au dos ? [pausa 0.5s] Active simplement le double appui dans les réglages. Et voilà, sans aucun bouton !",
  i: "Sapevi che il tuo telefono ha un pulsante segreto sul retro? [pausa 0.5s] Basta attivare il doppio tocco nelle impostazioni. Fatto, senza pulsanti!",
};
function updateWelcome() {
  const hide = localStorage.getItem("locutor-welcome-off") || text.value.trim().length > 0;
  $("#welcome").classList.toggle("hidden", !!hide);
}
$("#btn-welcome-close").onclick = () => { localStorage.setItem("locutor-welcome-off", "1"); updateWelcome(); };
$("#btn-sample").onclick = () => {
  const fam = famOf((state.config.voice || "a")[0]);
  text.value = SAMPLES[fam] || SAMPLES.en;
  if (!SAMPLES[fam]) selectVoice(voiceForLang("en"));
  updateStats();
  text.focus();
};

// ======================================================================= comparar vozes
let comparing = false;
$("#btn-compare").onclick = async () => {
  if (comparing) { comparing = false; state.player.pause(); return; }
  const favs = (state.config.favorites || []).filter((id) => voiceById(id) && !packNeededFor(id));
  if (favs.length < 2) { toast("Favorite pelo menos 2 vozes (☆) para comparar.", true); return; }
  comparing = true;
  $("#btn-compare").textContent = "⏹️ Parar";
  const custom = text.value.trim() ? firstSnippet(text.value, 140) : null;
  for (const id of favs) {
    if (!comparing) break;
    $$(".voice").forEach((r) => r.classList.toggle("comparing", r.dataset.id === id));
    try {
      const blob = custom
        ? await api("/api/speak", { text: custom, voice: id, speed: state.config.speed })
        : await api(`/api/preview/${id}?speed=${parseFloat(state.config.speed || 1).toFixed(2)}`);
      if (!comparing) break;
      toast(`🔊 ${voiceLabel(id)}`, false, 2500);
      await playBlob(blob);
      await new Promise((res) => { state.player.onended = res; state.player.onpause = res; });
      await new Promise((res) => setTimeout(res, 350));
    } catch (e) { toast(e.message, true); break; }
  }
  comparing = false;
  state.player.onended = state.player.onpause = null;
  $$(".voice").forEach((r) => r.classList.remove("comparing"));
  $("#btn-compare").textContent = "🔁 Comparar favoritas";
};

// ======================================================================= tamanho da tela
function applyZoom(z) {
  z = Math.min(160, Math.max(80, Math.round(z / 10) * 10));
  document.body.style.zoom = z / 100;
  $("#zoom-val").textContent = `${z}%`;
  $("#ui_zoom").value = z;
  positionTaskbar();
  return z;
}
$("#ui_zoom").addEventListener("input", (e) => saveConfig({ ui_zoom: applyZoom(+e.target.value) }));
document.addEventListener("keydown", (e) => {
  if (!e.ctrlKey) return;
  const z = state.config.ui_zoom || 100;
  if (e.key === "+" || e.key === "=") { e.preventDefault(); saveConfig({ ui_zoom: applyZoom(z + 10) }); }
  if (e.key === "-") { e.preventDefault(); saveConfig({ ui_zoom: applyZoom(z - 10) }); }
  if (e.key === "0") { e.preventDefault(); saveConfig({ ui_zoom: applyZoom(100) }); }
});

// ======================================================================= medidores
async function pollUsage() {
  const box = $("#meters");
  if (!state.config.show_meters) { box.classList.add("hidden"); return; }
  if (!document.hidden) {
    try {
      const u = await api("/api/usage");
      const cpuName = u.device === "cuda" ? (u.cpu_name || "") : (u.device_name || u.cpu_name || "");
      const shortCpu = cpuName.replace(/\((R|TM)\)/gi, "").replace(/\b(AMD|Intel|Core|Processor|CPU)\b|\d+-Core|\d+th Gen/gi, "").replace(/\s+/g, " ").trim();
      let html = `<span class="meter" title="${esc(cpuName)}">🧠 ${esc(shortCpu)} <span class="mbar"><div style="width:${u.cpu ?? 0}%"></div></span><b>${Math.round(u.cpu ?? 0)}%</b></span>`;
      if (u.gpu) {
        const g = u.gpu;
        html += `<span class="meter gpu" title="${esc(u.device_name)}">🎮 ${esc(u.short)} <span class="mbar"><div style="width:${g.util}%"></div></span><b>${Math.round(g.util)}%</b> <span>${(g.mem_used / 1024).toFixed(1)}/${(g.mem_total / 1024).toFixed(0)} GB</span></span>`;
      }
      box.innerHTML = html;
      box.classList.remove("hidden");
    } catch (_) { /* tenta de novo */ }
  }
  setTimeout(pollUsage, 2000);
}

// ======================================================================= faixa de tarefas
const seenDone = new Set();
let taskTimer = null;
function positionTaskbar() {
  const h = $(".topbar").getBoundingClientRect().height;
  $("#taskbar").style.top = `${h}px`;
}
function fmtBytes(n) {
  if (!n) return "0 MB";
  return n >= 1e9 ? `${(n / 1e9).toFixed(2).replace(".", ",")} GB` : `${Math.round(n / 1e6)} MB`;
}
async function pollTasks() {
  clearTimeout(taskTimer);
  let tasks = [];
  try { ({ tasks } = await api("/api/tasks")); } catch (_) { taskTimer = setTimeout(pollTasks, 3000); return; }
  const running = tasks.find((t) => t.state === "running");
  const finished = tasks.find((t) => t.state !== "running" && !seenDone.has(`${t.id}:${t.state}:${t.result}`));
  const bar = $("#taskbar");
  const t = running || finished;
  if (!t) {
    bar.classList.add("hidden");
  } else {
    bar.classList.remove("hidden", "done", "error");
    positionTaskbar();
    const fill = $("#tb-fill");
    if (t.state === "running") {
      $("#tb-icon").textContent = t.id === "gpu" ? "🎮" : t.id === "update" ? "⬆️" : t.id === "engine" ? "🧠" : "🌐";
      $("#tb-title").textContent = t.title;
      const pct = t.percent;
      $("#tb-pct").textContent = pct != null ? `${Math.floor(pct * 100)}%` : "";
      fill.classList.toggle("indeterminate", pct == null);
      fill.style.width = pct != null ? `${pct * 100}%` : "";
      const parts = [t.stage];
      if (t.total) parts.push(`${fmtBytes(t.done)} de ${fmtBytes(t.total)}`);
      if (t.eta) parts.push(`~${fmtDur(t.eta)} restantes`);
      $("#tb-detail").textContent = parts.filter(Boolean).join(" · ");
    } else {
      bar.classList.add(t.state === "done" ? "done" : "error");
      $("#tb-icon").textContent = t.state === "done" ? "✅" : "❌";
      $("#tb-title").textContent = t.state === "done" ? t.done_title : `${t.title} — falhou`;
      $("#tb-pct").textContent = t.state === "done" ? "100%" : "";
      fill.classList.remove("indeterminate");
      fill.style.width = t.state === "done" ? "100%" : "0";
      $("#tb-detail").textContent = t.result || "";
      const key = `${t.id}:${t.state}:${t.result}`;
      setTimeout(() => { seenDone.add(key); pollTasks(); }, t.state === "done" ? 7000 : 15000);
      if (t.state === "done") notify(t.done_title, t.result || "");
      if (t.id === "engine" || t.id === "gpu") refreshState();
      return;
    }
  }
  taskTimer = setTimeout(pollTasks, running ? 800 : 4000);
}

// ======================================================================= início
async function init() {
  const [s, v, l] = await Promise.all([api("/api/state"), api("/api/voices"), api("/api/langs")]);
  state.langs = l;
  state.config = s.config;
  state.voices = v.voices;
  state.languages = v.languages;
  renderLangFilter();
  renderVoices();
  renderMixSelect();
  bindRange("speed", parseFloat);
  bindRange("pause_ms", (x) => parseInt(x, 10));
  bindRange("mix_weight", (x) => parseInt(x, 10));
  ["srt", "words_json", "normalize", "mix_enabled", "ask_save", "show_meters"].forEach(bindCheck);
  $("#show_meters").addEventListener("change", () => setTimeout(pollUsage, 100));
  applyZoom(state.config.ui_zoom || 100);
  renderPresets();
  // tarefas que já existiam antes da janela abrir (ex.: GPU instalando depois de reiniciar)
  (await api("/api/tasks")).tasks.filter((t) => t.state !== "running").forEach((t) => {
    seenDone.add(`${t.id}:${t.state}:${t.result}`);
  });
  if (l.install.state === "running") { refreshLangs.wasRunning = true; setTimeout(refreshLangs, 1000); }
  $("#mix-box").classList.toggle("hidden", !state.config.mix_enabled);
  const fmt = $("#format");
  fmt.value = state.config.format;
  fmt.onchange = () => saveConfig({ format: fmt.value });
  updateStats();
  refreshState();
  checkUpdate();
  pollTasks();
  pollUsage();
  updateWelcome();
  if (sessionStorage.getItem("locutor-open-settings")) {
    sessionStorage.removeItem("locutor-open-settings");
    $("#btn-settings").click();
  }
  setInterval(checkUpdate, 30 * 60 * 1000); // procura versão nova a cada 30 min
  api("/api/heartbeat", {}).catch(() => {});
  pollJobs();
}
init().catch((e) => toast(`Não consegui conectar ao Locutor: ${e.message}`, true, 10000));
