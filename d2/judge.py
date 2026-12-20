"""방어구 판정 + 장비 추천 + 주입 도우미.

기준: 빌드가 필요로 하는 능력치(가중치)가 높은 장비 우선, 세트 효과보다 능력치.
방어구는 "내 설정" 하나가 아니라 빌드 카탈로그의 모든 빌드(프로필)에 대해 따로 순위를 매기고,
그중 가장 좋은 결과를 최종 판정으로 삼는다. 어느 빌드에서든 부위 상위 KEEP 위 안이면 분해로 표시하지 않는다.
"""
from .model import ARMOR_STATS, ARMOR_BUCKETS, WEAPON_BUCKETS, B_SUBCLASS, vrank

STAT_KEYS = ["health", "melee", "grenade", "super", "class", "weapons"]
EXOTIC = 6
KEEP = 2            # 빌드별로 부위마다 남겨 둘 개수
LOCKED = 1          # item state 비트


def parse_weights(s):
    """'weapons:3,health:2' -> [0..3] * 6 (ARMOR_STATS 순서). 비어 있으면 None."""
    if not s:
        return None
    w = [0] * 6
    for part in s.split(","):
        k, _, v = part.partition(":")
        if k in STAT_KEYS:
            try:
                w[STAT_KEYS.index(k)] = max(0, min(3, int(v or 1)))
            except ValueError:
                pass
    return w if any(w) else None


def priority_weights(keys):
    """['class','weapons','melee'] -> 3,2,1 (넷째부터는 1)."""
    w = [0] * 6
    for rank, k in enumerate(keys or []):
        if k in STAT_KEYS:
            w[STAT_KEYS.index(k)] = max(1, 3 - rank)
    return w


def auto_weights(snap, cid):
    """현재 캐릭터 능력치가 높은 순으로 3·2·1 (사용자가 안 정했을 때)."""
    st = (snap["chars"].get(cid) or {}).get("stats") or {}
    vals = [st.get(str(h), 0) for h in ARMOR_STATS]
    order = sorted(range(6), key=lambda i: -vals[i])
    w = [0] * 6
    for rank, i in enumerate(order[:3]):
        w[i] = 3 - rank
    return w


def score(ab, w):
    return sum(a * x for a, x in zip(ab, w))


def _armor_rows(snap, M, cls):
    rows = []
    for it in snap["items"].values():
        d = M["items"].get(str(it["h"]))
        if d and d["it"] == 2 and d.get("c") == cls and "ab" in it and it["b"] in ARMOR_BUCKETS:
            rows.append((it, d))
    return rows


def _order(rows, w):
    return sorted(rows, key=lambda r: (-score(r[0]["ab"], w), -sum(r[0]["ab"]), -r[0].get("gt", 0),
                                       -r[0].get("pw", 0), r[0]["id"]))


def judge_armor(snap, M, cid, profs):
    """cid 캐릭터 직업의 모든 방어구 판정.

    profs: [{"id","name","w","ex"}] — 첫 번째는 사용자 설정(id "user"), 나머지는 카탈로그 빌드.
    돌려주는 값: {itemId: {"g","r","rank","n","total","need","via":[{"id","name","rank"}],"other"}}
    """
    ch = snap["chars"].get(cid)
    if not ch or not profs:
        return {}
    user = profs[0]
    w = user["w"]
    need = [i for i in range(6) if w[i]]
    stat_name = lambda i: M["stats"][str(ARMOR_STATS[i])]["n"]
    slot_name = lambda b: M["buckets"].get(str(b)) or "부위"
    legs, exos = {}, {}
    for it, d in _armor_rows(snap, M, ch["cls"]):
        if d["tt"] == EXOTIC:
            exos.setdefault(d["n"], []).append((it, d))
        else:
            legs.setdefault(it["b"], []).append((it, d))
    out = {}

    def base(it, rank, n):
        ab = it["ab"]
        return {"rank": rank, "n": n, "total": sum(ab), "need": sum(ab[i] for i in need), "score": score(ab, w)}

    def tier_txt(it):
        return (f"티어 {it['gt']}, " if it.get("gt") else "") + f"총합 {sum(it['ab'])}"

    # ----- 전설 이하: 빌드마다 부위 순위 -----
    for b, rows in legs.items():
        n = len(rows)
        ranks = {it["id"]: {} for it, _ in rows}
        for p in profs:
            for i, (it, _) in enumerate(_order(rows, p["w"]), 1):
                ranks[it["id"]][p["id"]] = i
        for it, d in rows:
            ab, total = it["ab"], sum(it["ab"])
            rk = ranks[it["id"]]
            v = base(it, rk["user"], n)
            keeps = [(p, rk[p["id"]]) for p in profs if rk[p["id"]] <= KEEP]
            via = [{"id": p["id"], "name": p["name"], "rank": r} for p, r in keeps if p["id"] != "user"]
            quality = it.get("gt", 0) >= 4 or total >= 65
            firsts = [p for p, r in keeps if r == 1 and p["w"][max(range(6), key=lambda i: ab[i])]]
            dom = next(((o, od) for o, od in rows if o is not it and sum(o["ab"]) > total
                        and all(o["ab"][i] >= ab[i] for i in range(6))), None)
            rs = []
            if rk["user"] <= KEEP:
                rs.append(f"내 설정 기준 {slot_name(b)} {n}개 중 {rk['user']}위, 필요 능력치 합 {v['need']}")
            if via:
                rs.append("빌드 " + ", ".join(f"{x['name']} {x['rank']}위" for x in via[:3]) +
                          (f" 외 {len(via) - 3}개" if len(via) > 3 else ""))
            if firsts and quality:
                top = max(range(6), key=lambda i: ab[i])
                g = "god"
                rs.append(f"{stat_name(top)} 높음 — 빌드 필요 능력치와 일치")
            elif keeps:
                g = "ok"
            elif it.get("eq") or it.get("s", 0) & LOCKED:
                g = "ok"
                rs.append(f"어느 빌드에서도 {slot_name(b)} {KEEP}위 밖")
                rs.append("장착 중이라 분해 제안 제외" if it.get("eq") else "잠금 상태라 분해 제안 제외")
            else:
                g = "trash"
                best = min(profs, key=lambda p: rk[p["id"]])
                rs.append(f"빌드 {len(profs) - 1}개와 내 설정 모두에서 {slot_name(b)} {KEEP}위 밖")
                rs.append(f"가장 높은 순위: {best['name']} {rk[best['id']]}위")
            if dom and g != "god":
                rs.append(f"{dom[1]['n']}(총합 {sum(dom[0]['ab'])})보다 모든 능력치가 같거나 낮음")
            rs.append(tier_txt(it))
            v.update(g=g, r=rs)
            if via:
                v["via"] = via
                if rk["user"] > KEEP:
                    v["other"] = 1          # 가치가 '다른 빌드'에서 나온다
            out[it["id"]] = v

    # ----- 경이: 같은 경이끼리만 비교. 하나뿐이면 절대 분해가 아니다 -----
    for name, rows in exos.items():
        n = len(rows)
        users = [p for p in profs[1:] if name in p.get("ex", ())]
        via_all = [{"id": p["id"], "name": p["name"], "rank": 1} for p in users]
        judges = [user] + users
        best_ids = {p["id"]: _order(rows, p["w"])[0][0]["id"] for p in judges}
        for rank, (it, d) in enumerate(_order(rows, w), 1):
            ab, total = it["ab"], sum(it["ab"])
            v = base(it, rank, n)
            mine = [p for p in judges if best_ids[p["id"]] == it["id"]]
            quality = it.get("gt", 0) >= 4 or total >= 65
            rs = []
            if users:
                rs.append("빌드 핵심 경이: " + ", ".join(p["name"] for p in users[:3]) +
                          (f" 외 {len(users) - 3}개" if len(users) > 3 else ""))
            if n == 1:
                g = "god" if users and quality else "ok"
                rs.append("경이, 1개만 보유 — 분해 제안 제외")
            elif mine:
                g = "god" if quality and any(p["w"][max(range(6), key=lambda i: ab[i])] for p in mine) else "ok"
                rs.append(f"같은 경이 {n}개 중 능력치 최고")
            elif it.get("eq") or it.get("s", 0) & LOCKED:
                g = "ok"
                rs.append(f"같은 경이 {n}개 중 {rank}위")
                rs.append("장착 중이라 분해 제안 제외" if it.get("eq") else "잠금 상태라 분해 제안 제외")
            else:
                g = "trash"
                rs.append(f"같은 경이 {n}개 중 {rank}위, 더 좋은 사본 보유")
            rs.append(tier_txt(it))
            v.update(g=g, r=rs, exo=1)
            if via_all and g != "trash":
                v["via"] = via_all
                if not it.get("eq"):
                    v["other"] = 1
            out[it["id"]] = v
    return out


# ---------- 부위별 추천 ----------
def _equipped(snap, cid, buckets):
    cur = {}
    for it in snap["items"].values():
        if it.get("eq") and it["loc"] == cid and it["b"] in buckets:
            cur[it["b"]] = it
    return cur


def set_pick(by_slot, fixed, w, wants):
    """출처 세트의 효과를 먼저 채우고 그 안에서 능력치가 가장 높은 전설 방어구 조합.

    by_slot: {부위: [(아이템, 정의)]}  fixed: {부위: 행} (경이처럼 이미 정한 부위)  wants: advice.set_wants() 결과.
    부위마다 후보 = 그 부위 능력치 1위 전설 + 원하는 세트별 능력치 1위 전설. 모든 조합(최대 4^4)을 보고
    (출처 세트 점수, 능력치 가중 합, 능력치 총합, 자동 세트 점수) 가 가장 큰 것을 고른다.
    - 출처 세트(wants 의 src 가 1: 공략 작성자가 입은 세트)만 능력치보다 먼저 본다.
    - 자동 세트(앱이 효과 설명의 낱말로 고른 것, src 가 0 이거나 없음)는 능력치가 완전히 같을 때만 순서를 가른다.
      낱말 일치로 뽑은 세트 때문에 능력치를 포기하지 않는다.
    원하는 세트가 없으면 능력치만으로 고른 것과 같다.
    돌려주는 값: {부위: 행 또는 None}
    """
    from itertools import product
    from .advice import set_value
    free = [b for b in ARMOR_BUCKETS if b not in fixed]
    cands = {}
    for b in free:
        legs = _order([r for r in by_slot.get(b, ()) if r[1]["tt"] != EXOTIC], w)
        opts = legs[:1]
        for want in wants or ():
            r = next((r for r in legs if r[1].get("set") == want["h"]), None)
            if r and r not in opts:
                opts.append(r)
        cands[b] = opts or [None]
    base = {b: r for b, r in fixed.items()}
    src_wants = [x for x in wants or () if x.get("src")]
    auto_wants = [x for x in wants or () if not x.get("src")]
    best, best_key = None, None
    for combo in product(*(cands[b] for b in free)):
        p = {**base, **dict(zip(free, combo))}
        counts = {}
        for r in p.values():
            if r and r[1].get("set"):
                counts[r[1]["set"]] = counts.get(r[1]["set"], 0) + 1
        rows = [r for r in p.values() if r]
        key = (set_value(counts, src_wants), sum(score(r[0]["ab"], w) for r in rows), sum(sum(r[0]["ab"]) for r in rows),
               set_value(counts, auto_wants))
        if best_key is None or key > best_key:
            best, best_key = p, key
    return best


def set_report(p, stat_only, w, wants, M, by_slot):
    """세트 우선 조합의 결과 한 줄과 내역: 얻은 세트 효과, 능력치만으로 고른 조합과의 차이, 못 채운 이유."""
    from .advice import set_value
    counts = {}
    for r in p.values():
        if r and r[1].get("set"):
            counts[r[1]["set"]] = counts.get(r[1]["set"], 0) + 1
    rows = lambda q: [r for r in q.values() if r]
    tot = lambda q: sum(sum(r[0]["ab"]) for r in rows(q))
    wsum = lambda q: sum(score(r[0]["ab"], w) for r in rows(q))
    got = []
    for want in wants or ():
        c = counts.get(want["h"], 0)
        on = [pk["n"] for pk in want["perks"] if c >= pk["need"]]
        if on:
            got.append({"h": want["h"], "n": want["n"], "count": c, "on": on, "src": 1 if want.get("src") else 0})
    out = {"want": [x["n"] for x in wants or ()], "got": got, "value": set_value(counts, wants),
           "loss": tot(stat_only) - tot(p), "wloss": wsum(stat_only) - wsum(p)}
    if got:
        top = max(got, key=lambda g: g["count"])
        out["text"] = f"세트 {top['count']}개 달성 ({top['n']})" + (f" (스탯 -{out['loss']})" if out["loss"] > 0 else "")
    elif any(x.get("src") for x in wants or ()):
        # 못 채운 이유는 출처 세트일 때만 적는다. 자동 세트(앱이 고름)는 채우라고 권하지 않는다
        first = next(x for x in wants if x.get("src"))
        have = sorted({M["buckets"].get(str(b)) or "부위" for b, rs in by_slot.items()
                       for r in rs if r[1].get("set") == first["h"] and r[1]["tt"] != EXOTIC})
        need_slots = [M["buckets"].get(str(b)) or "부위" for b in ARMOR_BUCKETS
                      if not any(r[1].get("set") == first["h"] for r in by_slot.get(b, ()))]
        out["text"] = (f"세트 미달성: {first['n']} 보유 부위 {len(have)}개" + (f" ({'·'.join(have)})" if have else "")
                       + " — 2개부터 효과" + (f", {'·'.join(need_slots)} 부족" if need_slots else ""))
    return out


def armor_plans(snap, M, cid, w, exotic_names=None, want_sets=None, guard=False):
    """부위별 방어구 조합 후보.

    exotic_names 가 None 이면: 경이 없이 / 지금 낀 경이 유지 / 능력치가 가장 높은 경이.
    exotic_names 가 목록이면(빌드 분석): 그 경이들 중 보유한 첫 번째를 쓰는 조합 하나 ("build").
    want_sets(빌드 분석만): 빌드가 원하는 세트(advice.set_wants). 주면 세트 효과를 먼저 채우고 그 안에서 능력치를 본다.
    guard: 게임 내 로드아웃에 저장된 방어구(lo)를 후보에서 뺀다. 그것밖에 없는 부위·경이만 예외로 쓴다 (개조 부품은 sockets 가 건드리지 않는다).
    """
    ch = snap["chars"].get(cid)
    stat_name = lambda i: M["stats"][str(ARMOR_STATS[i])]["n"]
    rows = _armor_rows(snap, M, ch["cls"])
    by_slot = {b: [] for b in ARMOR_BUCKETS}
    for it, d in rows:
        by_slot[it["b"]].append((it, d))
    cur = {b: next((r for r in rs if r[0].get("eq") and r[0]["loc"] == cid), None) for b, rs in by_slot.items()}
    if guard:
        legs_free = {b for b, rs in by_slot.items() if any(r[1]["tt"] != EXOTIC and not r[0].get("lo") for r in rs)}
        exo_free = {r[1]["n"] for r in rows if r[1]["tt"] == EXOTIC and not r[0].get("lo")}
        ok = lambda r: not r[0].get("lo") or (r[1]["n"] not in exo_free if r[1]["tt"] == EXOTIC else r[0]["b"] not in legs_free)
        rows = [r for r in rows if ok(r)]
        by_slot = {b: [r for r in rs if ok(r)] for b, rs in by_slot.items()}
    best_leg, best_exo = {}, {}
    for b, rs in by_slot.items():
        leg = _order([r for r in rs if r[1]["tt"] != EXOTIC], w)
        best_leg[b] = leg[0] if leg else None
        best_exo[b] = _order([r for r in rs if r[1]["tt"] == EXOTIC], w)
    cur_exo = next((r for r in cur.values() if r and r[1]["tt"] == EXOTIC), None)

    def plan(exo_row):
        return {b: (exo_row if exo_row and b == exo_row[0]["b"] else best_leg[b]) for b in ARMOR_BUCKETS}

    def plan_score(p):
        return sum(score(r[0]["ab"], w) for r in p.values() if r)

    plans = {}
    if exotic_names is not None:
        pick = None
        for name in exotic_names:
            copies = _order([r for r in rows if r[1]["tt"] == EXOTIC and r[1]["n"] == name], w)
            if copies:
                pick = copies[0]
                break
        plans["build"] = plan(pick)
        chosen = "build"
        if want_sets:
            fixed = {pick[0]["b"]: pick} if pick else {}
            stat_only = plans["build"]
            plans["build"] = set_pick(by_slot, fixed, w, want_sets)
            set_info_build = set_report(plans["build"], stat_only, w, want_sets, M, by_slot)
    else:
        plans["none"] = plan(None)
        if cur_exo:
            plans["keep"] = plan(cur_exo)
        best_any = None
        for b in ARMOR_BUCKETS:
            for r in best_exo[b][:1]:
                p = plan(r)
                if best_any is None or plan_score(p) > plan_score(best_any):
                    best_any = p
        if best_any:
            plans["best"] = best_any
        # 기본 선택: 지금 낀 경이를 유지 (경이 효과는 능력치로 비교할 수 없으므로), 없으면 능력치 최고
        chosen = "keep" if "keep" in plans else max(plans, key=lambda k: plan_score(plans[k]))

    def describe(p):
        slots, total, cur_total = [], [0] * 6, [0] * 6
        for b in ARMOR_BUCKETS:
            r, c = p[b], cur[b]
            if c:
                cur_total = [x + y for x, y in zip(cur_total, c[0]["ab"])]
            if not r:
                slots.append({"b": b, "pick": None, "cur": c[0]["id"] if c else None, "why": ["이 부위 방어구 없음"]})
                continue
            it, d = r
            ab = it["ab"]
            total = [x + y for x, y in zip(total, ab)]
            why = []
            tops = sorted([i for i in range(6) if w[i] and ab[i] >= 15], key=lambda i: -ab[i] * w[i])[:2]
            for i in tops:
                why.append(f"{stat_name(i)} {ab[i]} 높음 — 빌드 필요 능력치와 일치")
            if not tops:
                why.append(f"필요 능력치 합 {sum(ab[i] for i in range(6) if w[i])}, 보유 중 최고")
            if d["tt"] == EXOTIC:
                why.append("경이 방어구 (1개 제한)")
            if c and c[0]["id"] == it["id"]:
                why.append("현재 장착 중")
            elif c and c[1]["tt"] == EXOTIC and d["tt"] != EXOTIC and exotic_names is None:
                why.append(f"지금은 경이 {c[1]['n']} 장착 중")
            elif c:
                why.append(f"현재 장비 대비 가중 점수 {score(ab, w) - score(c[0]['ab'], w):+d}")
            if it["loc"] == "vault":
                why.append("보관함에 있음")
            elif it["loc"] != cid:
                why.append("다른 캐릭터가 보유")
            if it.get("pw", 0) < (ch.get("light") or 0) - 40:
                why.append(f"전투력 {it.get('pw', 0)}, 주입 필요")
            hit = next((x for x in want_sets or () if d.get("set") and x["h"] == d["set"]), None)
            if hit:
                why.insert(0, f"세트 {M['sets'].get(str(d['set']), {}).get('n', '')} — "
                              + ("공략 지정 세트" if hit.get("src") else "앱이 고른 세트 (능력치가 같을 때만 반영)"))
            if guard and it.get("lo"):
                why.insert(0, f"인게임 로드아웃 {', '.join(map(str, it['lo']))}번에도 쓰는 장비 (대신할 것이 없음) — 개조 부품은 그대로 둠")
            slots.append({"b": b, "pick": it["id"], "cur": c[0]["id"] if c else None, "why": why})
        sets = {}
        for b in ARMOR_BUCKETS:
            if p[b] and p[b][1].get("set"):
                sets[p[b][1]["set"]] = sets.get(p[b][1]["set"], 0) + 1
        set_info = [{"n": M["sets"][str(h)]["n"], "count": c} for h, c in sets.items()
                    if c >= 2 and str(h) in M["sets"]]
        return {"slots": slots, "total": total, "cur": cur_total, "score": plan_score(p), "sets": set_info}

    out = {k: describe(p) for k, p in plans.items()}
    if exotic_names is not None and want_sets:
        out["build"]["setPlan"] = set_info_build
    return chosen, out


def subclass_of(snap, M, cid):
    """(장착한 하위 직업 아이템, 원소 속성 해시)"""
    sub = next((it for it in snap["items"].values() if it["b"] == B_SUBCLASS and it["loc"] == cid and it.get("eq")), None)
    if not sub:
        return None, None
    enum = (M["items"].get(str(sub["h"])) or {}).get("dm")
    dm = next((int(h) for h, d in M["damage"].items() if d.get("e") == enum), None)
    return sub, dm


def recommend(snap, M, cid, w):
    """부위별 추천 장비. 경이 방어구는 1개, 경이 무기도 1개."""
    ch = snap["chars"].get(cid)
    if not ch:
        return None
    chosen, plans = armor_plans(snap, M, cid, w)
    # 무기: 판정 > 사용 가능한 전투력 > 하위 직업 속성 일치 > 전투력
    sub, sub_dm = subclass_of(snap, M, cid)
    light = ch.get("light") or 0
    weapons = []
    for b in WEAPON_BUCKETS:
        cands, cur_id = [], None
        for it in snap["items"].values():
            d = M["items"].get(str(it["h"]))
            if not d or d["it"] != 3 or it["b"] != b or "v" not in it:
                continue
            if it.get("eq") and it["loc"] == cid:
                cur_id = it["id"]
            v = it["v"]
            usable = 1 if it.get("pw", 0) >= light - 40 else 0
            r = vrank(v)
            k = (min(r, 2) if not usable else r, usable, 1 if v.get("full") else 0,
                 1 if sub_dm and it.get("dm") == sub_dm else 0, it.get("pw", 0))
            cands.append((k, it, d))
        cands.sort(key=lambda c: c[0], reverse=True)
        top = []
        for k, it, d in cands[:4]:
            if k[0] < 1.5:
                break
            why = list(it["v"]["r"][:2])
            if k[3]:
                why.append("하위 직업 속성과 일치")
            if not k[1]:
                why.append(f"전투력 {it.get('pw', 0)}, 주입 필요")
            if d["tt"] == EXOTIC:
                why.append("경이 무기 (1개 제한)")
            if it["loc"] == "vault":
                why.append("보관함에 있음")
            elif it["loc"] != cid:
                why.append("다른 캐릭터가 보유")
            elif it.get("eq"):
                why.append("현재 장착 중")
            top.append({"id": it["id"], "why": why})
        weapons.append({"b": b, "cur": cur_id, "top": top})
    return {"cid": cid, "weights": w, "chosen": chosen, "plans": plans,
            "weapons": weapons, "subclass": sub["id"] if sub else None}


# ---------- 주입 도우미 ----------
def infusion(snap, M, cid, armor_verdicts, build_weapon_names=()):
    """장착한 부위마다 주입 재료로 쓰기 좋은 장비 하나.

    재료 조건: 같은 부위(방어구는 같은 직업), 전투력이 더 높음, 잠금·장착·경이 아님,
    어느 빌드에서도 쓰지 않음(방어구 판정 분해) / 갓롤이 아님(무기 판정 분해 또는 더 좋은 사본이 있는 중복).
    """
    ch = snap["chars"].get(cid)
    if not ch:
        return []
    cur = _equipped(snap, cid, WEAPON_BUCKETS + ARMOR_BUCKETS)
    names = set(build_weapon_names)
    out = []
    for b in WEAPON_BUCKETS + ARMOR_BUCKETS:
        c = cur.get(b)
        if not c or c.get("pw") is None:
            continue
        higher, safe = 0, []
        for it in snap["items"].values():
            d = M["items"].get(str(it["h"]))
            if not d or it["b"] != b or it["id"] == c["id"] or it.get("pw", 0) <= c["pw"]:
                continue
            if d["it"] == 2 and d.get("c") != ch["cls"]:
                continue
            higher += 1
            if it.get("eq") or it.get("s", 0) & LOCKED or d["tt"] == EXOTIC or it.get("pm"):
                continue
            if d["it"] == 2:
                v = armor_verdicts.get(it["id"])
                if not v or v["g"] != "trash":
                    continue
                why = v["r"][0]
            else:
                v = it.get("v") or {}
                if d["n"] in names or v.get("hold"):
                    continue
                if v.get("g") == "trash":
                    why = v["r"][0]
                elif v.get("better") and v.get("g") not in ("god", "great"):
                    why = "더 좋은 롤의 같은 무기 보유"
                else:
                    continue
            safe.append((it, why))
        row = {"b": b, "cur": c["id"], "pw": c["pw"], "higher": higher, "fodder": None}
        if safe:
            it, why = max(safe, key=lambda x: (x[0]["pw"], x[0]["id"]))
            row.update(fodder=it["id"], gain=it["pw"] - c["pw"], why=why, n=len(safe))
        out.append(row)
    return out
