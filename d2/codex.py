"""도감: 전설·경이 무기와 방어구 전부의 목록(/api/codex)과, 장비 상세(/api/item)에 덧붙이는 계정과 무관한 값.

자료는 번지 슬림 매니페스트(M["items"], M["sets"])와 빌드 카탈로그, light.gg 파일(builds/lightgg.json)뿐이다.
서버는 새로 외부에 접속하지 않는다.

- listing_bytes(M): 목록 JSON (원본·gzip·ETag). 매니페스트 버전·카탈로그 mtime·light.gg mtime·시즌 표가 바뀔 때만 다시 만든다.
  서버가 켜질 때 미리 만들지 않는다 (첫 요청 때 한 번).
- detail(h, M, wl, mode): 상세에 덧붙이는 값 (획득처 판본별 줄·꼬리표, 플레이버 글, 세트 효과, 경이 고유 효과, 경이 무기 고정 특성,
  전설 무기의 종결 롤(파밍 카드와 같은 계산)과 같이 쓰면 좋은 무기). 최근 DETAIL_MAX 개만 기억한다.

출처 구분 낱말: 위시리스트 추천 메모 / light.gg 실사용 / 앱 규칙 / 게임 속 설명 / 빌드 카탈로그. 근거가 없으면 비워 둔다.
"""
import gzip, hashlib, json, re, threading
from collections import Counter, OrderedDict
from . import builds, farmcard, gamedata, lightgg

EXOTIC, LEGEND = 6, 5
ARMOR, WEAPON = 2, 3
# 구획: (키, 아이템 종류, 등급, 이름)
SECTIONS = (("xw", WEAPON, EXOTIC, "경이 무기"), ("xa", ARMOR, EXOTIC, "경이 방어구"),
            ("lw", WEAPON, LEGEND, "전설 무기"), ("la", ARMOR, LEGEND, "전설 방어구"))
MATES_MAX = 6          # 같이 쓰면 좋은 무기 수
DETAIL_MAX = 64        # 상세 메모 수 (메모리)
MODES = ("PvE", "PvP")

_lock = threading.Lock()
_list = {"key": None, "body": None, "gz": None, "etag": None, "n": 0}
_detail = {"key": None, "rows": OrderedDict()}


def _key(M):
    builds.resolved(M)                   # 카탈로그 파일이 바뀌었으면 여기서 다시 읽는다 (mtime 갱신)
    return (M.get("version"), id(M["items"]), builds._raw["mtime"], lightgg.mtime(), gamedata.w2s_key(M))


def _snum(d, M):
    return (gamedata.season(d, M) or {}).get("num") or 0


def _real_src(d):
    s = d.get("src")
    return bool(s) and not s.startswith("무작위 특성")


def copies_num(s):
    """light.gg 사본 수 문구 '117.5K+' -> 117500 (정렬용). 모르는 모양이면 0."""
    m = re.match(r"\s*([\d.,]+)\s*([KkMm])?", str(s or ""))
    if not m:
        return 0
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0
    return int(v * {"k": 1e3, "m": 1e6}.get((m.group(2) or "").lower(), 1))


def group_key(d):
    """도감에서 한 장비로 묶는 키: (종류, 등급, 이름, 방어구면 직업). 이름만 같은 경이·전설은 다른 장비다."""
    return (d.get("it"), d.get("tt"), d.get("n"), d.get("c") if d.get("it") == ARMOR else None)


def _in_codex(d):
    return d.get("it") in (ARMOR, WEAPON) and d.get("tt") in (LEGEND, EXOTIC) and bool(d.get("n"))


def build_counts(M):
    """카탈로그에서 장비마다 그것을 쓰는 빌드 수: {group_key: 수}. 무기는 경이·전설 칸 모두, 방어구는 경이(직업 일치)만."""
    cnt = Counter()
    for b in builds.resolved(M)["builds"]:
        keys = set()
        for x in (b.get("exoticWeapons") or []) + (b.get("weapons") or []):
            if not x.get("miss") and x.get("n"):
                keys.add((WEAPON, EXOTIC if x.get("exo") else LEGEND, x["n"], None))
        for x in b.get("exotics") or []:
            if not x.get("miss") and x.get("n"):
                keys.add((ARMOR, EXOTIC, x["n"], b.get("cls")))
        cnt.update(keys)
    return cnt


# ---------------------------------------------------------------- 목록
def listing(M):
    """도감 목록 (파이썬 값). 같은 이름(+방어구는 직업)의 판본은 하나로 묶는다.

    행: {"h": 대표 판본, "n", "e": 영어 이름, "i", "t": 종류 이름, "tt", "it", "b": 버킷, "dm"·"a"(무기), "c"(방어구 직업),
         "s": 가장 최근 판본의 시즌 번호, "w": 그 판본의 워터마크(wms 의 번호), "set": 방어구 세트 해시, "nv": 판본 수,
         "nb": 카탈로그에서 쓰는 빌드 수, "lg": light.gg 사본 수 문구, "cp": 정렬용 사본 수}  — 값이 없는 칸은 싣지 않는다.
    대표 판본: light.gg 통계가 있는 판본 > 최근 시즌 판본 > 획득처 문구가 있는 판본 > 일반판(홀로포일이 아님).
    """
    items = M["items"]
    lg_items = lightgg.data().get("items") or {}
    groups = {}
    for h, d in items.items():
        if _in_codex(d):
            groups.setdefault(group_key(d), []).append((h, d))
    nb = build_counts(M)
    wms, wm_ix, used_sets, seasons = [], {}, {}, {}
    rows = []
    for k, vers in groups.items():
        info = {h: (bool((lg_items.get(h) or {}).get("combos")), _snum(d, M)) for h, d in vers}
        rank = lambda v: (info[v[0]][0], info[v[0]][1], _real_src(v[1]), not v[1].get("hf"), int(v[0]))
        h, d = max(vers, key=rank)
        latest = max(vers, key=lambda v: (info[v[0]][1], v[0] == h, bool(v[1].get("w")), int(v[0])))
        it, tt = d["it"], d["tt"]
        row = {"h": int(h), "n": d["n"], "i": d.get("i"), "t": d.get("t") or "", "tt": tt, "it": it, "b": d.get("b")}
        if d.get("e"):
            row["e"] = d["e"]
        if it == WEAPON:
            row["dm"], row["a"] = d.get("dm"), d.get("a")
        else:
            row["c"] = d.get("c")
            st = next((x.get("set") for x in [d] + [v for _, v in vers] if x.get("set") and str(x["set"]) in (M.get("sets") or {})), None)
            if st:
                row["set"] = st
                used_sets[str(st)] = M["sets"][str(st)].get("n") or ""
        sn = info[latest[0]][1]
        if sn:
            row["s"] = sn
            if str(sn) in (M.get("seasons") or {}):
                seasons[str(sn)] = M["seasons"][str(sn)][0]
        wm = latest[1].get("w") or d.get("w")
        if wm:
            if wm not in wm_ix:
                wm_ix[wm] = len(wms)
                wms.append(wm)
            row["w"] = wm_ix[wm]
        if len(vers) > 1:
            row["nv"] = len(vers)
        if nb.get(k):
            row["nb"] = nb[k]
        pop = next(((vh, e) for vh, e in ((vh, lg_items.get(vh)) for vh, _ in sorted(vers, key=rank, reverse=True))
                    if e and e.get("combos")), None)
        if pop:
            row["lg"] = pop[1].get("copies") or "?"
            row["cp"] = copies_num(pop[1].get("copies"))
        rows.append({k2: v for k2, v in row.items() if v is not None})
    rows.sort(key=lambda r: (r["n"], r.get("c", -1), r["h"]))
    counts = {s: sum(1 for r in rows if r["it"] == it and r["tt"] == tt) for s, it, tt, _ in SECTIONS}
    lg = lightgg.data()
    return {"sections": [{"k": s, "it": it, "tt": tt, "n": name, "count": counts[s]} for s, it, tt, name in SECTIONS],
            "rows": rows, "wms": wms, "sets": used_sets, "seasons": seasons,
            "lightgg": {"date": lg.get("collected"), "n": len(lg_items)} if lg_items else None,
            "catalog": builds.resolved(M).get("updated")}


def listing_bytes(M):
    """(JSON 원본 bytes, gzip bytes, ETag). 키가 그대로면 만들어 둔 것을 그대로 준다."""
    key = _key(M)
    with _lock:
        if _list["key"] == key:
            return _list["body"], _list["gz"], _list["etag"]
    data = listing(M)
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    gz = gzip.compress(body, 6)
    etag = '"cx-' + hashlib.sha1(body).hexdigest()[:16] + '"'
    with _lock:
        _list.update(key=key, body=body, gz=gz, etag=etag, n=len(data["rows"]))
    return body, gz, etag


# ---------------------------------------------------------------- 상세
def versions(h, M):
    """장비 h 와 같은 장비(group_key 가 같은)의 판본 [(해시, 정의)] (해시 순)."""
    items = M["items"]
    d = items.get(str(h)) or {}
    if not _in_codex(d):
        return []
    builds.resolved(M)
    with builds._lock:
        names = builds._resolved["names"]
    k = group_key(d)
    hs = names.get((d["it"], d["n"])) or [int(h)]
    out = [(int(x), items[str(x)]) for x in hs if str(x) in items and group_key(items[str(x)]) == k]
    return sorted(out) or [(int(h), d)]


def _perk(ph, M):
    p = M["items"].get(str(ph)) or {}
    return {"h": int(ph), "n": p.get("n") or str(ph), "i": p.get("i"), "d": p.get("d") or ""}


def _does(roll, M):
    """'이 조합이 하는 일': 최상위 순위(공동이면 모두) 조합의 특성을 게임 속 설명 전체로. 열 순서, 같은 특성은 한 번."""
    combos = (roll or {}).get("combos") or []
    ranks = [c.get("rank") for c in combos if (c.get("rank") or 0) > 0]
    if not ranks:
        return []
    best, out, seen = min(ranks), [], set()
    for c in combos:
        if c.get("rank") != best:
            continue
        for p in c.get("perks") or []:
            if p.get("h") in seen:
                continue
            seen.add(p.get("h"))
            out.append(dict(_perk(p["h"], M), col=p.get("col")))
    out.sort(key=lambda p: p.get("col") or 0)
    return out


def mates(d, M):
    """같이 쓰면 좋은 무기 (전설 무기). 카탈로그에서 이 무기를 쓰는 빌드에 함께 들어간 다른 무기를 센다.

    이 무기를 쓰는 빌드가 없으면 같은 종류·속성의 전설 무기를 쓰는 빌드 기준(앱이 고름). 그것도 없으면 None.
    다른 칸 무기를 먼저, 모자라면 같은 칸 무기로 채운다. 돌려주는 값: {"by": "builds"|"type", "n": 기준 빌드 수, "rows": [...]}
    """
    items = M["items"]
    blist = builds.resolved(M)["builds"]
    weapons_of = lambda b: [x for x in (b.get("exoticWeapons") or []) + (b.get("weapons") or []) if not x.get("miss") and x.get("h")]
    is_me = lambda x: x["n"] == d["n"] and not x.get("exo")
    users = [b for b in blist if any(is_me(x) for x in weapons_of(b))]
    by, skip = "builds", {(d["n"], False)}
    if not users:
        same_kind = lambda x: not x.get("exo") and (items.get(str(x["h"])) or {}).get("t") == d.get("t") and \
            (items.get(str(x["h"])) or {}).get("dm") == d.get("dm")
        users = [b for b in blist if any(same_kind(x) for x in weapons_of(b))]
        skip |= {(x["n"], False) for b in users for x in weapons_of(b) if same_kind(x)}      # 같은 종류 무기는 대체재라 짝으로 세지 않는다
        by = "type"
    if not users:
        return None
    cnt, rep = Counter(), {}
    for b in users:
        seen = set()
        for x in weapons_of(b):
            k = (x["n"], bool(x.get("exo")))
            if k in skip or k in seen:
                continue
            seen.add(k)
            cnt[k] += 1
            rep.setdefault(k, x)
    if not cnt:
        return None
    rows = []
    for k, n in cnt.items():
        x = rep[k]
        xd = items.get(str(x["h"])) or {}
        rows.append({"h": int(x["h"]), "n": x["n"], "i": x.get("i") or xd.get("i"), "t": xd.get("t") or "", "dm": xd.get("dm"),
                     "b": xd.get("b"), "tt": xd.get("tt"), "k": n, "same": xd.get("b") == d.get("b")})
    rows.sort(key=lambda r: (r["same"], -r["k"], r["n"]))
    return {"by": by, "n": len(users), "rows": rows[:MATES_MAX]}


def _lg_head(vers):
    h, e = lightgg.entry([vh for vh, _ in sorted(vers, key=lambda v: -v[0])])
    if not e:
        return None
    lg = lightgg.data()
    url = (lg.get("url") or "https://www.light.gg/db/items/{h}/").replace("{h}", str(h))
    return {"h": int(h), "copies": e.get("copies"), "date": lg.get("collected"), "url": url}


def _compute(h, M, wl, modes):
    items = M["items"]
    d = items.get(str(h)) or {}
    vers = versions(h, M)
    out = {"nv": len(vers), "w": d.get("w"),
           "fl": d.get("fl") or next((x.get("fl") for _, x in vers if x.get("fl")), None),
           "acq": farmcard.acquire(vers, h, M)}
    lg = _lg_head(vers)
    if lg:
        out["lg"] = lg
    if d["it"] == ARMOR:
        sg = (M.get("statGroups") or {}).get(str(d.get("sg"))) or []
        out["astats"] = [((M.get("stats") or {}).get(str(s[0])) or {}).get("n") for s in sg
                         if ((M.get("stats") or {}).get(str(s[0])) or {}).get("n")]
        st = d.get("set") or next((x.get("set") for _, x in vers if x.get("set")), None)
        sd = (M.get("sets") or {}).get(str(st)) if st else None
        if sd:
            out["set"] = {"h": st, "n": sd.get("n") or "",
                          "perks": [{"need": p.get("need"), "n": p.get("n"), "d": p.get("d") or "", "i": p.get("i")}
                                    for p in sd.get("perks") or []]}
        xp = d.get("xp") or next((x.get("xp") for _, x in vers if x.get("xp")), None)
        if xp and (items.get(str(xp)) or {}).get("n"):
            out["xp"] = _perk(xp, M)
        return out
    hs = [vh for vh, _ in vers]
    if d.get("tt") == EXOTIC:
        c = farmcard._core(hs, "PvE", M, wl)
        if c:
            out["fixed"], choices = farmcard.exotic_perks(c, M, cut=False)
            if choices:
                out["choices"] = choices
        return out
    end = {}
    for m in modes:
        e = farmcard.endgame(hs, M, wl, m)
        if e:
            e["does"] = _does(e["roll"], M)
            end[m] = e
    if end:
        out["end"] = end
    mt = mates(d, M)
    if mt:
        out["mates"] = mt
    return out


def detail(h, M, wl=None, mode=None):
    """/api/item 응답의 "codex" 칸. 도감 대상이 아니면 None. mode("PvE"/"PvP")를 주면 종결 롤은 그 용도만 계산한다.

    여러 요청이 같은 값을 함께 쓴다 -> 받은 쪽에서 고치면 안 된다.
    """
    d = M["items"].get(str(h)) or {}
    if not _in_codex(d):
        return None
    modes = (mode,) if mode in MODES else MODES
    key = _key(M) + (id(wl), getattr(wl, "loaded_at", None))
    with _lock:
        if _detail["key"] != key:
            _detail.update(key=key, rows=OrderedDict())
        rows = _detail["rows"]
        hit = rows.get((int(h), modes))
        if hit is not None:
            rows.move_to_end((int(h), modes))
            return hit
    val = _compute(int(h), M, wl, modes)
    with _lock:
        if _detail["key"] == key:
            rows[(int(h), modes)] = val
            while len(rows) > DETAIL_MAX:
                rows.popitem(last=False)
    return val
