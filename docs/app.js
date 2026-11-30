"use strict";

const PL = {
  WAW: "Warszawa", WMI: "Modlin", KRK: "Kraków", KTW: "Katowice", GDN: "Gdańsk", WRO: "Wrocław",
  POZ: "Poznań", RZE: "Rzeszów", LUZ: "Lublin", SZZ: "Szczecin", BZG: "Bydgoszcz", LCJ: "Łódź",
  SZY: "Olsztyn", RDO: "Radom", IEG: "Zielona Góra",
};
const SOURCE_NAMES = { ryanair: "Ryanair", google: "Google Flights", travelpayouts: "Aviasales", przesiadka: "własna przesiadka" };
const WEEKDAYS = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"];
const WD_SHORT = ["niedz", "pon", "wt", "śr", "czw", "pt", "sob"];
const MONTHS = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"];
const IS_LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { deals: null, feed: null, charters: null, dealFilter: "all", feedFilter: "ai", search: null, day: "", mode: "anywhere", month: "" };
const MONTHS_FULL = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"];
// najbliższe N miesięcy jako "RRRR-MM" (od jutra – kończący się dziś miesiąc pomijamy)
function nextMonths(n) {
  const t = new Date(Date.now() + 864e5);
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(t.getFullYear(), t.getMonth() + i, 1);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  });
}
function monthName(ym) {
  const [y, m] = ym.split("-").map(Number);
  return MONTHS_FULL[m - 1] + (y !== new Date().getFullYear() ? ` ${y}` : "");
}
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

async function loadJSON(path) {
  try {
    const r = await fetch(`${path}?t=${Date.now()}`, { cache: "no-store" });
    return r.ok ? r.json() : null;
  } catch { return null; }
}

// ---------------------------------------------------------------- daty
const toDate = (iso) => new Date(iso.length <= 10 ? iso + "T00:00" : iso);
const hasTime = (iso) => iso && iso.length > 10 && iso.slice(11, 16) !== "00:00";
function dayDiff(iso) {
  const d = toDate(iso), t = new Date();
  return Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(t.getFullYear(), t.getMonth(), t.getDate())) / 864e5);
}
function relDays(iso) {
  const n = dayDiff(iso);
  if (n === 0) return "dziś";
  if (n === 1) return "jutro";
  if (n < 0) return `${-n} dni temu`;
  if (n < 14) return `za ${n} dni`;
  if (n < 60) return `za ${Math.round(n / 7)} tyg.`;
  return `za ${Math.round(n / 30)} mies.`;
}
// "pt 12.02" – krótko, np. w legach i pasku dni
function shortDate(iso) {
  if (!iso) return "";
  const d = toDate(iso);
  return `${WD_SHORT[d.getDay()]} ${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}`;
}
// kafelek daty: WYLOT / 12 lut / piątek, 05:30 / za 3 tyg.
function dateTile(label, iso) {
  if (!iso) return "";
  const d = toDate(iso);
  const year = d.getFullYear() !== new Date().getFullYear() ? ` ${d.getFullYear()}` : "";
  return `<div class="date-tile">
    <div class="dt-label">${label}</div>
    <div class="dt-day">${d.getDate()} ${MONTHS[d.getMonth()]}${year}</div>
    <div class="dt-week">${WEEKDAYS[d.getDay()]}${hasTime(iso) ? `, <b>${iso.slice(11, 16)}</b>` : ""}</div>
    <div class="dt-rel">${relDays(iso)}</div>
  </div>`;
}
function stayText(o) {
  if (!o.return_date) return "";
  const n = Math.round((toDate(o.return_date.slice(0, 10)) - toDate(o.depart.slice(0, 10))) / 864e5);
  return `<div class="stay">${n} ${n === 1 ? "dzień" : "dni"}<br><span>pobytu</span></div>`;
}
const ago = (iso) => {
  if (!iso) return "nigdy";
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  if (m < 1) return "przed chwilą";
  if (m < 60) return `${m} min temu`;
  if (m < 24 * 60) return `${Math.round(m / 60)} godz. temu`;
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};
const city = (code, name) => PL[code] || name || code;
const ryanairUrl = (o, d, day) => `https://www.ryanair.com/pl/pl/trip/flights/select?adults=1&teens=0&children=0&infants=0&dateOut=${day.slice(0, 10)}&originIata=${o}&destinationIata=${d}&isReturn=false`;

// ---------------------------------------------------------------- karta oferty
function offerCard(o, { destFirst = false } = {}) {
  const el = $("#tpl-offer").content.firstElementChild.cloneNode(true);
  if (o.level) {
    el.classList.add(o.level);
    $(".level-tag", el).textContent = o.level === "super" ? "🔥 Super okazja" : "★ Okazja";
  } else {
    $(".level-tag", el).remove();
  }
  if (destFirst) {
    // tryb "dokądkolwiek": najważniejsze jest MIEJSCE, potem skąd
    $(".route", el).innerHTML = `${esc(city(o.destination, o.dest_name))}`;
    $(".sub", el).textContent = [o.dest_country, `wylot z: ${city(o.origin)} (${o.origin})`, o.distance_km ? `${o.distance_km} km` : ""].filter(Boolean).join(" · ");
  } else {
    $(".route", el).innerHTML = `${esc(city(o.origin))} <span class="arrow">→</span> ${esc(city(o.destination, o.dest_name))}`;
    $(".sub", el).textContent = [`${o.origin} → ${o.destination}`, o.dest_country, o.distance_km ? `${o.distance_km} km` : ""].filter(Boolean).join(" · ");
  }
  $(".price", el).innerHTML = `${Math.round(o.price)} zł<small>${o.return_date ? "tam i z powrotem" : "w jedną stronę"}</small>`;
  $(".dates", el).innerHTML = dateTile("Wylot", o.depart) + (o.return_date ? stayText(o) + dateTile("Powrót", o.return_date) : "");

  const stops = o.stops ? `${o.stops} ${o.stops === 1 ? "przesiadka" : "przesiadki"}` : "bezpośredni";
  const airlines = (o.airlines || []).slice(0, 2).join(", ");
  const meta = [`✈️ ${esc(airlines || SOURCE_NAMES[o.source] || o.source)}`, `🔁 ${stops}`];
  if (o.source !== "ryanair" && o.source !== "google") meta.push(`📡 ${esc(SOURCE_NAMES[o.source] || o.source)}`);
  $(".meta", el).innerHTML = meta.map((m) => `<span>${m}</span>`).join("");

  $(".reasons", el).innerHTML = (o.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("") + (o.note ? `<li>${esc(o.note)}</li>` : "");
  if (o.stops && o.legs?.length) {
    $(".legs", el).innerHTML = o.legs.map((l, i) => {
      const time = hasTime(l.depart) ? ` ${l.depart.slice(11, 16)}` : "";
      const txt = `<b>${i + 1}.</b> ${esc(l.origin)} → ${esc(l.destination)} · ${esc(shortDate(l.depart))}${time}${l.carrier ? " · " + esc(l.carrier) : ""}`;
      return o.source === "przesiadka"
        ? `<a href="${ryanairUrl(l.origin, l.destination, l.depart)}" target="_blank" rel="noopener">${txt} ↗</a>`
        : `<div>${txt}</div>`;
    }).join("");
  } else {
    $(".legs", el).remove();
  }
  if (!$(".reasons", el).children.length) $(".reasons", el).remove();
  $(".book", el).href = o.url;
  $(".book", el).textContent = o.source === "przesiadka" ? "Rezerwuj 1. lot (2. lot – link wyżej)" : "Zobacz i rezerwuj";
  return el;
}

function renderDeals() {
  const box = $("#deals");
  if (!state.deals) { box.innerHTML = `<div class="empty">Brak danych – skaner jeszcze nie działał.</div>`; return; }
  const origin = $("#deal-origin").value;
  let items = state.dealFilter === "cheapest" ? state.deals.cheapest : state.deals.deals;
  if (state.month) items = items.filter((o) => o.depart.startsWith(state.month));
  if (state.dealFilter === "super") items = items.filter((o) => o.level === "super");
  if (state.dealFilter === "ow") items = items.filter((o) => !o.return_date);
  if (state.dealFilter === "rt") items = items.filter((o) => o.return_date);
  if (origin) items = items.filter((o) => o.origin === origin);
  if (state.dealFilter === "cheapest") items = [...items].sort((a, b) => perKm(a) - perKm(b));
  box.replaceChildren(...items.slice(0, 120).map((o) => offerCard(o)));
  if (!items.length) {
    const when = state.month ? ` na ${monthName(state.month)}` : "";
    box.innerHTML = `<div class="empty">Brak okazji${when} przy obecnych filtrach.<br><span class="small">Progi są celowo wysoko, żeby pokazywać tylko naprawdę dobre ceny.</span>
      ${state.dealFilter !== "cheapest" ? `<br><br><button class="btn primary" id="show-cheapest">Pokaż najtańsze kierunki${when}</button>` : ""}</div>`;
    $("#show-cheapest")?.addEventListener("click", () => $('#deal-chips [data-f="cheapest"]').click());
  }
}

// pasek miesięcy na górze zakładki Okazje: nazwa + najniższa cena w miesiącu
function renderMonthChips() {
  const all = [...(state.deals?.deals || []), ...(state.deals?.cheapest || [])];
  const minByMonth = {};
  for (const o of all) {
    const m = o.depart.slice(0, 7);
    if (!(m in minByMonth) || o.price < minByMonth[m]) minByMonth[m] = o.price;
  }
  const months = [...new Set([...nextMonths(6), ...Object.keys(minByMonth)])].filter((m) => m >= nextMonths(1)[0]).sort();
  const chip = (m, label, sub) =>
    `<button class="chip ${state.month === m ? "active" : ""}" data-m="${m}">${label}${sub ? `<small>${sub}</small>` : ""}</button>`;
  $("#month-chips").innerHTML = chip("", "Wszystkie", "miesiące") +
    months.map((m) => chip(m, monthName(m), m in minByMonth ? `od ${Math.round(minByMonth[m])} zł` : "brak danych")).join("");
  $$("#month-chips .chip").forEach((c) => c.addEventListener("click", () => {
    state.month = c.dataset.m;
    renderMonthChips(); renderDeals();
  }));
  $("#month-chips .chip.active")?.scrollIntoView({ inline: "center", block: "nearest" });
}

// ---------------------------------------------------------------- z sieci
function renderFeed() {
  const box = $("#feed");
  if (state.feedFilter === "charters") {
    const items = state.charters?.items || [];
    box.innerHTML = items.length ? items.map((c) => `
      <article class="card feed-item ${c.drop >= 0.1 ? "hot" : ""}">
        <div class="offer-head"><div><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.name)}</a>
        <div class="src">${esc(c.country)} · czarter Rainbow · ${esc(c.type)}</div></div>
        <div class="price">${Math.round(c.price)} zł<small>od${c.prev_price && c.prev_price !== c.price ? ` (było ${Math.round(c.prev_price)})` : ""}</small></div></div>
      </article>`).join("") : `<div class="empty">Brak danych o czarterach.</div>`;
    return;
  }
  let items = state.feed?.items || [];
  if (state.feedFilter === "ai") {
    const ready = items.filter((i) => i.ai?.is_flight_deal);
    if (ready.length) { box.innerHTML = ready.slice(0, 100).map(aiCard).join(""); return; }
    const anyAi = items.some((i) => i.ai);
    box.innerHTML = `<div class="empty">${anyAi ? "Agent AI nie znalazł jeszcze konkretnych ofert lotów w nowych wpisach."
      : "Gotowce przygotowuje agent AI – włączy się po dodaniu klucza <code>ANTHROPIC_API_KEY</code> w GitHub Secrets."}
      <br><span class="small">Na razie zobacz zakładkę „Gorące”.</span></div>`;
    return;
  }
  if (state.feedFilter === "hot") items = items.filter((i) => i.hot || i.priority);
  box.innerHTML = items.length ? items.slice(0, 120).map((i) => `
    <article class="card feed-item ${i.priority ? "priority" : i.hot ? "hot" : ""}">
      <div class="feed-top"><span class="src">${esc(i.source)}${i.priority ? " · 🚨 priorytet" : ""}</span>
        <span class="feed-when">${esc(ago(i.published || i.found))}</span></div>
      <a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.title)}</a>
      ${i.price ? `<div class="feed-price">od ${Math.round(i.price)} zł</div>` : ""}
    </article>`).join("") : `<div class="empty">Brak wpisów.</div>`;
}

// gotowiec od agenta AI: konkretne miejsca, ceny, terminy i linki – bez czytania artykułu
const VERDICT = { super: ["super", "🔥 Super okazja"], dobra: ["dobra", "★ Dobra cena"], przecietna: ["plain", "Zwykła cena"] };
function aiCard(i) {
  const ai = i.ai;
  const [cls, label] = VERDICT[ai.verdict] || ["", ""];
  const deals = ai.deals.map((d) => {
    const meta = [d.origins?.length ? `z ${d.origins.slice(0, 4).join(", ")}` : "", d.dates, d.airline, d.trip !== "nieznane" ? d.trip : ""]
      .filter(Boolean).map(esc).join(" · ");
    return `<div class="ai-deal">
      <div class="ai-deal-main">
        <div class="ai-dest">📍 ${esc(d.destination)}${d.country ? `<span class="muted">, ${esc(d.country)}</span>` : ""}</div>
        <div class="ai-price">${d.price_pln ? `${Math.round(d.price_pln)} zł` : "—"}</div>
      </div>
      <div class="ai-deal-meta small">${meta}${d.url ? ` · <a href="${esc(d.url)}" target="_blank" rel="noopener">rezerwuj ↗</a>` : ""}</div>
    </div>`;
  }).join("");
  return `<article class="card ai-card ${cls}">
    <div class="feed-top">
      ${label ? `<span class="level-tag ${cls}">${label}</span>` : "<span></span>"}
      <span class="feed-when">${esc(i.source)} · ${esc(ago(i.published || i.found))}</span>
    </div>
    <div class="ai-headline">${esc(ai.headline)}</div>
    ${ai.summary ? `<div class="muted small">${esc(ai.summary)}</div>` : ""}
    ${deals ? `<div class="ai-deals">${deals}</div>` : ""}
    ${ai.valid_until ? `<div class="ai-valid small">⏳ Ważne ${esc(ai.valid_until)}</div>` : ""}
    <a class="btn" href="${esc(i.url)}" target="_blank" rel="noopener">Pełny wpis na ${esc(i.source)} ↗</a>
  </article>`;
}

// ---------------------------------------------------------------- info
function renderInfo(status, log) {
  const hours = new Array(24).fill(0);
  (log || []).forEach((a) => { hours[new Date(a.at).getHours()]++; });
  const max = Math.max(1, ...hours);
  $("#hours").innerHTML = hours.map((n, h) => `<div title="${h}:00 – ${n}" style="height:${(n / max) * 100}%"></div>`).join("");
  $("#hours").insertAdjacentHTML("afterend", `<div class="hours-labels">${hours.map((_, h) => `<span>${h % 3 ? "" : h}</span>`).join("")}</div>`);

  const src = status?.sources || {};
  $("#sources").innerHTML = Object.keys(src).length ? Object.entries(src).map(([name, s]) => `
    <div class="src-row"><span>${s.ok ? "🟢" : "🔴"} ${esc(name)}</span>
    <span class="muted small">${s.items} wyników · ${ago(s.at)}</span></div>
    ${!s.ok && s.errors?.length ? `<div class="muted small">${esc(s.errors[0])}</div>` : ""}`).join("")
    : `<div class="muted">Brak danych.</div>`;
  $("#alerts-log").innerHTML = (log || []).slice(-25).reverse().map((a) =>
    `<div class="src-row"><span>${esc(a.title)}</span><span class="muted">${ago(a.at)}</span></div>`).join("") || "Brak.";
  const parts = [];
  if (status?.last_pelny) parts.push(`loty: ${ago(status.last_pelny)}`);
  if (status?.last_rss) parts.push(`portale: ${ago(status.last_rss)}`);
  $("#updated").textContent = parts.length ? "Sprawdzono " + parts.join(" · ") : "";
}

// ---------------------------------------------------------------- GitHub
function repoInfo() {
  const saved = localStorage.getItem("loty.repo");
  if (saved) return saved;
  const m = location.hostname.match(/^([^.]+)\.github\.io$/);
  const seg = location.pathname.split("/").filter(Boolean)[0];
  return m && seg ? `${m[1]}/${seg}` : "";
}
function gh(path, opts = {}) {
  const repo = repoInfo(), token = localStorage.getItem("loty.token");
  if (!repo || !token) throw new Error("Najpierw połącz z GitHub (niżej w tej zakładce: repozytorium i token).");
  return fetch(`https://api.github.com/repos/${repo}${path}`, {
    ...opts,
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", ...(opts.headers || {}) },
  });
}
async function dispatch(workflow, inputs = {}) {
  const r = await gh(`/actions/workflows/${workflow}/dispatches`, { method: "POST", body: JSON.stringify({ ref: "main", inputs }) });
  if (r.status !== 204) throw new Error(`GitHub odrzucił zapytanie (${r.status}). Sprawdź token i uprawnienia.`);
}

// ---------------------------------------------------------------- szukaj
async function searchLocal(params) {
  const r = await fetch("/api/search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(params) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "Błąd wyszukiwania");
  return j;
}

async function searchGitHub(params, onTick) {
  const id = `s${Date.now().toString(36)}`;
  await dispatch("search.yml", params.tryb === "dokadkolwiek"
    ? { id, z: params.z, do: "*", data: params.od, data_do: params.do, pobyt: params.pobyt, max_cena: String(params.max_cena || "") }
    : { id, z: params.z, do: params.do, data: params.data, powrot: params.powrot || "",
        elastycznie: String(params.elastycznie), max_przesiadek: String(params.max_przesiadek ?? "") });
  const started = Date.now();
  while (Date.now() - started < 8 * 60000) {
    await new Promise((res) => setTimeout(res, 7000));
    onTick(Math.round((Date.now() - started) / 1000));
    const f = await gh(`/contents/docs/data/searches/${id}.json?ref=main&t=${Date.now()}`, {
      headers: { Accept: "application/vnd.github.raw+json" }, cache: "no-store",
    });
    if (f.ok) return f.json();
  }
  throw new Error("Przekroczono czas oczekiwania. Sprawdź zakładkę Actions w repozytorium.");
}

// pasek "najtańsze dni": najniższa cena dla każdej daty wylotu
function renderDayStrip() {
  const strip = $("#day-strip");
  const res = state.search?.results || [];
  const byDay = new Map();
  for (const o of res) {
    const d = o.depart.slice(0, 10);
    if (!byDay.has(d) || o.price < byDay.get(d)) byDay.set(d, o.price);
  }
  if (byDay.size < 2) { strip.hidden = true; return; }
  const min = Math.min(...byDay.values());
  strip.hidden = false;
  strip.innerHTML = `<button class="day ${state.day ? "" : "active"}" data-day=""><span>Wszystkie</span><b>dni</b></button>` +
    [...byDay].sort().map(([d, p]) => `
      <button class="day ${state.day === d ? "active" : ""} ${p === min ? "best" : ""}" data-day="${d}">
        <span>${shortDate(d)}</span><b>${Math.round(p)} zł</b>
      </button>`).join("");
  $$(".day", strip).forEach((b) => b.addEventListener("click", () => { state.day = b.dataset.day; renderSearch(); }));
}

const perKm = (o) => (o.return_date ? o.price / 2 : o.price) / Math.max(o.distance_km || 1000, 300);

function renderSearch() {
  const anywhere = state.search?.mode === "anywhere";
  let res = state.search?.results || [];
  $("#result-tools").hidden = !anywhere || !res.length;
  if (anywhere) {
    $("#day-strip").hidden = true;
    const country = $("#country-filter").value;
    if (country) res = res.filter((o) => o.dest_country === country);
    const sort = $("#sort-by").value;
    res = [...res].sort(sort === "value" ? (a, b) => perKm(a) - perKm(b)
      : sort === "date" ? (a, b) => a.depart.localeCompare(b.depart) : (a, b) => a.price - b.price);
  } else {
    renderDayStrip();
    res = res.filter((o) => !state.day || o.depart.startsWith(state.day));
  }
  $("#search-results").replaceChildren(...res.map((o) => offerCard(o, { destFirst: anywhere })));
}

function fillCountries() {
  const countries = [...new Set((state.search?.results || []).map((o) => o.dest_country).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pl"));
  $("#country-filter").innerHTML = `<option value="">wszystkie (${countries.length})</option>` +
    countries.map((c) => `<option>${esc(c)}</option>`).join("");
}

function setMode(mode) {
  state.mode = mode;
  $("#search-form").dataset.mode = mode;
  $$("#mode-seg button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  const route = mode === "route";
  $("#f-do").required = route; $("#f-data").required = route;
  $("#f-od").required = !route; $("#f-dodo").required = !route;
  $("#search-form button[type=submit]").textContent = route ? "Szukaj najtańszych lotów" : "Pokaż, dokąd jest najtaniej";
}

function applyPreset(p) {
  const t = new Date();
  let a = addDays(t, 1), b;
  if (p === "2w") b = addDays(t, 14);
  else if (p === "m1") b = addDays(t, 31);
  else if (p.startsWith("m:")) {  // konkretny miesiąc: cały miesiąc (od jutra, jeśli to bieżący)
    const [y, m] = p.slice(2).split("-").map(Number);
    const first = new Date(y, m - 1, 1);
    a = first > a ? first : a;
    b = new Date(y, m, 0);
  }
  else b = addDays(t, 92);
  $("#f-od").value = isoDay(a); $("#f-dodo").value = isoDay(b);
  $$("#presets .chip").forEach((c) => c.classList.toggle("active", c.dataset.p === p));
}

async function onSearch(ev) {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  let params;
  if (state.mode === "anywhere") {
    params = { tryb: "dokadkolwiek", z: fd.get("z"), od: fd.get("od"), do: fd.get("data_do"),
      pobyt: fd.get("pobyt") || "", max_cena: fd.get("max_cena") || "" };
    if (params.do < params.od) { $("#search-status").textContent = "❌ „Wylot najpóźniej” musi być po „najwcześniej”."; return; }
  } else {
    params = {
      z: fd.get("z"), do: fd.get("do").toUpperCase().replace(/\s+/g, ""), data: fd.get("data"),
      powrot: fd.get("powrot") || null, elastycznie: Number(fd.get("elastycznie")),
      max_przesiadek: fd.get("max_przesiadek") === "" ? null : Number(fd.get("max_przesiadek")),
    };
    params.przesiadki = params.max_przesiadek !== 0;
  }
  const btn = $("button[type=submit]", ev.target);
  const status = $("#search-status");
  btn.disabled = true;
  state.search = null; state.day = ""; renderSearch();
  status.textContent = IS_LOCAL ? "Szukam… (do minuty)" : "Uruchamiam skaner w chmurze…";
  try {
    const res = IS_LOCAL ? await searchLocal(params)
      : await searchGitHub(params, (s) => { status.textContent = `Skaner pracuje… ${s} s (zwykle 1–3 min)`; });
    state.search = res;
    if (res.mode === "anywhere") { fillCountries(); $("#sort-by").value = "price"; }
    const what = res.mode === "anywhere" ? "kierunków" : "ofert";
    status.innerHTML = `Znaleziono <b>${res.count}</b> ${what}` + (res.errors?.length
      ? ` <details class="small"><summary>uwagi (${res.errors.length})</summary>${res.errors.map(esc).join("<br>")}</details>` : "");
    renderSearch();
  } catch (e) {
    status.textContent = "❌ " + e.message;
  } finally { btn.disabled = false; }
}

// ---------------------------------------------------------------- powiadomienia push
const pushStatus = (text, cls = "") => { const s = $("#push-status"); s.textContent = text; s.className = `small ${cls}`; };
const b64ToBytes = (b64) => {
  const s = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(s, (c) => c.charCodeAt(0));
};
const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
const isStandalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;

function deviceName() {
  const ua = navigator.userAgent;
  const os = /Android/.test(ua) ? "Android" : isIOS ? "iPhone" : /Windows/.test(ua) ? "Windows" : /Mac/.test(ua) ? "Mac" : "urządzenie";
  const br = /Edg\//.test(ua) ? "Edge" : /Firefox/.test(ua) ? "Firefox" : /Chrome/.test(ua) ? "Chrome" : /Safari/.test(ua) ? "Safari" : "";
  return `${os} ${br}`.trim();
}

async function saveSubscription(sub) {
  const entry = { endpoint: sub.endpoint, keys: sub.keys, device: deviceName(), added: new Date().toISOString().slice(0, 10) };
  let list = [], exists = false;
  const r = await gh("/actions/variables/PUSH_SUBSCRIPTIONS");
  if (r.ok) {
    exists = true;
    try { list = JSON.parse((await r.json()).value); } catch { list = []; }
    if (!Array.isArray(list)) list = [list];
  } else if (r.status !== 404) {
    throw new Error(`GitHub: brak dostępu do zmiennych (${r.status}). Token potrzebuje uprawnienia Variables: Read and write.`);
  }
  list = list.filter((s) => s.endpoint !== entry.endpoint).concat(entry).slice(-10);
  const body = JSON.stringify({ name: "PUSH_SUBSCRIPTIONS", value: JSON.stringify(list) });
  const w = exists
    ? await gh("/actions/variables/PUSH_SUBSCRIPTIONS", { method: "PATCH", body })
    : await gh("/actions/variables", { method: "POST", body });
  if (!w.ok) throw new Error(`Nie udało się zapisać subskrypcji (${w.status}).`);
  return list.length;
}

async function enablePush() {
  const btn = $("#push-enable");
  btn.disabled = true;
  $("#push-manual").hidden = true;
  let sub;
  try {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      throw new Error(isIOS && !isStandalone
        ? "Na iPhonie najpierw dodaj Loty do ekranu początkowego (Safari → Udostępnij → Do ekranu początkowego), otwórz z ikonki i wróć tutaj."
        : "Ta przeglądarka nie obsługuje powiadomień. Użyj Chrome (Android) albo Safari z ikonki na ekranie (iPhone).");
    }
    const perm = await Notification.requestPermission();
    if (perm !== "granted") throw new Error("Nie zezwolono na powiadomienia. Zmień to w ustawieniach przeglądarki dla tej strony.");
    const cfg = await loadJSON("push.json");
    if (!cfg?.vapidPublicKey) throw new Error("Brak pliku push.json – uruchom na komputerze: python -m loty klucze-push");
    const reg = await navigator.serviceWorker.ready;
    sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(cfg.vapidPublicKey) });
    pushStatus("Zapisuję w GitHub…");
    const n = await saveSubscription(sub.toJSON());
    localStorage.setItem("loty.push", "1");
    pushStatus(`✅ Powiadomienia włączone (urządzeń: ${n}). Wyślij test, żeby sprawdzić.`, "ok");
    $("#push-test").hidden = false;
    btn.textContent = "Odśwież subskrypcję";
  } catch (e) {
    pushStatus("⚠️ " + e.message, "warn");
    if (sub) {  // subskrypcja jest, tylko zapis się nie udał – ręczny fallback
      $("#push-json").value = JSON.stringify([{ ...sub.toJSON(), device: deviceName() }]);
      $("#push-manual").hidden = false;
    }
  } finally { btn.disabled = false; }
}

async function testPush() {
  const btn = $("#push-test");
  btn.disabled = true;
  try {
    await dispatch("test-push.yml");
    pushStatus("Wysłano prośbę o test – powiadomienie powinno przyjść w ciągu ok. 1 minuty.", "ok");
  } catch (e) {
    pushStatus("⚠️ " + e.message, "warn");
  } finally { setTimeout(() => { btn.disabled = false; }, 15000); }
}

async function setupPush() {
  $("#push-enable").addEventListener("click", enablePush);
  $("#push-test").addEventListener("click", testPush);
  $("#push-copy").addEventListener("click", () => { navigator.clipboard?.writeText($("#push-json").value); $("#push-copy").textContent = "Skopiowano ✓"; });
  if (!("Notification" in window) || !("serviceWorker" in navigator)) {
    pushStatus(isIOS && !isStandalone
      ? "Na iPhonie: Safari → Udostępnij → „Do ekranu początkowego”, potem otwórz Loty z ikonki."
      : "Ta przeglądarka nie obsługuje powiadomień.", "warn");
    return;
  }
  const reg = await navigator.serviceWorker.getRegistration();
  const sub = reg && (await reg.pushManager?.getSubscription());
  if (Notification.permission === "granted" && sub && localStorage.getItem("loty.push")) {
    pushStatus("✅ Powiadomienia są włączone na tym urządzeniu.", "ok");
    $("#push-enable").textContent = "Odśwież subskrypcję";
    $("#push-test").hidden = false;
  } else if (Notification.permission === "denied") {
    pushStatus("Powiadomienia są zablokowane – odblokuj je w ustawieniach przeglądarki dla tej strony.", "warn");
  } else {
    pushStatus("Wyłączone. Dotknij przycisku, żeby dostawać okazje prosto na ten telefon.");
  }
}

// ---------------------------------------------------------------- start
function setupTabs() {
  $$(".tabs button").forEach((b) => b.addEventListener("click", () => {
    $$(".tabs button").forEach((x) => x.classList.toggle("active", x === b));
    $$(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${b.dataset.tab}`));
    scrollTo(0, 0);
  }));
  const chips = (sel, key, render) => $$(`${sel} .chip`).forEach((c) => c.addEventListener("click", () => {
    $$(`${sel} .chip`).forEach((x) => x.classList.toggle("active", x === c));
    state[key] = c.dataset.f; render();
  }));
  chips("#deal-chips", "dealFilter", renderDeals);
  chips("#feed-chips", "feedFilter", renderFeed);
  $("#deal-origin").addEventListener("change", renderDeals);
}

function setupForm() {
  const opts = Object.entries(PL).map(([c, n]) => `<option value="${c}">${n} (${c})</option>`).join("");
  $("#deal-origin").insertAdjacentHTML("beforeend", opts);
  $("#f-z").insertAdjacentHTML("beforeend", opts);
  const d = new Date(Date.now() + 30 * 864e5);
  $("#f-data").value = d.toISOString().slice(0, 10);
  $("#f-data").min = new Date().toISOString().slice(0, 10);
  $("#f-data").addEventListener("change", () => { $("#f-powrot").min = $("#f-data").value; });
  $("#f-od").min = $("#f-dodo").min = $("#f-data").min;
  $$("#mode-seg button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  $("#presets").insertAdjacentHTML("beforeend",
    nextMonths(6).map((m) => `<button type="button" class="chip" data-p="m:${m}">${monthName(m)}</button>`).join(""));
  $$("#presets .chip").forEach((c) => c.addEventListener("click", () => applyPreset(c.dataset.p)));
  ["#f-od", "#f-dodo"].forEach((s) => $(s).addEventListener("change", () => $$("#presets .chip").forEach((c) => c.classList.remove("active"))));
  $("#sort-by").addEventListener("change", renderSearch);
  $("#country-filter").addEventListener("change", renderSearch);
  applyPreset("m1");
  setMode("anywhere");
  $("#search-form").addEventListener("submit", onSearch);
  $("#search-mode").textContent = IS_LOCAL
    ? "Tryb lokalny: wyszukiwanie na tym komputerze."
    : "Wyszukiwanie w chmurze (1–3 min) – wyniki pojawią się tutaj.";
  $("#s-repo").value = repoInfo();
  $("#s-token").value = localStorage.getItem("loty.token") || "";
  $("#s-save").addEventListener("click", () => {
    localStorage.setItem("loty.repo", $("#s-repo").value.trim());
    localStorage.setItem("loty.token", $("#s-token").value.trim());
    $("#s-saved").textContent = "Zapisano ✓";
  });
}

function fillDestinations() {
  const seen = new Map();
  for (const o of [...(state.deals?.cheapest || []), ...(state.deals?.deals || [])]) {
    if (!seen.has(o.destination)) seen.set(o.destination, o.dest_name || o.destination);
  }
  $("#dest-list").innerHTML = [...seen].sort((a, b) => a[1].localeCompare(b[1], "pl"))
    .map(([c, n]) => `<option value="${esc(c)}">${esc(n)}</option>`).join("");
}

async function init() {
  setupTabs();
  setupForm();
  if ("serviceWorker" in navigator) await navigator.serviceWorker.register("sw.js").catch(() => {});
  setupPush();
  const [deals, feed, charters, status, log] = await Promise.all([
    loadJSON("data/deals.json"), loadJSON("data/feed.json"), loadJSON("data/charters.json"),
    loadJSON("data/status.json"), loadJSON("data/alerts_log.json"),
  ]);
  Object.assign(state, { deals, feed, charters });
  renderMonthChips(); renderDeals(); renderFeed(); renderInfo(status, log); fillDestinations();
}
init();
