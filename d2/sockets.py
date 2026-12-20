"""빌드 장착의 소켓 적용 계획: 방어구 개조 부품 + 하위 직업 구성(궁극기·능력·상·조각).

여기서는 계획만 세운다 (번지 호출 없음). 실제 끼우기(InsertSocketPlugFree)는 actions.py 가 한다.

- 소켓 배치는 매니페스트에서 읽는다: 아이템 정의의 sl -> M["sockLayouts"] 의 [[소켓 번호, [끼울 수 있는 plug 분류], 빈 소켓 plug]].
- 끼울 plug 는 "한국어 이름 + plug 분류가 그 소켓의 허용 분류에 들어 있는 것"으로 찾는다.
  같은 이름·분류가 둘이면(시즌 유물 할인판) 비용이 큰 기본판을 먼저 쓴다.
- 지금 끼운 것은 스냅샷의 ms ([[소켓 번호, plug 해시, 켜짐]]) 로 본다.
"""
from .model import B_HELMET, B_ARMS, B_CHEST, B_LEGS, B_CLASS, B_SUBCLASS

SLOT_BUCKET = {"헬멧": B_HELMET, "건틀릿": B_ARMS, "가슴": B_CHEST, "다리": B_LEGS, "직업 아이템": B_CLASS}
PART_LABEL = {"super": "궁극기", "class_ability": "직업 능력", "melee": "근접 공격", "grenade": "수류탄",
              "aspect": "상", "fragment": "조각"}
FIRST_KINDS = ("super", "class_ability", "melee", "grenade", "aspect")     # 조각은 상을 끼운 뒤에 (칸 수가 상에 달려 있다)
MOD_LABEL = "개조 부품"

_ix = {"key": None, "data": None}


def _index(M):
    """한국어 이름 -> [(해시, plug 분류, 에너지 비용)]. 소켓 배치에 나오는 분류의 plug 만 담는다."""
    key = (id(M["items"]), len(M["items"]), M.get("version"))
    if _ix["key"] != key:
        cats = {c for lay in M.get("sockLayouts") or [] for e in lay for c in e[1]}
        data = {}
        for h, d in M["items"].items():
            if d.get("n") and d.get("pc") in cats:
                data.setdefault(d["n"], []).append((int(h), d["pc"], d.get("ec") or 0))
        _ix.update(key=key, data=data)
    return _ix["data"]


def candidates(M, name, cats, prefer=None):
    """이 소켓(허용 분류 cats)에 끼울 수 있는 그 이름의 plug 해시들. 먼저 시도할 것부터."""
    rows = [r for r in _index(M).get(name, ()) if r[1] in cats]
    rows.sort(key=lambda r: (r[0] != prefer, -r[2], r[0]))
    return [r[0] for r in rows]


def layout(M, d):
    lays = M.get("sockLayouts") or []
    sl = (d or {}).get("sl")
    return lays[sl] if sl is not None and sl < len(lays) else []


def state_of(it):
    """스냅샷 아이템 -> {소켓 번호: [plug 해시, 켜짐]}"""
    return {i: [h, en] for i, h, en in it.get("ms") or []}


def live_state(lay, live):
    """번지 응답의 sockets 목록 -> 같은 모양"""
    return {e[0]: [live[e[0]].get("plugHash") or 0, 1 if live[e[0]].get("isEnabled", True) else 0]
            for e in lay if e[0] < len(live)}


def _name(M, h):
    return (M["items"].get(str(h)) or {}).get("n") or ""


def _cost(M, h):
    return (M["items"].get(str(h)) or {}).get("ec") or 0


def capacity(M, st):
    """끼운 상들이 열어 주는 조각 칸 수 (알 수 없으면 0)."""
    return sum((M["items"].get(str(h)) or {}).get("cap") or 0 for h, _ in st.values())


def assign(M, wants, socks, st):
    """원하는 plug 들을 소켓에 나눠 놓는다.

    wants: [(이름, 먼저 시도할 해시 또는 None)], socks: 쓸 수 있는 소켓 배치 항목들.
    이미 끼워져 있는 것은 그대로 두고(kept), 나머지를 남은 소켓에 가장 많이 들어가게 놓는다 (빈 소켓 먼저).
    돌려주는 값: (kept [(이름, 소켓 번호)], new [(이름, 소켓 항목, [후보 해시])], miss [(이름, 'none'|'full')])
    """
    free = sorted(socks, key=lambda e: (st[e[0]][0] not in (0, e[2]), e[0]))
    kept, rest = [], []
    for name, pref in wants:
        s = next((e for e in free if _name(M, st[e[0]][0]) == name and candidates(M, name, e[1])), None)
        if s:
            free.remove(s)
            kept.append((name, s[0]))
        else:
            rest.append((name, pref))
    best = []

    def go(k, used, acc):
        nonlocal best
        if len(best) == len(rest):
            return
        if k == len(rest):
            if len(acc) > len(best) or not best:
                best = list(acc)
            return
        name, pref = rest[k]
        for e in free:
            if e[0] in used:
                continue
            hs = candidates(M, name, e[1], pref)
            if hs:
                used.add(e[0])
                acc.append((k, name, e, hs))
                go(k + 1, used, acc)
                acc.pop()
                used.discard(e[0])
                if rest and len(best) == len(rest):
                    return
        go(k + 1, used, acc)

    if rest:
        go(0, set(), [])
    placed = {k for k, _, _, _ in best}
    miss = [(name, "full" if any(candidates(M, name, e[1]) for e in socks) else "none")
            for k, (name, _) in enumerate(rest) if k not in placed]
    return kept, [(name, e, hs) for _, name, e, hs in best], miss


def _op(M, name, e, hs, st, label):
    return {"i": e[0], "hs": hs, "n": name, "label": label, "cur": _name(M, st[e[0]][0])}


def armor_plan(M, it, names):
    """방어구 한 벌의 개조 부품 계획: {"ops": [...], "kept": [이름], "notes": [한국어 문장]}

    에너지가 모자라면 계획에 없는 기존 개조 부품을 먼저 빼고(비용 큰 것부터), 그래도 모자라면 목록 뒤쪽부터 생략한다.
    ops 는 빼기 -> 비용이 줄어드는 교체 -> 늘어나는 교체 순서라 중간에 에너지를 넘지 않는다.
    """
    d = M["items"].get(str(it["h"])) or {}
    st = state_of(it)
    lay = [e for e in layout(M, d) if e[0] in st]
    out = {"ops": [], "kept": [], "notes": []}
    if not lay:
        out["notes"].append("개조 부품 소켓 정보를 읽지 못해 건너뜀")
        return out
    kept, new, miss = assign(M, [(n, None) for n in names], [e for e in lay if st[e[0]][1]], st)
    out["kept"] = [n for n, _ in kept]
    for name, why in miss:
        out["notes"].append(f"{name} 생략 — " + ("빈 소켓 없음" if why == "full" else "이 방어구에 끼울 수 있는 개조 부품을 찾지 못함"))
    cap = it.get("en")
    held = {i for _, i in kept} | {e[0] for _, e, _ in new}
    clears = []
    if cap is not None:
        total = sum(_cost(M, st[e[0]][0]) for e in lay if e[0] not in {x[0] for _, x, _ in new}) + \
            sum(_cost(M, hs[0]) for _, _, hs in new)
        spare = sorted((e for e in lay if e[0] not in held and e[2] and st[e[0]][0] != e[2] and _cost(M, st[e[0]][0])),
                       key=lambda e: -_cost(M, st[e[0]][0]))
        while total > cap and spare:
            e = spare.pop(0)
            total -= _cost(M, st[e[0]][0])
            clears.append({"i": e[0], "hs": [e[2]], "n": _name(M, st[e[0]][0]), "label": MOD_LABEL, "clear": 1})
        while total > cap and new:
            name, e, hs = new.pop()
            total += _cost(M, st[e[0]][0]) - _cost(M, hs[0])
            out["notes"].append(f"{name} 생략 — 에너지 부족 (비용 {_cost(M, hs[0])}, 방어구 에너지 {cap})")
    new.sort(key=lambda x: _cost(M, x[2][0]) - _cost(M, st[x[1][0]][0]))
    out["ops"] = clears + [_op(M, name, e, hs, st, MOD_LABEL) for name, e, hs in new]
    return out


def subclass_ops(M, d, st, parts, kinds, slots=None):
    """하위 직업의 kinds 에 해당하는 구성 계획. slots: 조각 칸 수 (None 이면 지금 켜져 있는 소켓만 쓴다)."""
    lay = [e for e in layout(M, d) if e[0] in st]
    out = {"ops": [], "kept": [], "notes": []}
    for kind in kinds:
        label = PART_LABEL[kind]
        wants = []
        for p in parts:
            if p["kind"] != kind:
                continue
            if p.get("lock"):
                out["notes"].append(f"{label} {p['n']} 생략 — {p['lock']}")
            else:
                wants.append((p["n"], p.get("h")))
        if not wants:
            continue
        socks = [e for e in lay if any(candidates(M, n, e[1]) for n, _ in wants)]
        if kind == "fragment" and slots:
            socks = socks[:slots]
        else:
            socks = [e for e in socks if st[e[0]][1]]
        kept, new, miss = assign(M, wants, socks, st)
        out["kept"] += [n for n, _ in kept]
        for name, why in miss:
            out["notes"].append(f"{label} {name} 생략 — " + (
                ("조각 칸 부족" if kind == "fragment" else "빈 소켓 없음") if why == "full"
                else "이 하위 직업에서 찾지 못함"))
        out["ops"] += [_op(M, name, e, hs, st, label) for name, e, hs in new]
    return out


def subclass_plan(M, it, parts):
    """미리 보기용 전체 계획. 조각 칸 수는 끼울 상의 정의(cap)로 미리 셈한다 (실행 때는 번지 응답의 실제 상태를 쓴다)."""
    d = M["items"].get(str(it["h"])) or {}
    st = state_of(it)
    if not st or not layout(M, d):
        return {"ops": [], "kept": [], "notes": ["하위 직업 소켓 정보를 읽지 못해 건너뜀"]}
    a = subclass_ops(M, d, st, parts, FIRST_KINDS)
    slots = None
    if any(op["label"] == PART_LABEL["aspect"] for op in a["ops"]):
        after = {i: list(v) for i, v in st.items()}
        for op in a["ops"]:
            after[op["i"]][0] = op["hs"][0]
        slots = capacity(M, after) or None
    b = subclass_ops(M, d, st, parts, ("fragment",), slots)
    return {k: a[k] + b[k] for k in ("ops", "kept", "notes")}


EMPTY_ART = "빈 유물 개조 부품"


def guarded(snap, it, want):
    """이 방어구의 개조 부품을 건드리면 안 되는 이유 (한국어) 또는 None."""
    if not want.get("guard"):
        return None
    if it.get("lo"):
        return f"인게임 로드아웃 {', '.join(map(str, it['lo']))}번에 저장된 장비라 개조 부품을 그대로 둠"
    if not snap.get("loOk"):
        return "인게임 로드아웃 정보를 읽지 못해 개조 부품을 그대로 둠"
    return None


def artifact_want(a):
    """advice.artifact() 결과의 1위 -> 끼울 목표 {"h", "n", "slots": [칸별 최대 단계], "picks": [(칸 번호, 특성 해시, 단계, 이름)]}"""
    if not a or not a.get("list"):
        return None
    rec = a["list"][0]
    return {"h": rec["h"], "n": rec["n"], "slots": rec["slots"],
            "picks": [(p["slot"] - 1, p["h"], p["tier"], p["n"]) for p in rec["picks"] if p.get("h")]}


def artifact_plan(snap, M, cid, art):
    """유물 장착 계획: {"id", "equip": 장착해야 하는지, "ops": [...], "note": 못 하는 이유 또는 None}

    이미 끼운 추천 특성은 그 칸에 두고 나머지만 남은 칸에 놓는다. 그렇게 안 들어가면 추천 배치 그대로 하되,
    다른 칸에 있는 같은 특성을 먼저 뺀다 (같은 특성은 두 칸에 끼울 수 없다). 추천이 비운 칸은 건드리지 않는다.
    """
    ch = snap["chars"].get(cid) or {}
    mine = (ch.get("arts") or {}).get(str(art["h"]))
    if not mine:
        return {"id": None, "equip": False, "ops": [], "note": "이 캐릭터에서 찾지 못해 건너뜀"}
    out = {"id": mine["id"], "equip": (ch.get("art") or {}).get("h") != art["h"], "ops": [], "note": None}
    slots, cur = art["slots"], list(mine["p"][:len(art["slots"])])
    if len(cur) < len(slots):
        out["note"] = "특성 칸 정보를 읽지 못해 특성은 건너뜀"
        return out
    op = lambda i, h, n: {"i": i, "hs": [h], "n": n, "label": "유물 특성"}
    hs = {h for _, h, _, _ in art["picks"]}
    free = [i for i in range(len(slots)) if cur[i] not in hs]
    put = []
    for _, h, tier, n in sorted((p for p in art["picks"] if p[1] not in cur), key=lambda p: -p[2]):
        fit = [i for i in free if slots[i] >= tier]
        if not fit:
            break
        i = min(fit, key=lambda i: (slots[i], i))
        free.remove(i)
        put.append(op(i, h, n))
    else:
        out["ops"] = sorted(put, key=lambda o: o["i"])
        return out
    target = {i: h for i, h, _, _ in art["picks"]}
    empty = next((h for h, _, _ in _by_name(M, EMPTY_ART)), None)
    clears = [dict(op(i, empty, _name(M, cur[i])), clear=1) for i in range(len(slots))
              if empty and cur[i] in hs and target.get(i) != cur[i]]
    out["ops"] = clears + [op(i, h, n) for i, h, _, n in art["picks"] if cur[i] != h]
    return out


def _by_name(M, name):
    return [(int(h), d.get("pc"), 0) for h, d in M["items"].items() if d.get("n") == name]


def artifact_steps(snap, M, cid, want):
    """장착 계획 화면에 보여 줄 유물 변경 (art=1). 실제 호출은 하지 않는다."""
    art = (want or {}).get("art")
    if not art:
        return []
    p, out = artifact_plan(snap, M, cid, art), []
    if p["equip"]:
        out.append({"text": f"유물 {art['n']}: 장착", "art": 1})
    ins = [o["n"] for o in p["ops"] if not o.get("clear")]
    if ins:
        out.append({"text": f"유물 {art['n']}: 특성 {', '.join(ins)} 끼움", "art": 1})
    if p["note"]:
        out.append({"text": f"유물 {art['n']}: {p['note']}", "art": 1, "noop": 1})
    elif not out:
        out.append({"text": f"유물 {art['n']}: 이미 맞춰져 있음", "art": 1, "noop": 1})
    return out


def plan_steps(snap, M, cid, ids, want):
    """장착 계획 화면에 보여 줄 소켓 변경 (한국어 한 줄씩, sock=1). 실제 호출은 하지 않는다."""
    out = []
    if not want:
        return out

    def line(text, noop=0):
        out.append({"text": text, "sock": 1, **({"noop": 1} if noop else {})})

    for i in ids:
        it = snap["items"].get(str(i))
        if not it:
            continue
        n = (M["items"].get(str(it["h"])) or {}).get("n") or "아이템"
        if it["b"] == B_SUBCLASS:
            if not want.get("parts") or it["id"] != want.get("sub"):
                continue
            p = subclass_plan(M, it, want["parts"])
            groups = {}
            for op in p["ops"]:
                groups.setdefault(op["label"], []).append(op["n"])
            for label, names in groups.items():
                line(f"{n}: {label} {', '.join(names)} 끼움")
            if not groups and p["kept"]:
                line(f"{n}: 하위 직업 구성 이미 맞춰져 있음", 1)
        elif want.get("mods", {}).get(it["b"]):
            keep = guarded(snap, it, want)
            if keep:
                line(f"{n}: {keep}", 1)
                continue
            p = armor_plan(M, it, want["mods"][it["b"]])
            ins = [op["n"] for op in p["ops"] if not op.get("clear")]
            out_ = [op["n"] for op in p["ops"] if op.get("clear")]
            if ins or out_:
                text = f"{n}: {MOD_LABEL} " + (", ".join(ins) + " 끼움" if ins else "")
                if out_:
                    text += (", " if ins else "") + ", ".join(out_) + " 뺌(에너지 확보)"
                if p["kept"]:
                    text += f" · 이미 있음: {', '.join(p['kept'])}"
                line(text)
            elif p["kept"]:
                line(f"{n}: {MOD_LABEL} 이미 끼워져 있음", 1)
        else:
            continue
        for note in p["notes"]:
            line(f"{n}: {note}", 1)
    return out
