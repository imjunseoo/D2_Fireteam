"""게임 데이터 보강: 무기 특성 풀, 확장팩 필요 여부, 시즌, 상인 판매 목록, 기본 능력치.

- 만드는 쪽 (perk_sockets, collapse_plugs, requirement_key, activity_requirements, decide_requirements ...):
  manifest.py 가 번지 매니페스트 원본을 한 항목씩 읽으면서 부른다. 네트워크를 쓰지 않는 순수 함수다.
- 쓰는 쪽 (perk_pool, expansion, season, base_stats ...): builds.item_detail() 이 슬림 매니페스트로 화면용 값을 만든다.

확장팩 필요 여부는 번지 데이터에 근거가 적혀 있을 때만 말한다. 근거가 없으면 "모름"이다 (무료라고 단정하지 않는다).
"""
import json, os, re, time
from . import bungie

C_INTRINSIC, C_WEAPON_PERKS = 3956125808, 4241085061
RAID_DUNGEON_TYPES = (2043403989, 608898761)   # DestinyActivityTypeDefinition: 레이드, 던전
# 특성 풀에 넣지 않는 plug 분류: 처치 수 추적기, 빈 소켓, 촉매제 소켓
POOL_SKIP_PC = ("v400.plugs.weapons.masterworks.trackers", "crafting.recipes.empty_socket",
                "v400.empty.exotic.masterwork", "catalysts")
ENHANCED_TIER = 3          # 강화된 총열·탄창·특성의 tierType

# ---------- 확장팩 ----------
# 프로필의 versionsOwned 비트 (번지 API 의 DestinyGameVersions)
VERSION_BIT = {"forsaken": 8, "shadowkeep": 32, "beyond_light": 64, "anniversary": 128, "witch_queen": 256,
               "lightfall": 512, "final_shape": 1024, "edge_of_fate": 2048, "renegades": 4096}
# 번지 영어 문구 "Requires Destiny 2: <이름>" 의 이름 -> 키. 표에 없는 이름(시즌, 오래된 무료 확장팩)은 근거로 쓰지 않는다.
EXPANSION_EN = {"Forsaken Pack": "forsaken", "Shadowkeep": "shadowkeep", "Beyond Light": "beyond_light",
                "Bungie 30th Anniversary Pack": "anniversary", "The Witch Queen": "witch_queen", "Lightfall": "lightfall",
                "The Final Shape": "final_shape", "The Edge of Fate": "edge_of_fate", "Renegades": "renegades"}
# 한국어 매니페스트에서 이름을 얻지 못했을 때만 쓰는 이름
EXPANSION_KO = {"forsaken": "포세이큰 팩", "shadowkeep": "섀도우킵", "beyond_light": "빛의 저편", "anniversary": "번지 30주년 팩",
                "witch_queen": "마녀 여왕", "lightfall": "빛의 추락", "final_shape": "최후의 형체", "edge_of_fate": "운명의 경계",
                "renegades": "저항자"}
DUNGEON = ":dungeon"       # 키 꼬리말: 확장팩이 아니라 그 확장팩의 던전 열쇠가 필요하다 (보유 여부는 API 로 알 수 없다)
_REQ_EN = re.compile(r"^Requires (?:Destiny 2: )?(.+?)\.?$")
_REQ_KO = re.compile(r"^(?:데스티니 가디언즈: )?(.+?) 필요\.?$")
# 획득처 문구만으로 확실한 것 (활동 이름이 아닌 목적지·퀘스트). 왼쪽 낱말이 문구에 들어 있으면 오른쪽 확장팩.
#   창백한 심장(Exploring the Pale Heart): 최후의 형체 캠페인으로만 들어가는 목적지
#   와일드카드 경이 퀘스트(Wild Card): 최후의 형체 캠페인 뒤 퀘스트
#   케플러(Exploring Kepler): 이 획득처의 전설 장비는 번지 데이터에 운명의 경계 DLC 전용으로 표시돼 있다
SOURCE_RULES = (("창백한 심장", "final_shape"), ("와일드카드 경이 퀘스트", "final_shape"), ("케플러", "edge_of_fate"))
UNKNOWN_TEXT = "확장팩 필요 여부 확인 불가"
BASIS_TEXT = {"v": "상인 {}의 구매 조건", "a": "활동 '{}'의 입장 조건", "s": "획득처 문구 '{}'", "d": "번지 데이터의 DLC 전용 표시",
              "c": "빌드 카탈로그"}

W2S_URL = "https://raw.githubusercontent.com/DestinyItemManager/d2-additional-info/master/output/watermark-to-season.json"
W2S_PATH = os.path.join(bungie.DATA, "manifest", "watermark-to-season.json")
W2S_MAX_AGE = 7 * 86400


# ====================== 만드는 쪽 ======================
def perk_sockets(d):
    """무기 정의(원본) -> 특성 소켓 목록 [[plug set 해시 | plug 해시 목록, 무작위 여부(1/0)]] (소켓 순서).

    무작위 특성은 randomizedPlugSetHash, 고정 특성은 reusablePlugSetHash 에 들어 있다.
    둘 다 없는 소켓(기원 특성에 많다)은 소켓에 직접 적힌 plug 목록을 쓴다.
    """
    sk = d.get("sockets") or {}
    ents = sk.get("socketEntries") or []
    idxs = sorted({i for c in sk.get("socketCategories") or []
                   if c.get("socketCategoryHash") in (C_INTRINSIC, C_WEAPON_PERKS)
                   for i in c.get("socketIndexes") or [] if 0 <= i < len(ents)})
    out = []
    for i in idxs:
        s = ents[i]
        if s.get("randomizedPlugSetHash"):
            out.append([s["randomizedPlugSetHash"], 1])
        elif s.get("reusablePlugSetHash"):
            out.append([s["reusablePlugSetHash"], 0])
        else:
            hs = [p["plugItemHash"] for p in s.get("reusablePlugItems") or [] if p.get("plugItemHash")]
            init = s.get("singleInitialItemHash")
            if init and init not in hs:
                hs.insert(0, init)
            if hs:
                out.append([hs, 0])
    return out


C_WEAPON_MODS = 2685412949
WEAPON_MOD_EMPTY_PC = "v400.weapon.mod_empty"


def mod_socket_set(d, whitelist):
    """무기 정의(원본) -> 무기 개조 부품 소켓의 plug set 해시 (없으면 None).

    무기 개조 부품 소켓 = 무기 개조 부품 분류의 소켓 중 허용 분류(소켓 종류의 plugWhitelist)에 빈 개조 부품
    (v400.weapon.mod_empty)이 들어 있는 것. 경이 무기는 이 소켓이 없다 (걸작 업그레이드 소켓만 있다).
    """
    sk = d.get("sockets") or {}
    ents = sk.get("socketEntries") or []
    for c in sk.get("socketCategories") or []:
        if c.get("socketCategoryHash") != C_WEAPON_MODS:
            continue
        for i in c.get("socketIndexes") or []:
            e = ents[i] if 0 <= i < len(ents) else {}
            if WEAPON_MOD_EMPTY_PC in (whitelist.get(e.get("socketTypeHash")) or []):
                return e.get("reusablePlugSetHash") or e.get("randomizedPlugSetHash") or None
    return None


def slim_mod_set(d, items):
    """무기 개조 부품 plug set(원본) -> 지금 끼울 수 있는 개조 부품 해시 목록 (빈 소켓 plug 는 뺀다)."""
    out = []
    for p in d.get("reusablePlugItems") or []:
        h = p.get("plugItemHash")
        pd = items.get(str(h)) or {}
        if not pd.get("n") or pd.get("pc") == WEAPON_MOD_EMPTY_PC or not p.get("currentlyCanRoll", True):
            continue
        if h not in out:
            out.append(h)
    return out


B_ARTIFACT = 1506418338        # 유물 칸 (유물 2.0: 유물마다 장착할 수 있는 아이템이 따로 있다)
ARTIFACT_PERKS_PC, ARTIFACT_RESET_PC = "artifact_perks", "artifact_reset"


def artifact_sockets(d, whitelist):
    """유물 아이템(원본) -> {"n","i","d","socks":[[plug set 해시, 빈 칸 plug 해시]]} 또는 None.

    유물 특성 소켓만 (초기화 소켓처럼 artifact_reset 을 받는 소켓은 뺀다). 소켓 순서 = 게임 화면의 칸 순서.
    """
    if (d.get("inventory") or {}).get("bucketTypeHash") != B_ARTIFACT:
        return None
    socks = []
    for e in (d.get("sockets") or {}).get("socketEntries") or []:
        cats = whitelist.get(e.get("socketTypeHash")) or []
        ps = e.get("reusablePlugSetHash") or e.get("randomizedPlugSetHash")
        if ARTIFACT_PERKS_PC in cats and ARTIFACT_RESET_PC not in cats and ps:
            socks.append([ps, e.get("singleInitialItemHash") or 0])
    if not socks:
        return None
    dp = d.get("displayProperties") or {}
    return {"n": dp.get("name") or "", "i": dp.get("icon"), "d": (dp.get("description") or "")[:300], "socks": socks}


def plug_list(d):
    """plug set(원본) -> 지금 끼울 수 있는 plug 해시 목록 (순서 유지)."""
    return [p["plugItemHash"] for p in d.get("reusablePlugItems") or []
            if p.get("plugItemHash") and p.get("currentlyCanRoll", True)]


def slim_artifacts(raw, sets, items):
    """유물 2.0: {아이템 해시: artifact_sockets 결과}, {plug set 해시(str): plug 목록} -> 유물 목록.

    번지 데이터에서 칸마다 끼울 수 있는 plug set 이 다르다. 칸들의 plug set 은 포개져 있어서(작은 것 ⊂ 큰 것)
    가장 작은 set 에 처음 나오는 특성 = 1단계, 다음 set 에 새로 나오는 특성 = 2단계, 가장 큰 set 에만 있는 특성 = 3단계로 본다.
    칸의 최대 단계 = 그 칸 plug set 의 크기 순위. (지금 데이터: [1,1,2,2,2,3,3] = 앞 2칸 1단계만, 뒤 5칸 2단계까지, 마지막 2칸 3단계까지)
    돌려주는 값: [{"h","n","i","d","slots":[칸별 최대 단계],"perks":{"1":[해시],"2":[...],"3":[...]}}] (이름순)
    """
    out = []
    for h, a in raw.items():
        lists = [sets.get(str(ps)) or [] for ps, _ in a["socks"]]
        empties = {e for _, e in a["socks"]}
        order = sorted({tuple(x) for x in lists if x}, key=len)
        if not order:
            continue
        tier_of = {}
        for t, ps in enumerate(order, 1):
            for p in ps:
                pd = items.get(str(p)) or {}
                if p in empties or not pd.get("n") or pd.get("pc") != ARTIFACT_PERKS_PC:
                    continue
                tier_of.setdefault(p, t)
        perks = {}
        for p, t in tier_of.items():
            perks.setdefault(str(t), []).append(p)
        out.append({"h": int(h), "n": a["n"], "i": a["i"], "d": a["d"],
                    "slots": [order.index(tuple(x)) + 1 if x else 0 for x in lists], "perks": perks})
    out.sort(key=lambda x: x["n"])
    return out


def collapse_plugs(entries, items):
    """plug 목록에서 강화판을 같은 이름의 기본판으로 합치고, 추적기·빈 소켓을 뺀다.

    entries: [(plug 해시, 지금 나올 수 있는지)] 순서 있는 목록. items: 슬림 매니페스트 items.
    돌려주는 값: [[지금 나오는 것], [더 이상 나오지 않는 것]] (없으면 둘째 목록은 생략)
    """
    order, kept, can = [], {}, {}
    for h, rolls in entries:
        pd = items.get(str(h))
        if not pd or not pd.get("n") or (pd.get("pc") or "") in POOL_SKIP_PC:
            continue
        key = (pd.get("pc"), pd["n"])
        if key not in kept:
            order.append(key)
            kept[key] = h
        elif (items.get(str(kept[key])) or {}).get("tt") == ENHANCED_TIER and pd.get("tt") != ENHANCED_TIER:
            kept[key] = h                      # 강화판이 먼저 나왔으면 기본판으로 바꾼다
        can[key] = can.get(key, False) or bool(rolls)
    now = [kept[k] for k in order if can[k]]
    gone = [kept[k] for k in order if not can[k]]
    return [now, gone] if gone else [now]


def slim_plug_set(d, items):
    """DestinyPlugSetDefinition(원본) -> collapse_plugs 결과."""
    return collapse_plugs([(p.get("plugItemHash"), p.get("currentlyCanRoll", True))
                           for p in d.get("reusablePlugItems") or []], items)


def dlc_trait(d):
    """아이템 정의(원본)의 'releases.vNNN.dlc' 특성 id (번지가 DLC 전용으로 표시한 장비). 없으면 None."""
    return next((t for t in d.get("traitIds") or [] if t.startswith("releases.") and t.endswith(".dlc")), None)


def requirement_key(text):
    """번지 영어 문구 'Requires Destiny 2: Lightfall' -> 'lightfall'. 던전 열쇠는 'lightfall:dungeon'. 모르는 문구는 None."""
    m = _REQ_EN.match((text or "").strip())
    if not m:
        return None
    name = m.group(1)
    if name in EXPANSION_EN:
        return EXPANSION_EN[name]
    if name.endswith(" Dungeon Key") and name[:-len(" Dungeon Key")] in EXPANSION_EN:
        return EXPANSION_EN[name[:-len(" Dungeon Key")]] + DUNGEON
    return None


def ko_expansion_name(text):
    """한국어 문구 '데스티니 가디언즈: 빛의 추락 필요' -> '빛의 추락'. 모양이 다르면 None."""
    m = _REQ_KO.match((text or "").strip())
    return m.group(1) if m else None


def activity_base(name):
    """활동 이름에서 난이도 꼬리말을 뗀 것: '악몽의 뿌리: 표준' -> '악몽의 뿌리'."""
    return (name or "").split(":")[0].strip()


def activity_requirements(acts):
    """활동 이름 -> 필요한 확장팩 키.

    acts: (활동 이름, [영어 요구 문구]) 반복자. 같은 이름의 변형(난이도)마다 요구 문구가 다를 수 있어,
    요구 문구가 있는 변형들의 교집합이 정확히 하나일 때만 인정한다 (오시리스의 시험처럼 시기마다 달랐던 활동은 빠진다).
    """
    by = {}
    for name, labels in acts:
        base = activity_base(name)
        keys = {k for k in (requirement_key(x) for x in labels) if k}
        if base and keys:
            by[base] = (by[base] & keys) if base in by else keys
    return {b: next(iter(k)) for b, k in by.items() if len(k) == 1}


def source_body(src):
    """'출처: ' 머리말과 끝의 마침표를 뗀 획득처 문구."""
    return re.sub(r"^출처:\s*", "", (src or "").strip()).rstrip(". ")


def source_names(src):
    """획득처 문구에서 활동 이름 후보를 뽑는다: 따옴표 안, '출처: ' 뒤 전체, 거기서 '레이드'·'던전' 꼬리말을 뗀 것."""
    s = source_body(src)
    out = [x.strip() for x in re.findall(r'"([^"]+)"', s)]
    if s:
        out.append(s)
        t = re.sub(r"\s*(레이드|던전)(에서 획득)?$", "", s).strip()
        if t and t != s:
            out.append(t)
    return out


def source_requirement(src, act_req, names):
    """획득처 문구 하나 -> (키, 근거 종류, 근거) 또는 None.

    act_req: activity_requirements() 결과. names: {키: 한국어 확장팩 이름}.
    순서: 활동 이름과 정확히 같은 것 > 확장팩 이름 그 자체 또는 '<확장팩> 캠페인' > SOURCE_RULES.
    """
    for c in source_names(src):
        if c in act_req:
            return act_req[c], "a", c
    body = source_body(src)
    for key, name in names.items():
        if name and body in (name, name + " 캠페인"):
            return key, "s", body
    for word, key in SOURCE_RULES:
        if word in (src or ""):
            return key, "s", body
    return None


def decide_requirements(items, dlc, vendor_req, src_req):
    """장비마다 필요한 확장팩을 정해 items[h]["rq"] = [키, 근거 종류, 근거] 로 적는다.

    dlc: {아이템 해시: 'releases.vNNN.dlc'}  vendor_req: {아이템 해시: (키, 상인 이름)}  src_req: 획득처 문구 -> source_requirement 결과
    - 상인 구매 조건 > 획득처(활동·확장팩 이름) > DLC 전용 표시 순서로 쓴다.
    - DLC 전용 표시(vNNN.dlc)가 어느 확장팩인지는 표로 두지 않는다. 그 표시가 붙은 장비들의 다른 근거가
      한 확장팩만 가리킬 때 그 확장팩으로 본다. 가리키는 것이 없거나 둘 이상이면 쓰지 않는다.
    돌려주는 값: {dlc 특성 id: 키} (기록용)
    """
    found = {}
    for h, d in items.items():
        if d.get("it") not in (2, 3):
            continue
        if h in vendor_req:
            found[h] = [vendor_req[h][0], "v", vendor_req[h][1]]
        else:
            r = src_req(d.get("src"))
            if r:
                found[h] = list(r)
    votes = {}
    for h, t in dlc.items():
        if h in found and not found[h][0].endswith(DUNGEON):
            votes.setdefault(t, set()).add(found[h][0])
    trait_key = {t: next(iter(ks)) for t, ks in votes.items() if len(ks) == 1}
    for h, t in dlc.items():
        if h not in found and t in trait_key and h in items:
            found[h] = [trait_key[t], "d", t]
    for h, r in found.items():
        items[h]["rq"] = r
    return trait_key


def inherit_sources(items):
    """획득처 문구가 없는 장비는 같은 이름·같은 판본(워터마크)의 장비에서 가져온다 (홀로포일·중복 정의).

    그 판본의 문구가 하나로 모일 때만 가져오고, 가져온 것은 sx=1 로 표시한다. 다른 판본(재출시 전)의 문구는 가져오지 않는다.
    """
    real = lambda d: d.get("src") and not d["src"].startswith("무작위 특성")
    groups = {}
    for d in items.values():
        if d.get("it") in (2, 3) and d.get("n") and d.get("w"):
            groups.setdefault((d["it"], d["n"], d.get("c"), d["w"]), []).append(d)
    n = 0
    for ds in groups.values():
        srcs = {d["src"] for d in ds if real(d)}
        if len(srcs) != 1:
            continue
        src = next(iter(srcs))
        for d in ds:
            if not real(d):
                d["src"], d["sx"] = src, 1
                n += 1
    return n


def seasons_table(defs):
    """DestinySeasonDefinition(원본) -> {시즌 번호(str): [이름, 시작일, 종료일]} (이름이 있는 시즌만)."""
    out = {}
    for d in defs:
        name = (d.get("displayProperties") or {}).get("name")
        if name and d.get("seasonNumber"):
            out[str(d["seasonNumber"])] = [name, (d.get("startDate") or "")[:10], (d.get("endDate") or "")[:10]]
    return out


# ---------- 워터마크 -> 시즌 번호 (DIM d2-additional-info, 공개 파일) ----------
def ensure_w2s(log=print):
    """워터마크 -> 시즌 번호 표를 7일마다 다시 받는다. 실패하면 저장된 것을 쓴다 (없으면 시즌 표시 없이 진행)."""
    try:
        if os.path.exists(W2S_PATH) and time.time() - os.path.getmtime(W2S_PATH) <= W2S_MAX_AGE:
            return
        os.makedirs(os.path.dirname(W2S_PATH), exist_ok=True)
        body = bungie.raw_get(W2S_URL, timeout=30)
        if not isinstance(json.loads(body), dict):
            raise ValueError
        with open(W2S_PATH + ".tmp", "wb") as f:
            f.write(body)
        os.replace(W2S_PATH + ".tmp", W2S_PATH)
    except (bungie.BungieError, OSError, ValueError) as e:
        log(f"[manifest] 시즌 표 내려받기 실패({getattr(e, 'status', type(e).__name__)}) - " +
            ("저장된 파일 사용" if os.path.exists(W2S_PATH) else "시즌 표시 없이 진행"))


def load_w2s():
    try:
        with open(W2S_PATH, encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if isinstance(v, int)}
    except (OSError, ValueError):
        return {}


def w2s_key(M):
    """시즌 표(워터마크 -> 시즌 번호)의 내용 지문. 시즌 판정(season)이 구워진 메모의 키에 넣는다.

    manifest.load 는 매니페스트 버전이 그대로여도 시즌 표만 새로 읽어 M["w2s"] 를 바꾼다 (7일마다 다시 받는다).
    그때 표시 판본·시즌 표기를 기억해 둔 메모가 옛 값으로 남지 않게 한다. dict 의 id 는 재사용될 수 있어 내용으로 만든다.
    """
    w = (M or {}).get("w2s") or {}
    if _w2s_fp["ref"] is not w or _w2s_fp["n"] != len(w):      # 표 객체를 쥐고 있어 id 재사용으로 헷갈리지 않는다
        _w2s_fp.update(ref=w, n=len(w), key=(len(w), hash(frozenset(w.items()))))
    return _w2s_fp["key"]


_w2s_fp = {"ref": None, "n": -1, "key": None}


# ====================== 쓰는 쪽 ======================
def expansion_name(key, M):
    base = key[:-len(DUNGEON)] if key.endswith(DUNGEON) else key
    name = ((M or {}).get("expansions") or {}).get(base) or EXPANSION_KO.get(base) or base
    return name + " 던전 열쇠" if key.endswith(DUNGEON) else name


def req_of(defs):
    """같은 이름의 판본들이 가리키는 확장팩이 하나뿐일 때 그 [키, 근거 종류, 근거]. 엇갈리거나 없으면 None."""
    rs = [d["rq"] for d in defs if d.get("rq")]
    return rs[0] if rs and len({r[0] for r in rs}) == 1 else None


def expansion(defs, ver, M=None, catalog_key=None):
    """장비(같은 이름의 판본들)의 확장팩 필요 여부.

    돌려주는 값: {"state", "text", ...}
      need    확장팩이 필요하고 이 계정에 없다          have  필요하지만 보유 중
      key     던전 열쇠가 필요하다 (보유 여부 확인 불가)   unknown  근거 없음 -> "확장팩 필요 여부 확인 불가"
    무료라고는 말하지 않는다: 번지 데이터에 '필요 없음'이라는 표시는 없기 때문이다.
    """
    rq = [catalog_key, "c", ""] if catalog_key else req_of(defs)
    if not rq or (rq[0] not in VERSION_BIT and not rq[0].endswith(DUNGEON)):
        return {"state": "unknown", "text": UNKNOWN_TEXT}
    key, basis, detail = rq
    name = expansion_name(key, M)
    why = BASIS_TEXT.get(basis, "{}").format(detail)
    out = {"key": key, "name": name, "why": why}
    if key.endswith(DUNGEON):
        return dict(out, state="key", text=f"{name} 필요 — 보유 여부는 확인 불가")
    if ver & VERSION_BIT[key]:
        return dict(out, state="have", text=f"확장팩 {name} 필요 — 보유 중")
    return dict(out, state="need", text=f"확장팩 {name} 필요 — 미보유")


def season(d, M):
    """장비 판본의 출시 시즌: {"num", "name", "start", "end"} 또는 None (워터마크 표나 시즌 정의에 없으면 말하지 않는다)."""
    num = (M.get("w2s") or {}).get(d.get("w") or "")
    row = (M.get("seasons") or {}).get(str(num)) if num else None
    if not row:
        return None
    return {"num": num, "name": row[0], "start": row[1], "end": row[2]}


def vendors(defs, M):
    """이 장비가 판매 목록에 올라 있는 상인 이름 (지금 팔고 있다는 뜻은 아니다)."""
    names = M.get("vendors") or []
    out = []
    for d in defs:
        for i in d.get("vn") or []:
            if 0 <= i < len(names) and names[i] not in out:
                out.append(names[i])
    return out


def base_stats(d, M):
    """무기의 기본 능력치 (특성·개조 부품 적용 전, 번지 정의 기준): [{"h", "n", "v", "bar"}] 능력치 묶음의 표시 순서."""
    bs = d.get("bs") or []
    out = []
    for i, (sh, numeric, _) in enumerate((M.get("statGroups") or {}).get(str(d.get("sg"))) or []):
        v = bs[i] if i < len(bs) else None
        name = ((M.get("stats") or {}).get(str(sh)) or {}).get("n")
        if v is not None and name:
            out.append({"h": sh, "n": name, "v": v, "bar": 0 if numeric else 1})
    return out


def _column_kinds(cols):
    """열의 종류: intrinsic, barrel, magazine, perk3, perk4, origin, other (특성 열은 순서대로 3열·4열)."""
    kinds, n_frames, n_parts = [], 0, 0
    for pc in cols:
        if pc == "intrinsics":
            kinds.append("intrinsic")
        elif pc == "origins":
            kinds.append("origin")
        elif pc == "frames":
            n_frames += 1
            kinds.append({1: "perk3", 2: "perk4"}.get(n_frames, "other"))
        else:
            n_parts += 1
            kinds.append({1: "barrel", 2: "magazine"}.get(n_parts, "other"))
    return kinds


KIND_LABEL = {"intrinsic": "고유 특성", "perk3": "특성 (3열)", "perk4": "특성 (4열)", "origin": "기원 특성"}


def perk_pool(item_hash, M, wl=None, top=4, mode=None):
    """무기에 붙을 수 있는 특성 전체를 열별로.

    mode: "PvE"/"PvP" 를 주면 추천 표시(top)가 그 용도로 표기된 조합을 앞에 둔다 (빌드 화면의 목표 조합과 같은 순서).
    sup 은 용도와 무관하게 그 특성을 추천 롤에 넣은 메모 수다.

    돌려주는 값: [{"k": 열 종류, "label", "random": 무작위 열인지, "perks": [{"h", "n", "i", "d", "top", "sup", "gone"}]}]
      top  위시리스트 상위 조합(top_rolls 의 앞에서 top 개)에 든 특성이면 그 조합의 순위(1부터)
      sup  이 특성을 추천 롤에 넣은 큐레이터 수 (0 이면 생략),  of 는 열이 아니라 결과의 "of" 로 따로 준다
      gone 지금은 나오지 않는 특성
    슬림 매니페스트에 특성 소켓 정보가 없는 아이템은 빈 목록.
    """
    items = M["items"]
    d = items.get(str(item_hash)) or {}
    sets = M.get("plugSets") or {}
    canon = wl.canon if wl else (lambda h: h)
    rank, sup = {}, {}
    if wl:
        for i, r in enumerate(wl.top_rolls(item_hash, mode, top)):
            for c in r["pair"]:
                rank.setdefault(c, i + 1)
        for r in wl.prepared(item_hash)["rolls"]:
            if not r["trash"]:
                for c in r["perks"]:
                    sup.setdefault(c, set()).add(r["note"])
    cols = []
    for ref, rnd in d.get("ps") or []:
        groups = ([ref] if isinstance(ref, list) else sets.get(str(ref))) or []
        perks = []
        for gi, hs in enumerate(groups[:2]):
            for h in hs:
                pd = items.get(str(h))
                if not pd or not pd.get("n"):
                    continue
                p = {"h": h, "n": pd["n"], "i": pd.get("i"), "d": (pd.get("d") or "")[:200]}
                c = canon(h)
                if c in rank:
                    p["top"] = rank[c]
                if sup.get(c):
                    p["sup"] = len(sup[c])
                if gi:
                    p["gone"] = 1
                perks.append(p)
        if perks:
            first = items.get(str(perks[0]["h"])) or {}
            cols.append({"pc": first.get("pc") or "", "t": first.get("t") or "", "random": bool(rnd), "perks": perks})
    for col, kind in zip(cols, _column_kinds([c["pc"] for c in cols])):
        col["k"] = kind
        col["label"] = KIND_LABEL.get(kind) or re.sub(r"^강화된\s*", "", col["t"]) or "부품"
        del col["pc"], col["t"]
    return cols


def curators(item_hash, wl):
    """이 무기의 추천 롤을 낸 큐레이터(노트) 수 — perk_pool 의 sup 의 분모."""
    if not wl:
        return 0
    return len({r["note"] for r in wl.prepared(item_hash)["rolls"] if not r["trash"]})


def flags(d):
    """무기 표시: 제작 가능(패턴), 숙련자, 홀로포일."""
    out = []
    if d.get("cr"):
        out.append("제작 가능 (패턴)")
    if d.get("ad"):
        out.append("숙련자")
    if d.get("hf"):
        out.append("홀로포일")
    return out


def item_extras(item_hash, d, vers, M, wl=None, owned=(), max_pools=4, mode=None):
    """획득 경로 화면에 더하는 값 (builds.item_detail 이 부른다).

    vers: [(해시, 정의)] 같은 이름의 판본들.  owned: 보유한 사본의 아이템 해시들.
    돌려주는 값: {"season", "vendors"} + 무기면 {"flags", "stats", "pools"}
      pools: 판본별 특성 풀. 특성 구성이 똑같은 판본(홀로포일 등)은 한 줄로 합치고, 요청한 판본 > 최근 시즌 순서로 max_pools 개까지.
    """
    out = {"season": season(d, M), "vendors": vendors([x for _, x in vers], M)}
    if d.get("it") != 3:
        return out
    out["flags"] = flags(d)
    out["stats"] = base_stats(d, M)
    num = lambda x: (season(x, M) or {}).get("num") or 0
    pools = []
    for h, x in sorted(vers, key=lambda v: (int(v[0]) != int(item_hash), -num(v[1]), int(v[0]))):
        cols = perk_pool(h, M, wl, mode=mode)
        if not cols:
            continue
        sig = [[p["h"] for p in c["perks"]] for c in cols]
        n_own = sum(1 for o in owned if int(o) == int(h))
        of = curators(h, wl)
        twin = next((p for p in pools if p["sig"] == sig), None)
        if twin:
            twin["owned"] += n_own
            twin["flags"] += [f for f in flags(x) if f not in twin["flags"]]
            if of > twin["of"]:                 # 위시리스트 근거가 더 많은 판본의 추천 표시를 쓴다
                twin.update(h=int(h), cols=cols, of=of)
            continue
        src = source_body(x.get("src")) if x.get("src") and not x["src"].startswith("무작위 특성") else None
        pools.append({"h": int(h), "w": x.get("w"), "season": (season(x, M) or {}).get("name"), "src": src,
                      "owned": n_own, "flags": flags(x), "random": any(c["random"] for c in cols), "of": of,
                      "cols": cols, "sig": sig})
    from . import lightgg                # 순환 방지: 함수 안에서 들여온다
    for p in pools:
        del p["sig"]
        pop = lightgg.for_pool(p["h"], p["cols"], M)
        if pop:
            p["pop"] = pop
    out["pools"] = pools[:max_pools]
    out["morePools"] = max(0, len(pools) - max_pools)
    return out
