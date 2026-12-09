"use strict";
/* Andockbare Seitenleiste: Quests (☑ erledigt abhaken, ★ angenommen/verfolgt, Ziele auf der Karte),
   benötigte Items und Abgleich mit den Spiel-Logs.
   Nutzt die globalen Objekte aus app.js (api, settings, lmap, current, dataset, showMap, pos, escapeHtml, toast). */

const Quests = (() => {
  let qdata = null;            // {tasks, traders}
  let byId = new Map();
  let traders = new Map();
  let progress = { status: {}, manual: {}, level: 1, faction: "Any" };
  let expanded = new Set();
  let questLayer = null;
  let loading = null;
  let lastLogStatus = null;

  const P = () => settings.panel;
  const status = (id) => progress.status[id];
  const isDone = (id) => status(id) === "done";
  const isActive = (id) => status(id) === "active";
  const objDone = (oid) => !!(progress.obj && progress.obj[oid]);   // einzelner Quest-Schritt abgehakt

  function saveProgress() { api.save_progress(progress); }
  function savePanel() { api.save_settings({ panel: settings.panel }); }

  function unlocked(t) {
    return t.requires.every(isDone) && t.minLevel <= (progress.level || 1);
  }

  // einzelnen Zwischenschritt abhaken / wieder öffnen (abgehakte verschwinden von der Karte)
  function toggleObj(oid) {
    progress.obj = progress.obj || {};
    if (progress.obj[oid]) delete progress.obj[oid];
    else progress.obj[oid] = true;
    saveProgress();
    render();
    renderMarkers();
  }
  function taskMaps(t) {
    const s = new Set();
    if (t.map) s.add(t.map);
    for (const o of t.objectives) {
      o.maps.forEach((m) => s.add(m));
      o.zones.forEach((z) => s.add(z.map));
      o.locations.forEach((l) => s.add(l.map));
    }
    return s;
  }
  const mapName = (id) => dataset?.maps.find((m) => m.id === id)?.name;

  // ---------- Laden ----------
  async function load(force = false) {
    if (loading && !force) return loading;
    $("#qCount").textContent = t("q.loading");
    loading = (async () => {
      const res = await api.load_quests(force);
      if (res.error) {
        $("#qCount").textContent = res.error;
        return;
      }
      qdata = res;
      byId = new Map(res.tasks.map((x) => [x.id, x]));
      traders = new Map(res.traders.map((x) => [x.id, x]));
      buildTraderSelect();
      render();
      renderMarkers();
    })();
    return loading;
  }

  function buildTraderSelect() {
    const sel = $("#qTrader");
    sel.innerHTML = "";
    const all = document.createElement("option");
    all.value = "";
    all.textContent = t("q.allTraders");
    sel.appendChild(all);
    if (!qdata) return;
    const used = new Set(qdata.tasks.map((x) => x.trader));
    for (const tr of qdata.traders.filter((x) => used.has(x.id))) {
      const o = document.createElement("option");
      o.value = tr.id;
      o.textContent = tr.name;
      sel.appendChild(o);
    }
    sel.value = P().trader || "";
  }

  // ---------- Status ändern (vom Nutzer) ----------
  function setStatus(id, value) {
    if (value) progress.status[id] = value;
    else delete progress.status[id];
    // merken, damit ein späterer kompletter Log-Abgleich die Änderung nicht überschreibt
    progress.manual = progress.manual || {};
    progress.manual[id] = value || null;
    if (value === "done") {
      const stack = [...(byId.get(id)?.requires || [])];   // Vorgänger sind dann auch erledigt
      while (stack.length) {
        const r = stack.pop();
        if (!isDone(r)) {
          progress.status[r] = "done";
          stack.push(...(byId.get(r)?.requires || []));
        }
      }
    }
    saveProgress();
    render();
    renderMarkers();
  }

  // ---------- Quest-Liste ----------
  function filtered() {
    if (!qdata) return [];
    const q = $("#qSearch").value.trim().toLowerCase();
    const f = P().filter;
    const onlyMap = P().onlyMap && current;
    return qdata.tasks.filter((x) => {
      if (P().trader && x.trader !== P().trader) return false;
      const done = isDone(x.id);
      if (f === "available" && (done || isActive(x.id) || !unlocked(x))) return false;
      if (f === "active" && !isActive(x.id)) return false;
      if (f === "open" && done) return false;
      if (f === "done" && !done) return false;
      if (onlyMap && !taskMaps(x).has(current.id)) return false;
      if (q && !x.name.toLowerCase().includes(q) &&
          !x.objectives.some((o) => o.text.toLowerCase().includes(q))) return false;
      return true;
    }).sort((a, b) =>
      (isActive(b.id) - isActive(a.id)) || (isDone(a.id) - isDone(b.id)) ||
      (a.minLevel - b.minLevel) || a.name.localeCompare(b.name, LANG));
  }

  function objectiveHtml(task, o) {
    const where = [];
    const maps = new Set([...o.maps, ...o.zones.map((z) => z.map), ...o.locations.map((l) => l.map)]);
    for (const m of maps) {
      const n = mapName(m);
      if (!n) continue;
      const hasPos = o.zones.some((z) => z.map === m) || o.locations.some((l) => l.map === m);
      where.push(hasPos
        ? `<span class="goto" data-task="${task.id}" data-obj="${o.id}" data-map="${m}">${escapeHtml(n)} ⌖</span>`
        : escapeHtml(n));
    }
    let text = escapeHtml(o.text || o.type);
    if (o.items && o.items.length && !o.text) text = o.items.map((i) => escapeHtml(i.name)).join(", ");
    const fir = o.fir ? ' <span class="fir">FiR</span>' : "";
    const done = objDone(o.id);
    return `<li class="${o.optional ? "opt" : ""}${done ? " obj-done" : ""}">` +
      `<button class="obj-check${done ? " on" : ""}" data-act="obj" data-obj="${o.id}" title="${t("q.objTip")}">✓</button>` +
      `<span class="obj-text">${text}${fir}${where.length ? ` <span class="where">– ${where.join(", ")}</span>` : ""}</span></li>`;
  }

  function questHtml(task) {
    const tr = traders.get(task.trader);
    const st = status(task.id);
    const locked = !st && !unlocked(task);
    const cls = ["quest", st || "", locked ? "locked" : ""].join(" ");
    const badges = [
      `<span class="badge">Lv ${task.minLevel}</span>`,
      task.kappa ? `<span class="badge kappa" title="${t("q.kappa")}">K</span>` : "",
      task.lightkeeper ? `<span class="badge lk" title="${t("q.lk")}">LK</span>` : "",
      task.faction !== "Any" ? `<span class="badge">${task.faction}</span>` : "",
    ].join("");
    let body = "";
    if (expanded.has(task.id)) {
      const missing = task.requires.filter((r) => !isDone(r)).map((r) => byId.get(r)?.name).filter(Boolean);
      body = `<div class="qbody">
        ${missing.length && !st ? `<div class="req">${t("q.needFirst", { v: missing.map(escapeHtml).join(", ") })}</div>` : ""}
        ${task.minLevel > progress.level && !st ? `<div class="req">${t("q.needLevel", { v: task.minLevel })}</div>` : ""}
        <ul>${task.objectives.map((o) => objectiveHtml(task, o)).join("")}</ul>
        <div class="actions">
          ${isDone(task.id) ? "" : `<button data-act="track">${isActive(task.id) ? t("q.untrack") : t("q.track")}</button>`}
          <button data-act="done">${isDone(task.id) ? t("q.reopen") : t("q.markDone") + " ✓"}</button>
          ${task.wiki ? `<button data-act="wiki">${t("q.wiki")}</button>` : ""}
        </div>
      </div>`;
    }
    return `<div class="${cls}" data-id="${task.id}">
      <div class="qhead">
        <button class="check-btn" data-act="done" title="${t("q.checkTip")}">✓</button>
        <button class="star" data-act="track" title="${t("q.starTip")}">${isActive(task.id) ? "★" : "☆"}</button>
        ${tr?.image ? `<img class="trader" src="${escapeHtml(tr.image)}" alt="" loading="lazy">` : ""}
        <div class="qname"><b>${escapeHtml(task.name)}</b><small>${escapeHtml(tr?.name || "")}</small></div>
        ${badges}
      </div>${body}</div>`;
  }

  function counts() {
    const vals = Object.entries(progress.status).filter(([id]) => !qdata || byId.has(id)).map(([, v]) => v);
    return { done: vals.filter((v) => v === "done").length, active: vals.filter((v) => v === "active").length };
  }

  function render() {
    if (!qdata) return;
    const list = filtered();
    const c = counts();
    $("#qCount").textContent = t("q.count", { n: list.length, a: c.active, d: c.done, total: qdata.tasks.length });
    $("#qList").innerHTML = list.length ? list.map(questHtml).join("") : `<div class="small muted">${t("q.empty")}</div>`;
    if (P().tab === "items") renderItems();
  }

  // ---------- Items-Tab ----------
  function renderItems() {
    if (!qdata) return;
    const scope = $("#iScope").value;
    const firOnly = $("#iFir").checked;
    const agg = new Map();
    for (const task of qdata.tasks) {
      if (isDone(task.id)) continue;
      if (scope === "active" && !isActive(task.id)) continue;
      for (const o of task.objectives) {
        if (!["giveItem", "plantItem"].includes(o.type) || !o.items || o.items.length !== 1) continue;
        if (firOnly && !o.fir) continue;
        const it = o.items[0];
        const key = it.id + (o.fir ? ":fir" : "");
        const e = agg.get(key) || { item: it, fir: o.fir, count: 0, quests: new Set() };
        e.count += o.count || 1;
        e.quests.add(task.name);
        agg.set(key, e);
      }
    }
    const rows = [...agg.values()].sort((a, b) => b.count - a.count || a.item.name.localeCompare(b.item.name, LANG));
    $("#iList").innerHTML = rows.length ? rows.map((e) => `
      <div class="irow">
        <img src="https://assets.tarkov.dev/${encodeURIComponent(e.item.id)}-icon.webp" alt="" loading="lazy">
        <div class="iname">${escapeHtml(e.item.name)} ${e.fir ? '<span class="fir">FiR</span>' : ""}
          <small title="${escapeHtml([...e.quests].join(", "))}">${escapeHtml([...e.quests].join(", "))}</small></div>
        <span class="icount">×${e.count}</span>
      </div>`).join("")
      : `<div class="small muted">${scope === "active" ? t("i.emptyActive") : t("i.empty")}</div>`;
  }

  // ---------- Questziele auf der Karte (nur angenommene Quests) ----------
  function renderMarkers() {
    if (window.releasePlayer) window.releasePlayer();   // falls ein Marker im Hover entfernt wird, Standort wieder zeigen
    if (questLayer) {
      questLayer.remove();
      questLayer = null;
    }
    if (!lmap || !current || !qdata || !settings.filters.quests) return;
    questLayer = L.layerGroup();
    for (const id of Object.keys(progress.status)) {
      if (!isActive(id)) continue;
      const task = byId.get(id);
      if (!task) continue;
      for (const o of task.objectives) {
        if (objDone(o.id)) continue;   // abgehakte Zwischenschritte nicht mehr auf der Karte zeigen
        const tip = `<b>${escapeHtml(task.name)}</b><br>${escapeHtml(o.text || o.type)}<br><span class="muted">${t("q.clickDone")}</span>`;
        const floorOk = (p) => !window.onActiveFloor || onActiveFloor(p.x, p.y, p.z);
        for (const z of o.zones) {
          if (z.map !== current.id || !floorOk(z.position)) continue;
          if (z.outline.length > 2) {
            L.polygon(z.outline.map(pos), { color: "#c77dff", weight: 1, fillOpacity: 0.18, interactive: false })
              .addTo(questLayer);
          }
          questMarker(z.position, task.name, tip, false, o.id).addTo(questLayer);
        }
        for (const loc of o.locations) {
          if (loc.map !== current.id) continue;
          loc.positions.forEach((p) => floorOk(p) && questMarker(p, o.items?.[0]?.name || task.name, tip, true, o.id).addTo(questLayer));
        }
      }
    }
    questLayer.addTo(lmap);
  }

  function questMarker(p, label, tip, isItem, objId) {
    const icon = L.divIcon({
      className: `q-icon${isItem ? " qitem" : ""}`,
      html: `<div class="qdot"></div><span class="lbl">${escapeHtml(label)}</span>`,
      iconSize: [12, 12],
      iconAnchor: [6, 6],
    });
    const m = L.marker(pos(p), { icon, keyboard: false, riseOnHover: true, zIndexOffset: 200 })
      .bindTooltip(tip, { direction: "top", offset: [0, -8] });
    // Liegt der Standort-Marker über dieser Quest, beim Überfahren kurz ausblenden
    m.on("mouseover", () => window.suppressPlayerNear && window.suppressPlayerNear(m.getLatLng()));
    m.on("mouseout", () => window.releasePlayer && window.releasePlayer());
    if (objId) {
      // Klick auf den Marker hakt diesen Schritt ab -> verschwindet von der Karte
      m.on("click", () => { toggleObj(objId); toast(t("q.stepDone"), 2500); });
    }
    return m;
  }

  async function gotoObjective(taskId, objId, mapId) {
    const o = byId.get(taskId)?.objectives.find((x) => x.id === objId);
    if (!o) return;
    if (!isActive(taskId) && !isDone(taskId)) setStatus(taskId, "active");
    if (!settings.filters.quests) {
      settings.filters.quests = true;
      save({ filters: settings.filters });
      syncChips();
    }
    if (!current || current.id !== mapId) {
      const m = dataset?.maps.find((x) => x.id === mapId);
      if (!m) return;
      await showMap(m.normalizedName);
    }
    const pts = [...o.zones.filter((z) => z.map === mapId).map((z) => z.position),
                 ...o.locations.filter((l) => l.map === mapId).flatMap((l) => l.positions)];
    if (!pts.length || !lmap) return;
    lmap.flyToBounds(L.latLngBounds(pts.map(pos)).pad(0.6), { maxZoom: lmap.getMinZoom() + 3.5, duration: 0.5 });
  }

  // ---------- Seitenleiste öffnen/schließen (Fenster wächst nach rechts) ----------
  async function setPanelOpen(open, resizeWindow = true) {
    const w = P().width || 340;
    if (resizeWindow && open !== !$("#panel").hidden) {
      const size = await api.get_size();
      if (open) await api.resize(size.width + w, size.height);
      $("#panel").hidden = !open;
      if (!open) await api.resize(size.width - w, size.height);
    } else {
      $("#panel").hidden = !open;
    }
    P().open = open;
    savePanel();
    $("#btnPanel").classList.toggle("on", open);
    $("#panelArrow").textContent = open ? "◂" : "▸";
    if (open && !qdata) load();
    setTimeout(() => lmap && lmap.invalidateSize(), 80);
  }

  function togglePanel() {
    setPanelOpen($("#panel").hidden);
  }

  function setTab(tab) {
    P().tab = tab;
    savePanel();
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
    $("#tabQuests").hidden = tab !== "quests";
    $("#tabItems").hidden = tab !== "items";
    $("#tabLoot").hidden = tab !== "loot";
    $("#tabSettings").hidden = tab !== "settings";
    if (tab === "items") renderItems();
    if (tab === "loot" && window.Loot) Loot.onShow();
    if (tab === "settings" && window.SettingsTab) SettingsTab.refresh();
  }

  // ---------- Spiel-Logs ----------
  function showLogStatus(st, extra) {
    lastLogStatus = st;
    const el = $("#logState");
    $("#logAuto").checked = !!st.sync;
    $("#logMap").checked = !!st.autoMap;
    if (!st.path) {
      el.className = "logstate bad";
      el.textContent = st.error || t("log.notFound");
      el.title = "";
      return;
    }
    const when = st.lastSync
      ? new Date(st.lastSync * 1000).toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit" }) : "–";
    el.className = st.error ? "logstate bad" : "logstate ok";
    el.textContent = (st.error ? st.error : t("log.ok", { t: when })) + (extra ? " · " + extra : "");
    el.title = st.path;
  }

  function countsText() {
    const c = counts();
    return t("log.counts", { d: c.done, a: c.active });
  }

  function onLogSync(payload) {
    if (payload.progress) {
      progress = payload.progress;
      render();
      renderMarkers();
    }
    const s = payload.summary || {};
    if (s.reset) toast(t("log.reset"), 7000);
    if (payload.initial || payload.manual) {
      api.logs_status().then((st) => showLogStatus(st, countsText()));
      return;
    }
    // Live-Ereignis aus dem laufenden Spiel
    const lines = [];
    (s.done || []).forEach((n) => lines.push(t("log.done", { v: n })));
    (s.started || []).forEach((n) => lines.push(t("log.started", { v: n })));
    (s.failed || []).forEach((n) => lines.push(t("log.failed", { v: n })));
    if (lines.length) toast(lines.join("\n"), 7000);
    api.logs_status().then((st) => showLogStatus(st, countsText()));
  }

  async function logSyncNow() {
    $("#logState").textContent = t("log.syncing");
    await load(true);                     // Quest-Daten frisch von tarkov.dev holen (neue Quests nach Patch)
    const res = await api.logs_sync(true);
    if (res.error) return showLogStatus(res);
    onLogSync({ ...res, manual: true });
  }

  async function logChooseDir() {
    const res = await api.logs_choose();
    if (res.cancelled) return res;
    if (res.error) {
      showLogStatus(res);
      return res;
    }
    onLogSync({ ...res, manual: true });
    return res;
  }

  // ---------- Neu laden (Sprache/Modus geändert) ----------
  async function reloadAll() {
    progress = await api.get_progress();
    $("#qLevel").value = progress.level || 1;
    qdata = null;
    loading = null;
    await load(true);
  }

  function relabel() {
    buildTraderSelect();
    render();
    if (lastLogStatus) showLogStatus(lastLogStatus, countsText());
  }

  // ---------- Start ----------
  async function init() {
    progress = await api.get_progress();
    document.documentElement.style.setProperty("--panel-w", (P().width || 340) + "px");
    $("#qFilter").value = P().filter;
    $("#qOnlyMap").checked = !!P().onlyMap;
    $("#qLevel").value = progress.level || 1;
    buildTraderSelect();
    setTab(P().tab || "quests");
    setPanelOpen(!!P().open, false);   // Fenstergröße ist schon inkl. Leiste gespeichert

    $("#btnPanel").addEventListener("click", togglePanel);
    $("#btnPanelClose").addEventListener("click", () => setPanelOpen(false));
    document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
    $("#qSearch").addEventListener("input", render);
    $("#qFilter").addEventListener("change", (e) => { P().filter = e.target.value; savePanel(); render(); });
    $("#qTrader").addEventListener("change", (e) => { P().trader = e.target.value; savePanel(); render(); });
    $("#qOnlyMap").addEventListener("change", (e) => { P().onlyMap = e.target.checked; savePanel(); render(); });
    $("#qLevel").addEventListener("change", (e) => {
      progress.level = Math.max(1, Math.min(79, parseInt(e.target.value, 10) || 1));
      e.target.value = progress.level;
      saveProgress();
      render();
    });
    $("#iScope").addEventListener("change", renderItems);
    $("#iFir").addEventListener("change", renderItems);

    $("#qList").addEventListener("click", (e) => {
      const goto = e.target.closest(".goto");
      if (goto) {
        gotoObjective(goto.dataset.task, goto.dataset.obj, goto.dataset.map);
        return;
      }
      const card = e.target.closest(".quest");
      if (!card) return;
      const id = card.dataset.id;
      const actEl = e.target.closest("[data-act]");
      const act = actEl?.dataset.act;
      if (act === "obj") { toggleObj(actEl.dataset.obj); return; }
      if (act === "track") {
        if (!isDone(id)) setStatus(id, isActive(id) ? null : "active");
      } else if (act === "done") setStatus(id, isDone(id) ? null : "done");
      else if (act === "wiki") api.open_url(byId.get(id)?.wiki);
      else if (e.target.closest(".qhead")) {
        expanded.has(id) ? expanded.delete(id) : expanded.add(id);
        render();
      }
    });

    $("#btnLogSync").addEventListener("click", logSyncNow);
    $("#btnLogDir").addEventListener("click", logChooseDir);
    $("#logAuto").addEventListener("change", async (e) => showLogStatus(await api.logs_set({ sync: e.target.checked })));
    $("#logMap").addEventListener("change", async (e) => showLogStatus(await api.logs_set({ autoMap: e.target.checked })));
    api.logs_status().then((st) => showLogStatus(st));

    load();
  }

  function onMapChanged() {
    if (qdata) render();   // Kartennamen in den Zielen / Filter „Diese Karte“ aktualisieren
    renderMarkers();
  }

  return {
    init, load, render, renderMarkers, onMapChanged, togglePanel, onLogSync, setTab, setPanelOpen,
    reloadAll, relabel, logSyncNow, logChooseDir, showLogStatus,
    setProgress(p) { progress = p; render(); renderMarkers(); },
  };
})();
window.Quests = Quests;
