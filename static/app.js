"use strict";

const $ = (s, el = document) => el.querySelector(s);
const PAGE = 48;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtN = (n) => Number(n || 0).toLocaleString(LANG);
// Text colour that reads best on a given fill: black or white, by contrast.
function inkFor(hex) {
  const c = (hex || "#000").replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => {
    const v = parseInt(c.substr(i, 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return (L + 0.05) / 0.05 > 1.05 / (L + 0.05) ? "#0a0a0a" : "#ffffff";
}
const fmtSize = (b) => b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " kB";
const ICON = {
  close: `<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg>`,
  play: `<svg viewBox="0 0 24 24"><path d="M7 5v14l11-7z" fill="currentColor"/></svg>`,
  left: `<svg viewBox="0 0 24 24"><path d="m15 5-7 7 7 7"/></svg>`,
  right: `<svg viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></svg>`,
  star: `<svg viewBox="0 0 24 24"><path d="m12 3 2.8 5.8 6.2.9-4.5 4.4 1.1 6.3L12 17.5 6.4 20.4l1.1-6.3L3 9.7l6.2-.9z"/></svg>`,
};

const state = {
  platforms: [], byKey: {}, view: null, plat: null,
  sort: localStorage.getItem("sort") || "new",
  filter: localStorage.getItem("filter") || "free",
  q: "", offset: 0, total: 0, loading: false, done: false, seen: new Set(),
  syncing: false, poll: null, token: 0,
};

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  let data = {};
  try { data = await r.json(); } catch { /* empty body */ }
  if (!r.ok) { const e = new Error(data.error || `error ${r.status}`); e.code = data.error; e.reason = data.reason; throw e; }
  return data;
}
const post = (path, body) => api(path, body === undefined ? { method: "POST" }
  : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function toast(msg, ms = 2800) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), ms);
}

/* ------------------------------------------------------------- side rail */
function renderRail() {
  const groups = [["computer", t("rail.computers")], ["console", t("rail.consoles")]];
  let html = `<a class="rail-link home" href="#/" data-key=""><span class="dot"></span><span class="name">${t("rail.home")}</span></a>`;
  for (const [g, label] of groups) {
    html += `<div class="rail-group"><h3>${label}</h3>`;
    const inGroup = state.platforms.filter((x) => x.group === g)
      .sort((a, b) => a.name.localeCompare(b.name, LANG, { sensitivity: "base", numeric: true }));
    for (const p of inGroup) {
      html += `<a class="rail-link" href="#/p/${p.key}" data-key="${p.key}" style="--c:${p.color};--ci:${inkFor(p.color)}">
        <span class="dot"></span><span class="name">${esc(p.name)}</span><span class="count">${p.count ? fmtN(p.count) : ""}</span></a>`;
    }
    html += `</div>`;
  }
  html += `<div class="rail-group"><h3>${t("rail.more")}</h3><a class="rail-link home" href="#/settings" data-key="settings"><span class="dot"></span><span class="name">${t("rail.settings")}</span></a></div>`;
  $("#platformNav").innerHTML = html;
  markRail();
}

function markRail() {
  const key = state.view === "platform" ? state.plat.key : state.view === "settings" ? "settings" : "";
  document.querySelectorAll(".rail-link").forEach((a) => a.classList.toggle("active", a.dataset.key === key));
  const act = $(".rail-link.active");
  if (act && window.innerWidth <= 860) act.scrollIntoView({ inline: "center", block: "nearest" });
}

/* ------------------------------------------------------------- cards */
/* Games that carry a retro tag but hold no file for its emulator (PC, phone or
   browser games made to look old) are checked in the background and marked. */
const NOT_PLAYABLE = new Set(["none", "web", "elsewhere"]);
const checkBadge = (s) => NOT_PLAYABLE.has(s)
  ? `<span class="badge nope" title="${esc(t("check." + s + ".tip"))}">${t("check." + s)}</span>` : "";

let checkTimer = 0, checkRounds = 0;
function queueChecks() {
  clearTimeout(checkTimer);
  checkRounds = 0;
  checkTimer = setTimeout(runChecks, 400);
}
async function runChecks() {
  const cards = [...document.querySelectorAll(".card:not([data-checked])")]
    .filter((c) => c.dataset.plat && c.offsetParent !== null);
  if (!cards.length) return;
  const games = cards.slice(0, 120).map((c) => [Number(c.dataset.id), c.dataset.plat]);
  let d;
  try {
    d = await (await fetch("/api/check", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ games }) })).json();
  } catch { return; }
  let waiting = 0;
  for (const c of cards.slice(0, 120)) {
    const s = d.checks[c.dataset.id];
    if (!s) { waiting++; continue; }
    c.dataset.checked = s;
    if (NOT_PLAYABLE.has(s) && !c.classList.contains("unplayable")) {
      c.classList.add("unplayable");
      c.querySelector(".badges")?.insertAdjacentHTML("beforeend", checkBadge(s));
    }
  }
  // the server is still looking: ask again a little later, for a minute at most
  if (waiting && ++checkRounds < 25) checkTimer = setTimeout(runChecks, 2500);
}

function cardHTML(g, platKey, i = 0, tagged = false) {
  const p = state.byKey[platKey] || state.plat || {};
  const badges = [];
  if (g.owned) badges.push(`<span class="badge owned">${t("badge.owned")}</span>`);
  else if (!g.free) badges.push(`<span class="badge price">${esc(g.price || t("badge.paid"))}</span>`);
  if (g.web) badges.push(`<span class="badge">${t("badge.web")}</span>`);
  const nope = checkBadge(g.check_status);
  if (nope) badges.push(nope);
  const c = p.color || "#e5322a";
  return `<button class="card${NOT_PLAYABLE.has(g.check_status) ? " unplayable" : ""}" type="button" data-id="${g.id}"${g.check_status ? ` data-checked="${esc(g.check_status)}"` : ""} data-plat="${esc(platKey || "")}" style="--c:${c};--ci:${inkFor(c)};--i:${i % 12}">
    <div class="cover" style="--cc:${esc(g.cover_color || "")}">
      ${g.cover ? `<img src="/cover/${g.id}" alt="" loading="lazy" decoding="async" onload="this.classList.add('ok')" onerror="this.remove()">` : ""}
      <div class="badges">${badges.join("")}</div>
    </div>
    <div class="card-body">
      ${tagged && p.name ? `<span class="card-plat"><i></i>${esc(p.name)}</span>` : ""}
      <span class="card-title">${esc(g.title)}</span>
      <span class="card-author">${esc(g.author)}${g.genre ? " · " + esc(g.genre) : ""}</span>
      ${g.short ? `<span class="card-short">${esc(g.short)}</span>` : ""}
    </div>
  </button>`;
}

/* ------------------------------------------------------------- platform view */
function openPlatform(key) {
  const p = state.byKey[key];
  if (!p) return (location.hash = "#/");
  showView("platform");
  state.plat = p;
  setPlatformColour(p.color);
  $("#platName").textContent = p.name;
  $("#platIcon").src = iconURL(p.key);
  // the machine's own logo where there is one, its name otherwise
  const logo = $("#platLogo");
  $("#platTitle").classList.remove("has-logo"); logo.hidden = true;
  logo.removeAttribute("src");
  const mode = LOGOS[p.key];
  if (mode) {
    logo.className = "plat-logo " + mode;
    logo.onload = () => { if (state.plat === p) { logo.hidden = false; $("#platTitle").classList.add("has-logo"); } };
    logo.onerror = () => { logo.hidden = true; };
    logo.src = `/logos/${p.key}.svg`;
  }
  $("#platIcon").className = iconClass(p.key);
  showPlatMeta(p);
  $("#platSearch").value = "";
  state.q = "";
  markRail();
  resetList();
}

// Platform pictures: the ready-made icon set (PNG), our own pixel icons for the few it lacks (SVG)
/* The machines' own logos, as monochrome recreations from HVR88's Monochrome Gaming
   Logos (free to use with a link back), shown in white on the dark header.
   ZX81 and ZX Spectrum Next have none: their name is shown instead. */
const LOGOS = Object.fromEntries(["amiga", "cpc", "plus4", "c64", "msx", "vic20", "zx-spectrum", "a2600", "a7800",
  "jaguar", "gb", "gba", "gg", "sms", "md", "ngp", "nes", "pce", "snes", "vb", "ws"].map((k) => [k, "mono"]));
const DRAWN_ICONS = new Set(["jaguar", "zx81", "zx-next"]);
// the icons trimmed to their drawing (same pictures, without the empty canvas around them)
const iconURL = (key) => `/icons/trim/${key}.${DRAWN_ICONS.has(key) ? "svg" : "png"}`;
const iconClass = () => "plat-icon";

function ago(ts) {
  const m = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (m < 2) return t("plat.updatedNow");
  if (m < 60) return t("plat.updatedMin", { n: m });
  if (m < 48 * 60) return t("plat.updatedHours", { n: Math.round(m / 60) });
  return t("plat.updatedDays", { n: Math.round(m / 1440) });
}

function setPlatformColour(c) {
  document.documentElement.style.setProperty("--pc", c);
  document.documentElement.style.setProperty("--pc-ink", inkFor(c));
}

function showPlatMeta(p) {
  const parts = [`${p.maker} · ${p.year}`];
  if (p.count) parts.push(t("plat.games", { n: fmtN(p.count) }));
  if (p.updated) parts.push(t("plat.updated", { when: ago(p.updated) }));
  if (!p.player) parts.push(t("plat.noEmulator"));
  $("#platMeta").textContent = parts.join(" · ");
}

function resetList() {
  state.token++;
  state.offset = 0; state.done = false; state.loading = false; state.seen = new Set();
  clearTimeout(state.poll); state.poll = null;
  $("#grid").innerHTML = "";
  $("#syncNote").hidden = true;
  document.querySelectorAll("[data-sort]").forEach((b) => b.classList.toggle("on", b.dataset.sort === state.sort));
  document.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("on", b.dataset.filter === state.filter));
  window.scrollTo(0, 0);
  loadMore();
}

function retryLater(token, ms) {
  state.poll = setTimeout(() => {
    if (token !== state.token) return;
    state.poll = null; state.loading = false; loadMore();
  }, ms);
}

async function loadMore() {
  if (state.loading || state.done || state.view !== "platform") return;
  state.loading = true;
  const token = state.token;
  const sent = $("#sentinel");
  sent.classList.remove("idle");
  $("#sentinelText").textContent = state.offset ? "" : t("list.loading");
  const qs = new URLSearchParams({ platform: state.plat.key, sort: state.sort, filter: state.filter, offset: state.offset, limit: PAGE, q: state.q });
  let d;
  try { d = await api(`/api/games?${qs}`); }
  catch (e) {
    if (token !== state.token) return;
    $("#sentinelText").textContent = t("list.error", { msg: e.message });
    sent.classList.add("idle");
    return retryLater(token, 5000);
  }
  if (token !== state.token) return;
  const fresh = d.games.filter((g) => !state.seen.has(g.id));
  fresh.forEach((g) => state.seen.add(g.id));
  if (fresh.length) $("#grid").insertAdjacentHTML("beforeend", fresh.map((g, i) => cardHTML(g, state.plat.key, i)).join(""));
  queueChecks();
  state.offset += d.games.length;
  state.total = d.total;
  const wasSyncing = state.syncing;
  state.syncing = d.syncing;
  updateSyncNote(d, wasSyncing);
  if (d.games.length < PAGE) {
    if (d.syncing) {                       // the list is still filling up: try again soon
      $("#sentinelText").textContent = t("list.collecting");
      return retryLater(token, 2500);
    }
    state.done = true;
    sent.classList.add("idle");
    $("#sentinelText").textContent = state.seen.size ? t("list.count", { n: fmtN(state.seen.size) }) : "";
    if (!state.seen.size) {
      $("#grid").innerHTML = `<p class="empty">${state.q ? t("list.noMatch") : state.filter === "free" ? t("list.noFree") : t("list.none")}</p>`;
    }
  }
  state.loading = false;
  requestAnimationFrame(() => { if (isNearBottom()) loadMore(); });   // fill the screen
}

function isNearBottom() {
  return $("#sentinel").getBoundingClientRect().top < window.innerHeight + 1200;
}

function updateSyncNote(d, wasSyncing) {
  const note = $("#syncNote");
  if (d.syncing) {
    note.hidden = false;
    note.innerHTML = `<span class="loader" aria-hidden="true"></span> ${esc(t(state.sort === "az" ? "sync.runningAz" : "sync.running", { n: fmtN(d.total) }))}`;
  } else if (wasSyncing && state.sort === "az" && state.offset > 0) {
    note.hidden = false;
    note.innerHTML = `${esc(t("sync.done", { n: fmtN(d.total) }))} <button type="button" id="reloadList">${t("sync.reorder")}</button>`;
    $("#reloadList").onclick = () => resetList();
  } else if (!wasSyncing) {
    note.hidden = true;
  }
  const p = state.byKey[state.plat.key];
  if (p) {
    if (!state.q && state.filter === "all") p.count = d.total;
    if (d.updated && !d.syncing) p.updated = d.updated;
    showPlatMeta(p);
  }
}

/* ------------------------------------------------------------- home */
async function openHome() {
  showView("home");
  setPlatformColour("#ec6512");
  markRail();
  renderBoard();
  const total = state.platforms.reduce((a, p) => a + (p.count || 0), 0);
  $("#introStat").textContent = total ? t("home.stat", { n: fmtN(total) }) : "";
  try {
    const d = await api("/api/home");
    const latest = d.latest || [];
    renderFeatured(latest.slice(0, 6));
    let html = "";
    const shelf = (title, games) => `<section class="shelf"><div class="row-head"><h2>${title}</h2>
      <div class="arrows"><button class="arrow" type="button" data-dir="-1" aria-label="${t("shelf.prev")}">${ICON.left}</button>
      <button class="arrow" type="button" data-dir="1" aria-label="${t("shelf.next")}">${ICON.right}</button></div></div>
      <div class="shelf-row">${games.map((g, i) => cardHTML(g, g.platform, i, true)).join("")}</div></section>`;
    if (d.recent.length) html += shelf(t("home.recent"), d.recent);
    if (latest.length > 6) html += shelf(t("home.latest"), latest.slice(6));
    if (d.favorites.length) html += shelf(t("home.favorites"), d.favorites);
    $("#homeShelves").innerHTML = html;
    wireShelves();
    queueChecks();
  } catch { $("#homeShelves").innerHTML = ""; }
}

// Rows of covers scroll sideways: arrows move one screenful, and switch off at the ends.
function wireShelves() {
  document.querySelectorAll(".shelf").forEach((sh) => {
    const row = sh.querySelector(".shelf-row");
    const [prev, next] = sh.querySelectorAll(".arrow");
    const update = () => {
      const max = row.scrollWidth - row.clientWidth;
      sh.classList.toggle("fits", max <= 2);
      prev.disabled = row.scrollLeft <= 2;
      next.disabled = row.scrollLeft >= max - 2;
    };
    sh.querySelectorAll(".arrow").forEach((b) => (b.onclick = () => {
      const card = row.firstElementChild;
      const step = card ? card.getBoundingClientRect().width + 16 : row.clientWidth;
      const per = Math.max(1, Math.floor((row.clientWidth + 16) / step));
      row.scrollBy({ left: +b.dataset.dir * per * step, behavior: "smooth" });
    }));
    row.addEventListener("scroll", update, { passive: true });
    update();
  });
}
window.addEventListener("resize", () => { if (state.view === "home") wireShelves(); });

// Back to the top once a list has gone a couple of screens down.
window.addEventListener("scroll", () => { $("#toTop").hidden = window.scrollY < window.innerHeight * 0.6; }, { passive: true });
$("#toTop").onclick = () => window.scrollTo({ top: 0, behavior: "smooth" });
// Its label must not be "Back to top": some ad blockers hide buttons with those words.

$("#refreshBtn").onclick = async () => {
  const b = $("#refreshBtn");
  b.disabled = true;
  toast(t("plat.refreshing"));
  try {
    await api(`/api/games?${new URLSearchParams({ platform: state.plat.key, refresh: 1, limit: 1 })}`);
    resetList();
  } catch (e) { toast(e.message); }
  setTimeout(() => (b.disabled = false), 3000);
};

// Featured: one big banner for a new game and a list beside it to switch;
// it moves on by itself every few seconds unless the pointer rests on it.
const feat = { games: [], i: 0, timer: null, hover: false };

function renderFeatured(games) {
  feat.games = games;
  $("#featured").hidden = !games.length;
  if (!games.length) return;
  $("#pickList").innerHTML = games.map((g, i) => `<button class="pick" type="button" role="tab" data-i="${i}">
      <img src="/cover/${g.id}" alt="" decoding="async"><span>${esc(g.title)}</span></button>`).join("");
  $("#pickList").onclick = (e) => { const b = e.target.closest(".pick"); if (b) showFeatured(+b.dataset.i); };
  $("#featured").onmouseenter = () => (feat.hover = true);
  $("#featured").onmouseleave = () => (feat.hover = false);
  showFeatured(0, true);
}

function showFeatured(i, first) {
  clearTimeout(feat.timer);
  feat.i = i;
  const g = feat.games[i], p = state.byKey[g.platform] || {};
  const hero = $("#hero");
  hero.classList.remove("swap"); void hero.offsetWidth; if (!first) hero.classList.add("swap");
  $("#heroBg").style.backgroundImage = `url(/cover/${g.id})`;
  $("#heroArt").innerHTML = `<img src="/cover/${g.id}" alt="">`;
  $("#heroPlat").innerHTML = `<i style="--c:${p.color || "#888"}"></i>${esc(p.name || "")}${g.author ? " · " + esc(g.author) : ""}`;
  $("#heroTitle").textContent = g.title;
  $("#heroText").textContent = g.short || g.genre || "";
  $("#heroActions").innerHTML = `<button class="btn primary" type="button" id="heroPlay">${ICON.play}${t("game.play")}</button>
    <button class="btn" type="button" id="heroMore">${t("home.details")}</button>`;
  $("#heroPlay").onclick = async () => { await openGame(g.id, g.platform); $("#playBtn")?.click(); };
  $("#heroMore").onclick = () => openGame(g.id, g.platform);
  document.querySelectorAll("#pickList .pick").forEach((b, k) => { b.classList.toggle("on", k === i); b.setAttribute("aria-selected", k === i); });
  const next = () => {
    if (state.view !== "home") return;
    if (feat.hover || !$("#sheetWrap").hidden || !$("#player").hidden) { feat.timer = setTimeout(next, 2000); return; }
    showFeatured((feat.i + 1) % feat.games.length);
  };
  feat.timer = setTimeout(next, 7000);
}

function renderBoard() {
  const list = state.platforms.slice().sort((a, b) => (b.count || 0) - (a.count || 0) || a.name.localeCompare(b.name));
  $("#platTiles").innerHTML = list.map((p) => `<a class="plat-tile" href="#/p/${p.key}" style="--c:${p.color}">
      <img class="${iconClass(p.key)}" src="${iconURL(p.key)}" alt="" height="52" loading="lazy">
      <strong>${esc(p.name)}</strong>
      <span class="meta">${esc(p.maker)} · ${p.year}</span>
      <span class="num">${p.count ? `${fmtN(p.count)} ${t("tile.gamesUnit")}` : t("tile.notOpened")}${p.player ? "" : " · " + t("tile.noEmulator")}</span></a>`).join("");
}

let searchTimer;
$("#globalSearch").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  const q = e.target.value.trim();
  searchTimer = setTimeout(async () => {
    if (q.length < 2) return ($("#globalResults").innerHTML = "");
    const d = await api(`/api/search?q=${encodeURIComponent(q)}`);
    $("#globalResults").innerHTML = d.games.length
      ? `<div class="row-head"><h2>${t("home.results")}</h2></div><div class="grid">${d.games.map((g, i) => cardHTML(g, g.platform, i, true)).join("")}</div>`
      : `<p class="empty">${t("home.noResults")}</p>`;
    queueChecks();
  }, 250);
});

/* ------------------------------------------------------------- settings */
async function openSettings() {
  if (state.view !== "platform") openHome();
  state.view = "settings";
  markRail();
  $("#sheet").style.setProperty("--pc", "#e5322a");
  $("#sheet").style.setProperty("--pc-ink", "#ffffff");
  openSheet(`<div class="sheet-body" style="padding-top:76px">
      <button class="icon-btn sheet-close" data-close type="button" aria-label="${t("settings.close")}">${ICON.close}</button>
      <h2 id="sheetTitle">${t("settings.title")}</h2>

      <section class="form">
        <h3 class="form-title">${t("settings.kickTitle")}</h3>
        <p class="hint">${t("settings.kickText")}</p>
        <p class="note" id="kickStatus">${t("settings.apiChecking")}</p>
        <div class="actions"><label class="btn" for="kickFile">${t("settings.kickAdd")}</label>
          <input id="kickFile" type="file" hidden></div>
      </section>

      <form class="form" id="apiForm">
        <h3 class="form-title">${t("settings.apiTitle")}</h3>
        <p class="hint">${t("settings.apiText")}</p>
        <div class="field">
          <label for="apiKey">${t("settings.apiLabel")}</label>
          <input id="apiKey" type="password" autocomplete="off" spellcheck="false" placeholder="${t("settings.apiPlaceholder")}">
          <small id="keyStatus">${t("settings.apiChecking")}</small>
          <small>${t("settings.apiHelp")}</small>
        </div>
        <div class="actions">
          <button class="btn primary" type="submit">${t("settings.apiSave")}</button>
          <button class="btn" type="button" id="removeKey">${t("settings.apiRemove")}</button>
        </div>
      </form>

      <details class="advanced">
        <summary>${t("settings.advanced")}</summary>
        <form class="form" id="extrasForm">
          <p class="hint">${t("settings.advancedText")}</p>
          <div class="field"><label for="viceDir">${t("settings.vice")}</label><input id="viceDir" type="text" spellcheck="false"><small id="viceFound"></small></div>
          <div class="field"><label for="fsuae">${t("settings.fsuae")}</label><input id="fsuae" type="text" spellcheck="false"><small id="fsuaeFound"></small></div>
          <div class="field"><label for="kickDir">${t("settings.kickDir")}</label><input id="kickDir" type="text" spellcheck="false"></div>
          <div class="actions"><button class="btn" type="submit">${t("settings.save")}</button></div>
        </form>
      </details>
      <p class="hint" id="dataDir"></p>
      <p class="hint">${t("settings.credits", {
        icons: `<a href="https://github.com/KyleBing/retro-game-console-icons" target="_blank" rel="noopener">KyleBing</a>`,
        logos: `<a href="https://github.com/HVR88/Monochrome-Gaming-Logos" target="_blank" rel="noopener">HVR88</a>` })}</p>
    </div>`);

  const show = (d) => {
    const a = d.account, x = d.extras;
    $("#keyStatus").textContent = a.has_key
      ? (a.user ? t("settings.apiOk", { user: a.user, n: fmtN(a.owned) }) : t("settings.apiBad", { err: a.error ? ": " + a.error : "" }))
      : t("settings.apiNone");
    $("#removeKey").hidden = !a.has_key;
    $("#kickStatus").textContent = x.kickstarts.length ? t("settings.kickFound", { list: x.kickstarts.join(", ") }) : t("settings.kickNone");
    $("#viceDir").value = x.vice_dir; $("#fsuae").value = x.fsuae_path; $("#kickDir").value = x.kickstart_dir;
    $("#viceFound").textContent = x.vice ? t("settings.found", { path: x.vice }) : t("settings.notFound");
    $("#fsuaeFound").textContent = x.fsuae ? t("settings.found", { path: x.fsuae }) : t("settings.notFound");
    $("#dataDir").textContent = t("settings.dataDir", { path: d.data_dir });
  };
  api("/api/settings").then(show).catch((e) => ($("#keyStatus").textContent = e.message));

  $("#kickFile").onchange = async (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    try {
      const r = await api("/api/kickstart", { method: "POST", body: await file.arrayBuffer() });
      toast(t("settings.kickAdded", { label: r.added }));
      show(await api("/api/settings"));
    } catch (e) { toast(e.message, 5000); }
    ev.target.value = "";
  };
  $("#apiForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const key = $("#apiKey").value.trim();
    if (!key) return toast(t("settings.apiPasteFirst"));
    $("#keyStatus").textContent = t("settings.apiChecking");
    try { show(await post("/api/settings", { api_key: key })); $("#apiKey").value = ""; }
    catch (e) { $("#keyStatus").textContent = e.message; }
  };
  $("#removeKey").onclick = async () => { show(await post("/api/settings", { api_key: "" })); toast(t("settings.apiRemoved")); };
  $("#extrasForm").onsubmit = async (ev) => {
    ev.preventDefault();
    show(await post("/api/settings", { vice_dir: $("#viceDir").value, fsuae: $("#fsuae").value, kickstart_dir: $("#kickDir").value }));
    await refreshPlatforms();
    toast(t("settings.saved"));
  };
}

async function refreshPlatforms() {
  state.platforms = await api("/api/platforms");
  state.platforms.forEach((p) => (state.byKey[p.key] = p));
  renderRail();
}

/* ------------------------------------------------------------- game sheet */
function openSheet(html) {
  $("#sheet").innerHTML = html;
  $("#sheetWrap").hidden = false;
  document.body.style.overflow = "hidden";
  $("#sheet").scrollTop = 0;
}

function closeSheet() {
  $("#sheetWrap").hidden = true;
  document.body.style.overflow = "";
  if (state.view === "settings") history.back();
}

$("#sheetWrap").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });

document.addEventListener("click", (e) => {
  const card = e.target.closest(".card, .frame");
  if (card) openGame(+card.dataset.id, card.dataset.plat);
});

async function openGame(id, platKey) {
  const p = state.byKey[platKey] || state.plat || state.platforms[0];
  $("#sheet").style.setProperty("--pc", p.color);
  $("#sheet").style.setProperty("--pc-ink", inkFor(p.color));
  openSheet(`<div class="sheet-cover"></div><div class="sheet-body"><div class="skeleton" style="width:70%;height:26px"></div><div class="skeleton"></div><div class="skeleton" style="width:85%"></div></div>`);
  state.sheetGame = id;
  // Show the sheet at once from what Retrove already knows, then add the store
  // page's details (description, screenshots, files) when they arrive.
  let g;
  try { g = await api(`/api/game/${id}?quick=1`); }
  catch (e) { return openSheet(`<div class="sheet-body"><p class="note err">${esc(e.message)}</p></div>`); }
  if (state.sheetGame !== id) return;
  renderGame(g, p);
  if (!g.details_pending) return;
  let full;
  try { full = await api(`/api/game/${id}`); } catch { return; }
  const busy = $("#playNote") && !$("#playNote").hidden;           // a download or a game has started
  if (state.sheetGame !== id || $("#sheetWrap").hidden || busy) return;
  const top = $("#sheet").scrollTop;
  renderGame(full, p);
  $("#sheet").scrollTop = top;
}

// Hovering a card for a moment reads its store page ahead, so the sheet opens complete.
const warmed = new Set();
let warmTimer = 0;
document.addEventListener("pointerover", (e) => {
  const card = e.target.closest(".card, .frame");
  clearTimeout(warmTimer);
  if (!card || warmed.has(card.dataset.id)) return;
  warmTimer = setTimeout(() => {
    warmed.add(card.dataset.id);
    fetch(`/api/game/${card.dataset.id}`).catch(() => {});
  }, 250);
});

function renderGame(g, p) {
  const d = g.details || {};
  const playable = !!p.player && (g.free || g.owned);
  const prepared = (g.prepared || {})[p.key];
  const runOn = prepared ? state.byKey[prepared.platform] || p : p;
  const plats = g.platforms.map((k) => state.byKey[k]).filter(Boolean);
  const actions = [];
  if (p.player) {
    actions.push(playable
      ? `<button class="btn primary" id="playBtn" type="button">${ICON.play}${t("game.play")}</button>`
      : `<button class="btn" type="button" disabled>${t("game.paid")}</button>`);
  }
  // itch.io does not let its browser games run inside other sites: they open on the game's own page
  if (d.web_url) actions.push(`<a class="btn ${p.player ? "" : "primary"}" href="${esc(g.url)}" target="_blank" rel="noopener">${t("game.web")}</a>`);
  if (runOn.native && playable) actions.push(`<button class="btn" id="nativeBtn" type="button">${esc(t("game.openIn", { app: runOn.native }))}</button>`);
  if (!d.web_url) actions.push(`<a class="btn" href="${esc(g.url)}" target="_blank" rel="noopener">${t("game.store")}</a>`);
  actions.push(`<button class="btn star ${g.favorite ? "on" : ""}" id="favBtn" type="button" aria-label="${t("game.favorite")}">${ICON.star}</button>`);

  const files = prepared ? prepared.files : null;
  const fileList = files
    ? files.map((f, i) => `<div class="file-row pick ${i === 0 ? "on" : ""}" data-file="${esc(f.name)}"><span>${esc(f.name)}</span><span>${fmtSize(f.size)}</span></div>`).join("")
    : (d.files || []).map((f) => `<div class="file-row"><span>${esc(f.name)}</span><span>${esc(f.size)}</span></div>`).join("");
  const needsKick = runOn.needs_kickstart && !g.has_kickstart && playable;

  openSheet(`
    <div class="sheet-cover" style="--cc:${esc(g.cover_color || "")}">
      ${g.cover ? `<img src="/cover/${g.id}" alt="">` : ""}
      <button class="icon-btn sheet-close" data-close type="button" aria-label="${t("settings.close")}">${ICON.close}</button>
    </div>
    <div class="sheet-band"></div>
    <div class="sheet-body">
      <div>
        <h2 id="sheetTitle">${esc(g.title)}</h2>
        <p class="byline">${t("game.by", { author: `<a href="${esc(g.author_url)}" target="_blank" rel="noopener">${esc(g.author)}</a>` })}${g.genre ? " · " + esc(g.genre) : ""}${!g.free ? " · " + esc(g.price) : ""}</p>
      </div>
      <div class="chips">${plats.map((x) => `<a class="chip" href="#/p/${x.key}" style="--c:${x.color};--ci:${inkFor(x.color)}">${esc(x.name)}</a>`).join("")}</div>
      ${g.short ? `<p class="short">${esc(g.short)}</p>` : ""}
      <div class="actions">${actions.join("")}</div>
      <p class="note" id="playNote" ${p.player ? "hidden" : ""}>${p.player ? "" : t("game.noEmulator")}</p>
      ${p.player && !prepared && NOT_PLAYABLE.has((g.checks || {})[p.key]) ? `<p class="note warn">${esc(t("check." + g.checks[p.key] + ".tip"))}</p>` : ""}
      ${needsKick ? kickstartNote() : ""}
      ${fileList ? `<div><p class="section-label">${files ? t("game.files") : t("game.storeFiles")}</p><div class="files" id="fileList">${fileList}</div></div>` : ""}
      ${d.screenshots && d.screenshots.length ? `<div><p class="section-label">${t("game.images")}</p><div class="shots">${d.screenshots.map((s) => `<img src="${esc(s)}" alt="" loading="lazy">`).join("")}</div></div>` : ""}
      ${g.details_pending ? `<div><div class="skeleton" style="width:40%"></div><div class="skeleton"></div><div class="skeleton" style="width:85%"></div></div>` : ""}
      ${d.description ? `<div class="desc-wrap"><p class="section-label">${t("game.description")}</p><p class="desc" id="desc">${esc(d.description)}</p><button class="link-btn" id="moreDesc" type="button">${t("game.more")}</button></div>` : ""}
      ${g.details_error ? `<p class="note err">${esc(t("game.detailsError", { msg: g.details_error }))}</p>` : ""}
    </div>`);

  const desc = $("#desc");
  if (desc) {
    const more = $("#moreDesc");
    if (desc.scrollHeight <= desc.clientHeight + 4) { desc.classList.add("open"); more.hidden = true; }
    more.onclick = () => { desc.classList.toggle("open"); more.textContent = desc.classList.contains("open") ? t("game.less") : t("game.more"); };
  }
  $("#fileList")?.addEventListener("click", (e) => {
    const row = e.target.closest(".pick");
    if (row) document.querySelectorAll("#fileList .pick").forEach((r) => r.classList.toggle("on", r === row));
  });
  $("#favBtn").onclick = async () => {
    const r = await post(`/api/favorite/${g.id}?platform=${p.key}`);
    $("#favBtn").classList.toggle("on", r.favorite);
    toast(r.favorite ? t("fav.added") : t("fav.removed"));
  };
  $("#kickBtn")?.addEventListener("click", () => (location.hash = "#/settings"));
  $("#playBtn")?.addEventListener("click", () => play(g, p, "browser"));
  $("#nativeBtn")?.addEventListener("click", () => play(g, p, "native"));
}

function kickstartNote() {
  return `<div class="note kick"><strong>${t("game.kickstartTitle")}</strong><span>${t("game.kickstartText")}</span>
    <button class="btn" id="kickBtn" type="button">${t("game.kickstartAdd")}</button></div>`;
}

function setBusy(busy) {
  document.querySelectorAll(".actions button.btn").forEach((b) => { if (!b.classList.contains("star")) b.disabled = busy; });
}

// While the server downloads a game, read how far it has got and move the bar.
function watchDownload(id) {
  let on = true;
  const mb = (b) => (b / 1048576).toFixed(b < 10485760 ? 1 : 0);
  const tick = async () => {
    if (!on) return;
    try {
      const d = await api(`/api/progress/${id}`);
      const bar = $("#dlBar"), label = $("#dlLabel");
      if (on && bar && d.step) {
        if (d.step === "downloading" && d.total) {
          const pc = Math.min(100, (d.done / d.total) * 100);
          bar.classList.remove("busy");
          bar.firstElementChild.style.width = pc.toFixed(1) + "%";
          label.textContent = t("game.downloadingMb", { done: mb(d.done), total: mb(d.total), pc: Math.floor(pc) });
        } else if (d.step === "downloading") {
          bar.classList.add("busy");
          label.textContent = t("game.downloadingMb2", { done: mb(d.done || 0) });
        } else {
          bar.classList.add("busy");
          label.textContent = t(d.step === "unpacking" ? "game.unpacking" : "game.looking");
          if (d.step === "unpacking") bar.firstElementChild.style.width = "100%";
        }
      }
    } catch { /* keep the last state */ }
    if (on) setTimeout(tick, 350);
  };
  tick();
  return () => { on = false; };
}

async function ensureFiles(g, p) {
  const ready = (g.prepared || {})[p.key];
  const picked = $("#fileList .pick.on");
  if (ready && picked) return { name: picked.dataset.file, platform: ready.platform };
  const note = $("#playNote");
  $(".note.warn")?.remove();                 // the answer to Play replaces the warning: never two notes
  note.hidden = false; note.classList.remove("err", "kick");
  note.innerHTML = `<span class="dl-label" id="dlLabel">${esc(t("game.looking"))}</span>
    <span class="dl-bar" id="dlBar"><i></i></span>`;
  setBusy(true);
  const stop = watchDownload(g.id);
  try {
    const r = await post(`/api/prepare/${g.id}?platform=${p.key}`).finally(stop);
    g.prepared = { ...(g.prepared || {}), [p.key]: r };
    renderGame(g, p);
    if (r.platform !== p.key) toast(t("game.otherPlatform", { name: state.byKey[r.platform].name }), 4000);
    return { name: r.files[0].name, platform: r.platform };
  } catch (e) {
    const web = g.details && g.details.web_url;
    if (e.message === "web_build") {
      setBusy(false);
      note.classList.remove("err");
      note.innerHTML = `${esc(t("game.webBuild"))} <a class="btn" href="${esc(g.url)}" target="_blank" rel="noopener">${t("game.web")}</a>`;
      note.classList.add("kick");
      return null;
    }
    note.textContent = t("game.failed", { msg: e.message }) + (web ? t("game.tryWeb") : "");
    note.classList.add("err");
    setBusy(false);
    return null;
  }
}

async function play(g, from, where) {
  const f = await ensureFiles(g, from);
  if (!f) return;
  const p = state.byKey[f.platform] || from;
  const qs = `platform=${p.key}&file=${encodeURIComponent(f.name)}`;
  if (where === "native") {
    try { const r = await post(`/api/launch/${g.id}?${qs}`); toast(t("game.started", { app: r.emulator })); }
    catch (e) { toast(e.message, 4500); }
    return;
  }
  let cfg;
  try { cfg = await post(`/api/play/${g.id}?${qs}`); }
  catch (e) {
    if (e.code === "unsupported") {
      const note = $("#playNote");
      note.hidden = false; note.classList.add("err");
      note.textContent = e.reason === "cpc_plus" ? t("game.cpcPlus") : t("game.unsupported");
    } else if (e.code === "kickstart_missing") {
      if (!$(".note.kick")) { $("#playNote").insertAdjacentHTML("afterend", kickstartNote()); $("#kickBtn").onclick = () => (location.hash = "#/settings"); }
      $(".note.kick").scrollIntoView({ behavior: "smooth", block: "center" });
    } else toast(e.message, 4500);
    return;
  }
  let src;
  if (cfg.player === "webmsx") {
    const ext = f.name.split(".").pop().toLowerCase();
    const param = ext === "dsk" ? "DISK" : ext === "cas" ? "TAPE" : "ROM";
    src = `/emu/webmsx.html?${param}=${encodeURIComponent(cfg.url)}`;
  } else {
    const q = new URLSearchParams({ core: cfg.core, url: cfg.url, title: g.title, color: p.color });
    if (Object.keys(cfg.opts).length) q.set("opts", JSON.stringify(cfg.opts));
    if (cfg.bios) q.set("bios", cfg.bios);
    if (cfg.press_after) q.set("press", cfg.press_after);
    if (cfg.keyboard) q.set("kbd", "1");
    src = `/play.html?${q}`;
  }
  const keys = t(cfg.player === "webmsx" ? "player.keysMsx" : cfg.keyboard ? "player.keysComputer" : "player.keysConsole");
  openPlayer({ title: g.title, sub: `${p.name} · ${keys}`, src });
}

/* ------------------------------------------------------------- player */
function openPlayer({ title, sub, src }) {
  $("#playerTitle").textContent = title;
  $("#playerSub").textContent = sub;
  $("#playerStage").innerHTML = `<iframe src="${esc(src)}" allow="autoplay; fullscreen; gamepad; clipboard-write" allowfullscreen></iframe>`;
  $("#player").hidden = false;
  document.body.style.overflow = "hidden";
  setTimeout(() => $("#playerStage iframe")?.focus(), 300);
}

function closePlayer() {
  $("#playerStage").innerHTML = "";          // stops the emulator
  $("#player").hidden = true;
  if (document.fullscreenElement) document.exitFullscreen();
  document.body.style.overflow = $("#sheetWrap").hidden ? "" : "hidden";
}

$("#playerClose").onclick = closePlayer;
$("#playerFull").onclick = () => $("#player").requestFullscreen?.();
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("#player").hidden) return;          // inside a game Esc belongs to the emulator
  if (!$("#sheetWrap").hidden) closeSheet();
});

/* ------------------------------------------------------------- list controls */
document.querySelectorAll("[data-sort]").forEach((b) => (b.onclick = () => {
  if (state.sort === b.dataset.sort) return;
  state.sort = b.dataset.sort; localStorage.setItem("sort", state.sort); resetList();
}));
document.querySelectorAll("[data-filter]").forEach((b) => (b.onclick = () => {
  if (state.filter === b.dataset.filter) return;
  state.filter = b.dataset.filter; localStorage.setItem("filter", state.filter); resetList();
}));
let platTimer;
$("#platSearch").addEventListener("input", (e) => {
  clearTimeout(platTimer);
  platTimer = setTimeout(() => { state.q = e.target.value.trim(); resetList(); }, 250);
});

new IntersectionObserver((entries) => { if (entries[0].isIntersecting) loadMore(); }, { rootMargin: "1200px 0px" }).observe($("#sentinel"));

/* ------------------------------------------------------------- navigation */
function showView(v) {
  state.view = v;
  clearTimeout(state.poll); state.poll = null;
  state.token++;
  $("#homeView").hidden = v !== "home";
  $("#platformView").hidden = v !== "platform";
}

function route() {
  const h = location.hash.replace(/^#\/?/, "");
  if (!$("#sheetWrap").hidden) { $("#sheetWrap").hidden = true; document.body.style.overflow = ""; }
  if (h.startsWith("p/")) openPlatform(h.slice(2));
  else if (h === "settings") openSettings();
  else openHome();
}

(async function start() {
  applyI18n();
  await refreshPlatforms();
  window.addEventListener("hashchange", route);
  route();
})();
