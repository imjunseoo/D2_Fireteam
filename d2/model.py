"""번지 프로필 응답 -> 브라우저용 스냅샷 (한국어 매니페스트 결합, 무기 판정 포함)."""
from . import advice

B_KINETIC, B_ENERGY, B_POWER = 1498876634, 2465295065, 953998645
B_HELMET, B_ARMS, B_CHEST, B_LEGS, B_CLASS = 3448274439, 3551918588, 14239492, 20886954, 1585787867
B_SUBCLASS, B_POSTMASTER, B_ARTIFACT = 3284755031, 215593132, 1506418338
WEAPON_BUCKETS = [B_KINETIC, B_ENERGY, B_POWER]
ARMOR_BUCKETS = [B_HELMET, B_ARMS, B_CHEST, B_LEGS, B_CLASS]
# 방어구 능력치 (게임 속 표시 순서): 생명력, 근접 공격, 수류탄, 궁극기, 직업, 무기
ARMOR_STATS = [392767087, 4244567218, 1735777505, 144602215, 1943323491, 2996146975]
STAT_POWER = 1935470627

C_INTRINSIC, C_WEAPON_PERKS, C_WEAPON_MODS = 3956125808, 4241085061, 2685412949
C_ARMOR_MODS, C_ARMOR_PERKS, C_ARMOR_INTRINSIC = 590099826, 3154740035, 2518356196
COSMETIC_CATS = {2048875504, 1926152773}
SKIP_PC = ("v400.plugs.weapons.masterworks.trackers", "generic_all_vfx", "shader", "armor_stats",
           "v400.weapon.mod_empty")

COMPONENTS_FULL = "100,102,200,201,205,206,300,304,305,310,1000"
COMPONENTS_PUBLIC = "100,200,205,300,304,305,1000"


def vrank(v):
    """판정 순위. 추정 판정은 같은 등급의 위시리스트 판정보다 반 단계 낮게 본다."""
    return {"god": 5, "great": 4, "ok": 3, "meh": 2, "na": 1, "trash": 0}[v["g"]] - (0.5 if v.get("est") and v["g"] != "na" else 0)


def is_balanced(pd):
    """균형 조정 부품인지 (가장 낮은 능력치 3개 +1. 조건부 값이라 매니페스트 슬림 자료의 iv 에는 없다)."""
    return "tuning" in (pd.get("pc") or "") and pd.get("n") == "균형 조정"


def tuned_stat(plugs, items):
    """조정 소켓의 선택지 [plug] 에서 올릴 수 있는 능력치가 하나로 정해져 있으면 그 번호 (5단계 방어구), 아니면 None."""
    up = {sh for p in plugs for sh, v in (items.get(str(p.get("plugItemHash"))) or {}).get("iv") or [] if v > 0 and sh in ARMOR_STATS}
    return ARMOR_STATS.index(up.pop()) if len(up) == 1 else None


def _sockets(d, live, reuse, items):
    """[[카테고리 해시, 끼운 plug 해시, [선택 가능한 다른 plug 해시]]]"""
    cat_of = {}
    for cat, idxs in d.get("sc") or []:
        for i in idxs:
            cat_of[i] = cat
    out = []
    for i, s in enumerate(live or []):
        ph = s.get("plugHash")
        cat = cat_of.get(i)
        if not ph or cat is None or cat in COSMETIC_CATS:
            continue
        pd = items.get(str(ph)) or {}
        pc = pd.get("pc") or ""
        if pc in SKIP_PC or pc.startswith("armor_skins"):
            continue
        if not s.get("isVisible", True) and pc != "armor_archetypes":
            continue
        if not pd.get("n"):
            continue
        opts = [p["plugItemHash"] for p in (reuse or {}).get(str(i), [])
                if p.get("plugItemHash") != ph and p.get("canInsert", True)]
        if cat != C_WEAPON_PERKS:
            opts = []          # 개조 부품 소켓의 선택지는 너무 많아서 보내지 않는다
        out.append([cat, ph, opts[:12]])
    return out


def build(profile, M, wl, public=False):
    """profile: GetProfile 응답. 돌려주는 값: (snapshot, defs)"""
    items_def = M["items"]
    layouts = M.get("sockLayouts") or []
    ic = profile.get("itemComponents") or {}
    inst = (ic.get("instances") or {}).get("data") or {}
    stats = (ic.get("stats") or {}).get("data") or {}
    socks = (ic.get("sockets") or {}).get("data") or {}
    reuse = (ic.get("reusablePlugs") or {}).get("data") or {}

    pdata = (profile.get("profile") or {}).get("data") or {}
    ui = pdata.get("userInfo") or {}
    name = ui.get("bungieGlobalDisplayName") or ui.get("displayName") or "수호자"
    code = ui.get("bungieGlobalDisplayNameCode")
    chars = {}
    for cid, ch in ((profile.get("characters") or {}).get("data") or {}).items():
        chars[cid] = {"cid": cid, "cls": ch.get("classType"), "light": ch.get("light"),
                      "emblem": ch.get("emblemPath"), "emblemBg": ch.get("emblemBackgroundPath"),
                      "last": ch.get("dateLastPlayed"),
                      "stats": {str(h): (ch.get("stats") or {}).get(str(h), 0) for h in ARMOR_STATS}}
    order = sorted(chars, key=lambda c: chars[c]["last"] or "", reverse=True)

    # 게임 내 로드아웃(206)에 저장된 장비: 인스턴스 id -> [로드아웃 번호]. 응답에 없으면 loOk=0 (보호할 장비를 알 수 없다)
    lo_data = (profile.get("characterLoadouts") or {}).get("data")
    in_lo = {}
    for lo in (lo_data or {}).values():
        for n, one in enumerate(lo.get("loadouts") or [], 1):
            for x in one.get("items") or []:
                i = str(x.get("itemInstanceId") or "0")
                if i != "0" and n not in in_lo.setdefault(i, []):
                    in_lo[i].append(n)

    out_items, used = {}, set()

    def add(it, loc, equipped):
        h = it["itemHash"]
        d = items_def.get(str(h))
        iid = it.get("itemInstanceId")
        if it.get("bucketHash") == B_ARTIFACT and loc in chars and iid:
            # 가지고 있는 유물 전부 (빌드 장착용): {유물 해시: {"id", "p": [칸별 plug]}}
            chars[loc].setdefault("arts", {})[str(h)] = {
                "id": iid, "p": [x.get("plugHash") or 0 for x in (socks.get(iid) or {}).get("sockets") or []]}
        if equipped and it.get("bucketHash") == B_ARTIFACT and loc in chars:
            # 유물 2.0: 장착한 유물과 칸별 특성 (유물 아이템은 장비 목록에 넣지 않고 캐릭터 정보에만 둔다)
            live = (socks.get(iid) or {}).get("sockets") or []
            chars[loc]["art"] = {"h": h, "p": [x.get("plugHash") or 0 for x in live]}
            return
        if not d or not iid or d["it"] not in (2, 3, 16):
            return
        ins = inst.get(iid) or {}
        row = {"id": iid, "h": h, "loc": loc, "b": d.get("b"), "eq": 1 if equipped else 0,
               "s": it.get("state") or 0}
        if it.get("bucketHash") == B_POSTMASTER:
            row["pm"] = 1
        if d["it"] == 2 and iid in in_lo:
            row["lo"] = in_lo[iid]
        ps = ins.get("primaryStat") or {}
        if ps.get("value") is not None and d["it"] != 16:
            row["pw"] = ps["value"]
        if ins.get("gearTier"):
            row["gt"] = ins["gearTier"]
        if d["it"] == 3:
            row["dm"] = ins.get("damageTypeHash") or d.get("dm")
        en = ins.get("energy")
        if en and d["it"] == 2:
            row["en"] = en.get("energyCapacity")
        sk = _sockets(d, (socks.get(iid) or {}).get("sockets"), (reuse.get(iid) or {}).get("plugs"), items_def)
        row["sk"] = sk
        if d.get("sl") is not None and d["it"] in (2, 16) and d["sl"] < len(layouts):
            # 빌드 장착의 소켓 적용용: [[소켓 번호, 지금 끼운 plug 해시, 켜져 있는지]] (개조 부품·하위 직업 소켓만)
            live = (socks.get(iid) or {}).get("sockets") or []
            ms = [[e[0], live[e[0]].get("plugHash") or 0, 1 if live[e[0]].get("isEnabled", True) else 0]
                  for e in layouts[d["sl"]] if e[0] < len(live)]
            if ms:
                row["ms"] = ms
        st = (stats.get(iid) or {}).get("stats") or {}
        if d["it"] == 3:
            row["st"] = {str(k): v.get("value", 0) for k, v in st.items()}
            perk_socks = [(s[1], s[2]) for s in sk if s[0] in (C_WEAPON_PERKS, C_INTRINSIC)]
            v = wl.judge(h, perk_socks) if wl else {"g": "na", "r": ["위시리스트 없음"]}
            if wl and v["g"] == "na":
                if d["tt"] == 6:
                    v = {"g": "na", "r": ["경이 무기: 특성이 고정이라 롤 판정 대상이 아님"]}
                else:                          # 위시리스트에 없는 무기: 추정 판정 (est=1 로 구분)
                    v = wl.estimate(h, perk_socks, row.get("gt", 0))
            row["v"] = v
            row["enh"] = sum(1 for ph, _ in perk_socks if (items_def.get(str(ph)) or {}).get("tt") == 3
                             and (items_def.get(str(ph)) or {}).get("pc") == "frames")
            row["qs"] = advice.roll_quality(row, d, M)[0]     # 롤 점수 0~100 (내역은 장비검사에서 best.py 가 다시 계산)
        elif d["it"] == 2:
            cur = [st.get(str(k), {}).get("value", 0) for k in ARMOR_STATS]
            # 끼워 둔 능력치 개조 부품·조정 부품의 증감은 빼고 비교한다
            mod = [0] * 6
            for cat, ph, _ in sk:
                if cat != C_ARMOR_MODS:
                    continue
                pd = items_def.get(str(ph)) or {}
                pc = pd.get("pc") or ""
                if pc.startswith("enhancements.") or "tuning" in pc:
                    for sh, val in pd.get("iv") or []:
                        if sh in ARMOR_STATS:
                            mod[ARMOR_STATS.index(sh)] += val
            ab = [max(0, c - m) for c, m in zip(cur, mod)]
            if any(is_balanced(items_def.get(str(x.get("plugHash"))) or {}) for x in (socks.get(iid) or {}).get("sockets") or []
                   if x.get("isEnabled", True)):
                for i in sorted(range(6), key=lambda i: (ab[i], i))[:3]:
                    ab[i] = max(0, ab[i] - 1)
            row["ab"] = ab
            tn = tuned_stat([p for ps in ((reuse.get(iid) or {}).get("plugs") or {}).values() for p in ps
                             if "tuning" in ((items_def.get(str(p.get("plugItemHash"))) or {}).get("pc") or "")], items_def)
            if tn is not None:
                row["tn"] = tn
            row["ac"] = cur
            for cat, ph, _ in sk:
                if (items_def.get(str(ph)) or {}).get("pc") == "armor_archetypes":
                    row["arch"] = ph
        out_items[iid] = row
        used.add(str(h))
        for _, ph, opts in sk:
            used.add(str(ph))
            used.update(str(o) for o in opts)

    for it in ((profile.get("profileInventory") or {}).get("data") or {}).get("items", []):
        add(it, "vault", False)
    for cid, inv in ((profile.get("characterInventories") or {}).get("data") or {}).items():
        for it in inv.get("items", []):
            add(it, cid, False)
    for cid, eq in ((profile.get("characterEquipment") or {}).get("data") or {}).items():
        for it in eq.get("items", []):
            add(it, cid, True)

    # 같은 이름의 무기 중복: 몇 개인지, 더 좋은 사본이 있는지, 가장 좋은 사본이 무엇인지
    groups = {}
    for row in out_items.values():
        if "v" in row:
            groups.setdefault(items_def[str(row["h"])]["n"], []).append(row)
    for rows in groups.values():
        if len(rows) < 2:
            continue
        key = lambda r: (vrank(r["v"]), 1 if r["v"].get("full") else 0)
        full_key = lambda r: key(r) + (r.get("qs", 0), r.get("gt", 0), r.get("enh", 0), r.get("pw", 0), r["id"])
        best = max(key(r) for r in rows)
        top = max(rows, key=full_key)
        for r in rows:
            r["v"] = dict(r["v"], dup=len(rows))
            if key(r) < best:
                r["v"]["better"] = 1
            if r is top:
                r["v"]["best"] = 1

    # 잠근 무기와 하나뿐인 경이 무기는 분해를 제안하지 않는다 ("보관" 으로 표시)
    for row in out_items.values():
        v = row.get("v")
        if not v or v["g"] != "trash":
            continue
        if row["s"] & 1:
            why = "잠금 상태라 분해 제안 제외"
        elif items_def[str(row["h"])]["tt"] == 6 and not v.get("dup"):
            why = "경이, 1개만 보유 — 분해 제안 제외"
        else:
            continue
        row["v"] = dict(v, g="na", hold=1, r=list(v["r"]) + [why])

    tr = (profile.get("profileTransitoryData") or {}).get("data")
    party = []
    if tr:
        for pm in tr.get("partyMembers") or []:
            party.append({"mid": str(pm.get("membershipId")), "name": pm.get("displayName") or "",
                          "status": pm.get("status")})
    snap = {"mid": str(ui.get("membershipId") or ""), "mtype": ui.get("membershipType"),
            "name": name, "code": f"{code:04d}" if isinstance(code, int) else None,
            "public": bool(public), "online": bool(tr), "party": party,
            "lastPlayed": pdata.get("dateLastPlayed"), "ver": pdata.get("versionsOwned") or 0,
            "minted": profile.get("responseMintedTimestamp"),
            "chars": chars, "order": order, "items": out_items, "loOk": int(lo_data is not None)}
    defs = {h: items_def[h] for h in used if h in items_def}
    return snap, defs
