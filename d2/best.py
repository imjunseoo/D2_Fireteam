"""장비검사의 "1위와 비교": 보유한 장비 하나를 그 장비의 1위(무기: 위시리스트 1위 롤, 방어구: 같은 부위 1위)와 나란히 놓는다.

요청한 플레이어의 스냅샷 하나만 읽는다 (다른 플레이어의 자료는 쓰지 않는다).
"""
from . import advice, builds, judge, upgrade
from .model import ARMOR_BUCKETS, C_WEAPON_MODS, C_WEAPON_PERKS
from .wishlist import TRAIT_PC

EXOTIC = 6
MODES = ((None, "전체"), ("PvE", "PvE"), ("PvP", "PvP"))


def _josa(word, pair=("은", "는")):
    """받침에 맞는 조사."""
    ch = word[-1:] if word else ""
    has = "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0
    return pair[0] if has else pair[1]


def col_labels(cols, items):
    """열 이름: 총열, 탄창, 3열 특성, 4열 특성, 기원 특성 (부품 이름은 매니페스트의 종류 이름)."""
    traits = [c for c in cols if c["kind"] in TRAIT_PC]
    out = []
    for c in cols:
        if c["kind"] in TRAIT_PC:
            out.append(f"{traits.index(c) + 3}열 특성" if len(traits) > 1 else "특성")
        elif c["kind"] == "origins":
            out.append("기원 특성")
        else:
            t = (items.get(str(c["mine"] or c["want"])) or {}).get("t") or "부품"
            out.append(t.replace("강화된 ", ""))
    return out


def summary(cols, labels):
    """한 줄 요약: "4칸 중 3칸 일치 · 탄창만 다름"."""
    by = {st: [l for c, l in zip(cols, labels) if c["st"] == st] for st in ("match", "avail", "diff", "none")}
    n = len(cols) - len(by["none"])
    parts = []
    if not n:
        parts.append("비교할 칸 없음")
    elif len(by["match"]) == n:
        parts.append(f"{n}칸 모두 일치")
    else:
        parts.append(f"{n}칸 중 {len(by['match'])}칸 일치")
        if by["avail"]:
            names = "·".join(by["avail"])
            parts.append(f"{names}{_josa(names)} 바꿔 끼우면 일치")
        if by["diff"]:
            only = len(by["diff"]) == 1 and not by["avail"]
            parts.append("·".join(by["diff"]) + ("만 다름" if only else " 다름"))
    if by["none"]:
        parts.append("·".join(by["none"]) + " 지정 없음")
    return " · ".join(parts)


def weapon_best(it, M, wl):
    """무기 하나를 1위 롤과 열 단위로 비교. 용도(PvE/PvP)별 1위가 다르면 따로 싣는다."""
    items = M["items"]
    d = items.get(str(it["h"])) or {}
    v = it.get("v") or {}
    out = {"kind": "weapon", "id": it["id"], "h": it["h"], "tops": []}
    # 롤 점수 내역 (티어·강화 특성·걸작·기원 특성), 개조 부품·기원 특성 추천
    score, parts = advice.roll_quality(it, d, M)
    out["quality"] = {"score": score, "parts": parts}
    orig = next((([ph] + list(opts)) for cat, ph, opts in it.get("sk") or []
                 if (items.get(str(ph)) or {}).get("pc") == "origins"), None)
    out["advice"] = builds.weapon_advice(d, M, None, orig)
    if orig and out["advice"].get("origin"):
        out["advice"]["origin"]["on"] = (items.get(str(orig[0])) or {}).get("n") == out["advice"]["origin"]["best"]["n"]
    cur_mod = next((ph for cat, ph, _ in it.get("sk") or [] if cat == C_WEAPON_MODS
                    and ((items.get(str(ph)) or {}).get("pc") or "").startswith(("v400.weapon.mod_", "v900.weapon.mod_"))), None)
    if cur_mod and out["advice"].get("mod") and not out["advice"]["mod"].get("none"):
        out["advice"]["mod"]["cur"] = (items.get(str(cur_mod)) or {}).get("n")
    if d.get("tt") == EXOTIC:
        return dict(out, why="exotic")
    socks = [(ph, opts) for cat, ph, opts in it.get("sk") or [] if cat == C_WEAPON_PERKS]
    perk = lambda h: None if not h else {"h": h, "n": (items.get(str(h)) or {}).get("n") or str(h),
                                         "i": (items.get(str(h)) or {}).get("i"),
                                         "d": ((items.get(str(h)) or {}).get("d") or "")[:200]}
    seen = set()
    for mode, label in MODES:
        c = wl.compare_top(it["h"], socks, mode) if wl else None
        if not c or tuple(c["pair"]) in seen or (mode and mode not in c["tags"]):
            continue
        seen.add(tuple(c["pair"]))
        labels = col_labels(c["cols"], items)
        out["tops"].append({
            "mode": mode, "label": label, "pair": c["pair"], "sup": c["sup"], "of": c["of"], "god": c["god"], "strong": c["strong"],
            "tags": c["tags"], "spec": c["spec"], "n": c["n"], "match": c["match"], "avail": c["avail"], "mine": c["mine"],
            "text": summary(c["cols"], labels),
            "cols": [{"k": k, "st": x["st"], "mine": perk(x["mine"]), "opts": [perk(h) for h in x["opts"]],
                      "want": perk(x["want"])} for x, k in zip(c["cols"], labels)]})
    if not out["tops"]:
        out["why"] = "est" if v.get("est") else "nolist"      # 위시리스트에 없는 무기: 1위 롤 자료가 없다
    return out


def armor_best(it, snap, M, cid, w_user=None):
    """방어구 하나를 같은 부위 1위와 비교.

    1위 = 판정에 쓰는 기준(내 설정 + 이 직업이 쓸 수 있는 카탈로그 빌드)들 가운데 가장 많은 기준에서 1위인 방어구.
    동률이면 내 설정 점수가 높은 쪽. 경이는 판정과 같이 같은 이름의 사본끼리만 비교한다.
    """
    d = M["items"].get(str(it["h"])) or {}
    c = builds.char_for(snap, d.get("c"), cid)
    if not c or it.get("b") not in ARMOR_BUCKETS or "ab" not in it:
        return None
    w = w_user or judge.auto_weights(snap, c)
    profs = builds.profiles(snap, M, c, w)
    exo = d.get("tt") == EXOTIC
    rows = [(o, od) for o, od in judge._armor_rows(snap, M, d.get("c")) if o["b"] == it["b"]
            and ((od["tt"] == EXOTIC and od["n"] == d.get("n")) if exo else od["tt"] != EXOTIC)]
    judges = [profs[0]] + [p for p in profs[1:] if not exo or d.get("n") in p.get("ex", ())]
    wins = {o["id"]: [] for o, _ in rows}
    for p in judges:
        wins[judge._order(rows, p["w"])[0][0]["id"]].append(p["name"])
    mine = judge._order(rows, w)                       # 동률은 내 설정 순위가 앞선 쪽
    top = max(mine, key=lambda r: len(wins[r[0]["id"]]))[0]
    side = lambda o: {"id": o["id"], "wins": len(wins[o["id"]]), "names": wins[o["id"]][:4],
                      "rank": next(i for i, r in enumerate(mine, 1) if r[0]["id"] == o["id"])}
    return {"kind": "armor", "id": it["id"], "b": it["b"], "cid": c, "exo": exo, "n": len(rows), "of": len(judges),
            "weights": w, "best": side(top), "me": side(it), "same": top["id"] == it["id"]}


def detail(it, snap, M, wl, cid, w_user=None):
    d = M["items"].get(str(it["h"])) or {}
    out = weapon_best(it, M, wl) if d.get("it") == 3 else armor_best(it, snap, M, cid, w_user) if d.get("it") == 2 else None
    if out:
        out["upgrade"] = upgrade.detail(it, snap, M, wl, cid, w_user)
    return out
