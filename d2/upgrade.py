"""장비를 업그레이드하면 어떤 능력치가 오르는지, 어떤 걸작 능력치·방어구 원형을 원하는지 (장비검사 화면). 읽기 전용 계산.

무기 걸작 (번지 매니페스트 + 실제 프로필 대조)
- 걸작 plug 는 능력치 하나를 N단계 = +N 올린다 (1~10). 소켓의 plug set 은 모든 전설 무기가 거의 같은 목록(능력치 14종)이라
  그것만으로는 좁혀지지 않는다. 그래서 "목록에 있고 그 무기가 실제로 가진 능력치"만 후보로 둔다. 충격은 검에만 나온다.
방어구
- 3.0(원형 있음): 업그레이드 한 단계마다 가장 낮은 능력치 3개가 +1, 5단계가 걸작 (번지 plug 설명).
- 그 이전: 1~9단계는 에너지만 +1, 10단계(걸작)에서 모든 능력치 +2.
"""
import re
from . import builds, judge
from .model import ARMOR_BUCKETS, ARMOR_STATS

# plug 분류의 끝 이름 -> 능력치 해시
MW_STATS = {"stability": 155624089, "range": 1240592695, "handling": 943549884, "reload": 4188031367, "damage": 4043523819,
            "blast_radius": 3614673599, "projectile_speed": 2523465841, "accuracy": 1591432999, "charge_time": 2961396640,
            "draw_time": 447667954, "persistence": 3085395333, "heat_efficiency": 4006394725, "vent_speed": 602570185,
            "shield_duration": 1842278586}
MW_KEY = {h: k for k, h in MW_STATS.items()}
MW_RE = re.compile(r"\.plugs\.weapons\.masterworks\.stat\.(\w+)$")
MW_MAX, ARMOR_MAX = 10, 5
SWORD, EXOTIC = 18, 6
ENERGY = 16120457
S_CRAFTED = 8
MIN_TREND = 10           # 같은 종류 무기의 추천이 이보다 적으면 경향으로 쓰지 않는다
WANT_SHARE = 0.5         # 1위 추천 수의 절반 이상이면 '원하는 능력치'로 본다

WHY = {"stability": "반동이 줄어 연사 때 조준이 안정됨", "range": "피해 감소 시작 거리가 늘고 조준 보정이 좋아짐",
       "handling": "꺼내기·조준 전환이 빨라짐", "reload": "재장전이 빨라져 공백이 줄어듦", "damage": "검의 타격 피해가 오름",
       "blast_radius": "폭발 범위가 넓어짐", "projectile_speed": "탄이 빨라져 맞히기 쉬움", "accuracy": "화살이 조준점에 더 정확히 감",
       "charge_time": "더 빨리 충전해 발사", "draw_time": "시위를 더 빨리 당김", "persistence": "효과가 더 오래 남음",
       "heat_efficiency": "과열되기까지 더 오래 쏨", "vent_speed": "열을 더 빨리 식힘", "shield_duration": "방어막을 더 오래 유지"}


NO_EXOTIC = "경이 무기: 고를 걸작 능력치가 없습니다. 걸작은 촉매제로 하며, 촉매제 효과는 무기마다 다릅니다."
NO_WEAPON = "업그레이드로 오르는 능력치가 없는 무기입니다."


def stat_name(sh, M):
    return ((M.get("stats") or {}).get(str(sh)) or {}).get("n") or str(sh)


def curve(points, v):
    """번지 능력치 환산표(꺾은선)로 내부 수치를 표시값으로 바꾼다 (반올림은 가까운 짝수)."""
    if v <= points[0][0]:
        return points[0][1]
    for (a, x), (b, y) in zip(points, points[1:]):
        if a <= v <= b:
            return round(x + (v - a) / (b - a) * (y - x)) if b != a else y
    return points[-1][1]


def candidates(d, M):
    """이 무기에 걸작으로 나올 수 있는 능력치 키 (걸작 plug 목록 ∩ 이 무기가 가진 능력치)."""
    if d.get("tt") == EXOTIC:
        return []
    if d.get("st") == SWORD:
        return ["damage"]
    rows = (M.get("statGroups") or {}).get(str(d.get("sg"))) or []
    have = {r[0] for r, v in zip(rows, d.get("bs") or []) if v}
    return [k for k, h in MW_STATS.items() if k != "damage" and h in have]


def current(it, M):
    """끼워 둔 걸작 plug -> (능력치 키, 단계) 또는 None."""
    for _, ph, _ in it.get("sk") or []:
        pd = M["items"].get(str(ph)) or {}
        m = MW_RE.search(pd.get("pc") or "")
        if m and m[1] in MW_STATS:
            return m[1], next((v for h, v in pd.get("iv") or [] if h == MW_STATS[m[1]]), 0)
    return None


def _investment(it, d, sh, M):
    """환산표가 있는 능력치의 내부 수치 = 무기 기본값 + 끼운 plug 합. 지금 표시값과 맞지 않으면 None (지어내지 않는다)."""
    pts = ((M.get("mwCurve") or {}).get(str(d.get("sg"))) or {}).get(str(sh))
    base = (d.get("mi") or {}).get(str(sh))
    if not pts or base is None:
        return None, None
    v = base + sum(x for _, ph, _ in it.get("sk") or [] for h, x in (M["items"].get(str(ph)) or {}).get("iv") or [] if h == sh)
    return (v, pts) if curve(pts, v) == (it.get("st") or {}).get(str(sh)) else (None, pts)


def value_at(it, d, key, add, M):
    """지금 능력치에서 내부 수치를 add 만큼 올렸을 때의 표시값 (계산할 수 없으면 None)."""
    sh = MW_STATS[key]
    now = (it.get("st") or {}).get(str(sh))
    if now is None:
        return None
    v, pts = _investment(it, d, sh, M)
    if pts:
        return None if v is None else curve(pts, v + add)
    if key in ("damage", "charge_time", "draw_time"):
        return None                                    # 환산표 자료가 없으면 단정하지 않는다
    return min(100, now + add)


def ideal(d, h, M, wl, mode):
    """원하는 걸작 능력치 순위. {"src": "큐레이터 추천"|"앱 규칙", "n", "list": [{"k","n","c","why","want"}]}"""
    cand = candidates(d, M)
    counts, n = wl.masterwork(h, mode) if wl else ({}, 0)
    src = "큐레이터 추천"
    if not any(k in cand for k in counts):
        counts, n = wl.masterwork_trend(d.get("t"), mode) if wl else ({}, 0)
        src = "앱 규칙"
        if n < MIN_TREND:
            counts, n = {}, 0
    rows = sorted(((c, k) for k, c in counts.items() if k in cand), key=lambda x: (-x[0], cand.index(x[1])))
    if not rows and len(cand) == 1:
        rows, src, n = [(0, cand[0])], "앱 규칙", 0     # 검처럼 하나뿐인 경우
    top = rows[0][0] if rows else 0
    return {"src": src, "n": n, "mode": mode,
            "list": [{"k": k, "n": stat_name(MW_STATS[k], M), "c": c, "why": WHY[k], "want": c >= top * WANT_SHARE} for c, k in rows[:4]]}


def want(d, h, M, wl):
    """사본 없이 무기 자체의 원하는 걸작 능력치 (획득 경로 화면)."""
    cand = candidates(d, M)
    if not cand:
        return {"none": NO_EXOTIC if d.get("tt") == EXOTIC else NO_WEAPON}
    return {"cand": [stat_name(MW_STATS[k], M) for k in cand],
            "ideal": [x for x in (ideal(d, h, M, wl, m) for m in ("PvE", "PvP")) if x["list"]]}


def weapon(it, d, M, wl):
    if d.get("tt") == EXOTIC:
        return {"kind": "weapon", "none": NO_EXOTIC}
    cand = candidates(d, M)
    cur = current(it, M)
    if not cand or (not cur and d.get("tt") != 5):
        return {"kind": "weapon", "none": NO_WEAPON}
    out = dict(want(d, it["h"], M, wl), kind="weapon")
    if cur:
        k, lv = cur
        sh = MW_STATS[k]
        steps = [[n, value_at(it, d, k, n - lv, M)] for n in range(lv + 1, MW_MAX + 1)]
        out["cur"] = {"k": k, "n": stat_name(sh, M), "lv": lv, "max": MW_MAX, "now": (it.get("st") or {}).get(str(sh)),
                      "top": steps[-1][1] if steps else (it.get("st") or {}).get(str(sh)), "steps": steps}
        for x in out["ideal"]:
            rank = next((i for i, r in enumerate(x["list"], 1) if r["k"] == k), None)
            x["rank"], x["hit"] = rank, bool(rank and x["list"][rank - 1]["want"])
        out["change"] = ("제작 무기는 걸작 능력치를 바꿀 수 있는지 확인하지 못했습니다." if (it.get("s") or 0) & S_CRAFTED else
                         "걸작 능력치는 바꿀 수 없는 것으로 보입니다. 번지 API 가 같은 능력치의 다음 단계만 끼울 수 있다고 알려 줍니다(공식 안내 문구는 확인 못 함).")
        if (it.get("gt") or 0) >= 5:
            out["bonus"] = "5단계 무기는 걸작이 되면 다른 능력치도 조금 오릅니다(번지 설명). 오르는 값은 API 로 확인되지 않아 위 수치에 넣지 않았습니다."
    else:
        out["state"] = "이 사본에는 걸작 능력치가 아직 정해지지 않았거나 API 에 없습니다."
    return out


# ---------------------------------------------------------------- 방어구
def archetypes(M):
    """방어구 원형 [{"h","n","i","a": 주 능력치 번호, "b": 보조 번호}] (매니페스트 설명 문구에서 읽는다)."""
    names = {stat_name(sh, M): i for i, sh in enumerate(ARMOR_STATS)}
    out = {}
    for h, d in M["items"].items():
        if d.get("pc") != "armor_archetypes":
            continue
        a, b = (re.search(x + r" 능력치:\s*([^\n]+)", d.get("d") or "") for x in ("주", "보조"))
        a, b = (names.get(m[1].strip()) if m else None for m in (a, b))
        if a is not None and b is not None:
            out.setdefault((a, b), {"h": int(h), "n": d["n"], "i": d.get("i"), "a": a, "b": b})
    return list(out.values())


IDEAL = (30, 25, 20)     # 5단계 방어구의 주·보조·세 번째 능력치 (보유한 5단계 실물 기준)


def best_shape(w, archs):
    """가중치 w 에 가장 맞는 원형과 세 번째 능력치: (점수, 원형, 세 번째 번호, 최대 능력치 6개)."""
    best = None
    for r in archs:
        for t in range(6):
            if t in (r["a"], r["b"]):
                continue
            ab = [ARMOR_MAX] * 6
            ab[r["a"]], ab[r["b"]], ab[t] = IDEAL
            s = judge.score(ab, w)
            if best is None or s > best[0]:
                best = (s, r, t, ab)
    return best


def armor_levels(it, d, M):
    """(방식, 지금 단계, 최대 단계, 지금 능력치, 걸작 때 능력치, 오르는 능력치 번호). 능력치는 개조·조정 부품을 뺀 값."""
    ab = list(it["ab"])
    if it.get("arch"):
        low = sorted(sorted(range(6), key=lambda i: (ab[i], i))[:3])
        lv = min(ARMOR_MAX, min(ab[i] for i in low))        # 원형이 주지 않는 능력치는 기본 0 이라, 값이 곧 단계다
        return "3.0", lv, ARMOR_MAX, ab, [v + (ARMOR_MAX - lv if i in low else 0) for i, v in enumerate(ab)], low
    for _, ph, _ in it.get("sk") or []:
        pd = M["items"].get(str(ph)) or {}
        if ".armor.masterworks" in (pd.get("pc") or ""):
            iv = dict(pd.get("iv") or [])
            full = any(sh in iv for sh in ARMOR_STATS)
            return "old", iv.get(ENERGY, 0), 10, ab, ab if full else [v + 2 for v in ab], list(range(6))
    return None


def armor(it, snap, d, M, cid, w_user=None):
    if it.get("b") not in ARMOR_BUCKETS or "ab" not in it:
        return None
    x = armor_levels(it, d, M)
    if not x:
        return {"kind": "armor", "none": "업그레이드로 오르는 능력치가 없는 방어구입니다."}
    kind, lv, mx, now, top, low = x
    name = lambda i: stat_name(ARMOR_STATS[i], M)
    out = {"kind": "armor", "sys": kind, "lv": lv, "max": mx, "now": now, "top": top, "low": [name(i) for i in low],
           "sum": [sum(now), sum(top)], "done": now == top, "arch": None, "tune": None}
    if kind == "3.0":
        a = M["items"].get(str(it["arch"])) or {}
        third = sorted((i for i in range(6) if i not in low), key=lambda i: -now[i])
        out["arch"] = {"n": a.get("n"), "i": a.get("i"), "stats": [name(i) for i in third]}
        if it.get("tn") is not None:
            out["tune"] = name(it["tn"])
    c = builds.char_for(snap, d.get("c"), cid)
    archs = archetypes(M)
    if not c or not archs:
        return out
    rows, exo = [], d.get("tt") == EXOTIC
    for p in builds.profiles(snap, M, c, w_user or judge.auto_weights(snap, c)):
        if not any(p["w"]) or (exo and p["id"] != "user" and d.get("n") not in p["ex"]):
            continue
        s, r, t, _ = best_shape(p["w"], archs)
        rows.append({"id": p["id"], "name": p["name"], "arch": r["n"], "i": r["i"], "third": name(t),
                     "stats": [name(r["a"]), name(r["b"])], "pct": round(judge.score(top, p["w"]) / s * 100),
                     "hit": bool(it.get("arch")) and (M["items"].get(str(it["arch"])) or {}).get("n") == r["n"]})
    user = [r for r in rows if r["id"] == "user"]
    rest = sorted((r for r in rows if r["id"] != "user"), key=lambda r: (-r["pct"], r["name"]))
    shapes = {}
    for r in rows:
        shapes.setdefault(r["arch"], {"n": r["arch"], "i": r["i"], "stats": r["stats"], "c": 0})["c"] += 1
    out["want"] = sorted(shapes.values(), key=lambda x: (-x["c"], x["n"]))[:3]
    out["fits"], out["of"] = user + rest[:4], len(rows)
    return out


def detail(it, snap, M, wl, cid, w_user=None):
    d = M["items"].get(str(it["h"])) or {}
    return weapon(it, d, M, wl) if d.get("it") == 3 else armor(it, snap, d, M, cid, w_user) if d.get("it") == 2 else None
