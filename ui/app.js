"use strict";

const $ = (s) => document.querySelector(s);
const factionLabel = (kind) => t("faction." + kind);
const COLORS = { pmc: "#00e599", scav: "#ff7800", shared: "#00e4e5", transit: "#e5e200" };

let api = null;
let settings = null;
let dataset = null;
let current = null;          // aktuelle Karte (Daten)
let lmap = null;             // Leaflet-Karte
let svgEl = null;            // aktuelles SVG
let markers = [];            // {kind, data, marker, outline}
let loadToken = 0;

// ---------- Koordinaten (gleiches Verfahren wie tarkov.dev) ----------
function applyRotation(latLng, rotation) {
  if (!latLng.lng && !latLng.lat) return L.latLng(0, 0);
  if (!rotation) return latLng;
  const a = (rotation * Math.PI) / 180;
  const c = Math.cos(a), s = Math.sin(a);
  const { lng: x, lat: y } = latLng;
  return L.latLng(x * s + y * c, x * c - y * s);
}

function getCRS(m) {
  let sx = 1, sy = 1, mx = 0, my = 0;
  if (m.transform) {
    sx = m.transform[0];
    sy = m.transform[2] * -1;
    mx = m.transform[1];
    my = m.transform[3];
  }
  return L.extend({}, L.CRS.Simple, {
    transformation: new L.Transformation(sx, mx, sy, my),
    projection: L.extend({}, L.Projection.LonLat, {
      project: (ll) => L.Projection.LonLat.project(applyRotation(ll, m.coordinateRotation)),
      unproject: (p) => applyRotation(L.Projection.LonLat.unproject(p), m.coordinateRotation * -1),
    }),
  });
}

const pos = (p) => [p.z, p.x];
const toBounds = (b) => (b ? L.latLngBounds([b[0][1], b[0][0]], [b[1][1], b[1][0]]) : undefined);

// ---------- UI-Helfer ----------
function showMessage(text) {
  const el = $("#message");
  el.textContent = text || "";
  el.hidden = !text;
}

function setStatus(text, warn = false) {
  const el = $("#status");
  el.textContent = text;
  el.classList.toggle("warn", warn);
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function save(partial) {
  api.save_settings(partial);
}

function syncChips() {
  document.querySelectorAll(".chip[data-filter]").forEach((b) => b.classList.toggle("on", !!settings.filters[b.dataset.filter]));
  document.body.classList.toggle("no-labels", !settings.filters.labels);
}

function setClickThroughUi(on) {
  $("#btnClick").classList.toggle("on", on);
  const hk = settings.hotkeys.click_through;
  $("#clickBadge").textContent = t("click.badge", { k: hk });
  $("#clickBadge").hidden = !on;
}

// ---------- Karte ----------
function buildMapSelect() {
  const sel = $("#mapSelect");
  sel.innerHTML = "";
  const sorted = [...dataset.maps].sort((a, b) => a.name.localeCompare(b.name, LANG));
  for (const m of sorted) {
    const o = document.createElement("option");
    o.value = m.normalizedName;
    o.textContent = m.name;
    sel.appendChild(o);
  }
}

// Satellit (Kacheln) oder abstrakte SVG-Karte?
function useTiles(m) {
  if (!m.svgPath) return true;
  return !!(m.tilePath && settings.satellite);
}

function buildLayerSelect(m) {
  const sel = $("#layerSelect");
  sel.innerHTML = "";
  const tiles = useTiles(m);
  const layers = m.layers.filter((l) => (tiles ? l.tilePath : l.svgLayer));
  if (!layers.length) {
    sel.hidden = true;
    return;
  }
  const all = document.createElement("option");
  all.value = "all";
  all.textContent = t("app.allLayers");
  sel.appendChild(all);
  const base = document.createElement("option");
  base.value = "";
  base.textContent = t("app.mainLayer");
  sel.appendChild(base);
  layers.forEach((l) => {
    const o = document.createElement("option");
    o.value = tiles ? l.tilePath : l.svgLayer;
    o.textContent = l.name;
    sel.appendChild(o);
  });
  sel.hidden = false;
}

let layerTile = null;
let baseTile = null;
function applyLayer(value) {
  // Einzel-Ebene gewählt? ("Alle Ebenen"/"Hauptebene" zeigen weiter das Basisbild)
  const isFloor = !!value && value !== "all";
  if (layerTile) {
    layerTile.remove();
    layerTile = null;
  }
  if (useTiles(current)) {
    // Bei einer Einzel-Ebene das Basisbild ausblenden und nur die Ebene zeigen
    if (baseTile) {
      if (isFloor) baseTile.remove();
      else if (!lmap.hasLayer(baseTile)) baseTile.addTo(lmap).bringToBack();
    }
    if (isFloor) {
      layerTile = L.tileLayer(value, {
        tileSize: current.tileSize, bounds: toBounds(current.bounds),
        maxNativeZoom: current.maxZoom, maxZoom: lmap.getMaxZoom(),
      }).addTo(lmap);
    }
    return;
  }
  if (!svgEl || !svgEl.children[0]) return;
  for (const g of svgEl.children[0].children) {
    if (g.nodeName !== "g" || !g.id) continue;
    if (g.classList.contains("base-layer")) {
      g.classList.toggle("hidden-layer", isFloor);   // Basis nur bei Einzel-Ebene ausblenden
    } else {
      g.classList.toggle("hidden-layer", g.id !== value);
    }
  }
}

// Passende Ebene (Stockwerk) zur Spielerhoehe finden -> Optionswert des aktuellen Modus, sonst null (= Basis)
function layerForHeight(m, x, y, z) {
  if (y == null || !m.layers || !m.layers.length) return null;
  const tiles = useTiles(m);
  let best = null, bestScore = Infinity;
  for (const l of m.layers) {
    const value = tiles ? l.tilePath : l.svgLayer;
    if (!value) continue;
    for (const e of l.extents || []) {
      const lo = e.h[0], hi = e.h[1];
      if (y < lo || y > hi) continue;
      const boxed = e.b && e.b.length;
      if (boxed && !e.b.some((b) => x >= b[0] && x <= b[2] && z >= b[1] && z <= b[3])) continue;
      const score = (boxed ? 0 : 1e6) + (hi - lo);   // genaue (begrenzte) Treffer bevorzugen, dann schmalster Bereich
      if (score < bestScore) { bestScore = score; best = value; }
    }
  }
  return best;
}

// Gehört ein Punkt zur gerade gewählten Ebene? (Dropdown "Alle Ebenen" = alles zeigen)
function onActiveFloor(x, y, z) {
  if (!current || !current.layers || !current.layers.length) return true;   // Karte ohne Ebenen
  const sel = $("#layerSelect");
  if (sel.hidden) return true;
  const v = sel.value;
  if (v === "all" || v == null) return true;           // alle Ebenen
  if (y == null) return true;                           // ohne Höhe nicht ausblenden
  return (layerForHeight(current, x, y, z) || "") === v;
}

// Ebene umschalten (und Auswahlfeld aktualisieren); gibt den Ebenennamen zurueck, wenn gewechselt wurde
function switchFloor(value) {
  const sel = $("#layerSelect");
  if (sel.hidden) return null;
  value = value || "";
  if (![...sel.options].some((o) => o.value === value)) value = "";
  if (sel.value === value) return null;
  sel.value = value;
  applyLayer(value);
  applyFilters();   // Marker auf die neue Ebene filtern (falls "Ebenen trennen" an)
  const opt = [...sel.options].find((o) => o.value === value);
  return opt ? opt.textContent : null;
}

async function showMap(normalizedName) {
  const m = dataset.maps.find((x) => x.normalizedName === normalizedName) || dataset.maps[0];
  if (!m) return;
  const token = ++loadToken;
  current = m;
  $("#mapSelect").value = m.normalizedName;
  buildLayerSelect(m);
  save({ map: m.normalizedName });

  if (lmap) {
    lmap.remove();
    lmap = null;
  }
  markers = [];
  svgEl = null;
  layerTile = null;
  baseTile = null;
  const btnStyle = $("#btnStyle");
  btnStyle.hidden = !(m.svgPath && m.tilePath);
  btnStyle.classList.toggle("on", useTiles(m));

  const bounds = toBounds(m.bounds);
  lmap = L.map("map", {
    crs: getCRS(m),
    zoomSnap: 0.1,
    zoomDelta: 0.5,
    wheelPxPerZoomLevel: 120,
    attributionControl: false,
    maxBoundsViscosity: 0.8,
  });
  lmap.fitBounds(bounds);
  lmap.setMinZoom(lmap.getZoom() - 1);
  lmap.setMaxZoom(Math.max(m.maxZoom, lmap.getZoom() + 4));
  lmap.setMaxBounds(bounds.pad(0.5));

  addMarkers(m);
  updateInfo(m);
  renderPlayer();
  if (window.Quests) Quests.onMapChanged();
  if (window.Loot) Loot.onMapChanged();

  if (useTiles(m)) {
    baseTile = L.tileLayer(m.tilePath, {
      tileSize: m.tileSize, bounds, maxNativeZoom: m.maxZoom, maxZoom: lmap.getMaxZoom(),
    }).addTo(lmap).bringToBack();
    applyLayer($("#layerSelect").value);   // ggf. direkt auf aktive Ebene umstellen
    showMessage("");
    return;
  }

  showMessage(t("map.loading"));
  const res = await api.get_svg(m.svgPath);
  if (token !== loadToken) return;
  if (res.error) {
    showMessage(res.error + "\n\n" + t("map.fallback"));
    setTimeout(() => token === loadToken && showMessage(""), 4000);
    return;
  }
  svgEl = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svgEl.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  svgEl.innerHTML = res.svg;
  const inner = svgEl.children[0];
  if (inner) {
    svgEl.setAttribute("viewBox", inner.getAttribute("viewBox"));
    for (const g of inner.children) {
      if (g.nodeName !== "g" || !g.id) continue;
      if (g.id === m.svgLayer || g.dataset.keepWithGroup === m.svgLayer) g.classList.add("base-layer");
      else g.classList.add("hidden-layer");
    }
  }
  L.svgOverlay(svgEl, toBounds(m.svgBounds) || bounds, { interactive: false }).addTo(lmap).bringToBack();
  showMessage("");
}

function exitNeeds(d) {
  // Markierung nur für Exits mit echter Voraussetzung: Item abgeben (⚿) oder Gebühr zahlen (💰).
  // Standard-Exits bleiben ohne Markierung.
  return (d.reqItem ? "⚿" : "") + (d.fee ? "💰" : "");
}

function feeText(f) {
  return f.count.toLocaleString(LOCALE()) + " " + f.cur;
}

function tooltipHtml(kind, d) {
  let html = `<b>${escapeHtml(d.name)}</b><br><span class="muted">${factionLabel(kind)}</span>`;
  if (kind === "transit" && d.target) html += `<br>${t("map.target", { v: escapeHtml(d.target) })}`;
  if (d.reqItem) html += `<br>⚿ ${t("map.reqItem", { v: (d.reqItem.count > 1 ? d.reqItem.count + "× " : "") + escapeHtml(d.reqItem.name) })}`;
  if (d.fee) html += `<br>💰 ${t("map.fee", { v: feeText(d.fee) })}`;
  return html;
}

function makeMarker(kind, d) {
  const needs = exitNeeds(d);
  const icon = L.divIcon({
    className: `ex-icon ${kind}${needs ? " needs" : ""}`,
    html: `<div class="dot ${kind}"></div><span class="lbl">${escapeHtml(d.name)}${needs ? ` <span class="exneed">${needs}</span>` : ""}</span>`,
    iconSize: [14, 14],
    iconAnchor: [7, 7],
  });
  const marker = L.marker(pos(d.position), { icon, riseOnHover: true, keyboard: false });
  marker.bindTooltip(tooltipHtml(kind, d), { direction: "top", offset: [0, -8] });
  let outline = null;
  if (d.outline && d.outline.length > 2) {
    outline = L.polygon(d.outline.map(pos), {
      color: COLORS[kind], weight: 1, fillOpacity: 0.2, interactive: false,
    });
  }
  return { kind, data: d, marker, outline };
}

function addMarkers(m) {
  for (const e of m.extracts) markers.push(makeMarker(e.faction in COLORS ? e.faction : "shared", e));
  for (const t of m.transits) markers.push(makeMarker("transit", t));
  applyFilters();
}

function applyFilters() {
  if (!lmap) return;
  if (window.Quests) Quests.renderMarkers();
  if (window.Loot) Loot.renderMarkers();
  for (const mk of markers) {
    const d = mk.data.position;
    const show = !!settings.filters[mk.kind] && onActiveFloor(d.x, d.y, d.z);
    for (const layer of [mk.marker, mk.outline]) {
      if (!layer) continue;
      if (show && !lmap.hasLayer(layer)) layer.addTo(lmap);
      if (!show && lmap.hasLayer(layer)) layer.remove();
    }
  }
}

function focusMarker(mk) {
  if (!settings.filters[mk.kind]) {
    settings.filters[mk.kind] = true;
    save({ filters: settings.filters });
    syncChips();
    applyFilters();
  }
  lmap.flyTo(mk.marker.getLatLng(), Math.max(lmap.getZoom(), lmap.getMinZoom() + 2.5), { duration: 0.5 });
  const el = mk.marker.getElement();
  if (el) {
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
  }
}

function updateInfo(m) {
  const parts = [];
  if (m.raidDuration) parts.push(t("info.raid", { v: m.raidDuration }));
  if (m.players) parts.push(t("info.players", { v: m.players }));
  parts.push(t("info.extracts", { v: m.extracts.length }));
  $("#info").textContent = parts.join(" · ");
}

function updateStatus() {
  const hk = settings.hotkeys;
  const age = dataset?.fetchedAt
    ? new Date(dataset.fetchedAt * 1000).toLocaleString(LOCALE(), { dateStyle: "short", timeStyle: "short" }) : "–";
  const mode = settings.mode === "pve" ? "PvE" : "PvP";
  let text = [t("status.data", { mode, age }), t("status.toggle", { k: hk.toggle_visible }),
              t("status.click", { k: hk.click_through })].join(" · ");
  let warn = false;
  if (dataset?.stale) { text = t("status.offline") + " · " + text; warn = true; }
  setStatus(text, warn);
}

// ---------- Daten ----------
async function loadData(force = false) {
  showMessage(force ? t("data.reloading") : t("data.loading"));
  const res = await api.load_data(force);
  if (res.error) {
    showMessage(res.error + "\n\n" + t("data.check"));
    setStatus(t("status.noData"), true);
    return;
  }
  dataset = res;
  buildMapSelect();
  updateStatus();
  await showMap(current?.normalizedName || settings.map);
}

// ---------- Fenstergröße per Griff ----------
function initGrip() {
  const grip = $("#grip");
  let start = null, pending = null, raf = 0;
  grip.addEventListener("pointerdown", (e) => {
    grip.setPointerCapture(e.pointerId);
    start = { x: e.screenX, y: e.screenY, w: window.outerWidth, h: window.outerHeight };
  });
  grip.addEventListener("pointermove", (e) => {
    if (!start) return;
    pending = [start.w + e.screenX - start.x, start.h + e.screenY - start.y];
    if (!raf) raf = requestAnimationFrame(() => {
      raf = 0;
      if (pending) api.resize(pending[0], pending[1]);
    });
  });
  const end = () => { start = null; setTimeout(() => lmap && lmap.invalidateSize(), 50); };
  grip.addEventListener("pointerup", end);
  grip.addEventListener("pointercancel", end);
}

// ---------- Eigene Position (aus Tarkov-Screenshot) ----------
let playerPos = null;      // {x, y, z, yaw, time, map}
let playerMarker = null;
let playerSuppressed = false;   // Standort-Marker vorübergehend ausgeblendet (z. B. beim Hover einer Quest darunter)

// Liegt der Standort-Marker (fast) über diesem Punkt, wird er kurz ausgeblendet, damit der Marker darunter sichtbar wird.
window.suppressPlayerNear = (latlng) => {
  if (!lmap || !playerMarker || playerSuppressed) return;
  const a = lmap.latLngToContainerPoint(playerMarker.getLatLng());
  const b = lmap.latLngToContainerPoint(latlng);
  if (a.distanceTo(b) <= 24) {   // ~Radius des Standort-Kreises
    playerMarker.setOpacity(0);
    playerSuppressed = true;
  }
};
window.releasePlayer = () => {
  if (playerSuppressed && playerMarker) playerMarker.setOpacity(1);
  playerSuppressed = false;
};

function renderPlayer() {
  if (playerMarker) {
    playerMarker.remove();
    playerMarker = null;
  }
  playerSuppressed = false;
  if (!lmap || !current || !playerPos || playerPos.map !== current.normalizedName) return;
  const here = L.latLng(pos(playerPos));
  // Blickrichtung: Punkt 100 m voraus (Unity: yaw 0 = +Z, 90 = +X) und beide Punkte projizieren –
  // so stimmt der Pfeil unabhängig von der Kartendrehung. lmap.project rundet nicht (latLngToLayerPoint schon).
  const r = (playerPos.yaw * Math.PI) / 180;
  const ahead = L.latLng(pos({ x: playerPos.x + Math.sin(r) * 100, z: playerPos.z + Math.cos(r) * 100 }));
  const p1 = lmap.project(here, lmap.getZoom()), p2 = lmap.project(ahead, lmap.getZoom());
  const angle = (Math.atan2(p2.y - p1.y, p2.x - p1.x) * 180) / Math.PI + 90;
  const icon = L.divIcon({
    className: "player-icon",
    html: `<svg viewBox="0 0 32 32" width="32" height="32" style="transform: rotate(${angle.toFixed(1)}deg)">
      <circle cx="16" cy="16" r="15" fill="#3fa9ff" fill-opacity="0.18" stroke="#3fa9ff" stroke-opacity="0.6"/>
      <path d="M16 3 L24 25 L16 20 L8 25 Z" fill="#3fa9ff" stroke="#001a33" stroke-width="1.5" stroke-linejoin="round"/>
    </svg>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
  const time = new Date(playerPos.time * 1000).toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit" });
  playerMarker = L.marker(here, { icon, zIndexOffset: 1000, keyboard: false })
    .bindTooltip(t("pos.you", { t: time }), { direction: "top", offset: [0, -14] })
    .addTo(lmap);
}

function onPosition(p) {
  playerPos = { ...p, map: current?.normalizedName };
  renderPlayer();
  if (current && playerPos.map === current.normalizedName) {
    const floor = switchFloor(layerForHeight(current, p.x, p.y, p.z));
    if (floor) toast(t("pos.floor", { name: floor }), 3500);
  }
  if (lmap && settings.position?.follow !== false && playerMarker) {
    lmap.setView(playerMarker.getLatLng(), Math.max(lmap.getZoom(), lmap.getMinZoom() + 2), { animate: true });
  }
  toast(t("pos.updated"), 3000);
}

// ---------- Ereignisse aus Python (Hotkeys) ----------
window.onOverlayEvent = (event, payload) => {
  if (event === "opacity") $("#opacity").value = Math.round(payload * 100);
  if (event === "clickThrough") setClickThroughUi(payload);
  if (event === "togglePanel" && window.Quests) Quests.togglePanel();
  if (event === "logSync" && window.Quests) Quests.onLogSync(payload);
  if (event === "position") onPosition(payload);
  if (event === "posHint") toast(t("pos.windowsHint"), 15000);
  if (event === "autoShotEnabled") {
    toast(t(payload ? "pos.autoOn" : "pos.autoOff"), 4000);
    if (settings.position) settings.position.autoShot = payload;
    const c = $("#sPosAuto"); if (c) c.checked = payload;
  }
  if (event === "raidMap" && dataset) {
    const m = dataset.maps.find((x) => x.scenePath === payload);
    if (m && m.normalizedName !== current?.normalizedName) {
      showMap(m.normalizedName);
      toast(t("raid.detected", { v: m.name }));
    }
  }
};

let toastTimer = 0;
function toast(text, ms = 5000) {
  const el = $("#toast");
  // Mehrere Meldungen kurz hintereinander untereinander anzeigen statt zu überschreiben
  el.textContent = el.hidden ? text : el.textContent + "\n" + text;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), ms);
}

// ---------- Start ----------
async function init() {
  api = window.pywebview.api;
  const state = await api.get_state();
  settings = state.settings;
  LANG = settings.uiLang || "de";
  applyI18n();

  $("#opacity").value = Math.round(settings.opacity * 100);
  syncChips();
  setClickThroughUi(state.clickThrough);

  document.querySelectorAll(".chip[data-filter]").forEach((b) =>
    b.addEventListener("click", () => {
      const f = b.dataset.filter;
      settings.filters[f] = !settings.filters[f];
      save({ filters: settings.filters });
      syncChips();
      applyFilters();
    }));
  $("#mapSelect").addEventListener("change", (e) => showMap(e.target.value));
  $("#btnStyle").addEventListener("click", () => {
    settings.satellite = !settings.satellite;
    save({ satellite: settings.satellite });
    if (current) showMap(current.normalizedName);
  });
  $("#layerSelect").addEventListener("change", (e) => { applyLayer(e.target.value); applyFilters(); });
  $("#opacity").addEventListener("input", (e) => api.set_opacity(e.target.value / 100));
  $("#btnClick").addEventListener("click", async () => setClickThroughUi(await api.set_click_through(true)));
  $("#btnReload").addEventListener("click", () => {
    loadData(true);
    if (window.Quests) Quests.load(true);
  });
  $("#btnHide").addEventListener("click", () => api.hide());
  $("#btnClose").addEventListener("click", () => api.close());
  window.addEventListener("resize", () => lmap && lmap.invalidateSize());
  initGrip();

  // Kurzinfo zum Hotkey-Status
  setTimeout(async () => {
    const st = await api.get_state();
    const errs = Object.values(st.hotkeyErrors || {});
    if (errs.length) setStatus(t("status.hotkey", { v: errs.join("; ") }), true);
  }, 1500);

  await Quests.init();               // Seitenleiste vorbereiten (lädt Quests im Hintergrund)
  if (window.Loot) Loot.init();      // Item-Fundorte
  await SettingsTab.init(state);     // Einstellungen; beim ersten Start mit Willkommen
  await loadData(false);
}

window.addEventListener("pywebviewready", init);
