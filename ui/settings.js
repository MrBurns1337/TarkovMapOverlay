"use strict";
/* Einstellungen-Tab: Sprache, Spielmodus, Log-Ordner, Hotkeys, Fortschritt zurücksetzen, Willkommen beim ersten Start. */

const SettingsTab = (() => {
  const LANG_NAMES = {
    en: "English", de: "Deutsch", ru: "Русский", fr: "Français", es: "Español", it: "Italiano", pl: "Polski",
    cs: "Čeština", hu: "Magyar", tr: "Türkçe", sk: "Slovenčina", ro: "Română", pt: "Português",
    ja: "日本語", ko: "한국어", zh: "中文",
  };
  const HK_ACTIONS = ["toggle_visible", "click_through", "opacity_down", "opacity_up", "toggle_panel", "toggle_autoshot"];
  let state = null;

  async function refresh() {
    $("#sUiLang").value = settings.uiLang;
    $("#sDataLang").value = settings.lang;
    $("#sMode").value = settings.mode;
    $("#sAutoShow").checked = !!settings.autoShow;
    const st = await api.logs_status();
    const el = $("#sLogPath");
    el.textContent = st.path
      ? `${st.custom ? t("s.logsCustom") : t("s.logsAuto")}: ${st.path}`
      : `${t("s.logs")}: ${t("s.logsNone")}`;
    el.classList.toggle("bad", !st.path);
    $("#sAbout").textContent = t("s.aboutText", { v: state.version, c: state.copyright, dir: state.appDir });
    showPosStatus(await api.position_status());
    renderHotkeys();
  }

  function showPosStatus(ps) {
    $("#sPosEnabled").checked = ps.enabled;
    $("#sPosFollow").checked = ps.follow;
    $("#sPosDelete").checked = ps.delete;
    $("#sPosAuto").checked = ps.autoShot;
    $("#sPosAutoStart").checked = ps.autoStart;
    if (document.activeElement !== $("#sPosAutoSec")) $("#sPosAutoSec").value = ps.autoShotSec;
    if (document.activeElement !== $("#sPosKey")) $("#sPosKey").value = ps.key;
    if (document.activeElement !== $("#sPosHold")) $("#sPosHold").value = ps.holdKey || "";
    $("#sPosPath").textContent = t("s.posFolder", { p: ps.path }) + (ps.exists ? "" : " " + t("s.posMissing"));
    settings.position = { ...(settings.position || {}), enabled: ps.enabled, follow: ps.follow,
                          delete: ps.delete, autoShot: ps.autoShot, autoStart: ps.autoStart,
                          autoShotSec: ps.autoShotSec, key: ps.key, holdKey: ps.holdKey };
  }

  function renderHotkeys(errors = {}) {
    const box = $("#sHotkeys");
    box.innerHTML = "";
    for (const a of HK_ACTIONS) {
      const label = document.createElement("span");
      label.textContent = t("s.hk." + a);
      const input = document.createElement("input");
      input.value = settings.hotkeys[a] || "";
      input.dataset.action = a;
      if (errors[a]) {
        input.classList.add("err");
        input.title = errors[a];
      }
      box.append(label, input);
    }
  }

  async function applyGeneral(partial) {
    // Spieldaten folgen der Oberflächensprache, solange sie bisher gleich waren
    if (partial.uiLang && settings.lang === settings.uiLang && state.dataLangs.includes(partial.uiLang)) {
      partial.lang = partial.uiLang;
    }
    const res = await api.set_general(partial);
    Object.assign(settings, res.settings);
    if (partial.uiLang) {
      LANG = settings.uiLang;
      applyI18n();
      relabelAll();
    }
    if (res.reload) {
      // Spielmodus oder Datensprache geändert → Karten, Quests, Fundorte und Fortschritt neu laden
      current = null;
      await loadData(true);
      await Quests.reloadAll();
      if (window.Loot) Loot.reload();
      if (partial.mode) Quests.logSyncNow();
    }
    refresh();
  }

  function relabelAll() {
    syncChips();
    setClickThroughUi($("#btnClick").classList.contains("on"));
    if (current) {
      buildLayerSelect(current);
      updateInfo(current);
      markers.forEach((mk) => mk.marker.setTooltipContent(tooltipHtml(mk.kind, mk.data)));
    }
    updateStatus();
    Quests.relabel();
    if (window.Loot) Loot.relabel();
  }

  async function applyHotkeys() {
    const hk = {};
    $("#sHotkeys").querySelectorAll("input").forEach((i) => (hk[i.dataset.action] = i.value.trim()));
    const res = await api.set_hotkeys(hk);
    settings.hotkeys = res.hotkeys;
    const errs = res.errors || {};
    renderHotkeys(errs);
    $("#sHkMsg").textContent = Object.keys(errs).length ? Object.values(errs).join("; ") : t("s.hkOk");
    setClickThroughUi($("#btnClick").classList.contains("on"));
    updateStatus();
  }

  async function init(st) {
    state = st;
    const sel = $("#sDataLang");
    sel.innerHTML = "";
    for (const code of st.dataLangs) {
      const o = document.createElement("option");
      o.value = code;
      o.textContent = LANG_NAMES[code] || code;
      sel.appendChild(o);
    }
    $("#sUiLang").addEventListener("change", (e) => applyGeneral({ uiLang: e.target.value }));
    $("#sDataLang").addEventListener("change", (e) => applyGeneral({ lang: e.target.value }));
    $("#sMode").addEventListener("change", (e) => applyGeneral({ mode: e.target.value }));
    $("#sAutoShow").addEventListener("change", (e) => { settings.autoShow = e.target.checked; api.save_settings({ autoShow: e.target.checked }); });
    $("#sLogChoose").addEventListener("click", async () => { await Quests.logChooseDir(); refresh(); });
    $("#sLogAuto").addEventListener("click", async () => {
      await api.logs_set({ path: "" });
      await Quests.logSyncNow();
      refresh();
    });
    $("#sHkApply").addEventListener("click", applyHotkeys);
    $("#sPosEnabled").addEventListener("change", async (e) => showPosStatus(await api.position_set({ enabled: e.target.checked })));
    $("#sPosFollow").addEventListener("change", async (e) => showPosStatus(await api.position_set({ follow: e.target.checked })));
    $("#sPosDelete").addEventListener("change", async (e) => showPosStatus(await api.position_set({ delete: e.target.checked })));
    $("#sPosChoose").addEventListener("click", async () => showPosStatus(await api.position_choose()));
    $("#sPosDefault").addEventListener("click", async () => showPosStatus(await api.position_set({ path: "" })));
    $("#sPosAuto").addEventListener("change", async (e) => showPosStatus(await api.position_set({ autoShot: e.target.checked })));
    $("#sPosAutoStart").addEventListener("change", async (e) => showPosStatus(await api.position_set({ autoStart: e.target.checked })));
    $("#sPosAutoSec").addEventListener("change", async (e) => showPosStatus(await api.position_set({ autoShotSec: e.target.value })));
    $("#sPosKey").addEventListener("change", async (e) => showPosStatus(await api.position_set({ key: e.target.value.trim() })));
    $("#sPosHold").addEventListener("change", async (e) => showPosStatus(await api.position_set({ holdKey: e.target.value.trim() })));
    $("#sReset").addEventListener("click", async () => {
      if (!confirm(t("s.resetConfirm"))) return;
      Quests.setProgress(await api.reset_progress());
    });
    $("#welcomeOk").addEventListener("click", async () => {
      await api.set_general({ firstRun: false });
      $("#welcome").hidden = true;
      $("#welcomeOk").hidden = true;
      Quests.setTab("quests");
    });

    // Erster Start: Seitenleiste mit Willkommen + Einstellungen öffnen
    if (settings.firstRun) {
      $("#welcome").hidden = false;
      $("#welcomeOk").hidden = false;
      await Quests.setPanelOpen(true);
      Quests.setTab("settings");
    }
  }

  return { init, refresh };
})();
window.SettingsTab = SettingsTab;
