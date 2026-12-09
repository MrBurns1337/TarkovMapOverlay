"use strict";
/* Item-Filter mit Fundorten: Item suchen → Spawn-Punkte (Loose Loot) auf der Karte.
   Nutzt globale Objekte aus app.js (api, settings, lmap, current, dataset, showMap, pos, escapeHtml, toast, $). */

const Loot = (() => {
  let data = null;             // {items:{id:name}, withLoot:[id], maps:{nn:{name,pos,idx}}}
  let itemList = [];           // [{id, name}] sortiert, für die Suche (ganzer Katalog)
  let withLoot = new Set();    // Items, die irgendwo als Loose Loot vorkommen
  let selected = null;         // {id, name}
  let layer = null;
  let loading = null;

  async function ensure() {
    if (data) return data;
    if (loading) return loading;
    loading = (async () => {
      const res = await api.load_loot();
      if (res.error) {
        $("#lootCount").textContent = res.error;
        return null;
      }
      data = res;
      withLoot = new Set(data.withLoot || []);
      itemList = Object.entries(data.items)
        .map(([id, name]) => ({ id, name }))
        .sort((a, b) => a.name.localeCompare(b.name, LANG));
      return data;
    })();
    return loading;
  }

  const ICON = (id) => `https://assets.tarkov.dev/${encodeURIComponent(id)}-icon.webp`;

  function mapsWithItem(id) {
    const out = [];
    for (const [nn, m] of Object.entries(data.maps)) {
      const n = (m.idx[id] || []).length;
      if (n) out.push({ nn, name: m.name, count: n });
    }
    return out.sort((a, b) => b.count - a.count);
  }

  function renderList() {
    if (!data) return;
    const q = $("#lootSearch").value.trim().toLowerCase();
    const onlyMap = $("#lootOnlyMap").checked && current;
    const onlyLoot = $("#lootOnlyLoot").checked;
    const curIdx = onlyMap ? (data.maps[current.normalizedName]?.idx || {}) : null;
    let list = itemList;
    if (onlyMap) list = list.filter((it) => curIdx[it.id]);
    else if (onlyLoot) list = list.filter((it) => withLoot.has(it.id));
    if (q) list = list.filter((it) => it.name.toLowerCase().includes(q));
    if (!q && !onlyMap && !onlyLoot) {
      $("#lootList").innerHTML = `<div class="small muted">${t("loot.hint")}</div>`;
      $("#lootCount").textContent = "";
      return;
    }
    const total = list.length;
    list = list.slice(0, 200);
    $("#lootCount").textContent = total ? (total > 200 ? "200 / " + total : "") : t("loot.none");
    $("#lootList").innerHTML = list.map((it) => {
      let sub;
      if (!withLoot.has(it.id)) sub = `<span class="muted">${t("loot.noLoc")}</span>`;
      else {
        const here = (data.maps[current?.normalizedName]?.idx[it.id] || []).length;
        sub = here ? t("loot.here", { n: here }) : t("loot.nMaps", { n: mapsWithItem(it.id).length });
      }
      return `<div class="lrow${selected?.id === it.id ? " on" : ""}${withLoot.has(it.id) ? "" : " noloc"}" data-id="${it.id}">
        <img src="${ICON(it.id)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'">
        <div class="iname"><span>${escapeHtml(it.name)}</span><small>${sub}</small></div>
      </div>`;
    }).join("");
  }

  function selectItem(id) {
    const it = itemList.find((x) => x.id === id);
    if (!it) return;
    selected = it;
    renderSelected();
    renderList();
    renderMarkers();
    // zu einer Karte wechseln, auf der es vorkommt, falls aktuelle keine hat (nur wenn es überhaupt Fundorte gibt)
    if (withLoot.has(id) && current && !(data.maps[current.normalizedName]?.idx[id])) {
      const best = mapsWithItem(id)[0];
      if (best && dataset?.maps.some((m) => m.normalizedName === best.nn)) showMap(best.nn);
    }
  }

  function clearSelection() {
    selected = null;
    renderSelected();
    renderList();
    renderMarkers();
  }

  function renderSelected() {
    const box = $("#lootSelected");
    if (!selected) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    let info;
    if (!withLoot.has(selected.id)) {
      info = t("loot.noLocSel");
    } else {
      const here = (data.maps[current?.normalizedName]?.idx[selected.id] || []).length;
      const maps = mapsWithItem(selected.id);
      info = here
        ? t("loot.onThisMap", { n: here })
        : t("loot.notHere", { maps: maps.slice(0, 6).map((m) => escapeHtml(m.name)).join(", ") || "–" });
    }
    box.innerHTML = `
      <img src="${ICON(selected.id)}" alt="" onerror="this.style.visibility='hidden'">
      <div class="iname"><b>${escapeHtml(selected.name)}</b><small>${info}</small></div>
      <button id="lootClear" class="chip plain">${t("loot.clear")}</button>`;
    $("#lootClear").addEventListener("click", clearSelection);
  }

  // Marker auf der Karte (gold); wird bei Kartenwechsel neu gezeichnet
  function renderMarkers() {
    if (layer) {
      layer.remove();
      layer = null;
    }
    if (!lmap || !current || !selected || !data) return;
    const m = data.maps[current.normalizedName];
    const idxs = m?.idx[selected.id];
    if (!idxs || !idxs.length) return;
    layer = L.layerGroup();
    const tip = t("loot.marker", { name: escapeHtml(selected.name) });
    for (const i of idxs) {
      const p = m.pos[i];   // [x, z, y]
      if (window.onActiveFloor && !onActiveFloor(p[0], p[2], p[1])) continue;   // nur aktuelle Ebene
      const icon = L.divIcon({
        className: "loot-icon",
        html: `<div class="ldot"></div>`,
        iconSize: [12, 12],
        iconAnchor: [6, 6],
      });
      L.marker(pos({ x: p[0], z: p[1] }), { icon, keyboard: false, zIndexOffset: 300 })
        .bindTooltip(tip, { direction: "top", offset: [0, -6] })
        .addTo(layer);
    }
    layer.addTo(lmap);
  }

  function onMapChanged() {
    renderSelected();
    renderMarkers();
    if (!$("#tabLoot").hidden) renderList();
  }

  function onShow() {
    ensure().then(() => {
      renderSelected();
      renderList();
    });
  }

  function relabel() {
    if (!data) return;
    itemList.sort((a, b) => a.name.localeCompare(b.name, LANG));
    renderSelected();
    renderList();
  }

  async function reload() {
    data = null;
    loading = null;
    selected = null;
    renderMarkers();
    if (!$("#tabLoot").hidden) onShow();
  }

  function init() {
    $("#lootSearch").addEventListener("input", renderList);
    $("#lootOnlyMap").addEventListener("change", renderList);
    $("#lootOnlyLoot").addEventListener("change", renderList);
    $("#lootList").addEventListener("click", (e) => {
      const row = e.target.closest(".lrow");
      if (row) selectItem(row.dataset.id);
    });
  }

  return { init, onShow, onMapChanged, renderMarkers, relabel, reload };
})();
window.Loot = Loot;
