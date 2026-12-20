"""무기 사용 기록 통계: 번지 공식 API 의 활동 결과 보고서(PGCR)를 표본으로 모은 집계 (builds/usage.json).

모으기: tools/collect_usage.py (PC 에서 손으로 실행). 이 모듈은 집계 규칙(모드 묶기, 보고서 하나 더하기)과 읽기만 한다.
- 보고서에는 **처치를 기록한 무기만** 나온다. 장착률이 아니고, 특성(롤)은 없다.
- 저장하는 것은 무기 해시 x 모드별 개수뿐이다 (플레이어 이름·ID·보고서 원본·보고서 번호는 저장하지 않는다).
"""
import json, os, re, threading
from . import bungie

PATH = os.path.join(bungie.WEB, "builds", "usage.json")
GROUPS = ("pve", "crucible", "gambit")
GROUP_NAME = {"pve": "PvE", "crucible": "시련의 장", "gambit": "갬빗"}
CATEGORY = {1: "pve", 2: "crucible", 3: "gambit"}   # DestinyActivityModeCategory: PvE, PvP, PvECompetitive
PRIVATE, RACING = 32, 94                            # 개인 경기, 참새 경주(무기 전투 아님)는 뺀다

# 표본 기준. 비율 p 의 95% 오차는 최악(p=50%)일 때 1.96*sqrt(.25/n): n=400 이면 ±4.9%p.
# 한 경기의 참가자끼리는 서로 닮으므로(같은 활동·같은 분대) 경기 수도 100 이상이어야 한다.
# 무기 하나의 기록이 10건 미만이면 상대 오차가 1/sqrt(10)=32% 를 넘어 비율을 보여 주지 않는다.
MIN_ENTRIES, MIN_MATCHES, MIN_WEAPON = 400, 100, 10

VARIANT = re.compile(r"\s*\((?:숙련자|잃어버린 시간|고뇌|바로크)\)$")
_lock = threading.Lock()
_raw = {"mtime": None, "data": None}
_index = {"key": None, "data": None}


def base_name(n):
    """'섬광(숙련자)', '헤젠의 복수(잃어버린 시간)' -> 판본 표시를 뗀 이름."""
    return VARIANT.sub("", n or "")


def own_key(d):
    """보유 묶음 키: (판본 표시를 뗀 이름, 무기 종류, 경이인지). 재출시·숙련자 판본은 같은 무기로 세고,
    이름만 같은 다른 무기(경이 추적 소총 '길잡이별' / 전설 자동 소총 '길잡이별')는 따로 센다.

    d: 매니페스트 정의({"n","t","tt"}) 또는 파밍 카드의 무기 항목({"n","t","exo"}).
    빌드 화면의 파밍 카드·내 보유 무기·파밍 목록·없는 것이 모두 이 키 하나로 보유를 센다.
    """
    exo = d.get("exo") if "exo" in d else d.get("tt") == 6
    return (base_name(d.get("n")), d.get("t") or "", bool(exo))


# ---------------------------------------------------------------- 모으기 규칙
def mode_table(defs):
    """DestinyActivityModeDefinition(원본) -> {모드 번호: 묶음 또는 None(빼는 모드)}. 번지 정의의 분류와 부모 모드로 정한다."""
    out = {}

    def excluded(d, seen):
        if d["modeType"] in (PRIVATE, RACING) or (d.get("friendlyName") or "").startswith("private-matches"):
            return True
        return any(excluded(defs[str(p)], seen | {p}) for p in d.get("parentHashes") or [] if str(p) in defs and p not in seen)

    for d in defs.values():
        out[d["modeType"]] = None if excluded(d, frozenset()) else CATEGORY.get(d.get("activityModeCategory"))
    return out


def group_of(details, table):
    """activityDetails -> 'pve'|'crucible'|'gambit'|None. modes 전부를 본다.

    빼는 모드가 하나라도 있거나, 분류가 없거나(소셜·알 수 없음), 서로 다른 묶음이 섞여 있으면 None.
    """
    modes = [m for m in set(details.get("modes") or []) | {details.get("mode") or 0} if m]
    known = [table[m] for m in modes if m in table]
    cats = set(known)
    return known[0] if len(known) == len(modes) and len(cats) == 1 and None not in cats else None


def empty_counts():
    return {g: {"matches": 0, "entries": 0, "kills": 0, "slotEntries": {}, "slotKills": {}, "w": {}} for g in GROUPS}


def add_report(counts, r, table, bucket_of):
    """보고서 하나를 집계에 더한다. 돌려주는 값: 묶음 이름 또는 None.

    bucket_of(무기 해시) -> 무기 칸 해시 또는 None (매니페스트에 없는 무기는 전체 수에만 넣는다).
    참가 기록(entries): 무기 처치가 하나라도 기록된 참가자(캐릭터) 한 명의 한 경기.
    """
    g = group_of(r.get("activityDetails") or {}, table)
    if not g:
        return None
    c = counts[g]
    used = False
    for e in r.get("entries") or []:
        kills = {}
        for w in (e.get("extended") or {}).get("weapons") or []:
            k = int((((w.get("values") or {}).get("uniqueWeaponKills") or {}).get("basic") or {}).get("value") or 0)
            if w.get("referenceId") and k > 0:
                kills[w["referenceId"]] = kills.get(w["referenceId"], 0) + k
        if not kills:
            continue
        used = True
        c["entries"] += 1
        slots = set()
        for h, k in kills.items():
            row = c["w"].setdefault(str(h), [0, 0])
            row[0] += 1
            row[1] += k
            c["kills"] += k
            b = bucket_of(h)
            if b:
                slots.add(str(b))
                c["slotKills"][str(b)] = c["slotKills"].get(str(b), 0) + k
        for b in slots:
            c["slotEntries"][b] = c["slotEntries"].get(b, 0) + 1
    if used:
        c["matches"] += 1
    return g


# ---------------------------------------------------------------- 읽기
def raw():
    """builds/usage.json (없거나 깨졌으면 None). 파일이 바뀌면 다시 읽는다."""
    with _lock:
        try:
            mt = os.path.getmtime(PATH)
            if _raw["mtime"] != mt:
                with open(PATH, encoding="utf-8") as f:
                    _raw.update(mtime=mt, data=json.load(f))
        except (OSError, ValueError):
            _raw.update(mtime=None, data=None)
        return _raw["data"]


def group_key(d):
    """같은 무기로 볼 판본: 판본 표시를 뗀 이름 + 무기 종류 + 칸 + 속성 (속성이 다른 재출시는 다른 무기로 둔다)."""
    return (base_name(d.get("n")), d.get("t"), d.get("b"), d.get("dm"))


def index(M):
    """{모드: {무기 묶음 키: [참가 기록 수, 처치 수, 대표 해시]}} (재출시·숙련자 판본을 합친 것)."""
    data = raw()
    if not data:
        return None
    key = (M.get("version"), _raw["mtime"], id(M["items"]))
    if _index["key"] != key:
        out = {}
        for g in GROUPS:
            rows = {}
            for h, (n, k) in ((data["modes"].get(g) or {}).get("w") or {}).items():
                d = M["items"].get(h)
                if not d or d.get("it") != 3:
                    continue
                r = rows.setdefault(group_key(d), [0, 0, int(h), 0])
                r[0] += n
                r[1] += k
                if n > r[3]:
                    r[2], r[3] = int(h), n
            out[g] = rows
        _index.update(key=key, data=out)
    return _index["data"]


def meta(g):
    """화면에 항상 같이 보여 줄 표본 정보."""
    data = raw()
    if not data:
        return None
    c = data["modes"].get(g) or {}
    n, m = c.get("entries") or 0, c.get("matches") or 0
    return {"mode": g, "name": GROUP_NAME[g], "entries": n, "matches": m, "from": data.get("from"), "to": data.get("to"),
            "collected": data.get("collected"), "low": n < MIN_ENTRIES or m < MIN_MATCHES}


def _row(r, b, c, low):
    slot = (c.get("slotKills") or {}).get(str(b)) or 0
    few = low or r[0] < MIN_WEAPON
    return {"n": r[0], "low": few, "p": None if few else round(min(1, r[0] / c["entries"]) * 100, 1),
            "k": None if few or not slot else round(r[1] / slot * 100, 1)}


def of(d, M, g):
    """무기 정의 하나의 사용 기록: {"n" 기록 수, "low" 표본 부족, "p" 참가 기록 중 %, "k" 같은 칸 처치 중 %} 또는 None(자료 없음)."""
    ix, mt = index(M), meta(g)
    if not ix or not d or d.get("it") != 3:
        return None
    return _row(ix[g].get(group_key(d)) or [0, 0], d.get("b"), raw()["modes"][g], mt["low"])


def weapon(d, M):
    """무기 정보 화면용: 모드별 [{meta + of}]."""
    return [dict(meta(g), **{"use": of(d, M, g)}) for g in GROUPS] if index(M) else None


def top(M, g, limit=5):
    """모드별 무기 칸마다 기록이 많은 무기 (표본 부족인 모드는 빈 목록)."""
    ix, mt = index(M), meta(g)
    if not ix:
        return None
    out = {}
    if not mt["low"]:
        for k, r in sorted(ix[g].items(), key=lambda x: (-x[1][0], -x[1][1], str(x[0]))):
            rows = out.setdefault(str(k[2]), [])
            if len(rows) < limit and r[0] >= MIN_WEAPON:
                d = M["items"][str(r[2])]
                rows.append(dict(_row(r, k[2], raw()["modes"][g], False), h=r[2], name=k[0], i=d.get("i"), t=d.get("t")))
    return dict(mt, top=out)


# ================================================================ 빌드 조합별 무기 (builds/usage-builds.json)
# 모으기: tools/collect_builds.py. 최근 경기 참가자의 공개 장착 상태를 읽어 직업 x 하위 직업 x 경이 방어구 -> 무기·특성 수만 더한다.
# 프로필은 **지금** 장착한 것이라 그 경기의 장비와 다를 수 있다. 장착 무기 중 하나라도 그 경기에 처치 기록이 있는 캐릭터만 센다.
BUILD_PATH = os.path.join(bungie.WEB, "builds", "usage-builds.json")
ELEMENT = {1: "prismatic", 2: "arc", 3: "solar", 4: "void", 6: "stasis", 7: "strand"}
EXOTIC_TIER = 6
# 조합 하나의 비율: n=30 이면 95% 오차가 최악 ±18%p. 그보다 적으면 비율을 보여 주지 않는다.
MIN_BUILD, MIN_BUILD_WEAPON = 30, 3
PUBLISH_MIN = 5          # 5명 미만 조합은 파일에 싣지 않는다 (한두 사람의 장비 구성이 그대로 드러나지 않게)

_braw = {"mtime": None, "data": None}


def empty_builds():
    return {g: {"tried": 0, "failed": 0, "private": 0, "changed": 0, "odd": 0, "counted": 0, "delay": 0, "combos": {}} for g in GROUPS}


def read_loadout(resp, M):
    """캐릭터 응답(컴포넌트 205, 305) -> {"cls","el","exo","w":{무기 해시:[특성 해시]}} 또는 'private'/'odd'.

    특성은 3·4열(분류 frames)만. 경이 무기는 특성이 고정이라 담지 않는다.
    """
    from .model import ARMOR_BUCKETS, B_SUBCLASS, WEAPON_BUCKETS
    rows = ((resp.get("equipment") or {}).get("data") or {}).get("items")
    if not rows:
        return "private"
    items = M["items"]
    socks = (((resp.get("itemComponents") or {}).get("sockets") or {}).get("data") or {})
    out = {"cls": None, "el": None, "exo": 0, "w": {}}
    for it in rows:
        h, b = it.get("itemHash"), it.get("bucketHash")
        d = items.get(str(h)) or {}
        if b == B_SUBCLASS:
            out["cls"], out["el"] = d.get("c"), ELEMENT.get(d.get("dm"))
        elif b in ARMOR_BUCKETS and d.get("tt") == EXOTIC_TIER:
            out["exo"] = h
        elif b in WEAPON_BUCKETS and d.get("it") == 3:
            plugs = [s.get("plugHash") for s in (socks.get(str(it.get("itemInstanceId"))) or {}).get("sockets") or []]
            out["w"][h] = [] if d.get("tt") == EXOTIC_TIER else \
                [p for p in plugs if (items.get(str(p)) or {}).get("pc") == "frames"]
    return out if out["cls"] is not None and out["el"] and out["w"] else "odd"


def add_loadout(c, load, recorded, M):
    """장착 상태 하나를 묶음 집계 c 에 더한다. recorded: 그 경기에서 그 캐릭터가 처치를 기록한 무기 해시."""
    if isinstance(load, str):
        c[load] += 1
        return False
    if not set(load["w"]) & set(recorded):
        c["changed"] += 1
        return False
    c["counted"] += 1
    name = lambda h: (M["items"].get(str(h)) or {}).get("n")
    exo = load["exo"]
    for key in {f"{load['cls']}|{load['el']}|*", f"{load['cls']}|{load['el']}|{exo}"}:
        row = c["combos"].setdefault(key, {"n": 0, "w": {}})
        row["n"] += 1
        for h, perks in load["w"].items():
            w = row["w"].setdefault(str(h), [0, {}])
            w[0] += 1
            for p in {name(p): p for p in perks if name(p)}.values():
                w[1][str(p)] = w[1].get(str(p), 0) + 1
    return True


def publishable(counts):
    """5명 미만 조합, 2명 미만 무기·특성 줄을 뺀 공개용 집계."""
    out = {}
    for g, c in counts.items():
        combos = {}
        for k, r in c["combos"].items():
            if r["n"] >= PUBLISH_MIN:
                combos[k] = {"n": r["n"], "w": {h: [n, {p: x for p, x in ps.items() if x > 1}] for h, (n, ps) in r["w"].items() if n > 1}}
        out[g] = dict(c, combos=combos)
    return out


def build_raw():
    with _lock:
        try:
            mt = os.path.getmtime(BUILD_PATH)
            if _braw["mtime"] != mt:
                with open(BUILD_PATH, encoding="utf-8") as f:
                    _braw.update(mtime=mt, data=json.load(f))
        except (OSError, ValueError):
            _braw.update(mtime=None, data=None)
        return _braw["data"]


def _combo(rows, M, limit=4):
    """조합 집계 여러 개(같은 경이의 판본들) -> {"n","low","slots":{칸:[무기]}}."""
    items, n, ws = M["items"], sum(r["n"] for r in rows), {}
    for r in rows:
        for h, (k, perks) in r["w"].items():
            d = items.get(h)
            if not d or d.get("it") != 3:
                continue
            w = ws.setdefault(group_key(d), {"n": 0, "h": int(h), "best": 0, "perks": {}})
            w["n"] += k
            if k > w["best"]:
                w["h"], w["best"] = int(h), k
            for p, x in perks.items():
                pd = items.get(p) or {}
                if pd.get("n"):
                    e = w["perks"].setdefault(pd["n"], {"n": pd["n"], "i": pd.get("i"), "c": 0})
                    e["c"] += x
    out = {"n": n, "low": n < MIN_BUILD, "slots": {}}
    if out["low"]:
        return out
    for k, w in sorted(ws.items(), key=lambda x: (-x[1]["n"], str(x[0]))):
        rows_ = out["slots"].setdefault(str(k[2]), [])
        if len(rows_) < limit and w["n"] >= MIN_BUILD_WEAPON:
            d = items[str(w["h"])]
            perks = sorted(w["perks"].values(), key=lambda p: (-p["c"], p["n"]))[:4]
            rows_.append({"h": w["h"], "name": k[0], "i": d.get("i"), "t": d.get("t"), "n": w["n"], "p": round(w["n"] / n * 100),
                          "perks": [dict(p, p=round(p["c"] / w["n"] * 100)) for p in perks if p["c"] > 1]})
    return out


def _group(b):
    """빌드 모드 -> 통계 묶음. 강철 깃발은 따로 모은 표본이 없어 시련의 장 통계를 쓴다."""
    m = b.get("mode") or "pve"
    return {"ironbanner": "crucible"}.get(m, m)


def for_build(b, M):
    """빌드의 '이 조합 사용자들이 많이 쓴 무기': 경이 방어구까지 같은 조합 + 하위 직업 전체. 자료가 없으면 None."""
    data = build_raw()
    if not data:
        return None
    g = _group(b)
    c = data["modes"].get(g) or {"combos": {}}
    names = {x["n"] for x in b.get("exotics") or [] if not x.get("miss")}
    pre = f"{b['cls']}|{b['element']}|"
    hit, whole = [], []
    for k, r in c["combos"].items():
        if not k.startswith(pre):
            continue
        e = k[len(pre):]
        if e == "*":
            whole.append(r)
        elif e != "0" and (M["items"].get(e) or {}).get("n") in names:
            hit.append(r)
    return {"mode": g, "name": GROUP_NAME[g], "from": data.get("from"), "to": data.get("to"), "min": MIN_BUILD,
            "few": PUBLISH_MIN, "counted": c.get("counted") or 0, "exotics": sorted(names),
            "combo": _combo(hit, M) if names else None, "subclass": _combo(whole, M)}


def for_view(b, guide, items_owned, M):
    """빌드 화면의 '실사용 통계 무기' 블록. 보유 사본(owned)과 공략에도 있는지(guide)만 덧붙인다.

    공략 추천·롤 판정·장착 선택에는 쓰지 않는다 (builds.analyze 가 그것들을 다 정한 뒤에 부른다).
    guide: 공략 추천 무기 정의 목록, items_owned: 스냅샷 아이템 목록.
    돌려주는 값: (블록, 통계 목록에 있는 무기의 group_key 집합)
    """
    out = {"mode": top(M, _group(b)), "build": for_build(b, M)}
    in_guide, own, listed = {group_key(d) for d in guide}, {}, set()
    for it in items_owned:
        d = M["items"].get(str(it["h"])) or {}
        if d.get("it") == 3:
            own.setdefault(group_key(d), []).append(it)
    blocks = [(out["mode"] or {}).get("top")] + [(c or {}).get("slots") for c in ((out["build"] or {}).get("combo"), (out["build"] or {}).get("subclass"))]
    for rows in blocks:
        for x in (y for r in (rows or {}).values() for y in r):
            k = group_key(M["items"][str(x["h"])])
            listed.add(k)
            x["guide"] = k in in_guide
            x["owned"] = [i["id"] for i in sorted(own.get(k, []), key=lambda i: (not i.get("eq"), -(i.get("pw") or 0), i["id"]))]
    return out, listed
