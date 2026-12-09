"""Lädt Karten- und Extract-Daten von tarkov.dev und cached sie lokal.

Quellen:
  - https://json.tarkov.dev/<mode>/maps        Spieldaten (Extracts, Transits, Schalter ...)
  - https://json.tarkov.dev/<mode>/maps_<lang> Übersetzungen
  - tarkov-dev maps.json (GitHub)              Darstellung (SVG, Koordinaten-Transformation)
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import time
import urllib.parse
import urllib.request

APP_DIR = pathlib.Path(os.environ.get("LOCALAPPDATA") or pathlib.Path.home()) / "TarkovMapOverlay"
CACHE_DIR = APP_DIR / "cache"

USER_AGENT = "TarkovMapOverlay/1.0"
DATA_TTL = 12 * 3600          # Spieldaten: 12 Stunden
SVG_TTL = 7 * 24 * 3600       # Kartengrafiken: 7 Tage

GAME_URL = "https://json.tarkov.dev/{mode}/maps"
LANG_URL = "https://json.tarkov.dev/{mode}/maps_{lang}"
META_URL = "https://raw.githubusercontent.com/the-hideout/tarkov-dev/main/src/data/maps.json"

# Währungs-Item-IDs – transferItem mit diesen IDs sind bezahlte Auto-Exits (Gebühr), kein abzugebendes Item
CURRENCIES = {
    "5449016a4bdc2d6f028b456f": "₽",   # Rubel
    "5696686a4bdc2da3298b456a": "$",   # Dollar
    "569668774bdc2da2298b4568": "€",   # Euro
}

SVG_HOSTS = {"assets.tarkov.dev", "raw.githubusercontent.com"}
SVG_FALLBACK = ("https://assets.tarkov.dev/maps/svg",
                "https://raw.githubusercontent.com/the-hideout/tarkov-dev-svg-maps/refs/heads/main")


def _fetch(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _cached(name: str, url: str, max_age: int, force: bool = False) -> tuple[bytes, float, bool]:
    """Liefert (inhalt, zeitstempel, veraltet). Fällt bei Netzwerkfehlern auf den Cache zurück."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / name
    if path.exists() and not force and time.time() - path.stat().st_mtime < max_age:
        return path.read_bytes(), path.stat().st_mtime, False
    try:
        content = _fetch(url)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(content)
        tmp.replace(path)
        return content, time.time(), False
    except Exception:
        if path.exists():
            return path.read_bytes(), path.stat().st_mtime, True
        raise


def _pos(p: dict | None) -> dict | None:
    if not p:
        return None
    return {"x": p.get("x", 0), "y": p.get("y", 0), "z": p.get("z", 0)}


def _outline(points) -> list:
    return [{"x": p["x"], "z": p["z"]} for p in (points or [])]


def _num_pair(v):
    """[min, max] aus einem Zahlenpaar (toleriert vertauschte Reihenfolge)."""
    try:
        a, b = float(v[0]), float(v[1])
        return [min(a, b), max(a, b)]
    except (TypeError, ValueError, IndexError):
        return None


def _layer_extents(layer) -> list:
    """Höhen-/Flächenbereiche einer Ebene:
    [{"h": [minY, maxY], "b": [[minX, minZ, maxX, maxZ], ...]}]  (b leer = ganze Karte).
    So lässt sich aus der Spielerhöhe (und optional x/z) die richtige Ebene bestimmen.
    """
    out = []
    for e in layer.get("extents") or []:
        h = _num_pair(e.get("height"))
        if not h:
            continue
        boxes = []
        for rect in e.get("bounds") or []:
            try:
                (x1, z1), (x2, z2) = rect[0], rect[1]
                boxes.append([min(x1, x2), min(z1, z2), max(x1, x2), max(z1, z2)])
            except (TypeError, ValueError, IndexError):
                continue
        out.append({"h": h, "b": boxes})
    return out


def build_dataset(mode: str = "pve", lang: str = "de", force: bool = False) -> dict:
    warnings: list[str] = []
    stale = False

    raw, fetched_at, s = _cached(f"maps_{mode}.json", GAME_URL.format(mode=mode), DATA_TTL, force)
    stale |= s
    game = json.loads(raw)["data"]["maps"]

    tr: dict = {}
    for code in dict.fromkeys([lang, "en"]):
        try:
            raw_tr, _, s = _cached(f"maps_{mode}_{code}.json", LANG_URL.format(mode=mode, lang=code), DATA_TTL, force)
            tr = json.loads(raw_tr)["data"]
            stale |= s
            break
        except Exception as e:  # noqa: BLE001
            warnings.append(f"Übersetzung '{code}' nicht verfügbar: {e}")

    raw_meta, _, s = _cached("maps_meta.json", META_URL, DATA_TTL, force)
    stale |= s
    meta = json.loads(raw_meta)

    tr_items = _load_lang("items", ITEMS_LANG_URL, mode, lang, force)

    def item_name(i: str) -> str:
        return tr_items.get(f"{i} Name") or i

    def t(key: str | None) -> str:
        if not key:
            return ""
        return tr.get(key, key)

    by_nn = {m["normalizedName"]: m for m in game.values()}
    map_names = {m["id"]: t(f"{m['id']} Name") for m in game.values()}

    pairs = []  # (spieldaten, darstellungs-variante)
    seen = set()
    for entry in meta:
        variant = next((v for v in entry.get("maps", [])
                        if v.get("projection") == "interactive" and (v.get("svgPath") or v.get("tilePath"))), None)
        if not variant:
            continue
        for nn in [entry.get("normalizedName"), *(variant.get("altMaps") or [])]:
            if nn in by_nn and nn not in seen:
                seen.add(nn)
                pairs.append((by_nn[nn], variant))

    maps = []
    for g, variant in pairs:
        # Hinweis: das Feld extract.switches der Datenquelle ist unbrauchbar – es stempelt denselben
        # Karten-Stromschalter auf JEDEN Exit (z. B. alle 28 Customs-Exits). Daher nicht verwendet.
        extracts = []
        for e in g.get("extracts") or []:
            if not e.get("position"):
                continue
            ti = e.get("transferItem") or None
            req_item = None   # echtes Item, das am Exit abgegeben werden muss
            fee = None        # bezahlter Auto-Exit (Geld)
            if ti and ti.get("item"):
                iid = ti["item"]
                cnt = ti.get("count", 1)
                cur = CURRENCIES.get(iid)
                if cur:
                    fee = {"count": cnt, "cur": cur}
                else:
                    req_item = {"name": item_name(iid), "count": cnt}
            extracts.append({
                "id": e.get("id"),
                "name": t(e.get("name")),
                "faction": e.get("faction") or "shared",
                "position": _pos(e["position"]),
                "outline": _outline(e.get("outline")),
                "reqItem": req_item,
                "fee": fee,
            })
        transits = []
        for tr_ in g.get("transits") or []:
            if not tr_.get("position"):
                continue
            transits.append({
                "id": tr_.get("id"),
                "name": t(tr_.get("description")),
                "target": map_names.get(tr_.get("map"), ""),
                "position": _pos(tr_["position"]),
                "outline": _outline(tr_.get("outline")),
            })

        maps.append({
            "id": g["id"],
            "key": variant.get("key") or g["normalizedName"],
            "normalizedName": g["normalizedName"],
            "scenePath": (g.get("scenePath") or "").lower(),
            "name": map_names.get(g["id"]) or g["normalizedName"],
            "raidDuration": g.get("raidDuration"),
            "players": g.get("players"),
            "minLevel": g.get("minPlayerLevel") or 0,
            "maxLevel": g.get("maxPlayerLevel") or 0,
            "transform": variant.get("transform"),
            "coordinateRotation": variant.get("coordinateRotation", 0),
            "bounds": variant.get("bounds"),
            "svgBounds": variant.get("svgBounds"),
            "svgPath": variant.get("svgPath"),
            "svgLayer": variant.get("svgLayer"),
            "tilePath": variant.get("tilePath"),
            "tileSize": variant.get("tileSize", 256),
            "baseHeight": _num_pair(variant.get("heightRange")),
            "layers": [{"name": l.get("name"), "svgLayer": l.get("svgLayer"), "tilePath": l.get("tilePath"),
                        "extents": _layer_extents(l)}
                       for l in variant.get("layers") or [] if l.get("svgLayer") or l.get("tilePath")],
            "minZoom": variant.get("minZoom", 1),
            "maxZoom": variant.get("maxZoom", 5),
            "extracts": extracts,
            "transits": transits,
        })

    # Event-/Varianten-Karten ausblenden, die sich das Bild einer Hauptkarte teilen UND keine Exits haben
    # (z. B. the-lab-dark, infected-lab, infected-factory). Eigenstaendige Karten ohne Exits bleiben (Terminal).
    keys_with_exits = {m["key"] for m in maps if m["extracts"]}
    maps = [m for m in maps if m["extracts"] or m["key"] not in keys_with_exits]

    # Gleichnamige Karten (z. B. zwei "Ground Zero") per Levelbereich unterscheidbar machen
    by_name: dict[str, list] = {}
    for m in maps:
        by_name.setdefault(m["name"], []).append(m)
    for name, group in by_name.items():
        if len(group) < 2:
            continue
        for m in group:
            mn, mx = m.get("minLevel") or 0, m.get("maxLevel") or 0
            if 0 < mx < 99:
                m["name"] = f"{name} (Lvl {max(mn, 1)}-{mx})"
            else:
                caps = [s.get("maxLevel") or 0 for s in group if s is not m and 0 < (s.get("maxLevel") or 0) < 99]
                if caps:
                    m["name"] = f"{name} (Lvl {max(caps) + 1}+)"
                elif mn > 0:
                    m["name"] = f"{name} (ab Lvl {mn})"

    return {"mode": mode, "maps": maps, "fetchedAt": fetched_at, "stale": stale, "warnings": warnings}


TASKS_URL = "https://json.tarkov.dev/{mode}/tasks"
TASKS_LANG_URL = "https://json.tarkov.dev/{mode}/tasks_{lang}"
TRADERS_URL = "https://json.tarkov.dev/{mode}/traders"
TRADERS_LANG_URL = "https://json.tarkov.dev/{mode}/traders_{lang}"
ITEMS_LANG_URL = "https://json.tarkov.dev/{mode}/items_{lang}"
HIDEOUT_URL = "https://json.tarkov.dev/{mode}/hideout"
HIDEOUT_LANG_URL = "https://json.tarkov.dev/{mode}/hideout_{lang}"


def _load_lang(name: str, url_tpl: str, mode: str, lang: str, force: bool) -> dict:
    for code in dict.fromkeys([lang, "en"]):
        try:
            raw, _, _ = _cached(f"{name}_{mode}_{code}.json", url_tpl.format(mode=mode, lang=code), DATA_TTL, force)
            return json.loads(raw)["data"]
        except Exception:  # noqa: BLE001
            continue
    return {}


def build_quests(mode: str = "pve", lang: str = "de", force: bool = False) -> dict:
    raw, fetched_at, stale = _cached(f"tasks_{mode}.json", TASKS_URL.format(mode=mode), DATA_TTL, force)
    tdata = json.loads(raw)["data"]
    tr = _load_lang("tasks", TASKS_LANG_URL, mode, lang, force)
    raw_traders, _, _ = _cached(f"traders_{mode}.json", TRADERS_URL.format(mode=mode), DATA_TTL, force)
    traders_raw = json.loads(raw_traders)["data"]
    tr_traders = _load_lang("traders", TRADERS_LANG_URL, mode, lang, force)
    tr_items = _load_lang("items", ITEMS_LANG_URL, mode, lang, force)

    def t(key):
        return tr.get(key, key) if key else ""

    quest_items = {qid: t(q.get("name")) for qid, q in (tdata.get("questItems") or {}).items()}

    def item_name(iid: str) -> str:
        return tr_items.get(f"{iid} Name") or quest_items.get(iid) or iid

    traders = [{"id": tid, "name": tr_traders.get(f"{tid} Nickname", tv.get("normalizedName", tid)),
                "image": tv.get("imageLink")}
               for tid, tv in traders_raw.items()]

    tasks = []
    for task in tdata["tasks"].values():
        objectives = []
        for o in task.get("objectives") or []:
            obj = {
                "id": o.get("id"),
                "type": o.get("type"),
                "text": t(o.get("description")),
                "optional": bool(o.get("optional")),
                "maps": o.get("maps") or [],
                "count": o.get("count"),
                "fir": bool(o.get("foundInRaid")),
                "zones": [{"map": z.get("map"), "position": _pos(z.get("position")),
                           "outline": _outline(z.get("outline"))}
                          for z in o.get("zones") or [] if z.get("position")],
                "locations": [{"map": loc.get("map"), "positions": [_pos(p) for p in loc.get("positions") or []]}
                              for loc in o.get("possibleLocations") or []],
            }
            items = o.get("items") or []
            if o.get("questItem"):
                items = [o["questItem"]]
            if o.get("markerItem"):
                items = [o["markerItem"]]
            if 0 < len(items) <= 3:
                obj["items"] = [{"id": i, "name": item_name(i)} for i in items]
            objectives.append(obj)

        requires = []
        for req in task.get("taskRequirements") or []:
            rid = req.get("task") if isinstance(req, dict) else req
            if isinstance(rid, dict):
                rid = rid.get("id")
            if rid and "complete" in (req.get("status") or ["complete"]):
                requires.append(rid)

        tasks.append({
            "id": task["id"],
            "name": t(task.get("name")),
            "trader": task.get("trader"),
            "minLevel": task.get("minPlayerLevel") or 1,
            "faction": task.get("factionName") or "Any",
            "kappa": bool(task.get("kappaRequired")),
            "lightkeeper": bool(task.get("lightkeeperRequired")),
            "wiki": task.get("wikiLink"),
            "map": task.get("map"),
            "requires": requires,
            "objectives": objectives,
        })

    return {"tasks": tasks, "traders": traders, "fetchedAt": fetched_at, "stale": stale}


def build_loot(mode: str = "pve", lang: str = "de", force: bool = False) -> dict:
    """Fundorte von frei herumliegenden Items (Loose Loot) je Karte.

    Ergebnis:
      items: {itemId: name}                     – alle Items, die als Loose Loot vorkommen
      maps:  {normalizedName: {
                 "name": Kartenname,
                 "pos":  [[x, z], ...]          – Spawn-Punkte der Karte
                 "idx":  {itemId: [posIndex, ...]}   – wo welches Item spawnen kann
              }}
    """
    raw, fetched_at, stale = _cached(f"maps_{mode}.json", GAME_URL.format(mode=mode), DATA_TTL, force)
    game = json.loads(raw)["data"]["maps"]
    raw_meta, _, s = _cached("maps_meta.json", META_URL, DATA_TTL, force)
    stale |= s
    tr_items = _load_lang("items", ITEMS_LANG_URL, mode, lang, force)

    tr_names = _load_lang("maps", LANG_URL, mode, lang, force)
    map_names = {g["id"]: tr_names.get(f"{g['id']} Name", g["normalizedName"]) for g in game.values()}
    # nur Karten, die wir auch darstellen können
    interactive = set()
    for entry in json.loads(raw_meta):
        if any(v.get("projection") == "interactive" and (v.get("svgPath") or v.get("tilePath"))
               for v in entry.get("maps", [])):
            interactive.add(entry.get("normalizedName"))

    # Vollständiger Item-Katalog des Spiels (id -> Name), damit JEDES Item durchsuchbar ist
    items: dict[str, str] = {}
    for key, name in tr_items.items():
        if key.endswith(" Name") and name:
            items[key[:-5]] = name

    maps_out: dict[str, dict] = {}
    with_loot: set[str] = set()
    for g in game.values():
        nn = g["normalizedName"]
        loose = g.get("lootLoose") or []
        if nn not in interactive or not loose:
            continue
        positions = []
        index: dict[str, list[int]] = {}
        for p in loose:
            if not p.get("position"):
                continue
            i = len(positions)
            positions.append([round(p["position"]["x"], 2), round(p["position"]["z"], 2),
                              round(p["position"].get("y", 0), 2)])   # [x, z, y] – y für Ebenen-Filter
            for iid in p.get("items") or []:
                index.setdefault(iid, []).append(i)
                with_loot.add(iid)
                items.setdefault(iid, iid)   # falls Katalog das Item nicht kennt
        if index:
            maps_out[nn] = {"name": map_names.get(g["id"], nn), "pos": positions, "idx": index}

    return {"items": items, "withLoot": sorted(with_loot), "maps": maps_out,
            "fetchedAt": fetched_at, "stale": stale}


def build_hideout(mode: str = "pve", lang: str = "de", force: bool = False) -> dict:
    """Hideout-Stationen mit Stufen und Baubedarf (Items, Stations-/Haendler-/Skill-Voraussetzungen)."""
    raw, fetched_at, stale = _cached(f"hideout_{mode}.json", HIDEOUT_URL.format(mode=mode), DATA_TTL, force)
    hdata = json.loads(raw)["data"]
    tr = _load_lang("hideout", HIDEOUT_LANG_URL, mode, lang, force)
    tr_items = _load_lang("items", ITEMS_LANG_URL, mode, lang, force)
    raw_traders, _, s = _cached(f"traders_{mode}.json", TRADERS_URL.format(mode=mode), DATA_TTL, force)
    stale |= s
    traders_raw = json.loads(raw_traders)["data"]
    tr_traders = _load_lang("traders", TRADERS_LANG_URL, mode, lang, force)

    def iname(i: str) -> str:
        return tr_items.get(f"{i} Name") or i

    traders = {tid: tr_traders.get(f"{tid} Nickname", tv.get("normalizedName", tid))
               for tid, tv in traders_raw.items()}
    station_names = {sid: tr.get(st["name"], st.get("normalizedName", sid)) for sid, st in hdata.items()}

    stations = []
    for sid, st in hdata.items():
        levels = []
        for l in sorted(st.get("levels") or [], key=lambda x: x.get("level", 0)):
            items = [{"id": r["item"], "name": iname(r["item"]), "count": r.get("count", 1),
                      "fir": bool((r.get("attributes") or {}).get("foundInRaid"))}
                     for r in l.get("itemRequirements") or [] if r.get("item")]
            st_req = [{"id": r["station"], "level": r.get("level")}
                      for r in l.get("stationLevelRequirements") or [] if r.get("station")]
            tr_req = [{"id": r["trader"], "level": r.get("value")}
                      for r in l.get("traderRequirements") or [] if r.get("trader")]
            sk_req = [{"name": r.get("skill"), "level": r.get("level")}
                      for r in l.get("skillRequirements") or [] if r.get("skill")]
            levels.append({"level": l.get("level"), "time": l.get("constructionTime"),
                           "items": items, "stations": st_req, "traders": tr_req, "skills": sk_req})
        stations.append({"id": sid, "name": station_names[sid], "image": st.get("imageLink"),
                         "normalizedName": st.get("normalizedName"),
                         "maxLevel": max((x["level"] for x in levels), default=0), "levels": levels})
    stations.sort(key=lambda x: x["name"])
    return {"stations": stations, "traders": traders, "stationNames": station_names,
            "fetchedAt": fetched_at, "stale": stale}


def get_svg(url: str) -> str:
    host = urllib.parse.urlparse(url).hostname
    if host not in SVG_HOSTS:
        raise ValueError(f"Unerlaubte Quelle: {host}")
    name = "svg_" + hashlib.sha1(url.encode()).hexdigest()[:16] + ".svg"
    try:
        content, _, _ = _cached(name, url, SVG_TTL)
    except Exception:
        if not url.startswith(SVG_FALLBACK[0]):
            raise
        content, _, _ = _cached(name, url.replace(*SVG_FALLBACK), SVG_TTL)
    return content.decode("utf-8")
