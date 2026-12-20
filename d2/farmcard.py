"""무기 파밍 카드: 빌드의 무기 칸마다 "무엇을, 어떤 롤로, 어디서, 못 얻으면 무엇을".

스냅샷(인벤토리) 없이 빌드·매니페스트·위시리스트만으로 만든다. 그래서 캐릭터가 없거나 공개 정보뿐인 사용자에게도 보여 줄 수 있다.
보유 정보는 attach_owned() 가 나중에 덧붙인다.

부르는 법 (builds.analyze 안에서, 캐릭터가 없어 일찍 돌아가기 전에):

    from . import farmcard
    cards = farmcard.cards(b, M, wl, feats=advice.features(b, M), catalog=resolved(M)["builds"])
    #   b: resolved() 의 빌드 하나.  wl 이 None 이어도 된다(목표 조합 없이 나온다).
    #   usage_block: usage.for_view() 의 블록 또는 usage.for_build() 결과. 안 주면 usage.for_build(b, M) 를 직접 부른다.
    #   catalog: resolved(M)["builds"]. 안 주면 builds.resolved(M) 를 직접 부른다.
    #   결과는 빌드 id + 매니페스트 버전 + 위시리스트 시각 + 사용 통계 파일에만 달려 있다 -> 호출 쪽에서 메모해도 된다.
    out["cards"] = farmcard.attach_owned(cards, snap, cid, M, wl) if snap else cards
    #   attach_owned 는 cards 를 고치지 않고 복사본을 돌려준다 (메모한 값을 그대로 넘겨도 안전하다).

기존 필드(slots[].top[].keys, farm[].roll, where)를 같은 값으로 맞출 때:

    w = farmcard.find(cards, x["n"])          # 카드 속 그 무기 (없으면 None)
    farmcard.keys(w)                          # 핵심 특성 이름 = 1순위 목표 조합의 3열·4열 특성 (equivalents 에 넘긴 것과 같다)
    farmcard.legacy_roll(w)                   # {"names","sup","of","god","tags"} 또는 None  (farm[].roll 모양)
    farmcard.where_line(w)                    # 획득처 한 줄 (판본 표기 포함). 없으면 None
    farmcard.weapon(b, x, M, wl)              # 카드 전체가 아니라 무기 하나만 필요할 때

원칙
- 표시 판본 하나를 정하고(최근 시즌) 획득처·특성 풀·목표 조합을 모두 그 판본에서 뽑는다. 위시리스트가 옛 판본에만 있으면
  그 판본을 표시 판본으로 삼고 ver.old / ver.note 로 알린다.
- 목표 조합은 위시리스트 추천 조합 중 표시 판본의 3열·4열로 실제로 끼울 수 있는 것만. 순서는 ① 공략이 적은 특성을 담은 조합
  ② 위시리스트 순위(빌드 용도 표기 우선). 연계 점수(advice.synergy)로 순위를 바꾸지 않는다.
- 총열·탄창은 한 줄을 임의로 고르지 않고 열마다 추천 메모가 많은 것 1~2개를 메모 수와 함께 준다.
- 걸작·기원 특성·개조 부품은 기존 규칙(upgrade.ideal, advice.origin_advice, advice.weapon_mod) 그대로다 ("앱 규칙" 표기는 그 값에 들어 있다).
- 획득처는 판본별로 나눈다. 꼬리표(tags)는 번지 데이터에 있는 사실만 적고 쉬움·어려움을 평가하지 않는다.
- 대체 무기: 전설은 advice.equivalents(비슷한 무기), 경이·빈 칸은 같은 하위 직업의 다른 공략과 실사용 통계. 경이는 대안으로 내지 않는다.
- sup/of 는 사람 수가 아니라 위시리스트 추천 메모 수다 (화면 표기: "추천 메모 n/m개").
"""
import threading
from . import advice, gamedata, lightgg, usage
from .model import WEAPON_BUCKETS

EXOTIC = 6
SLOT_NAME = dict(zip(WEAPON_BUCKETS, ("물리", "에너지", "파워")))
PVP_MODES = ("crucible", "ironbanner")
DESC_MAX = 200          # 특성 설명 자르는 길이
COMBO_MAX = 3           # 목표 조합 수
ALT_MAX = 6             # 대체 그룹 하나에 싣는 무기 수 (나머지는 more)
PART_MAX = 2            # 총열·탄창 열마다 싣는 수
WHERE_MAX = 4
ALT_WHERE_MAX = 1
VENDOR_TAG_MAX = 3
CHOICE_MAX = 2          # 경이 무기의 특성 열에 선택지가 이보다 많으면 이름을 싣지 않고 수만 알린다 (화면이 '특성 전체 보기'로 안내)
ALT_VENDOR_TAG_MAX = 1
ALL_VERSIONS = -1       # equivalents 의 ver: 확장팩 잠김으로 순서를 바꾸지 않는다 (보유 여부는 여기서 모른다)
USAGE_RATIO_MIN = 10    # 통계 분모가 이보다 작으면 비율 대신 "n명 중 k명"
NOTE_EXOTIC = "경이 고유 효과는 대체되지 않습니다"
NOTE_EMPTY = "공략이 이 칸을 정하지 않았습니다"
LABEL = {"similar": "비슷한 무기 (앱이 고름)",
         "other_builds": "같은 하위 직업의 다른 공략이 이 칸에 쓰는 무기",
         "usage": "이 조합 사용자들이 이 칸에 쓴 무기 (실사용 통계)"}
NOTE_SIMILAR = ("같은 종류·탄약의 전설 무기 중 속성·프레임·목표 특성이 겹치는 것입니다. "
                "지금 얻을 수 있는지는 번지 데이터로 확인되지 않습니다.")
NOTE_OTHER = "경이 방어구와 운용이 다른 공략입니다. 이 공략의 제작자가 고른 무기는 아닙니다."

_lock = threading.Lock()
_memo = {"key": None, "core": {}, "peers": {}, "traits": None}
MEMO_MAX = 1500


def roll_mode(b):
    """위시리스트 조합의 PvE/PvP 구분 (builds.roll_mode 와 같다): 시련의 장·강철 깃발은 PvP."""
    return "PvP" if b.get("mode") in PVP_MODES else "PvE"


def _cut(s):
    return (s or "")[:DESC_MAX]


def _plug(h, M, **kw):
    pd = M["items"].get(str(h)) or {}
    return dict({"h": int(h), "n": pd.get("n") or str(h), "i": pd.get("i"), "d": _cut(pd.get("d"))}, **kw)


def _season(d, M):
    return gamedata.season(d, M) or {}


def _snum(d, M):
    return _season(d, M).get("num") or 0


def _ver_label(num):
    return f"시즌 {num}" if num else "다른"


def _src(d):
    """획득처 문구. '무작위 특성 …' 안내문은 획득처가 아니다."""
    s = d.get("src")
    return gamedata.source_body(s) if s and not s.startswith("무작위 특성") else None


def _store(M, wl):
    """매니페스트·위시리스트가 바뀌면 비우는 메모 (무기 판본 묶음 하나의 계산은 빌드와 무관하다)."""
    key = (M.get("version"), id(M["items"]), id(wl), getattr(wl, "loaded_at", None), gamedata.w2s_key(M))
    with _lock:
        if _memo["key"] != key or len(_memo["core"]) > MEMO_MAX:
            _memo.update(key=key, core={}, peers={}, traits=None)
        return _memo


# ---------------------------------------------------------------- 판본·특성 풀
def _columns(d, M):
    """무기 정의의 특성 열: [{"k": 열 종류, "random", "hs": 지금 나오는 plug 해시}] (gamedata.perk_pool 과 같은 열 구분)."""
    items, sets = M["items"], M.get("plugSets") or {}
    cols = []
    for ref, rnd in d.get("ps") or []:
        groups = ([ref] if isinstance(ref, list) else sets.get(str(ref))) or []
        named = [[h for h in hs if (items.get(str(h)) or {}).get("n")] for hs in groups[:2]]
        first = next((h for hs in named for h in hs), None)
        if first is not None:
            cols.append({"pc": items[str(first)].get("pc") or "", "random": bool(rnd), "hs": named[0]})
    for col, kind in zip(cols, gamedata._column_kinds([c["pc"] for c in cols])):
        col["k"] = kind
    return cols


def _top_rolls(h, mode, wl):
    return wl.top_rolls(h, mode, 10 ** 6) if wl else []


def _pick_version(vers, M, wl, mode, exo, seen=None):
    """표시 판본: 최근 시즌 판본. 위시리스트가 옛 판본에만 있으면 그 판본 (old=True).

    같은 시즌의 판본이 여럿이면(홀로포일 등) 추천 조합이 있는 것, 일반판, 메모가 많은 것, 획득처 문구가 있는 것 순.
    돌려주는 값: (해시, 정의, old, note). seen: dict 를 주면 판본별 위시리스트 집계({해시: top_rolls 전체})를 담아 준다
    (고른 판본의 목표 조합을 만들 때 같은 집계를 다시 하지 않게).
    """
    rolls = {}
    for h, _ in vers:
        raw = getattr(wl, "raw", None)
        listed = not isinstance(raw, dict) or str(h) in raw or "-" + str(h) in raw      # 위시리스트에 없는 판본은 집계할 것이 없다
        top = [] if exo or not wl or not listed else _top_rolls(h, mode, wl)
        if seen is not None:
            seen[int(h)] = top
        rolls[h] = top[0]["of"] if top else 0
    key = lambda v: (_snum(v[1], M), bool(rolls[v[0]]), not v[1].get("ad"), rolls[v[0]], bool(_src(v[1])),
                     not v[1].get("hf"), -int(v[0]))
    ranked = sorted(vers, key=key, reverse=True)
    h, d = ranked[0]
    if exo or rolls[h]:
        return h, d, False, None
    older = next((v for v in ranked if rolls[v[0]]), None)
    if older:
        num = _snum(older[1], M)
        same = num == _snum(d, M)
        note = None if same else f"위시리스트가 옛 판본({'시즌 ' + str(num) if num else '시즌 확인 불가'})에만 있어 그 판본 기준"
        return older[0], older[1], not same, note
    return h, d, False, None


def _where(vers, h, d, M, limit=WHERE_MAX):
    """판본별 획득처 문구: [{"text","season","snum","cur"}] 표시 판본 것 먼저, 그다음 최근 시즌. 옛 판본 문구를 합치지 않는다."""
    out = []
    for vh, vd in sorted(vers, key=lambda v: (-_snum(v[1], M), int(v[0]))):
        s = _src(vd)
        if not s:
            continue
        sn = _season(vd, M)
        cur = int(vh) == int(h) or (bool(vd.get("w")) and vd.get("w") == d.get("w"))
        row = next((r for r in out if r["text"] == s and r["snum"] == sn.get("num")), None)
        if row:
            row["cur"] = row["cur"] or cur
        else:
            out.append({"text": s, "season": sn.get("name"), "snum": sn.get("num"), "cur": cur})
    out.sort(key=lambda r: (not r["cur"], -(r["snum"] or 0)))
    return out[:limit]


def _tags(vers, h, d, where, M, x=None, lite=False, newer=None):
    """사실 꼬리표: [{"k","t","why"}]. 평가어(쉬움·어려움)는 만들지 않는다. lite: 대체 무기용(상인 1개, 출시 시즌 생략).

    newer: 표시 판본이 옛 판본일 때 가장 최근 판본 {"d","snum"} — 그 판본의 상인 분류 근거를 판본을 적어 덧붙인다.
    """
    out = []
    for word, k, label in (("레이드", "raid", "레이드 전리품"), ("던전", "dungeon", "던전 전리품")):
        r = next((r for r in where if word in r["text"] and r["cur"]), None) or next((r for r in where if word in r["text"]), None)
        if r:
            old = "" if r["cur"] else f" ({_ver_label(r['snum'])} 판본 기준)"
            out.append({"k": k, "t": label + old, "why": f"획득처 문구 '{r['text']}'"})
    if d.get("cr"):
        out.append({"k": "craft", "t": "제작 가능", "why": "번지 데이터에 제작 패턴이 있음"})
    else:
        other = next((vd for _, vd in vers if vd.get("cr")), None)
        if other:
            out.append({"k": "craft", "t": f"제작 가능 ({_ver_label(_snum(other, M))} 판본)", "why": "번지 데이터에 제작 패턴이 있음"})
    same = [vd for vh, vd in vers if int(vh) == int(h) or (vd.get("w") and vd.get("w") == d.get("w"))] or [d]
    cap = ALT_VENDOR_TAG_MAX if lite else VENDOR_TAG_MAX
    seen = []
    for vd in same:
        for v in vd.get("vc") or []:
            if not isinstance(v, dict) or not v.get("v"):
                continue
            label = v["v"] + (f" — {v['c']}" if v.get("c") and v["c"] != v["v"] else "")
            if label not in seen:
                seen.append(label)
                if len(seen) <= cap:
                    out.append({"k": "vendor", "t": f"{label} 목록에 있음(지금 판매 여부는 아님)",
                                "why": "번지 상인 정의" + (" · 대리 아이템 연결" if v.get("px") else "")})
    if not seen:
        for name in gamedata.vendors(same, M)[:cap]:
            seen.append(name)
            out.append({"k": "vendor", "t": f"{name} 목록에 있음(지금 판매 여부는 아님)", "why": "번지 상인 정의"})
    if newer:
        labels = []
        for v in newer["d"].get("vc") or []:
            if isinstance(v, dict) and v.get("v"):
                label = v["v"] + (f" — {v['c']}" if v.get("c") and v["c"] != v["v"] else "")
                if label not in labels and label not in seen:
                    labels.append(label)
        for label in labels[:1 if lite else 2]:
            out.append({"k": "vendor", "t": f"{label} 목록에 있음(지금 판매 여부는 아님) — {_ver_label(newer['snum'])} 판본",
                        "why": "번지 상인 정의 (표시 판본과 다른 판본)"})
    # 확장팩·던전 열쇠: 표시 판본(과 같은 워터마크 판본)의 입장·구매 조건만 단정한다.
    # 다른 판본에만 근거가 있으면 그 판본을 적는다 (옛 판본의 조건을 표시 판본 것처럼 말하지 않는다)
    rq, other = gamedata.req_of(same), ""
    if not any(vd.get("rq") for vd in same):
        rest = [vd for _, vd in vers if not any(vd is s for s in same)]
        rq = gamedata.req_of(rest)
        if rq:
            other = f" ({_ver_label(_snum(next(vd for vd in rest if vd.get('rq')), M))} 판본 기준)"
    key, why = None, None
    if x and x.get("reqc") and x.get("req"):
        key, why, other = x["req"], "공략 카탈로그 표기", ""
    elif rq and (rq[0] in gamedata.VERSION_BIT or rq[0].endswith(gamedata.DUNGEON)):
        key, why = rq[0], gamedata.BASIS_TEXT.get(rq[1], "{}").format(rq[2] if len(rq) > 2 else "")
        if other:
            why += " (표시 판본과 다른 판본)"
    if key:
        name = gamedata.expansion_name(key, M)
        out.append({"k": "dlc", "t": (f"{name} 필요" if key.endswith(gamedata.DUNGEON) else f"확장팩 {name} 필요") + other, "why": why})
    sn = _season(d, M)
    if not lite and sn.get("num"):
        out.append({"k": "season", "t": f"출시: 시즌 {sn['num']}", "why": sn.get("name") or ""})
    if not seen and not any(r["cur"] for r in where):
        out.append({"k": "unknown", "t": "획득처 확인 불가",
                    "why": "표시 판본에 획득처 문구·상인 목록이 없음" + (" (다른 판본의 문구만 있음)" if where else "")})
    return out


def _combos(h, cols, mode, M, wl, seen=None):
    """표시 판본의 3열·4열로 실제 끼울 수 있는 위시리스트 추천 조합 전부 (위시리스트 순위 순).

    돌려주는 값: (조합 목록, 위시리스트에 조합이 있었는지). 조합: {"perks": [3열, 4열], "sup","of","tags","god","strong","lv": 지지 수준}
    """
    rows = seen[int(h)] if seen and int(h) in seen else _top_rolls(h, mode, wl)
    c3 = next((c for c in cols if c["k"] == "perk3"), None)
    c4 = next((c for c in cols if c["k"] == "perk4"), None)
    if not rows or not c3 or not c4:
        return [], bool(rows)
    m3, m4 = {}, {}
    for m, c in ((m3, c3), (m4, c4)):
        for ph in c["hs"]:
            m.setdefault(wl.canon(ph), ph)
    out = []
    for r in rows:
        a, b = r["pair"]
        if a in m3 and b in m4:
            pair = (m3[a], m4[b])
        elif b in m3 and a in m4:
            pair = (m3[b], m4[a])
        else:
            continue                      # 이 판본에서는 함께 끼울 수 없는 조합 (다른 판본의 풀이거나 같은 열)
        fits = not mode or mode in r["tags"] or not r["tags"]
        out.append({"perks": [_plug(pair[0], M, col=3), _plug(pair[1], M, col=4)], "sup": r["sup"], "of": r["of"],
                    "tags": r["tags"], "god": r["god"], "strong": r["strong"], "lv": (fits, r["strong"], r["sup"], r["god"])})
    return out, True


def _parts(h, cols, kind, M, wl):
    """총열·탄창 열에서 추천 메모가 많은 것 1~2개: [{"h","n","i","d","sup"}] (메모가 없으면 빈 목록)."""
    col = next((c for c in cols if c["k"] == kind), None)
    if not col or not wl:
        return []
    sup = {}
    for r in wl.prepared(h)["rolls"]:
        if not r["trash"]:
            for c in r["perks"]:
                sup.setdefault(c, set()).add(r["note"])
    best = {}
    for ph in col["hs"]:
        n = len(sup.get(wl.canon(ph)) or ())
        name = (M["items"].get(str(ph)) or {}).get("n")
        if n and name and name not in best:
            best[name] = (n, ph)
    rows = sorted(best.items(), key=lambda x: (-x[1][0], x[0]))[:PART_MAX]
    return [_plug(ph, M, sup=n) for _, (n, ph) in rows]


def _core(hs, mode, M, wl, force=None):
    """무기(같은 이름의 판본 묶음) 하나의 빌드와 무관한 계산. force: 표시 판본을 그 해시로 고정(비슷한 무기 후보)."""
    store = _store(M, wl)
    key = (tuple(hs), mode, force)
    hit = store["core"].get(key)
    if hit is not None:
        return hit
    items = M["items"]
    vers = [(int(h), items[str(h)]) for h in hs if (items.get(str(h)) or {}).get("it") == 3]
    if not vers:
        return None
    exo = any(d.get("tt") == EXOTIC for _, d in vers)
    seen = {}
    if force is not None and any(h == int(force) for h, _ in vers):
        h, d, old, note = int(force), items[str(force)], False, None
    else:
        h, d, old, note = _pick_version(vers, M, wl, mode, exo, seen)
    sn = _season(d, M)
    cols = _columns(d, M)
    where = _where(vers, h, d, M)
    frame = next((c for c in cols if c["k"] == "intrinsic" and c["hs"]), None)
    newer = None
    if old:                               # 더 최근 판본이 있다는 사실과 그 판본의 상인 분류 근거는 따로 알린다
        nh, nd = max(vers, key=lambda v: (_snum(v[1], M), not v[1].get("ad"), not v[1].get("hf"), -v[0]))
        newer = {"h": nh, "d": nd, "season": _season(nd, M).get("name"), "snum": _snum(nd, M) or None}
    c = {"h": int(h), "d": d, "vers": vers, "exo": exo, "cols": cols, "where": where, "newer": newer,
         "ver": {"h": int(h), "season": sn.get("name"), "snum": sn.get("num"), "old": old, "note": note},
         "frame": {k: v for k, v in _plug(frame["hs"][0], M).items() if k != "h"} if frame else None,
         "combos": [], "listed": False, "of": 0}
    if not exo:
        c["combos"], c["listed"] = _combos(h, cols, mode, M, wl, seen)
        c["of"] = gamedata.curators(h, wl)
    if newer:
        c["ver"]["newer"] = {k: newer[k] for k in ("h", "season", "snum")}
    with _lock:
        store["core"][key] = c
    return c


def _base(c, x=None):
    """카드·대체 무기에 공통인 머리 부분."""
    d = c["d"]
    return {"h": c["h"], "n": (x or {}).get("n") or d.get("n"), "i": d.get("i"), "t": d.get("t") or "", "dm": d.get("dm"),
            "a": d.get("a"), "b": d.get("b"), "exo": c["exo"], "ver": c["ver"]}


# ---------------------------------------------------------------- 공략이 적은 특성
def _trait_index(M, wl):
    """영어 이름(소문자) -> 3·4열 특성 plug 정의 (weapon_traits 를 한국어로 바꿀 때만 만든다)."""
    store = _store(M, wl)
    if store["traits"] is None:
        ix = {}
        for d in M["items"].values():
            if d.get("pc") == "frames" and d.get("tt") != 3 and d.get("e"):
                ix.setdefault(d["e"].lower(), d)
        store["traits"] = ix
    return store["traits"]


def _raw_weapon_traits(b):
    """카탈로그 원본의 weapon_traits (resolved 가 넘겨주지 않을 때). 없으면 {}."""
    try:
        from . import builds
        raw = next((x for x in builds._catalog().get("builds") or [] if x.get("id") == b.get("id")), None)
        return (raw or {}).get("weapon_traits") or {}
    except Exception:
        return {}


def guide_traits(b, x, M, wl=None):
    """공략이 적은 특성: (목록 [{"n","i","d"}], 그 무기 전용인지).

    카탈로그 weapon_traits 에 이 무기 항목이 있으면 그것(무기 전용), 없으면 빌드의 traits(빌드 전체에 적힌 특성).
    weapon_traits 값은 영어 이름 목록 또는 resolved 가 바꿔 둔 [{"n","i","d"}] 목록 둘 다 받는다.
    """
    wt = b.get("weapon_traits")
    if wt is None:
        wt = _raw_weapon_traits(b)
    own = None
    if isinstance(wt, dict) and wt:
        low = {str(k).lower(): v for k, v in wt.items()}
        own = low.get((x.get("en") or "").lower()) or low.get((x.get("n") or "").lower())
    if own and isinstance(own, (list, tuple)):
        out = []
        for t in own:
            if isinstance(t, dict):
                if not t.get("miss") and t.get("n"):
                    out.append({"n": t["n"], "i": t.get("i"), "d": _cut(t.get("d"))})
                continue
            d = _trait_index(M, wl).get(str(t).lower())
            if d:
                out.append({"n": d["n"], "i": d.get("i"), "d": _cut(d.get("d"))})
        if out:
            return out, True
    return [{"n": t["n"], "i": t.get("i"), "d": _cut(t.get("d"))} for t in b.get("traits") or []
            if not t.get("miss") and t.get("n")], False


# ---------------------------------------------------------------- 무기 하나
def _rank(combos):
    """위시리스트 지지 수준이 같은 조합은 같은 순위."""
    lvs = sorted({c["lv"] for c in combos}, reverse=True)
    return {lv: i + 1 for i, lv in enumerate(lvs)}


def _roll(c, b, x, M, wl, feats, mode):
    d, cols, items = c["d"], c["cols"], M["items"]
    gts, own = guide_traits(b, x, M, wl)
    col_of = {}                           # 특성 이름 -> [(열 번호, plug 해시)]
    for k, kind in ((3, "perk3"), (4, "perk4")):
        for cc in cols:
            if cc["k"] == kind:
                for ph in cc["hs"]:
                    n = (items.get(str(ph)) or {}).get("n")
                    if n and not any(kk == k for kk, _ in col_of.get(n, ())):
                        col_of.setdefault(n, []).append((k, ph))
    names = {t["n"] for t in gts if t["n"] in col_of}
    rank = _rank(c["combos"])
    rows = [dict(cb, by="wishlist", rank=rank[cb["lv"]]) for cb in c["combos"]]
    hit = lambda cb: sum(1 for p in cb["perks"] if p["n"] in names)
    guided = sorted((r for r in rows if hit(r)), key=lambda r: -hit(r))          # 안정 정렬: 같은 수면 위시리스트 순서
    gsrc = "weapon" if own else "build"   # weapon: 출처가 이 무기에 적은 특성 / build: 빌드 전체 목록의 특성(어느 무기용인지 기록 없음)
    for r in guided:
        r["by"], r["gsrc"] = "guide_trait", gsrc
    ordered = guided + [r for r in rows if not hit(r)]
    if own and not any(hit(r) >= 2 for r in guided):
        # 출처가 이 무기의 3열·4열을 둘 다 적었는데(weapon_traits) 위시리스트에 그 조합이 없으면, 출처 조합을 맨 앞에 싣는다
        # (추천 메모 0개, 순위 없음). 빌드 전체에 적힌 특성(traits)으로는 조합을 만들지 않는다: 어느 무기의 어느 짝인지 출처에
        # 기록이 없어 앱이 짝지으면 지어낸 목표가 된다 — 그런 특성은 guide_traits 로 보여 주기만 한다.
        gn = [t["n"] for t in gts if t["n"] in col_of]
        pairs = [(p3, p4) for a in gn for b_ in gn if a != b_
                 for k3, p3 in col_of[a] if k3 == 3 for k4, p4 in col_of[b_] if k4 == 4]
        if pairs:
            pair = pairs[0]
            ordered.insert(0, {"perks": [_plug(pair[0], M, col=3), _plug(pair[1], M, col=4)], "sup": 0, "of": c["of"],
                               "tags": [], "god": False, "strong": False, "lv": None, "by": "guide_trait", "gsrc": "weapon",
                               "rank": 0})
    shown = ordered[:COMBO_MAX]
    last = shown[-1] if shown else None
    tied_more = sum(1 for r in ordered[COMBO_MAX:] if r["by"] == last["by"] and r["lv"] == last["lv"]) if last else 0
    combos = [dict({"perks": r["perks"], "sup": r["sup"], "of": r["of"], "tags": r["tags"], "by": r["by"], "weak": r["sup"] <= 1,
                    "god": r["god"], "rank": r["rank"]}, **({"gsrc": r["gsrc"]} if r.get("gsrc") else {})) for r in shown]
    # 보유 판정용 목표: 화면에 실린 조합("shown") + 실리지 않았지만 마지막으로 실린 조합과 지지 수준이 같거나 높은 조합("tied").
    # 동률을 COMBO_MAX 로 자르는 것은 화면 사정일 뿐이라, 잘린 동률 조합을 가진 사본을 '목표 조합 없음'이라고 하지 않는다
    pair_of = lambda r: (r["perks"][0]["n"], r["perks"][1]["n"])
    targets = [(pair_of(r), "shown") for r in shown]
    if last and last["lv"] is not None:
        targets += [(pair_of(r), "tied") for r in ordered[COMBO_MAX:] if r["lv"] is not None and r["lv"] >= last["lv"]]
    mode_note = None
    if c["combos"] and not any(cb["lv"][0] for cb in c["combos"]):  # 위시리스트 조합은 있는데 빌드 용도로 표기된(또는 용도 표기가 없는) 것이 없다
        other = sorted({t for cb in combos for t in cb["tags"]})
        mode_note = f"{mode} 추천 조합 없음 — {'·'.join(other) or '다른 용도'} 조합"
    none_why = None
    if not combos:
        none_why = ("위시리스트를 불러오지 못했습니다" if not wl else
                    "추천 조합이 이 판본의 3열·4열 특성 풀에 없습니다" if c["listed"] else "위시리스트에 이 무기의 추천 조합이 없습니다")
    keys_ = [p["n"] for p in combos[0]["perks"]] if combos else []
    if not keys_:                        # 추천 조합이 없으면 공략이 적은 특성 중 이 무기에 나오는 것 (열마다 하나)
        used = set()
        for t in gts:
            k = next((k for k, _ in col_of.get(t["n"], ()) if k not in used), None)
            if k:
                used.add(k)
                keys_.append(t["n"])
    gt_out = []
    for t in gts:
        at = sorted({k for k, _ in col_of.get(t["n"], ())})
        g = dict(t, in_pool=bool(at), src="weapon" if own else "build")
        if at:
            g["col"] = at[0] if len(at) == 1 else at
        gt_out.append(g)
    from . import upgrade                 # upgrade 가 builds 를 들여오므로 여기서 들여온다 (builds -> farmcard 순환 방지)
    idl = upgrade.ideal(d, c["h"], M, wl, mode)
    first = (idl.get("list") or [None])[0]
    mw = {"n": first["n"], "src": idl["src"], "c": first.get("c") or 0, "of": idl.get("n") or 0} if first else None
    mod = advice.weapon_mod(d, M)
    if mod and mod.get("d"):
        mod = dict(mod, d=_cut(mod["d"]))
        if mod.get("alt"):
            mod["alt"] = dict(mod["alt"], d=_cut(mod["alt"].get("d")))
    org = advice.origin_advice(d, M, feats, None)
    origin = None
    if org:
        best = dict(org["best"], d=_cut(org["best"].get("d")))
        if org["others"]:
            origin = {"best": best, "why": org["why"],
                      "others": [{"h": o["h"], "n": o["n"], "i": o["i"], "score": o["score"]} for o in org["others"][:3]]}
        else:                            # 하나뿐이면 고를 것이 없다 -> 점수·이유 없이 이름만
            origin = {"best": {k: best.get(k) for k in ("h", "n", "i", "d")}, "others": [], "why": None, "only": True}
    # light.gg 인기 조합 (있으면): 목표 조합 순위는 그대로 두고 각 조합의 실사용 비율과 인기 상위 목록을 덧붙인다
    en_of = {}
    for k, kind in ((3, "perk3"), (4, "perk4")):
        for cc in cols:
            if cc["k"] == kind:
                for ph in cc["hs"]:
                    e = (items.get(str(ph)) or {}).get("e")
                    if e and e not in en_of:
                        en_of[e] = (k, ph)
    vers_hs = [c["h"]] + [v[0] for v in (c.get("vers") or []) if v[0] != c["h"]]
    pop = lightgg.for_weapon(vers_hs, en_of, lambda ph, col: _plug(ph, M, col=col), [pair_of(r) for r in shown])
    if pop:
        for cb in combos:
            pct = lightgg.pct_of(pop, [p["n"] for p in cb["perks"]])
            if pct is not None:
                cb["pop"] = pct
        pop.pop("_all", None)
    out = {"combos": combos, "tied_more": tied_more, "keys": keys_, "guide_traits": gt_out,
           "barrel": _parts(c["h"], cols, "barrel", M, wl), "magazine": _parts(c["h"], cols, "magazine", M, wl),
           "of": c["of"], "mw": mw, "origin": origin, "mod": mod, "mode": mode, "mode_note": mode_note, "none_why": none_why,
           "pop": pop, "_t": targets}     # _t 는 weapon() 이 떼어 낸다 (응답에 싣지 않는다)
    if combos and not c["combos"]:        # 실린 조합이 출처 조합뿐이다: 위시리스트에는 이 무기의 추천 조합이 없다
        out["wl_none"] = True
    return out


def weapon(b, x, M, wl=None, feats=None, targets=None):
    """공략 지정 무기 하나의 카드 항목. x: resolved() 의 무기 항목(hs 포함). 매니페스트에 없으면 None.

    targets: dict 를 주면 {표시 판본 해시: [((3열 특성 이름, 4열 특성 이름), "shown"|"tied")]} 를 적어 준다
    (보유 판정용 목표 조합 전부 — attach_owned·builds 가 쓴다. 응답에는 싣지 않는다).
    """
    if not x or x.get("miss") or x.get("h") is None:
        return None
    mode = roll_mode(b)
    c = _core(x.get("hs") or [x["h"]], mode, M, wl)
    if not c:
        return None
    w = _base(c, x)
    w["en"] = x.get("en")
    w["frame"] = c["frame"]
    if c["exo"]:
        w["roll"] = None
        w["fixed"], choices = exotic_perks(c, M)
        if choices:
            w["choices"] = choices
    else:
        w["roll"] = _roll(c, b, x, M, wl, feats if feats is not None else advice.features(b, M), mode)
        t = w["roll"].pop("_t", None)
        if targets is not None and t:
            targets[w["h"]] = t
        w["fixed"] = None
    w["where"] = c["where"]
    w["tags"] = _tags(c["vers"], c["h"], c["d"], c["where"], M, x, newer=c["newer"])
    return w


def exotic_perks(c, M, cut=True):
    """경이 무기의 (고정 특성, 선택지 열). weapon() 과 도감(codex)이 함께 쓴다.

    고정 특성: 고유 특성 하나(같은 이름의 강화판(II)은 그 열의 첫째만 쓰므로 빠진다) + 선택지가 하나뿐인 특성 열.
    선택지가 여럿인 열(무작위 롤이거나 골라 끼우는 열)은 고정이 아니다 -> choices 로 따로 알린다.
    cut=False 면 설명을 자르지 않는다 (게임 속 글 전체).
    """
    fixed, choices = [], []
    for col in c["cols"]:
        if col["k"] not in ("intrinsic", "perk3", "perk4") or not col["hs"]:
            continue
        opts = []
        for ph in col["hs"]:
            p = _plug(ph, M)
            if not cut:
                p["d"] = (M["items"].get(str(ph)) or {}).get("d") or ""
            if not any(o["n"] == p["n"] for o in opts):
                opts.append(p)
        if col["k"] == "intrinsic" or len(opts) == 1:
            fixed.append(opts[0])
        else:
            choices.append({"col": 3 if col["k"] == "perk3" else 4, "n": len(opts), "random": col["random"],
                            "perks": [{k: p[k] for k in ("n", "i", "d")} for p in opts] if len(opts) <= CHOICE_MAX else []})
    return [{k: p[k] for k in ("n", "i", "d")} for p in fixed] or None, choices


def endgame(hs, M, wl=None, mode="PvE"):
    """빌드 없이 전설 무기 하나의 목표 조합 블록 (도감의 '종결 롤'). 경이 무기이거나 매니페스트에 없으면 None.

    파밍 카드와 같은 계산(_core 의 표시 판본, _roll 의 목표 조합·총열·탄창·걸작·기원 특성·개조 부품·light.gg)을 쓰고,
    공략이 적은 특성만 없다 (빌드가 없으니 순위는 위시리스트 추천 메모 그대로). mode: "PvE" | "PvP".
    돌려주는 값: {"h": 표시 판본, "ver", "frame", "roll"} — roll 은 weapon()["roll"] 과 같은 모양.
    """
    c = _core(sorted(int(h) for h in hs), mode, M, wl)
    if not c or c["exo"]:
        return None
    b = {"id": None, "mode": "crucible" if mode == "PvP" else "pve", "weapon_traits": {}, "traits": []}
    x = {"n": c["d"].get("n"), "en": c["d"].get("e"), "h": c["h"], "hs": [v[0] for v in c["vers"]]}
    r = _roll(c, b, x, M, wl, None, mode)
    r.pop("_t", None)
    return {"h": c["h"], "ver": c["ver"], "frame": c["frame"], "roll": r}


def acquire(vers, h, M, limit=8):
    """판본 하나(h)를 기준으로 한 획득처: {"where": 판본별 문구, "tags": 사실 꼬리표}. 무기·방어구 모두 (도감이 쓴다).

    파밍 카드와 같은 규칙(_where, _tags): 옛 판본 문구는 판본을 적어 따로 두고, 상인 목록은 '지금 판매 여부는 아님'.
    다른 판본의 문구라도 있으면 '획득처 확인 불가'는 붙이지 않는다 (근거가 정말 없을 때만).
    """
    vers = [(int(vh), vd) for vh, vd in vers]
    d = next((vd for vh, vd in vers if vh == int(h)), None) or M["items"].get(str(h)) or {}
    where = _where(vers, int(h), d, M, limit)
    tags = _tags(vers, int(h), d, where, M)
    if where:
        tags = [t for t in tags if t["k"] != "unknown"]
    return {"where": where, "tags": tags}


# ---------------------------------------------------------------- 대체 무기
def _alt(c, M, **kw):
    """대체 무기 항목 (weapon 의 축약). 목표 조합은 1위 조합의 특성 이름 2개만."""
    w = _base(c)
    del w["exo"]
    w["ver"] = {k: v for k, v in c["ver"].items() if k in ("h", "season", "snum") or v}
    w["where"] = c["where"][:ALT_WHERE_MAX]
    w["tags"] = _tags(c["vers"], c["h"], c["d"], c["where"], M, lite=True, newer=c["newer"])
    w["match"] = None
    w["roll1"] = [p["n"] for p in c["combos"][0]["perks"]] if c["combos"] else None
    w.update(kw)
    return w


def _similar(top, bk, mode, M, wl, skip=()):
    """전설 무기의 비슷한 무기 그룹 (advice.equivalents). top: 카드의 무기 항목. skip: 이 빌드가 이미 지정한 무기(후보에서 뺀다)."""
    d = M["items"].get(str(top["h"])) or {}
    info = {}
    rows = advice.equivalents(d, M, (top.get("roll") or {}).get("keys") or (), (), ALL_VERSIONS, ALT_MAX, bucket=bk, info=info,
                              exclude=skip)
    items = []
    for e in rows:
        c = _core(e["hs"], mode, M, wl, force=e["h"])
        if c:
            items.append(_alt(c, M, match=e["match"], slot=e["slot"]))
    if not items:
        return None
    return {"by": "similar", "label": LABEL["similar"], "note": NOTE_SIMILAR, "for": top["n"], "items": items,
            "more": max(0, info.get("more") or 0)}


def _peers(b, catalog, M, wl):
    """같은 직업·속성·모드의 다른 공략이 칸마다 쓰는 전설 무기: {버킷: [[무기 항목, [공략 이름]]]} 많이 쓰인 순."""
    store = _store(M, wl)
    key = (b.get("cls"), b.get("element"), b.get("mode"))
    with _lock:
        if store["peers"].get("cat") is not catalog:      # 카탈로그 목록 객체를 쥐고 있어야 id 재사용으로 헷갈리지 않는다
            store["peers"] = {"cat": catalog}
        held = store["peers"]
    ix = held.get(key)
    if ix is None:
        ix = []
        for o in catalog or []:
            if (o.get("cls"), o.get("element"), o.get("mode")) != key:
                continue
            for x in o.get("weapons") or []:
                d = M["items"].get(str(x.get("h"))) or {}
                if x.get("miss") or d.get("it") != 3 or d.get("tt") == EXOTIC or x.get("exo"):
                    continue
                ix.append((o.get("id"), o.get("name"), d.get("b"), usage.base_name(d.get("n")), x))
        held[key] = ix
    out = {}
    for oid, oname, bk, base, x in ix:
        if oid == b.get("id"):
            continue
        row = out.setdefault(bk, {}).setdefault(base, [x, []])
        if oname not in row[1]:
            row[1].append(oname)
    return {bk: sorted(rows.values(), key=lambda r: -len(r[1])) for bk, rows in out.items()}


def _other_builds(peers, bk, skip, mode, M, wl):
    rows = [r for r in peers.get(bk) or [] if usage.base_name(r[0].get("n")) not in skip]
    items = []
    for x, names in rows[:ALT_MAX]:
        c = _core(x.get("hs") or [x["h"]], mode, M, wl)
        if c:
            items.append(_alt(c, M, n=x.get("n"), nb=len(names), **{"from": names[0]}))
    if not items:
        return None
    return {"by": "other_builds", "label": LABEL["other_builds"], "note": NOTE_OTHER, "items": items,
            "more": max(0, len(rows) - len(items))}


def _usage_block(b, M, usage_block):
    """usage.for_view 의 블록({"mode","build"}) 또는 usage.for_build 결과를 받아 for_build 모양으로."""
    if usage_block is None:
        try:
            return usage.for_build(b, M)
        except Exception:
            return None
    if isinstance(usage_block, dict) and "build" in usage_block:
        return usage_block.get("build")
    return usage_block


def _usage(ub, bk, skip, mode, M, wl):
    """실사용 통계 그룹: 경이 방어구까지 같은 조합에 그 칸 기록이 있으면 그것, 없으면 하위 직업 전체."""
    if not ub:
        return None
    period = "~".join(x for x in (ub.get("from"), ub.get("to")) if x) or None
    for scope in ("combo", "subclass"):
        c = ub.get(scope)
        if not c or c.get("low"):
            continue
        rows = []
        for r in (c.get("slots") or {}).get(str(bk)) or []:
            d = M["items"].get(str(r.get("h"))) or {}
            if d.get("it") == 3 and d.get("tt") != EXOTIC and usage.base_name(d.get("n")) not in skip:
                rows.append((r, d))
        if not rows:
            continue
        of = c.get("n") or 0
        items = []
        for r, d in rows[:ALT_MAX]:
            core = _core(advice.versions_of(d, r["h"], M), mode, M, wl)
            if not core:
                continue
            k = r.get("n") or 0
            share = f"{of}명 중 {k}명" if of < USAGE_RATIO_MIN else f"{round(k / of * 100)}% ({of}명 중 {k}명)"
            items.append(_alt(core, M, n=r.get("name") or d.get("n"), k=k, of=of, period=period, share=share,
                              used=[{"n": p["n"], "p": p.get("p")} for p in (r.get("perks") or [])[:2]]))
        if not items:
            continue
        who = (f"경이 방어구({', '.join(ub.get('exotics') or [])})까지 같은 조합" if scope == "combo"
               else "같은 직업·하위 직업 전체 (경이 방어구 무관)")
        note = f"{ub.get('name') or ''} {who} {of}명" + (f" · {period}" if period else "") + " · 수집 시점에 장착한 무기 기준"
        return {"by": "usage", "label": LABEL["usage"], "note": note.strip(), "scope": scope, "n": of, "period": period,
                "items": items, "more": max(0, len(rows) - len(items))}
    return None


# ---------------------------------------------------------------- 카드
def cards(b, M, wl=None, feats=None, usage_block=None, catalog=None, targets=None):
    """빌드의 무기 칸 3개(물리·에너지·파워)의 파밍 카드. 모양은 모듈 설명과 SPEC 3절.

    targets: dict 를 주면 보유 판정용 목표 조합을 적어 준다 (weapon() 설명 참고).
    대체 후보까지 훑으며 준비한 위시리스트 항목은 남기지 않는다 (wl.transient — 메모리).
    """
    if wl is not None and hasattr(wl, "transient"):
        with wl.transient():
            return _cards(b, M, wl, feats, usage_block, catalog, targets)
    return _cards(b, M, wl, feats, usage_block, catalog, targets)


def _cards(b, M, wl, feats, usage_block, catalog, targets):
    if feats is None:
        feats = advice.features(b, M)
    mode = roll_mode(b)
    by, seen = {bk: [] for bk in WEAPON_BUCKETS}, set()
    for x in (b.get("exoticWeapons") or []) + (b.get("weapons") or []):
        if x.get("miss") or x.get("n") in seen:
            continue
        w = weapon(b, x, M, wl, feats, targets)
        if w and w["b"] in by:
            seen.add(x["n"])
            by[w["b"]].append(w)
    skip = {usage.base_name(n) for n in seen}
    peers = ub = None
    out = []
    for bk in WEAPON_BUCKETS:
        picks = by[bk]
        kind = "empty" if not picks else "exotic" if picks[0]["exo"] else "legendary"
        groups = []
        # 전설 지정 무기가 있으면 첫 전설의 비슷한 무기. 경이와 전설이 함께 지정된 칸도 전설 쪽 대체 후보를 빠뜨리지 않는다
        legend = next((w for w in picks if not w["exo"]), None)
        if legend:
            groups.append(_similar(legend, bk, mode, M, wl, skip))
        if kind != "legendary":
            if peers is None:
                if catalog is None:
                    from . import builds
                    catalog = builds.resolved(M)["builds"]
                peers = _peers(b, catalog, M, wl)
                ub = _usage_block(b, M, usage_block)
            groups.append(_other_builds(peers, bk, skip, mode, M, wl))
            groups.append(_usage(ub, bk, skip, mode, M, wl))
        out.append({"b": bk, "slot": SLOT_NAME[bk], "src": "guide" if picks else "none", "picks": picks,
                    "alts": {"kind": kind, "note": {"exotic": NOTE_EXOTIC, "empty": NOTE_EMPTY}.get(kind),
                             "groups": [g for g in groups if g]}})
    return out


# ---------------------------------------------------------------- 통합 담당용 헬퍼
def find(cards_, name):
    """카드들에서 공략 지정 무기 하나 (한국어 이름 또는 표시 판본 해시). 없으면 None."""
    for c in cards_ or []:
        for w in c["picks"]:
            if w["n"] == name or w["h"] == name:
                return w
    return None


def keys(w):
    """핵심 특성 이름 (1순위 목표 조합의 3열·4열 특성. 조합이 없으면 공략이 적은 특성 중 이 무기에 나오는 것)."""
    return list(((w or {}).get("roll") or {}).get("keys") or [])


def legacy_roll(w):
    """기존 farm[].roll 모양 {"names","sup","of","god","tags"} (1순위 목표 조합). 없으면 None."""
    combos = ((w or {}).get("roll") or {}).get("combos") or []
    if not combos:
        return None
    c = combos[0]
    return {"names": [p["n"] for p in c["perks"]], "sup": c["sup"], "of": c["of"], "god": c["god"], "tags": c["tags"]}


def where_line(w):
    """획득처 한 줄: 표시 판본의 문구. 없으면 다른 판본 문구에 판본을 적어서. 그것도 없으면 None."""
    rows = (w or {}).get("where") or []
    cur = [r["text"] for r in rows if r["cur"]]
    if cur:
        return " / ".join(cur)
    return " / ".join(f"{r['text']} ({_ver_label(r['snum'])} 판본의 획득처)" for r in rows) or None


def copy_cols(it, items):
    """보유 사본의 특성 열(3열, 4열 … 순서)마다 고를 수 있는 특성 이름 집합. 열 구분은 wishlist.judge 와 같다(특성 plug 가 있는 소켓)."""
    cols = []
    for row in it.get("sk") or []:
        ph, opts = (row[1], row[2]) if len(row) > 2 else (row[0], row[1] if len(row) > 1 else [])
        names = set()
        for h in [ph] + list(opts or []):
            d = (items.get(str(h)) or {}) if h else {}
            if d.get("pc") == "frames" and d.get("n"):
                names.add(d["n"])
        if names:
            cols.append(names)
    return cols


def target_hit(it, targets, items):
    """이 사본이 목표 조합 중 하나를 함께 끼울 수 있으면 그 종류("shown" 화면에 실린 조합 / "tied" 실리지 않은 동률 이상 조합), 아니면 None.

    열 단위로 본다: 3열 특성은 사본의 첫 특성 열에, 4열 특성은 둘째 특성 열에 있어야 한다
    (두 특성이 사본의 같은 열에만 있으면 함께 끼울 수 없으므로 가진 것이 아니다).
    """
    cols = copy_cols(it, items)
    if len(cols) < 2:
        return None
    found = None
    for (a, b_), kind in targets or ():
        if a in cols[0] and b_ in cols[1]:
            if kind == "shown":
                return kind
            found = found or kind
    return found


def targets_of(w, targets=None):
    """무기 항목의 보유 판정용 목표 조합. targets(cards 가 적어 준 것)에 없으면 화면에 실린 조합만."""
    t = (targets or {}).get(w.get("h"))
    if t is None:
        t = [((cb["perks"][0]["n"], cb["perks"][1]["n"]), "shown") for cb in ((w.get("roll") or {}).get("combos") or [])
             if len(cb.get("perks") or []) == 2]
    return t


def owned_target(w, copies, items, targets=None):
    """보유 사본들 가운데 목표 조합을 가진 것이 있는가: "shown" | "tied" | False. 목표가 없으면 None.

    파밍 카드의 own.has_target 과 파밍 목록의 roll.have 가 모두 이 함수를 쓴다 (같은 화면에서 서로 다른 결론이 나오지 않게).
    """
    t = targets_of(w, targets)
    if not t:
        return None
    kinds = {target_hit(it, t, items) for it in copies}
    return "shown" if "shown" in kinds else "tied" if "tied" in kinds else False


_GRADE = {"god": 5, "great": 4, "ok": 3, "meh": 2, "na": 1, "trash": 0}


def attach_owned(cards_, snap, cid=None, M=None, wl=None, targets=None):
    """카드의 무기마다 보유 정보를 덧붙인 복사본을 돌려준다 (cards_ 는 고치지 않는다).

    공략 지정 무기: own = {"n": 보유 수, "best": 가장 좋은 판정(god/great/ok/meh/na/trash) 또는 None, "est": 추정 판정인지,
                          "has_target": 목표 조합을 가진 사본이 있는지(목표가 없으면 None),
                          "target": "shown"(화면에 실린 조합) | "tied"(실리지 않은 동률 이상 조합) | None,
                          "ids": [아이템 id (좋은 순)]}
    대체 무기: own = {"n", "ids"}.  같은 무기 = usage.own_key 가 같은 것(판본 표시를 뗀 이름 + 종류 + 경이 여부, 재출시·숙련자 포함).
    builds 의 slots·farm·missing 도 같은 키로 세므로 같은 응답 안에서 보유 여부가 어긋나지 않는다.
    targets: cards(…, targets=dict) 가 적어 준 보유 판정용 목표 조합. 안 주면 화면에 실린 조합만 본다.
    cid 를 주면 같은 판정일 때 그 캐릭터가 가진 사본을 앞에 둔다. wl 은 받기만 한다(판정은 스냅샷의 v 를 쓴다).
    """
    items = (M or {}).get("items") or {}
    mine = {}
    for it in ((snap or {}).get("items") or {}).values():
        d = items.get(str(it.get("h"))) or {}
        if d.get("it") == 3:
            mine.setdefault(usage.own_key(d), []).append(it)
    grade = lambda it: _GRADE.get((it.get("v") or {}).get("g"), -1) - (0.5 if (it.get("v") or {}).get("est") else 0)

    def rows_of(w):
        rows = mine.get(usage.own_key(w)) or []
        return sorted(rows, key=lambda it: (-grade(it), it.get("loc") != cid, not it.get("eq"), -(it.get("pw") or 0), str(it.get("id"))))

    out = []
    for c in cards_ or []:
        picks = []
        for w in c["picks"]:
            rows = rows_of(w)
            kind = owned_target(w, rows, items, targets)
            v = (rows[0].get("v") or {}) if rows else {}
            picks.append(dict(w, own={"n": len(rows), "best": v.get("g"), "est": bool(v.get("est")),
                                      "has_target": None if kind is None else bool(kind), "target": kind or None,
                                      "ids": [it.get("id") for it in rows]}))
        groups = [dict(g, items=[dict(a, own={"n": len(r), "ids": [it.get("id") for it in r]})
                                 for a in g["items"] for r in [rows_of(a)]]) for g in c["alts"]["groups"]]
        out.append(dict(c, picks=picks, alts=dict(c["alts"], groups=groups)))
    return out
