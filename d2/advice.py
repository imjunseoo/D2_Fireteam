"""빌드·무기 조언: 유물 특성, 방어구 세트 효과, 무기 개조 부품, 기원 특성, 롤 점수, 동등 무기.

모두 번지 매니페스트의 이름·설명 문구와 정해 둔 규칙만으로 계산한다 (외부 통계 없음, 결과는 "앱 규칙" 이라고 표시한다).
규칙은 README 의 "빌드 조언 규칙" 에 같은 내용으로 적혀 있다. 숫자를 바꾸면 거기도 고친다.
"""
import re
from . import gamedata, usage

EXOTIC = 6
ENHANCED = 3
C_WEAPON_PERKS, C_WEAPON_MODS, C_INTRINSIC = 4241085061, 2685412949, 3956125808
PART_PC = ("barrels", "scopes", "tubes", "blades", "bowstrings", "hafts", "magazines", "magazines_gl", "batteries",
           "guards", "arrows")
MW_PC = "v400.plugs.weapons.masterworks.stat"

# ---------------------------------------------------------------- 빌드 특징
ELEMENTS = {"arc": "전기", "solar": "태양", "void": "공허", "stasis": "시공", "strand": "초월"}
# 무기 종류(매니페스트 이름) -> 설명 문구에서 찾을 정규식
WEAPON_WORDS = {
    "핸드 캐논": r"핸드 캐논", "저격총": r"저격총", "파동 소총": r"파동 소총", "기관단총": r"기관단총",
    "전투 활": r"(?<![가-힣])활(?![성동용약])", "선형 융합 소총": r"선형 융합 소총",
    "융합 소총": r"(?<!선형 )융합 소총", "기관총": r"(?<![가-힣])기관총", "검": r"(?<![가-힣])검(?!은 무기고)(?=[은을의이과,\s]|$)",
    "월도": r"월도", "로켓 발사기": r"로켓 발사기", "유탄 발사기": r"유탄 발사기", "산탄총": r"산탄총",
    "자동 소총": r"자동 소총", "정찰 소총": r"정찰 소총", "보조 무기": r"보조 무기", "추적 소총": r"추적 소총",
}
# 빌드 설명(하위 직업 구성·경이 설명)과 겹치면 연계로 보는 상태 효과·자원 낱말
VERBS = ("약화", "충격", "소각", "점화", "감속", "동결", "구속", "해체", "단절", "타래", "증폭", "광채", "회복", "과보호막",
         "투명", "섭취", "실명", "방향 감각", "탈진", "결정체", "파열", "공허 방벽", "치료", "섬조", "혼란", "속도 증폭기")
# 능력 낱말 -> 빌드 능력치 우선순위 키
ABILITY = (("수류탄", "grenade"), ("근접 공격", "melee"), ("궁극기", "super"), ("필살기", "super"), ("직업 능력", "class"))
STAT_KO = {"grenade": "수류탄", "melee": "근접 공격", "super": "궁극기", "class": "직업 능력", "weapons": "무기", "health": "생명력"}


def features(b, M):
    """빌드 하나의 특징: 속성들, 무기 종류, 능력치 우선순위, 설명 문구 묶음."""
    items = M["items"]
    text = " ".join([p.get("n") or "" for p in b.get("parts") or []] + [p.get("d") or "" for p in b.get("parts") or []]
                    + [x.get("d") or "" for x in b.get("exotics") or []] + [x.get("n") or "" for x in b.get("traits") or []]
                    + [b.get("summary") or "", b.get("loop") or ""])
    if b.get("element") == "prismatic":
        els = {ko for ko in ELEMENTS.values() if ko in text}
    else:
        els = {ELEMENTS.get(b.get("element"))} - {None}
    wtypes, ammo = set(), set()
    for x in (b.get("exoticWeapons") or []) + (b.get("weapons") or []):
        d = items.get(str(x.get("h"))) or {}
        if d.get("t"):
            wtypes.add(d["t"])
        if d.get("a"):
            ammo.add(d["a"])
    return {"els": els, "wtypes": wtypes, "ammo": ammo, "stats": list(b.get("stats") or []), "text": text}


def _weapon_hits(desc):
    """설명이 말하는 무기 종류들."""
    return [t for t, pat in WEAPON_WORDS.items() if re.search(pat, desc)]


def synergy(desc, feats):
    """설명 문구 하나가 빌드와 얼마나 맞는지: (점수, [이유]).

    +3 속성 일치 / -6 다른 속성 전용
    +3 빌드 무기 종류 / -4 빌드에 없는 무기 종류 전용
    +2 빌드 설명과 같은 상태 효과·자원 낱말 (최대 3개)
    +2 빌드 능력치 우선순위 1·2위 능력을 다룸
    +1 범용(힘의 보주, 피해 저항, 치유·생명력, 특수·중화기 탄약) 각각
    """
    desc = desc or ""
    score, why = 0, []
    els = [ko for ko in ELEMENTS.values() if ko in desc]
    if els:
        hit = [e for e in els if e in feats["els"]]
        if hit:
            score += 3
            why.append(f"{'·'.join(hit)} 속성 일치")
        else:
            score -= 6
            why.append(f"{'·'.join(els)} 속성 전용 — 빌드 속성 아님")
    ws = _weapon_hits(desc)
    if ws:
        hit = [t for t in ws if t in feats["wtypes"]]
        if hit:
            score += 3
            why.append(f"빌드 무기 {'·'.join(hit)}")
        else:
            score -= 4
            why.append(f"{'·'.join(ws)} 전용 — 빌드 무기에 없음")
    vs = [v for v in VERBS if v in desc and v in feats["text"]][:3]
    if vs:
        score += 2 * len(vs)
        why.append("빌드의 " + "·".join(f"'{v}'" for v in vs) + " 연계")
    focus = feats["stats"][:2]
    ab = sorted({k for word, k in ABILITY if word in desc and k in focus})
    if ab:
        score += 2
        why.append("·".join(STAT_KO[k] for k in ab) + " 중심 빌드")
    for words, label in ((("힘의 보주",), "힘의 보주"), (("피해 저항",), "피해 저항"), (("치유", "생명력"), "생존"),
                         (("특수 화기 탄약", "중화기 탄약"), "탄약")):
        if any(w in desc for w in words):
            score += 1
            why.append(f"범용: {label}")
    return score, why


def _icon_item(h, M):
    d = M["items"].get(str(h)) or {}
    return {"h": int(h), "n": d.get("n") or str(h), "i": d.get("i"), "d": (d.get("d") or "")[:300]}


# ---------------------------------------------------------------- 유물 (유물 2.0: 여러 유물 중 하나 + 특성 7칸)
ART_PICK = 3          # 이 점수 이상이면 "추천", 아래면 빈칸 채우기("범용")
ART_BEST_EL = 2       # 유물 설명의 "최고 조합" 원소가 빌드 속성과 맞을 때 하나당
ART_BEST_W = 2        # "최고 조합" 무기가 빌드 무기 종류와 맞을 때 하나당
ART_SHOW = 3          # 화면에 보여 줄 유물 수 (점수 순)
# 유물 설명의 [원소] 표기 -> 속성 이름. [처치] 는 영어판 [Kill] 로, 물리(키네틱) 아이콘으로 본다 (확인 필요)
ART_EL_WORDS = {"처치": "물리"}
# 시련의 장: 전투원(PvE 적)·챔피언·보스에만 걸리는 효과는 수호자에게 적용되지 않는다 (shatteredvault 9.7.0 유물 안내)
ART_PVE_ONLY = re.compile(r"전투원|챔피언|보스")
ART_PVE_ONLY_PTS = -3
ART_MODE_NOTE = {
    "crucible": "시련의 장: 유물은 오시리스의 시험·경쟁전에서 꺼지고, 다른 시련의 장 플레이리스트에서는 켜지지만 전투원·챔피언·보스 전용 효과는 수호자에게 적용되지 않습니다. 그런 특성은 점수를 낮췄습니다.",
    "ironbanner": "강철 깃발: 시련의 장 플레이리스트라 유물은 켜지지만 전투원·챔피언·보스 전용 효과는 수호자에게 적용되지 않습니다. 그런 특성은 점수를 낮췄습니다.",
    "gambit": "갬빗: PvE(전투원 처치·보스)와 PvP(침공) 혼합입니다. 유물은 PvE 기준으로 고르고, 침공 때 전투원 전용 효과는 수호자에게 적용되지 않습니다.",
}


def artifact_best(d):
    """유물 설명 '최고 조합: 원소: [태양] [시공] … 무기: [로켓 발사기] …' -> {"els": [...], "w": [...]} (번지가 정한 궁합)."""
    out = {"els": [], "w": []}
    for line in (d or "").splitlines():
        words = re.findall(r"\[([^\]]+)\]", line)
        if line.strip().startswith("원소"):
            out["els"] = [ART_EL_WORDS.get(w, w) for w in words]
        elif line.strip().startswith("무기"):
            out["w"] = words
    return out


def fill_slots(perks, slots):
    """특성을 칸에 배치한다: 점수 높은 것부터, 그 특성의 단계를 받는 칸 중 가장 제약이 센(최대 단계가 낮은) 빈칸에.

    perks: [{"h","tier","score",...}] / slots: 칸별 최대 단계 (예: [1,1,2,2,2,3,3]).
    칸 제약이 포개진 구조(1단계 ⊂ 2단계 ⊂ 3단계)라 이 탐욕 배치가 점수 합을 최대로 만든다. 같은 특성은 한 번만.
    돌려주는 값: 칸 순서의 특성 목록 (못 채운 칸은 None).
    """
    out = [None] * len(slots)
    seen = set()
    for x in sorted(perks, key=lambda x: (-x["score"], x["tier"], x["h"])):
        if x["h"] in seen:
            continue
        free = [i for i, mx in enumerate(slots) if out[i] is None and mx >= x["tier"]]
        if not free:
            continue
        i = min(free, key=lambda i: (slots[i], i))
        out[i] = x
        seen.add(x["h"])
    return out


def _artifact_plan(a, M, feats, mode="pve"):
    rows = []
    for t, hs in sorted((a.get("perks") or {}).items()):
        for h in hs:
            x = _icon_item(h, M)
            x["tier"] = int(t)
            x["score"], x["why"] = synergy(x["d"], feats)
            if mode in ("crucible", "ironbanner") and ART_PVE_ONLY.search(x["d"]):
                x["score"] += ART_PVE_ONLY_PTS
                x["why"] = x["why"] + ["PvE 대상 전용 — 수호자에게 적용 안 됨"]
            rows.append(x)
    slots = a.get("slots") or []
    # 연계 점수가 음수인 특성(다른 속성·다른 무기 전용 등)은 칸이 남아도 넣지 않고 비운다 — 빈칸 채우기로 권하지 않는다
    placed = fill_slots([x for x in rows if x["score"] >= 0], slots)
    picks = []
    for i, x in enumerate(placed):
        if x is None:
            picks.append({"slot": i + 1, "max": slots[i], "none": 1})
            continue
        picks.append(dict(x, slot=i + 1, max=slots[i], pick=1 if x["score"] >= ART_PICK else 2))
    best = artifact_best(a.get("d"))
    hit_el = [e for e in best["els"] if e in feats["els"]]
    # 빌드 무기 종류 하나는 한 번만 센다 ('유탄 발사기' 와 '특수 화기 유탄 발사기' 가 둘 다 있어도 1)
    hit_w = [t for t in sorted(feats["wtypes"]) if any(w == t or w.endswith(" " + t) for w in best["w"])]
    perk_sum = sum(max(0, x["score"]) for x in placed if x)
    score = perk_sum + ART_BEST_EL * len(hit_el) + ART_BEST_W * len(hit_w)
    why = [f"추천 특성 {sum(1 for p in picks if p.get('pick') == 1)}개 (특성 점수 합 {perk_sum})"]
    if hit_el or hit_w:
        why.append("번지 '최고 조합'과 일치: " + " · ".join(hit_el + hit_w))
    return {"h": a["h"], "n": a.get("n"), "i": a.get("i"), "best": best, "score": score, "why": why,
            "slots": slots, "picks": picks, "pool": len(rows)}


def _source_artifact(src, plan, M):
    """출처 작성자의 유물 구성 {"h": 유물 해시, "perks": [영어 이름]} 으로 앱 계획(plan)의 칸을 바꾼다. 특성을 못 찾으면 None.

    작성자가 끼운 특성을 칸 제약에 맞게 놓는다 (낮은 단계부터 앞 칸에). 점수는 앱 규칙 점수 그대로라 순위에는 쓰지 않는다.
    """
    a = next((x for x in M.get("artifacts") or [] if x["h"] == src.get("h")), None)
    if not a or not plan:
        return None
    by = {}
    for t, hs in (a.get("perks") or {}).items():
        for h in hs:
            by[((M["items"].get(str(h)) or {}).get("e") or "").lower()] = (int(t), h)
    rows = []
    for en in src.get("perks") or []:
        if en.lower() not in by:
            return None
        t, h = by[en.lower()]
        rows.append(dict(_icon_item(h, M), tier=t, score=0, why=["출처 구성"]))
    placed = fill_slots(rows, plan["slots"])
    if sum(1 for x in placed if x) != len(rows):
        return None
    picks = [dict(x, slot=i + 1, max=plan["slots"][i], pick=1) if x else {"slot": i + 1, "max": plan["slots"][i], "none": 1}
             for i, x in enumerate(placed)]
    return dict(plan, picks=picks, src=1, why=["출처 작성자가 공유한 유물 구성"])


def artifact(b, M, feats=None, cur=None, mode="pve"):
    """유물 2.0 추천: 모든 유물에 대해 특성 7칸을 채워 보고 점수 순으로 고른다.

    유물 점수 = 배치한 특성의 연계 점수(양수만) 합 + 유물 설명의 '최고 조합' 원소 일치 x2 + 무기 일치 x2.
    cur: 이 캐릭터가 지금 장착한 유물 {"h": 아이템 해시, "p": [칸별 plug 해시]} (스냅샷 chars[cid]["art"]).
    mode: 빌드 모드. crucible 이면 전투원·챔피언·보스 전용 특성에 ART_PVE_ONLY_PTS, 화면 안내문(note)을 붙인다.
    돌려주는 값: None 또는 {"list": [유물 계획 (점수 순, ART_SHOW 개)], "cur": {...}|None, "diff": [...]}
    """
    arts = M.get("artifacts") or []
    if not arts:
        return None
    feats = feats or features(b, M)
    plans = sorted((_artifact_plan(a, M, feats, mode) for a in arts), key=lambda x: (-x["score"], x["n"] or ""))
    src = b.get("artSrc")
    mine = _source_artifact(src, next((x for x in plans if x["h"] == src.get("h")), None), M) if src else None
    if mine:                          # 출처 구성이 있으면 앱 점수보다 먼저 보여 준다
        plans = [mine] + [x for x in plans if x["h"] != mine["h"]]
    out = {"list": plans[:ART_SHOW], "count": len(plans), "cur": None, "diff": None, "mode": mode,
           "note": ART_MODE_NOTE.get(mode)}
    if cur and cur.get("h"):
        a = next((x for x in plans if x["h"] == cur["h"]), None)
        names = []
        for ph in (cur.get("p") or [])[:len(a["slots"]) if a else 7]:
            pd = M["items"].get(str(ph)) or {}
            names.append(None if not ph or pd.get("n") in (None, "", "빈 유물 개조 부품") else _icon_item(ph, M))
        out["cur"] = {"h": cur["h"], "n": a["n"] if a else (M["items"].get(str(cur["h"])) or {}).get("n"),
                      "i": a["i"] if a else None, "perks": names,
                      "rank": next((i + 1 for i, x in enumerate(plans) if x["h"] == cur["h"]), None)}
        out["diff"] = artifact_diff(plans[0], out["cur"])
    return out


def artifact_diff(rec, cur):
    """추천 유물 계획과 지금 장착한 유물의 차이 (한국어 문장 목록)."""
    lines = []
    if rec["h"] != cur["h"]:
        lines.append(f"유물 바꾸기: {cur.get('n') or '-'} → {rec['n']}")
        return lines
    want = {p["h"] for p in rec["picks"] if p.get("h")}
    have = {p["h"] for p in cur["perks"] if p}
    add = [p["n"] for p in rec["picks"] if p.get("h") and p["h"] not in have]
    drop = [p["n"] for p in cur["perks"] if p and p["h"] not in want]
    empty = sum(1 for p in cur["perks"] if not p)
    if add:
        lines.append("넣기: " + ", ".join(add))
    if drop:
        lines.append("빼기: " + ", ".join(drop))
    if empty and not add:
        lines.append(f"빈칸 {empty}개")
    if not lines:
        lines.append("추천과 같음")
    return lines


# ---------------------------------------------------------------- 방어구 세트
SET_MIN = 3           # 세트 점수(효과 점수 중 양수의 합)가 이 이상이어야 "원하는 세트"
SET_MAX = 3


def set_wants(b, M, feats=None):
    """빌드가 원하는 방어구 세트 (세트 효과 설명과 빌드의 연계 점수 순).

    돌려주는 값: [{"h","n","score","perks":[{"need","n","d","i","score","why"}],"value":{개수: 점수}}]
      value: 그 개수(2, 4)를 채웠을 때 얻는 점수(양수인 효과만). 방어구 고르기(judge.armor_plans)가 쓴다.
    """
    feats = feats or features(b, M)
    mine = b.get("setSrc") or {}                # 출처 세트: 해시 하나(4개 착용) 또는 {해시: 착용 개수}
    if not isinstance(mine, dict):
        mine = {mine: 4}
    mine = {int(h): n for h, n in mine.items()}
    out = []
    for h, s in (M.get("sets") or {}).items():
        perks = []
        for p in s.get("perks") or []:
            sc, why = synergy(p.get("d"), feats)
            perks.append(dict(p, score=sc, why=why))
        value = {p["need"]: max(0, p["score"]) for p in perks}
        src = int(h) in mine                     # 출처 작성자가 입은 세트: 점수가 낮아도 맨 앞에 둔다
        if src:
            value = {need: max(SET_MIN, v) if need <= mine[int(h)] else v for need, v in value.items()}
            for p in perks:
                if p["need"] <= mine[int(h)]:
                    p["why"] = ["출처 구성"] + p["why"]
        total = sum(value.values())
        if total >= SET_MIN:
            out.append({"h": int(h), "n": s.get("n") or "", "score": total, "perks": perks, "value": value, "src": int(src)})
    out.sort(key=lambda x: (-x["src"], -x["score"], x["n"]))
    return out[:SET_MAX]


def set_value(counts, wants):
    """착용 개수 {세트 해시: 개수} 로 얻는 세트 점수 합."""
    total = 0
    for w in wants or ():
        c = counts.get(w["h"], 0)
        total += sum(v for need, v in w["value"].items() if c >= need)
    return total


# ---------------------------------------------------------------- 무기 개조 부품
# itemSubType -> [(개조 부품 이름, 이유)] 앞에서부터, 그 무기의 개조 부품 plug set 에 있는 첫 번째를 추천한다
_PRECISION = [("조준 조정기", "정밀 사격 무기라 표적 획득(조준 보정) 증가가 가장 체감됨"),
              ("상쇄 개머리판", "반동 편차를 줄여 연사 때 조준점이 덜 흔들림")]
_SPRAY = [("상쇄 개머리판", "연사 무기라 반동 편차를 줄이면 오래 쏠 때 탄이 덜 퍼짐"),
          ("조준 조정기", "표적 획득(조준 보정) 증가")]
_HEAVY = [("예비 탄창", "탄창이 작은 무기라 탄창 크기 증가가 곧 재장전 없이 넣는 피해"),
          ("조준 조정기", "표적 획득(조준 보정) 증가")]
_LAUNCHER = [("빠른 접근 슬링", "꺼내자마자 쏘는 일이 많은 발사기류 — 준비·격납 속도 증가"),
             ("예비 탄창", "탄창 크기 증가")]
MOD_RULES = {
    9: _PRECISION, 14: _PRECISION, 13: _PRECISION, 31: _PRECISION,
    6: _SPRAY, 24: _SPRAY, 8: _SPRAY, 25: _SPRAY,
    17: [("자유형 손잡이", "근거리 비조준 사격이 많은 무기 — 비조준 정확도·준비 속도 증가"), _SPRAY[0]],
    7: [("자유형 손잡이", "산탄총은 대개 비조준으로 쏨 — 비조준 정확도·준비 속도 증가"), ("예비 탄창", "탄창 크기 증가로 재장전 전에 한 발 더")],
    12: _HEAVY, 11: _HEAVY, 22: _HEAVY,
    23: _LAUNCHER, 10: _LAUNCHER,
}
MOD_BASE_T = "무기 개조 부품"


def weapon_mod(d, M):
    """무기 정의 하나에 끼울 무기 개조 부품 추천.

    - 경이 무기: 개조 부품 칸이 없다 -> {"none": 이유}
    - 개조 부품 plug set 이 없는 무기 -> {"none": 이유}
    - 규칙(MOD_RULES)의 후보를 그 무기의 plug set 에 실제로 있는 것만 고른다 (보스·리더·부하용 사양처럼 지금 plug set 에 없는 것은 나오지 않는다).
    돌려주는 값: {"h","n","i","d","why","alt":{...} 또는 None, "enh": 같은 이름의 강화판이 목록에 있는지, "rule": 1}
    """
    if not d:
        return None
    if d.get("tt") == EXOTIC:
        return {"none": "경이 무기는 무기 개조 부품 칸이 없습니다"}
    hs = (M.get("modSets") or {}).get(str(d.get("wm"))) or []
    if not hs:
        return {"none": "이 무기에는 무기 개조 부품 칸이 없습니다"}
    items = M["items"]
    base, enh = {}, set()
    for h in hs:
        pd = items.get(str(h)) or {}
        if pd.get("t") == MOD_BASE_T:
            base.setdefault(pd["n"], h)
        elif pd.get("n"):
            enh.add(pd["n"])
    found = [(base[n], why) for n, why in MOD_RULES.get(d.get("st"), ()) if n in base]
    if not found:
        return {"none": f"앱 규칙에 {d.get('t') or '이 무기'} 추천 개조 부품이 없음 — 취향대로"}
    (h, why), alt = found[0], (found[1] if len(found) > 1 else None)
    x = dict(_icon_item(h, M), why=why, rule=1, enh=items[str(h)]["n"] in enh)
    if alt:
        x["alt"] = dict(_icon_item(alt[0], M), why=alt[1])
    return x


# ---------------------------------------------------------------- 기원 특성
# (정규식, 점수, 이유). 기본 40 점에서 더하고 뺀다. 0~100 으로 자른다.
ORIGIN_RULES = (
    (r"여명 선물", -100, "행사 선물(여명)만 주고 전투 효과 없음"),
    (r"상대 수호자", -15, "상대 수호자(PvP) 위주 효과"),
    (r"아군이 근처에 없을 때|솔로", -15, "혼자일 때 발동·강화 — 분대 플레이에서 약함"),
    (r"차량|구조물", -8, "차량·구조물 상대 위주"),
    (r"생명력이 낮을 때|피해를 받으면|피해를 입은 상태|피해를 입었을 때|치명적인 타격|아군이 (처치|사망)", -8, "맞거나 아군이 쓰러져야 발동"),
    (r"전투 중이 아닐 때|전투에서 벗어나", -8, "전투 밖에서만 유지"),
    (r"적은 확률|일정 확률", -3, "확률 발동"),
    (r"공격력|피해량|추가 피해|주는 피해|피해가 [^.]*(증가|향상)|큰 피해를 줍니다", 15, "피해량 증가"),
    (r"폭발|미사일|투사체", 10, "추가 폭발·투사체로 광역 피해"),
    (r"탄창을 (일부 )?채우|탄창[^.]*재장전|탄약을 장전|재장전합니다|재장전됩니다|비상 탄약|탄약 생성|탄약[^.]*수집|탄약에서", 10, "탄약·재장전 유지"),
    (r"(궁극기|능력|수류탄|근접 공격|직업 능력) 에너지", 12, "능력 에너지 회복"),
    (r"생명력(을|이)? ?(얻|회복|증가)|치유|피해 저항|소량의 생명력", 8, "생존력"),
    (r"탈진", 6, "적 공격력 감소(탈진)"),
    (r"아군 근처|아군이 근처", 3, "분대에서 발동 쉬움"),
)
ORIGIN_BASE = 40


def origin_score(desc, feats=None):
    """기원 특성 설명 -> (점수, [이유]). feats 가 있으면 빌드 능력치 우선순위와 맞는 능력 에너지에 +5."""
    desc = desc or ""
    score, why = ORIGIN_BASE, []
    for pat, pts, reason in ORIGIN_RULES:
        if re.search(pat, desc):
            score += pts
            why.append(("+" if pts > 0 else "") + f"{pts} {reason}")
    if feats:
        hit = sorted({k for word, k in ABILITY if f"{word} 에너지" in desc and k in feats["stats"][:2]})
        if hit:
            score += 5
            why.append("+5 " + "·".join(STAT_KO[k] for k in hit) + " 중심 빌드와 연계")
    return max(0, min(100, score)), why


_rank_cache = {}


def origin_rank(hashes, M, feats=None):
    """기원 특성 후보들을 점수 순으로: [{h,n,i,d,score,why}] (같은 이름은 하나로). 빌드 없이 부르면 결과를 기억해 둔다."""
    key = tuple(hashes) if feats is None else None
    if key is not None and key in _rank_cache:
        return _rank_cache[key]
    out = _origin_rank(hashes, M, feats)
    if key is not None:
        if len(_rank_cache) > 2000:
            _rank_cache.clear()
        _rank_cache[key] = out
    return out


def _origin_rank(hashes, M, feats):
    seen, out = set(), []
    for h in hashes:
        d = M["items"].get(str(h)) or {}
        if d.get("pc") != "origins" or not d.get("n") or d["n"] in seen:
            continue
        seen.add(d["n"])
        x = _icon_item(h, M)
        x["score"], x["why"] = origin_score(x["d"], feats)
        out.append(x)
    out.sort(key=lambda x: -x["score"])
    return out


def origin_options(d, M):
    """무기 정의의 기원 특성 열에 나올 수 있는 plug 해시들 (없으면 빈 목록)."""
    for ref, _ in d.get("ps") or []:
        hs = ref if isinstance(ref, list) else ((M.get("plugSets") or {}).get(str(ref)) or [[]])[0]
        if hs and (M["items"].get(str(hs[0])) or {}).get("pc") == "origins":
            return list(hs)
    return []


def origin_advice(d, M, feats=None, plugged=None):
    """무기 하나의 기원 특성 추천. 후보가 둘 이상일 때만 의미가 있다.

    돌려주는 값: None 또는 {"best": {...}, "others": [...], "why": 한 줄, "on": 지금 끼운 것이 추천인지(plugged 를 줬을 때)}
    """
    ranked = origin_rank(origin_options(d, M) if not plugged else plugged, M, feats)
    if not ranked:
        return None
    best = ranked[0]
    reasons = [w for w in best["why"]] or ["특별한 조건 없이 무난함"]
    line = ", ".join(r.split(" ", 1)[1] for r in reasons[:2]) if best["why"] else reasons[0]
    if len(ranked) > 1:
        o = ranked[1]
        weak = ", ".join(r.split(" ", 1)[1] for r in o["why"] if r.startswith("-")) or "효과가 더 약함"
        line += f" — {o['n']}({o['score']}점)보다 나음: {weak}"
    return {"best": best, "others": ranked[1:], "why": line}


# ---------------------------------------------------------------- 롤 점수
ROLL_PTS = {"god": 60, "great": 50, "ok": 38, "meh": 25, "na": 20, "trash": 5}
EST_PENALTY = 5
TIER_PTS = 4          # (티어 - 1) x 4, 최대 16
ENH_TRAIT_PTS = 4     # 강화된 3·4열 특성 하나, 최대 2개
ENH_PART_PTS = 2      # 강화된 총열·탄창 하나, 최대 2개
MW_MAX = 5            # 걸작 단계 0~10 -> 0~5
ORIGIN_PTS = (7, 0, 2)   # 최대 / (쓰지 않음) / 기원 특성 열이 없는 무기는 2 (중립)
ORIGIN_FULL = 55         # 끼운 기원 특성의 점수(origin_score)가 이 이상이면 7점 만점, 아래면 비례
_MW_RE = re.compile(r"^(\d+)단계:")


def masterwork_level(name):
    """걸작 plug 이름 -> 단계 (걸작: X = 10, N단계: X = N, 모르면 0)."""
    if not name:
        return 0
    if name.startswith("걸작"):
        return 10
    m = _MW_RE.match(name)
    return int(m.group(1)) if m else 0


def roll_quality(row, d, M, feats=None):
    """무기 사본 하나의 롤 점수 (0~100)와 내역.

    내역(parts): [[항목, 점수, 최대, 설명]]
      롤 판정 60 (위시리스트 판정: 갓롤 60, 준갓롤 50, 쓸만함 38, 애매 25, 정보 없음 20, 분해 5, 추정은 -5)
      장비 티어 16 ((티어-1) x 4. 티어가 없는 예전 무기는 0)
      강화 특성 12 (강화된 3·4열 특성 x 4, 강화된 총열·탄창 x 2)
      걸작 5 (걸작 단계 x 0.5)
      기원 특성 7 (끼운 기원 특성의 점수 / 55 x 7, 55점 이상이면 7. 더 좋은 기원 특성을 고를 수 있으면 바꿨을 때 오르는 점수를 적는다.
                  기원 특성 열이 없는 예전 무기는 2)
    경이 무기는 위시리스트 판정 대신 '특성 고정'으로 롤 판정 항목을 20 으로 둔다.
    """
    items = M["items"]
    v = row.get("v") or {"g": "na"}
    parts = []
    if d.get("tt") == EXOTIC:
        parts.append(["롤 판정", 20, 60, "경이 무기 — 특성 고정"])
    else:
        pts = ROLL_PTS.get(v["g"], 20) - (EST_PENALTY if v.get("est") and v["g"] != "na" else 0)
        label = {"god": "갓롤", "great": "준갓롤", "ok": "쓸만함", "meh": "애매", "na": "정보 없음", "trash": "분해"}.get(v["g"], "")
        parts.append(["롤 판정", max(0, pts), 60, ("추정 " if v.get("est") and v["g"] != "na" else "") + label])
    gt = row.get("gt") or 0
    parts.append(["장비 티어", max(0, gt - 1) * TIER_PTS, 16, f"티어 {gt}" if gt else "티어 없음 (예전 무기)"])
    et = ep = 0
    origin_col = None
    mw = 0
    for cat, ph, opts in row.get("sk") or []:
        pd = items.get(str(ph)) or {}
        pc = pd.get("pc") or ""
        if cat == C_WEAPON_PERKS:
            if pc == "frames" and pd.get("tt") == ENHANCED:
                et += 1
            elif pc in PART_PC and pd.get("tt") == ENHANCED:
                ep += 1
            elif pc == "origins":
                origin_col = (ph, opts)
        elif cat == C_WEAPON_MODS and pc.startswith(MW_PC):
            mw = max(mw, masterwork_level(pd.get("n")))
    et, ep = min(et, 2), min(ep, 2)
    enh_txt = [f"3·4열 {et}개" if et else None, f"총열·탄창 {ep}개" if ep else None]
    parts.append(["강화 특성", et * ENH_TRAIT_PTS + ep * ENH_PART_PTS, 12, ", ".join(x for x in enh_txt if x) or "없음"])
    parts.append(["걸작", round(mw * MW_MAX / 10), MW_MAX, f"{mw}단계" if mw else "없음"])
    if origin_col:
        ph, opts = origin_col
        ranked = origin_rank([ph] + list(opts or []), M)
        on = items.get(str(ph)) or {}
        s_on = next((x["score"] for x in ranked if x["n"] == on.get("n")), 0)
        pts = lambda sc: round(ORIGIN_PTS[0] * min(1, sc / ORIGIN_FULL))
        best = ranked[0] if ranked else None
        if not best or best["n"] == on.get("n"):
            text = f"{on.get('n') or '-'} {s_on}점" + (" (고를 수 있는 것 중 최고)" if len(ranked) > 1 else "")
        else:
            text = f"{on.get('n') or '-'} {s_on}점 — {best['n']}({best['score']}점)로 바꾸면 +{pts(best['score']) - pts(s_on)}"
        parts.append(["기원 특성", pts(s_on), ORIGIN_PTS[0], text])
    else:
        parts.append(["기원 특성", ORIGIN_PTS[2], ORIGIN_PTS[0], "기원 특성 열 없음"])
    return sum(p[1] for p in parts), parts


# ---------------------------------------------------------------- 동등 무기
EQUIV_MAX = 6          # 화면에 보여 줄 비슷한 무기 수 (나머지는 '더 보기' 수로만)


def _frame(d, M):
    """무기의 프레임(고유 특성) 이름."""
    for ref, _ in d.get("ps") or []:
        hs = ref if isinstance(ref, list) else ((M.get("plugSets") or {}).get(str(ref)) or [[]])[0]
        if hs:
            pd = M["items"].get(str(hs[0])) or {}
            if pd.get("pc") == "intrinsics":
                return pd.get("n")
    return None


def _trait_names(d, M):
    """3·4열에 지금 나올 수 있는 특성 이름 집합 (강화판은 기본판 이름과 같다)."""
    out = set()
    for ref, _ in d.get("ps") or []:
        hs = ref if isinstance(ref, list) else ((M.get("plugSets") or {}).get(str(ref)) or [[]])[0]
        for h in hs:
            pd = M["items"].get(str(h)) or {}
            if pd.get("pc") == "frames" and pd.get("n"):
                out.add(pd["n"])
    return out


_eq_cache = {"key": None, "ix": None}
NO_EQUIV_SRC = "획득처 정보 없음"


_base_name = usage.base_name      # 숙련자·잃어버린 시간 같은 판본은 같은 무기로 본다


def _trait_cols(d, M):
    """3열·4열에 지금 나올 수 있는 특성 이름을 열별로: [3열 이름 집합, 4열 이름 집합, ...] (강화판은 기본판 이름과 같다)."""
    cols = []
    for ref, _ in d.get("ps") or []:
        hs = ref if isinstance(ref, list) else ((M.get("plugSets") or {}).get(str(ref)) or [[]])[0]
        names = {pd["n"] for pd in (M["items"].get(str(h)) or {} for h in hs) if pd.get("pc") == "frames" and pd.get("n")}
        if names:
            cols.append(names)
    return cols


def _usable_src(d):
    """획득처 문구 ('무작위 특성' 안내문은 획득처가 아니다). 없으면 None."""
    s = d.get("src")
    return gamedata.source_body(s) if s and not s.startswith("무작위 특성") else None


def _equiv_index(M):
    """(무기 종류, 탄약) -> [(해시, 정의, 같은 이름의 판본 [(해시, 정의)])] 전설 무기만, 같은 이름은 가장 최근 시즌 판본 하나.

    판본 목록은 획득처 문구를 같은 이름의 판본 전체에서 찾을 때 쓴다 (매니페스트가 바뀔 때만 다시 만든다).
    """
    key = (M.get("version"), id(M["items"]), gamedata.w2s_key(M))
    if _eq_cache["key"] == key:
        return _eq_cache["ix"]
    newest, vers = {}, {}
    for h, d in M["items"].items():
        if d.get("it") != 3 or d.get("tt") != 5 or not d.get("ps") or not d.get("n"):
            continue
        num = (gamedata.season(d, M) or {}).get("num") or 0
        base = _base_name(d["n"])
        vers.setdefault(base, []).append((h, d))
        cur = newest.get(base)
        if cur is None or (num, bool(d.get("src")), not d.get("ad"), int(h)) > cur[0]:
            newest[base] = ((num, bool(d.get("src")), not d.get("ad"), int(h)), h, d)
    ix = {}
    for base, (_, h, d) in newest.items():
        ix.setdefault((d.get("st"), d.get("a")), []).append((h, d, vers[base]))
    _eq_cache.update(key=key, ix=ix)
    return ix


def versions_of(d, h, M):
    """전설 무기 정의 d(해시 h)와 같은 이름(판본 표시를 뗀 이름)의 판본 해시들. 전설이 아니거나 색인에 없으면 [h]."""
    base = _base_name(d.get("n"))
    for _, _, vers in (_equiv_index(M).get((d.get("st"), d.get("a")), ()) if d.get("tt") == 5 else ()):
        if vers and _base_name(vers[0][1]["n"]) == base:
            return sorted(int(x) for x, _ in vers)
    return [int(h)]


def _equiv_src(d, vers, M):
    """동등 무기 후보의 획득처 한 줄: (문구, 근거 종류).

    근거 종류: "cur" 그 판본의 문구 / "old" 같은 이름의 다른 판본 문구(판본을 적는다) /
    "vendor" 상인 목록(지금 판매 여부는 아님) / None 없음. 옛 판본 문구를 최신 판본 것처럼 말하지 않는다.
    """
    s = _usable_src(d)
    if s:
        return s, "cur"
    num = lambda x: (gamedata.season(x, M) or {}).get("num") or 0
    for _, x in sorted(vers, key=lambda v: (-num(v[1]), int(v[0]))):
        s = _usable_src(x)
        if s and x is not d:
            sn = gamedata.season(x, M)
            return f"{s} ({'시즌 ' + str(sn['num']) if sn else '다른'} 판본의 획득처)", "old"
    vc = [x for x in d.get("vc") or [] if x.get("v")]
    if vc:
        x = vc[0]
        label = x["v"] + (f" — {x['c']}" if x.get("c") and x["c"] != x["v"] else "")
        return f"{label} 목록에 있음(지금 판매 여부는 아님)", "vendor"
    names = gamedata.vendors([d], M)
    if names:
        return f"{names[0]} 목록에 있음(지금 판매 여부는 아님)", "vendor"
    return NO_EQUIV_SRC, None


def _key_cols(top, M, key_perks):
    """핵심 특성 -> 원래 무기에서의 열 번호(3 또는 4). 원래 무기 풀에 없거나 열을 알 수 없으면 None."""
    cols = _trait_cols(top, M)
    out = []
    for k in key_perks:
        at = [i for i, c in enumerate(cols[:2]) if k in c]
        out.append(3 + at[0] if len(at) == 1 else None)
    # 두 열 모두에 나오는 특성은 다른 핵심 특성이 차지하지 않은 열로
    used = {c for c in out if c}
    for i, k in enumerate(key_perks):
        if out[i] is None:
            at = [3 + j for j, c in enumerate(cols[:2]) if k in c]
            free = [c for c in at if c not in used]
            if at:
                out[i] = (free or at)[0]
                used.add(out[i])
    return out


def _key_hits(keys, cols):
    """핵심 특성들을 후보 무기의 열에 하나씩 끼울 때 함께 끼울 수 있는 최대 조합: [핵심 특성별 가능 여부].

    한 열에는 하나만 끼울 수 있으므로, 두 특성이 같은 열에만 있으면 하나만 가능으로 센다.
    """
    best = [False] * len(keys)

    def go(i, used, cur):
        nonlocal best
        if i == len(keys):
            if sum(cur) > sum(best):
                best = list(cur)
            return
        for j, c in enumerate(cols):
            if j not in used and keys[i] in c:
                go(i + 1, used | {j}, cur + [True])
        go(i + 1, used, cur + [False])
    go(0, frozenset(), [])
    return best


def equivalents(top, M, key_perks=(), owned_names=(), ver=0, limit=EQUIV_MAX, bucket=None, info=None, exclude=()):
    """출처 추천 전설 무기(top 정의)를 대신할 수 있는 지금 무기들 ("비슷한 무기", 앱이 고름).

    필수: 같은 무기 종류, 같은 탄약, 그리고 속성·프레임·핵심 특성 중 하나 이상 같음.
    점수: 속성 같음 +3, 프레임 같음 +3, 핵심 특성(함께 끼울 수 있는 것만) 하나당 +2, 기원 특성 같음 +1.
    순서: 같은 칸(버킷) > 점수 > 보유 > 잠기지 않음 > 획득처 근거 있음 > 출시 시즌(최근) > 이름.
      확장팩이 없어 못 얻는 것은 lock 으로 표시만 한다. 경이 무기는 고유 효과가 본체라 비슷한 무기를 내지 않는다(빈 목록).
    key_perks: 핵심 특성 이름(목표 조합의 3열·4열 특성). 열별로 판정한다 — 두 특성이 후보의 같은 열에만 있으면
      함께 끼울 수 없으므로 하나만 일치로 센다 ("3열 ○ / 4열 ✕").
    bucket: 견줄 칸(없으면 top 의 칸). info: dict 를 주면 {"total": 조건을 통과한 후보 수, "more": 잘린 수}를 적어 준다.
    owned_names: 보유한 무기. 한국어 이름 또는 usage.own_key 키((판본 표시를 뗀 이름, 종류, 경이인지))를 담은 모음.
    exclude: 후보에서 뺄 무기(판본 표시를 뗀 이름) — 같은 빌드가 이미 지정한 다른 공략 무기.
    돌려주는 값: [{"h","n","i","t","dm","a","b","score","match": 한 줄,"cols": [{"col","n","ok"}],"src","srcKind","season","snum",
                 "owned","lock","slot": 같은 칸인지,"hs": 같은 이름 판본 해시}]
    """
    if not top or top.get("tt") == EXOTIC:
        return []
    frame = _frame(top, M)
    top_origin = {(M["items"].get(str(h)) or {}).get("n") for h in origin_options(top, M)} - {None}
    key_perks = [k for k in key_perks if k]
    key_col = _key_cols(top, M, key_perks)
    bucket = top.get("b") if bucket is None else bucket
    out = []
    for h, d, vers in _equiv_index(M).get((top.get("st"), top.get("a")), ()):
        if _base_name(d["n"]) == _base_name(top.get("n")) or _base_name(d["n"]) in exclude:
            continue
        have = d["n"] in owned_names or usage.own_key(d) in owned_names
        same_el = d.get("dm") == top.get("dm")
        same_fr = bool(frame) and _frame(d, M) == frame
        ok = _key_hits(key_perks, _trait_cols(d, M)) if key_perks else []
        hit = [k for k, o in zip(key_perks, ok) if o]
        org = {(M["items"].get(str(x)) or {}).get("n") for x in origin_options(d, M)} & top_origin
        score = 3 * same_el + 3 * same_fr + 2 * len(hit) + (1 if org else 0)
        if not (same_el or same_fr or hit):
            continue
        sn = gamedata.season(d, M) or {}
        bits = []
        if same_el and same_fr:
            bits.append("속성·프레임 동일")
        elif same_el:
            bits.append("속성 동일")
        elif same_fr:
            bits.append("프레임 동일")
        cols = [{"col": c, "n": k, "ok": o} for k, c, o in zip(key_perks, key_col, ok)]
        if cols:
            bits.append(" / ".join(f"{str(x['col']) + '열' if x['col'] else '핵심 특성'} {x['n']} {'○' if x['ok'] else '✕'}"
                                   for x in cols))
        if org:
            bits.append("기원 특성 " + ", ".join(sorted(org)))
        rq = d.get("rq")
        lock = None
        if rq and rq[0] in gamedata.VERSION_BIT and not ver & gamedata.VERSION_BIT[rq[0]] and not have:
            lock = f"확장팩 {gamedata.expansion_name(rq[0], M)} 필요"
        src, kind = _equiv_src(d, vers, M)
        out.append({"h": int(h), "n": d["n"], "i": d.get("i"), "t": d.get("t") or "", "dm": d.get("dm"), "a": d.get("a"),
                    "b": d.get("b"), "score": score, "match": " · ".join(bits), "cols": cols, "src": src, "srcKind": kind,
                    "season": sn.get("name"), "snum": sn.get("num") or 0, "owned": have, "lock": lock,
                    "slot": bucket is None or d.get("b") == bucket, "hs": sorted(int(x) for x, _ in vers)})
    out.sort(key=lambda x: (not x["slot"], -x["score"], not x["owned"], x["lock"] is not None, x["srcKind"] is None,
                            -x["snum"], x["n"]))
    keep = out[:limit] + [x for x in out[limit:] if x["owned"]][:2]
    if info is not None:
        info.update(total=len(out), more=len(out) - len(keep))
    return keep
