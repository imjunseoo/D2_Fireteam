"""light.gg 커뮤니티 롤 통계: 무기마다 실제 사본에서 많이 쓰인 3·4열 특성 조합(Popular Trait Combos)과 표본 사본 수.

자료는 PC 에서 브라우저로 light.gg 무기 페이지를 읽어 모은 파일 builds/lightgg.json 하나뿐이다(서버는 light.gg 에 접속하지 않는다).
파일 모양: {"source": "light.gg", "collected": "YYYY-MM-DD", "url": "https://www.light.gg/db/items/{h}/",
            "items": {"<아이템 해시>": {"copies": "345.5K+", "combos": [["3열 영어 이름", "4열 영어 이름", 15.83], ...]}}}

"인기"는 많은 사람이 끼고 있다는 뜻이지 최고 롤이라는 뜻이 아니다. 목표 조합(위시리스트) 순위는 바꾸지 않고 옆에 덧붙이기만 한다.
"""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "builds", "lightgg.json")
SHOW = 5                     # 카드에 싣는 인기 조합 수

_cache = {"m": None, "d": {}}


def data():
    """파일 내용 (없거나 깨졌으면 {}). 고쳐 쓰면 다시 읽는다."""
    try:
        m = os.path.getmtime(PATH)
    except OSError:
        return {}
    if _cache["m"] != m:
        try:
            with open(PATH, encoding="utf-8") as f:
                d = json.load(f)
            _cache["d"] = d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            _cache["d"] = {}
        _cache["m"] = m
    return _cache["d"]


def mtime():
    """메모 키용: 파일이 바뀌면 값이 달라진다."""
    try:
        return os.path.getmtime(PATH)
    except OSError:
        return None


def entry(hs):
    """해시 후보(표시 판본 먼저) 중 자료가 있는 첫 판본. (해시, 항목) 또는 (None, None)."""
    items = data().get("items") or {}
    for h in hs:
        e = items.get(str(h))
        if e and e.get("combos"):
            return h, e
    return None, None


def for_weapon(hs, en_of, plug, targets=()):
    """무기 하나의 인기 조합 블록. 자료가 없으면 None.

    hs: 판본 해시 후보(표시 판본 먼저). en_of: 영어 특성 이름 -> (열 번호, plug 해시) — 표시 판본의 3·4열 풀.
    plug: (plug 해시, col=) -> 화면용 특성 dict. targets: 위시리스트 목표 조합 [(3열 한국어 이름, 4열 한국어 이름), ...].
    """
    h, e = entry(hs)
    if not e:
        return None
    d = data()
    tset = {frozenset(t) for t in targets}
    rows = []
    for c in e["combos"]:
        if len(c) < 3:
            continue
        perks = []
        for name in c[:2]:
            k_ph = en_of.get(name)
            perks.append(plug(k_ph[1], col=k_ph[0]) if k_ph else {"n": name, "i": None, "d": None, "en": True})
        names = frozenset(p["n"] for p in perks)
        rows.append({"perks": perks, "pct": c[2], "target": names in tset,
                     "in_pool": all(not p.get("en") for p in perks)})
    if not rows:
        return None
    url = (d.get("url") or "https://www.light.gg/db/items/{h}/").replace("{h}", str(h))
    return {"copies": e.get("copies"), "date": d.get("collected"), "url": url, "h": h,
            "other_ver": str(h) != str(hs[0]) if hs else False,
            "combos": rows[:SHOW], "more": max(0, len(rows) - SHOW),
            "_all": {frozenset(p["n"] for p in r["perks"]): r["pct"] for r in rows}}   # 호출 쪽이 떼어 낸다 (응답에 싣지 않는다)


def pct_of(block, pair):
    """인기 조합 블록에서 (3열, 4열) 한국어 이름 조합의 비율. light.gg 상위 목록(보통 8개)에 없으면 None."""
    if not block:
        return None
    return (block.get("_all") or {}).get(frozenset(pair))


def for_pool(h, cols, M, targets=()):
    """획득 경로 화면용: 특성 풀(gamedata.perk_pool 결과)로 영어 이름 -> 3·4열 특성을 잇는다. 자료가 없으면 None."""
    items = M["items"]
    en_of, by_h = {}, {}
    for c in cols or []:
        k = {"perk3": 3, "perk4": 4}.get(c.get("k"))
        if not k:
            continue
        for p in c.get("perks") or []:
            e = (items.get(str(p.get("h"))) or {}).get("e")
            if e and e not in en_of:
                en_of[e] = (k, p["h"])
                by_h[p["h"]] = p
    plug = lambda ph, col: {"h": ph, "n": by_h[ph].get("n"), "i": by_h[ph].get("i"), "d": by_h[ph].get("d"), "col": col}
    b = for_weapon([h], en_of, plug, targets)
    if b:
        b.pop("_all", None)
    return b


_find = {"key": None, "rows": []}


def _season_num(d, M):
    from . import gamedata
    return (gamedata.season(d, M) or {}).get("num") or 0


def find(q, M, limit=30):
    """무기 이름 검색(한국어·영어, 부분 일치). 같은 이름은 하나로 묶고, light.gg 통계가 있는 판본 > 최근 시즌 판본을 대표로.

    돌려주는 값: [{"h", "n", "en", "i", "t", "tt", "dm", "season", "pop": 통계 있음, "copies"}] (통계 있는 무기를 앞에)
    """
    q = (q or "").strip().lower()
    if not q:
        return []
    key = (M.get("version"), mtime())
    if _find["key"] != key:
        items = data().get("items") or {}
        best = {}
        for h, d in M["items"].items():
            if d.get("it") != 3 or not d.get("n") or d.get("tt") not in (5, 6):
                continue
            pop = h in items
            rank = (pop, _season_num(d, M), int(h))
            cur = best.get(d["n"])
            if not cur or rank > cur[0]:
                best[d["n"]] = (rank, h, d)
        rows = []
        for n, (rank, h, d) in best.items():
            rows.append({"h": int(h), "n": n, "en": d.get("e"), "i": d.get("i"), "t": d.get("t"), "tt": d.get("tt"),
                         "dm": d.get("dm"), "pop": rank[0], "copies": (items.get(h) or {}).get("copies"),
                         "_k": (n + " " + (d.get("e") or "")).lower()})
        _find.update(key=key, rows=rows)
    hit = [r for r in _find["rows"] if q in r["_k"]]
    hit.sort(key=lambda r: (not r["pop"], not r["n"].lower().startswith(q), r["n"]))
    return [{k: v for k, v in r.items() if k != "_k"} for r in hit[:limit]]
