"""웹용 슬림 매니페스트 (ko). 번지 매니페스트 버전이 바뀔 때만 다시 받는다.

저장: data/manifest/web-ko-<형식>.json (+ version-<형식>.json)
큰 표(아이템 정의, 100MB 이상)는 디스크로 받아 한 항목씩 읽는다. 메모리가 작은 서버에서도 돌게 하기 위해서다.
"""
import json, os, re, threading, time
from . import bungie, gamedata

DIR = os.path.join(bungie.DATA, "manifest")
FORMAT = 12  # 슬림 형식이 바뀌면 올린다 (파일 이름에도 들어가서 예전 형식 파일과 섞이지 않는다)
# 형식 11: 상·조각 설명(d)과 능력치 줄(dv), 경이 방어구의 고유 효과 plug(xp), 무기의 상인 분류 근거(vc)
SLIM = os.path.join(DIR, f"web-ko-{FORMAT}.json")
VER = os.path.join(DIR, f"version-{FORMAT}.json")
EN_SLIM = os.path.join(bungie.ROOT, "manifest", "slim-en.json")  # 로컬 모드: sync.py 가 만든 영어 이름표 (읽기 전용)

# itemType: 2 방어구, 3 무기, 16 하위 직업, 19 개조 부품/특성(plug)
KEEP_TYPES = {2, 3, 16, 19}
# 걸작으로 오르는데 표시값이 환산표를 거치는 능력치: 충전 시간, 발사 시간, 냉각 효율, 방열 속도 (+ 검의 충격)
CURVED, IMPACT, SWORD = {2961396640, 447667954, 4006394725, 602570185}, 4043523819, 18
# 하위 직업의 상·조각 plug 분류 (시공은 totems·trinkets). 설명이 아이템이 아니라 샌드박스 특성에 있다
SUB_PLUGS = (".aspects", ".totems", ".fragments", ".trinkets")
_STAT_LINE = re.compile(r"^[+-]\d+ ")       # "+10 근접 공격 ▲" 같은 능력치 증감 줄
_VAR = re.compile(r"\s*\([^()]*\{var:\d+\}[^()]*\)|\{var:\d+\}")   # 상인 분류 이름에 섞인 진행도 자리표시자
_OLD_FILE = re.compile(r"(?:web-ko|version)(?:-(\d+))?\.json")
_lock = threading.Lock()
_cache = None


def _split_stat_lines(text):
    """설명에서 능력치 증감 줄을 떼어 낸다 -> (설명, [능력치 줄])."""
    keep, dv = [], []
    for line in (text or "").replace("\r", "").split("\n"):
        if _STAT_LINE.match(line.strip()):
            dv.append(line.strip())
        else:
            keep.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip(), dv


def _sub_desc(own, perk_defs):
    """상·조각의 (설명, [능력치 줄]). perk_defs 는 그 plug 의 [샌드박스 특성 정의, 숨김 여부] 들(순서대로).

    효과 설명은 숨김이 아닌 특성의 것만 쓴다. 숨김 특성의 글은 효과가 아니라 안내문이다
    (시공 상·조각의 "퀘스트로 잠금 해제: ...구입하세요"). 능력치 줄은 숨김이어도 실제 증감이라 모두 모은다.
    """
    texts, dv = [own] if own else [], []
    for p, hidden in perk_defs:
        dp = (p or {}).get("displayProperties") or {}
        desc = (dp.get("description") or "").strip()
        if not desc:
            continue
        body, stat = _split_stat_lines(desc)
        dv += [x for x in stat if x not in dv]
        if body and not own and not hidden and body not in texts:
            texts.append(body)
    body, stat = _split_stat_lines("\n\n".join(texts))
    return body, [x for x in stat if x not in dv] + dv


def _proxy_targets(proxy, by_niw, by_ni):
    """상인이 무기 대신 거는 대리 아이템 (이름, 아이콘, 워터마크) -> 가리키는 무기 해시들.

    해시 연결이 없어서 이름과 아이콘이 둘 다 같은 무기만 잇는다. 판본이 여럿이면 워터마크(출시 시즌 표시)까지 같은 것만.
    대리 아이템에 워터마크가 없는데 판본이 여럿이면 어느 것인지 알 수 없으므로 잇지 않는다.
    """
    n, i, w = proxy
    if not n or not i:
        return []
    same = by_ni.get((n, i)) or []
    if w:
        return by_niw.get((n, i, w)) or []
    return same if len(same) == 1 else []


def _cat_name(cats, index):
    """상인 분류 이름 (진행도 자리표시자는 뺀다). 없으면 빈 문자열."""
    if index is None or not 0 <= index < len(cats):
        return ""
    return _VAR.sub("", ((cats[index].get("displayProperties") or {}).get("name") or "")).strip()


def _slim_item(d, en_name, sources, whitelist=None):
    dp = d.get("displayProperties") or {}
    inv = d.get("inventory") or {}
    it = d.get("itemType")
    o = {"n": dp.get("name") or "", "i": dp.get("icon"), "t": d.get("itemTypeDisplayName") or "",
         "tt": inv.get("tierType") or 0, "it": it}
    plug = d.get("plug")
    if plug:
        o["pc"] = plug.get("plugCategoryIdentifier") or ""
        # 소켓 적용(빌드 장착)용: 개조 부품의 에너지 비용, 상이 열어 주는 조각 칸 수
        cost = (plug.get("energyCost") or {}).get("energyCost")
        if cost and o["pc"].startswith("enhancements."):
            o["ec"] = cost
        cap = (plug.get("energyCapacity") or {}).get("capacityValue")
        if cap and o["pc"].endswith((".aspects", ".totems")):     # 시공 하위 직업은 상의 분류 이름이 totems
            o["cap"] = cap
        if (o["pc"] == "artifact_perks" or ".weapon.mod_" in o["pc"]) and d.get("perks") and not dp.get("description"):
            # 유물 특성·무기 개조 부품은 아이템 설명이 비어 있고 설명이 샌드박스 특성에 있다 (_build 가 채우고 지운다)
            o["_pk"] = [p["perkHash"] for p in d["perks"] if p.get("perkHash")]
        elif o["pc"].startswith("enhancements.") and d.get("perks"):
            # 방어구 개조 부품(충전 계열 등): 아이템 설명은 공통 문구("힘의 보주를 수집하면 방어구 충전")이고
            # 실제 효과는 샌드박스 특성에 있다 (_build 가 특성 설명을 앞에 붙인다)
            o["_pkm"] = [p["perkHash"] for p in d["perks"] if p.get("perkHash")]
        elif o["pc"].endswith(SUB_PLUGS) and d.get("perks"):
            # 상·조각도 설명이 샌드박스 특성에 있고, 조각은 능력치 줄이 따로 있다 (_build 가 d·dv 로 채우고 지운다)
            # [특성 해시, 숨김 여부]: perkVisibility 2 는 게임 화면에 보이지 않는 특성이다
            o["_pk"] = [[p["perkHash"], 1 if p.get("perkVisibility") == 2 else 0] for p in d["perks"] if p.get("perkHash")]
    if it == 19 or (plug and it not in (2, 3)):
        desc = dp.get("description") or ""
        if desc:
            o["d"] = desc[:600]
        inv_stats = [[s["statTypeHash"], s["value"]] for s in d.get("investmentStats") or []
                     if s.get("value") and not s.get("isConditionallyActive")]
        if inv_stats:
            o["iv"] = inv_stats
        return o
    o["b"] = inv.get("bucketTypeHash")
    o["c"] = d.get("classType")
    o["st"] = d.get("itemSubType")
    if d.get("iconWatermark"):
        o["w"] = d["iconWatermark"]
    if d.get("screenshot"):
        o["s"] = d["screenshot"]
    if d.get("flavorText"):
        o["fl"] = d["flavorText"][:300]
    src = sources.get(str(d.get("collectibleHash") or ""))
    if src:
        o["src"] = src[:200]
    eb = d.get("equippingBlock") or {}
    if it == 3:
        o["a"] = eb.get("ammoType") or 0
        o["dm"] = d.get("defaultDamageTypeHash")
        ps = gamedata.perk_sockets(d)          # 특성 소켓의 plug set (무작위 특성 풀). _build 가 뒤에서 정리한다
        if ps:
            o["ps"] = ps
        wm = gamedata.mod_socket_set(d, whitelist or {})
        if wm:
            o["wm"] = wm                       # 무기 개조 부품 소켓의 plug set (경이 무기에는 없다)
        bs = {h: s["value"] for h, s in ((d.get("stats") or {}).get("stats") or {}).items() if s.get("value")}
        if bs:
            o["bs"] = bs                       # 기본 능력치 (특성 적용 전). _build 가 표시되는 능력치만 남긴다
        want = CURVED | ({IMPACT} if d.get("itemSubType") == SWORD else set())
        mi = {str(x["statTypeHash"]): x.get("value") or 0 for x in d.get("investmentStats") or [] if x.get("statTypeHash") in want}
        if mi and o["tt"] == 5:
            o["mi"] = mi                       # 환산표를 거치는 능력치의 내부 기본값 (걸작 예상값 계산용)
        if inv.get("recipeItemHash"):
            o["cr"] = 1                        # 제작 가능 (패턴이 있는 무기)
        if d.get("isAdept"):
            o["ad"] = 1
        if d.get("isHolofoil"):
            o["hf"] = 1
    if eb.get("equipableItemSetHash"):
        o["set"] = eb["equipableItemSetHash"]
    if it == 2 and o["tt"] == 6 and whitelist:
        # 경이 방어구의 고유 효과 후보: 고유 속성 소켓에 처음 꽂혀 있는 plug (_build 가 이름 있는 것 하나로 정해 xp 로 바꾼다)
        xi = [e["singleInitialItemHash"] for e in (d.get("sockets") or {}).get("socketEntries") or []
              if e.get("singleInitialItemHash") and "intrinsics" in (whitelist.get(e.get("socketTypeHash")) or [])]
        if xi:
            o["_xi"] = xi
    st = d.get("stats") or {}
    if st.get("statGroupHash"):
        o["sg"] = st["statGroupHash"]
    sk = d.get("sockets") or {}
    if sk.get("socketCategories"):
        # 소켓 인덱스 -> 카테고리 해시
        o["sc"] = [[c["socketCategoryHash"], c["socketIndexes"]] for c in sk["socketCategories"]]
    if it == 16:
        o["dm"] = d.get("defaultDamageTypeHash") or (d.get("talentGrid") or {}).get("hudDamageType")
        o["d"] = (dp.get("description") or "")[:400]
    return o


def _sock_layout(d, whitelist):
    """빌드 장착이 바꿀 수 있는 소켓 배치: [[소켓 번호, [끼울 수 있는 plug 분류], 빈 소켓 plug 해시]].

    방어구는 개조 부품 소켓(분류가 enhancements.* 인 것)만, 하위 직업은 분류가 정해진 모든 소켓.
    번호·분류는 번지 정의(socketEntries + 소켓 종류의 plugWhitelist)에서 읽는다.
    """
    armor = d.get("itemType") == 2
    out = []
    for i, e in enumerate((d.get("sockets") or {}).get("socketEntries") or []):
        cats = whitelist.get(e.get("socketTypeHash")) or []
        if not cats or (armor and not any(c.startswith("enhancements.") for c in cats)):
            continue
        out.append([i, cats, e.get("singleInitialItemHash") or 0])
    return out


def _stream_table(url, name, log):
    """큰 표를 임시 파일로 받아 (해시, 정의) 를 하나씩 내준다."""
    tmp = os.path.join(DIR, f"tmp-{name}-{os.getpid()}.json")      # 두 프로세스가 같이 만들어도 섞이지 않게
    bungie.download(bungie.BASE + url, tmp)
    try:
        yield from bungie.iter_json_object(tmp)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _add_perk_pools(out, paths, log, art_raw=None):
    """무기 특성 소켓이 가리키는 plug set 만 골라 담는다 (강화판은 기본판으로 합치고, 추적기뿐인 소켓은 뺀다)."""
    items = out["items"]
    need = {ref for o in items.values() for ref, _ in o.get("ps") or [] if not isinstance(ref, list)}
    need_mods = {o["wm"] for o in items.values() if o.get("wm")}
    need_art = {ps for a in (art_raw or {}).values() for ps, _ in a["socks"]}
    sets, mod_sets, art_sets = {}, {}, {}
    if (need or need_mods or need_art) and "DestinyPlugSetDefinition" in paths:
        for h, d in _stream_table(paths["DestinyPlugSetDefinition"], "plugsets", log):
            if int(h) in need:
                sets[h] = gamedata.slim_plug_set(d, items)
            if int(h) in need_mods:
                mod_sets[h] = gamedata.slim_mod_set(d, items)
            if int(h) in need_art:
                art_sets[h] = gamedata.plug_list(d)
    out["artifacts"] = gamedata.slim_artifacts(art_raw or {}, art_sets, items)
    used = set()
    for o in items.values():
        if "ps" not in o:
            continue
        cols = []
        for ref, rnd in o["ps"]:
            if isinstance(ref, list):
                ref = gamedata.collapse_plugs([(x, True) for x in ref], items)[0]
                if ref:
                    cols.append([ref, rnd])
            elif any(sets.get(str(ref)) or []):
                cols.append([ref, rnd])
                used.add(str(ref))
        if cols:
            o["ps"] = cols
        else:
            del o["ps"]
    out["plugSets"] = {h: v for h, v in sets.items() if h in used}
    out["modSets"] = {h: v for h, v in mod_sets.items() if v}
    for o in items.values():
        if o.get("wm") and str(o["wm"]) not in out["modSets"]:
            del o["wm"]


def _set_exotic_perks(items):
    """경이 방어구에 고유 효과 plug 해시(xp)를 적는다. 후보 가운데 이름 있는 고유 속성 plug 가 정확히 하나일 때만.

    능력치용 고유 속성 plug 는 이름이 없다. 경이 직업 아이템(정신 두 개가 무작위)·영겁 장갑(고유 속성 없음)은 정할 수 없어 비운다.
    """
    n = 0
    for o in items.values():
        xi = o.pop("_xi", None)
        if not xi:
            continue
        named = [h for h in dict.fromkeys(xi)
                 if (items.get(str(h)) or {}).get("pc") == "intrinsics" and items[str(h)].get("n")]
        if len(named) == 1:
            o["xp"] = named[0]
            n += 1
    return n


def _fill_sub_descs(items, perks):
    """상·조각 plug 에 설명(d)과 능력치 줄(dv)을 채운다. perks 는 샌드박스 특성 표."""
    for o in items.values():
        if not (o.get("pc") or "").endswith(SUB_PLUGS):
            continue
        pk = o.pop("_pk", None) or []
        body, dv = _sub_desc(o.get("d") or "", [(perks.get(str(x)), hid) for x, hid in pk])
        if body:
            o["d"] = body[:1200]
        else:
            o.pop("d", None)
        if dv:
            o["dv"] = dv


def _add_requirements(out, dlc, paths, en_paths, log, proxies=None):
    """확장팩 필요 여부(rq), 상인 판매 목록(vn)·분류 근거(vc), 같은 판본에서 가져온 획득처를 아이템에 적는다.

    근거는 번지 데이터뿐이다: 상인 구매 조건과 활동 입장 조건의 "Requires Destiny 2: ..." 문구(영어판에서 읽는다),
    획득처 문구, DLC 전용 표시. 영어판 경로가 없으면 문구 근거 없이 진행한다.
    """
    items = out["items"]
    gamedata.inherit_sources(items)
    gear = {h for h, o in items.items() if o.get("it") in (2, 3)}
    en_paths = en_paths or {}
    names = {}                        # 확장팩 키 -> 한국어 이름 (한국어판의 같은 자리 문구에서)
    vendor_keys = {}                  # 상인 해시 -> {실패 문구 번호: 키}
    if "DestinyVendorDefinition" in en_paths:
        for h, d in _stream_table(en_paths["DestinyVendorDefinition"], "vendors-en", log):
            ks = {i: gamedata.requirement_key(s) for i, s in enumerate(d.get("failureStrings") or [])}
            ks = {i: k for i, k in ks.items() if k}
            if ks:
                vendor_keys[h] = ks
    vendor_req, vendor_names, sold = {}, [], {}
    # 상인 분류 근거(vc): 무기 해시 -> {(상인 이름, 분류 이름): 대리 연결 여부}
    weapons = {h for h in gear if items[h].get("it") == 3}
    by_niw, by_ni, vc = {}, {}, {}
    if proxies:
        for h in weapons:
            o = items[h]
            by_ni.setdefault((o.get("n"), o.get("i")), []).append(h)
            by_niw.setdefault((o.get("n"), o.get("i"), o.get("w")), []).append(h)
    if "DestinyVendorDefinition" in paths:
        for h, d in _stream_table(paths["DestinyVendorDefinition"], "vendors-ko", log):
            name = ((d.get("displayProperties") or {}).get("name") or "").strip()
            if not d.get("enabled") or not d.get("visible") or not name:
                continue              # 꺼진 상인(엔그램 내용표 등)은 오래된 조건이 남아 있을 수 있어 쓰지 않는다
            ks, fs = vendor_keys.get(h) or {}, d.get("failureStrings") or []
            for i, k in ks.items():
                ko = gamedata.ko_expansion_name(fs[i]) if i < len(fs) and not k.endswith(gamedata.DUNGEON) else None
                if ko:
                    names.setdefault(k, ko)
            cats = d.get("displayCategories") or []
            for it in d.get("itemList") or []:
                ih = str(it.get("itemHash"))
                # 무기가 직접 걸려 있거나(px 0), 이름·아이콘이 같은 대리 아이템으로 걸려 있다(px 1: 집중 해독·조율 상인)
                hit = [ih] if ih in weapons else _proxy_targets(proxies[ih], by_niw, by_ni) if proxies and ih in proxies else []
                if hit:
                    key, px = (name, _cat_name(cats, it.get("displayCategoryIndex"))), 0 if ih in weapons else 1
                    for wh in hit:
                        found = vc.setdefault(wh, {})
                        found[key] = min(px, found.get(key, 1))
                if ih not in gear:
                    continue
                sold.setdefault(ih, [])
                if name not in vendor_names:
                    vendor_names.append(name)
                if vendor_names.index(name) not in sold[ih]:
                    sold[ih].append(vendor_names.index(name))
                for k in {ks[i] for i in it.get("failureIndexes") or [] if i in ks}:
                    vendor_req.setdefault(ih, {})[k] = name
    for ih, idx in sold.items():
        items[ih]["vn"] = idx
    for wh, found in vc.items():
        items[wh]["vc"] = [{"v": v, "c": c, "px": px} for (v, c), px in found.items()]
    out["vendors"] = vendor_names
    # 상인마다 조건이 엇갈리는 장비는 쓰지 않는다
    vendor_req = {ih: next(iter(r.items())) for ih, r in vendor_req.items() if len(r) == 1}
    act_labels = {}                   # 활동 해시 -> [영어 요구 문구]  (레이드·던전만: 획득처 문구에 이름이 그대로 나오는 활동)
    if "DestinyActivityDefinition" in en_paths:
        for h, d in _stream_table(en_paths["DestinyActivityDefinition"], "activities-en", log):
            if d.get("activityTypeHash") not in gamedata.RAID_DUNGEON_TYPES:
                continue
            r = d.get("requirements") or {}
            labels = [x.get("displayString") or "" for k in ("leaderRequirementLabels", "fireteamRequirementLabels")
                      for x in r.get(k) or []]
            labels = [x for x in labels if gamedata.requirement_key(x)]
            if labels:
                act_labels[h] = labels
    acts = []
    if act_labels and "DestinyActivityDefinition" in paths:
        for h, d in _stream_table(paths["DestinyActivityDefinition"], "activities-ko", log):
            if h in act_labels:
                acts.append(((d.get("displayProperties") or {}).get("name") or "", act_labels[h]))
    act_req = gamedata.activity_requirements(acts)
    cache = {}

    def src_req(src):
        if src not in cache:
            cache[src] = gamedata.source_requirement(src, act_req, names) if src else None
        return cache[src]

    traits = gamedata.decide_requirements(items, dlc, vendor_req, src_req)
    out["expansions"] = names
    n = sum(1 for o in items.values() if o.get("rq"))
    log(f"[manifest] 확장팩 필요 표시 {n}개 (상인 {len(vendor_req)}, 활동 {len(act_req)}종, DLC 표시 {traits})")
    log(f"[manifest] 상인 분류 근거 {len(vc)}개 무기 (대리 연결 {sum(1 for f in vc.values() if any(f.values()))})")


def _build(paths, en_paths, log):
    def table(name):
        if name not in paths:
            return {}
        return json.loads(bungie.raw_get(bungie.BASE + paths[name], timeout=600))

    # 획득처 문구 (수집품 정의의 sourceString, 한국어)
    sources = {h: (d.get("sourceString") or "").strip()
               for h, d in table("DestinyCollectibleDefinition").items() if d.get("sourceString")}
    out = {"items": {}, "sockLayouts": []}
    # 소켓 종류 -> 끼울 수 있는 plug 분류 (방어구 개조 부품·하위 직업 소켓 배치를 만들 때만 쓰고 버린다)
    whitelist = {int(h): [w["categoryIdentifier"] for w in d.get("plugWhitelist") or [] if w.get("categoryIdentifier")]
                 for h, d in table("DestinySocketTypeDefinition").items()}
    layouts = {}                      # 같은 배치는 한 번만 저장한다 (아이템에는 번호 sl 만)
    dlc = {}                          # 장비 해시 -> 'releases.vNNN.dlc' (번지가 DLC 전용으로 표시한 장비)
    art_raw = {}                      # 유물 2.0: 유물 아이템 해시 -> 칸별 plug set (_add_perk_pools 가 단계로 바꾼다)
    proxies = {}                      # 상인이 무기 대신 거는 대리 아이템 후보: 해시 -> (이름, 아이콘, 워터마크). 슬림에는 남기지 않는다
    for h, d in _stream_table(paths["DestinyInventoryItemDefinition"], "items-ko", log):
        if d.get("redacted"):
            continue
        a = gamedata.artifact_sockets(d, whitelist)
        if a:
            art_raw[h] = a
        if d.get("itemType") in (0, 20) and not d.get("plug"):
            dp = d.get("displayProperties") or {}
            if dp.get("name") and dp.get("icon"):
                proxies[h] = (dp["name"], dp["icon"], d.get("iconWatermark"))
        if d.get("itemType") in KEEP_TYPES or d.get("plug"):
            if not (d.get("displayProperties") or {}).get("name") and not d.get("plug"):
                continue
            out["items"][h] = _slim_item(d, None, sources, whitelist)
            if d.get("itemType") in (2, 16):
                lay = _sock_layout(d, whitelist)
                if lay:
                    key = json.dumps(lay)
                    if key not in layouts:
                        layouts[key] = len(out["sockLayouts"])
                        out["sockLayouts"].append(lay)
                    out["items"][h]["sl"] = layouts[key]
            if d.get("itemType") in (2, 3) and gamedata.dlc_trait(d):
                dlc[h] = gamedata.dlc_trait(d)
    del sources, whitelist, layouts
    xp = _set_exotic_perks(out["items"])
    log(f"[manifest] 경이 방어구 고유 효과 연결 {xp}개")
    # 대리 후보는 이름과 아이콘이 무기와 같은 것만 남긴다
    keys = {(o.get("n"), o.get("i")) for o in out["items"].values() if o.get("it") == 3}
    proxies = {h: p for h, p in proxies.items() if p[:2] in keys}
    _add_perk_pools(out, paths, log, art_raw)
    _add_requirements(out, dlc, paths, en_paths, log, proxies)
    del proxies, keys
    # 영어 이름 (검색, 빌드 카탈로그 대조용)
    en = {}
    if not bungie.HOSTED:             # 로컬에 이미 있는 영어 이름표가 있으면 그것을 쓴다
        try:
            with open(EN_SLIM, encoding="utf-8") as f:
                en = {h: v.get("n") for h, v in json.load(f)["DestinyInventoryItemDefinition"].items()}
        except (OSError, KeyError, ValueError):
            pass
    if not en and en_paths:
        log("[manifest] 영어 이름표 내려받는 중...")
        for h, d in _stream_table(en_paths["DestinyInventoryItemDefinition"], "items-en", log):
            if h in out["items"]:
                en[h] = (d.get("displayProperties") or {}).get("name")
    for h, o in out["items"].items():
        if en.get(h) and en[h] != o["n"]:
            o["e"] = en[h]
    del en
    out["stats"] = {h: {"n": d["displayProperties"].get("name") or "", "i": d["displayProperties"].get("icon"),
                        "d": (d["displayProperties"].get("description") or "")[:200]}
                    for h, d in table("DestinyStatDefinition").items() if d["displayProperties"].get("name")}
    out["statGroups"] = {h: [[s["statHash"], 1 if s.get("displayAsNumeric") else 0, s.get("maximumValue") or 100]
                             for s in d.get("scaledStats") or []]
                         for h, d in table("DestinyStatGroupDefinition").items()}
    used = {str(o.get("sg")) for o in out["items"].values() if o.get("mi")}
    out["mwCurve"] = {h: {str(s["statHash"]): [[p["value"], p["weight"]] for p in s.get("displayInterpolation") or []]
                          for s in d.get("scaledStats") or [] if s["statHash"] in CURVED | {IMPACT} and s.get("displayInterpolation")}
                      for h, d in table("DestinyStatGroupDefinition").items() if h in used}
    for o in out["items"].values():   # 무기 기본 능력치: 그 무기의 능력치 묶음 순서대로 값만 남긴다 (없는 능력치는 null)
        if "bs" in o:
            bs = [o["bs"].get(str(s[0])) for s in out["statGroups"].get(str(o.get("sg"))) or []]
            if any(v is not None for v in bs):
                o["bs"] = bs
            else:
                del o["bs"]
    season_defs = list(table("DestinySeasonDefinition").values())
    out["seasons"] = gamedata.seasons_table(season_defs)
    out["classes"] = {str(d["classType"]): d["displayProperties"]["name"]
                      for d in table("DestinyClassDefinition").values()}
    out["damage"] = {h: {"n": d["displayProperties"].get("name") or "", "i": d["displayProperties"].get("icon"),
                         "ti": d.get("transparentIconPath"), "e": d.get("enumValue")}
                     for h, d in table("DestinyDamageTypeDefinition").items()}
    out["buckets"] = {h: d["displayProperties"].get("name") or "" for h, d in
                      table("DestinyInventoryBucketDefinition").items()}
    out["socketCats"] = {h: {"n": d["displayProperties"].get("name") or "", "s": d.get("categoryStyle")}
                         for h, d in table("DestinySocketCategoryDefinition").items()}
    perks = table("DestinySandboxPerkDefinition")
    _fill_sub_descs(out["items"], perks)   # 상·조각: 설명과 능력치 줄 (아래 반복문보다 먼저 _pk 를 가져간다)
    for o in out["items"].values():   # 유물 특성·무기 개조 부품: 아이템 설명이 비어 있어 샌드박스 특성의 설명을 쓴다
        pk = o.pop("_pk", None)
        if pk and not o.get("d"):
            ds = [((perks.get(str(x)) or {}).get("displayProperties") or {}).get("description") or "" for x in pk]
            ds = [x.strip() for x in ds if x.strip()]
            if ds:
                o["d"] = " ".join(ds)[:600]
        pkm = o.pop("_pkm", None)
        if pkm:
            ds = []
            for x in pkm:
                t = (((perks.get(str(x)) or {}).get("displayProperties") or {}).get("description") or "").strip()
                if t and t not in ds:
                    ds.append(t)
            base = (o.get("d") or "").strip()
            if ds:
                body = "\n".join(ds)
                o["d"] = (body + ("\n" + base if base and base not in body else ""))[:600]
    sets = {}
    for h, d in table("DestinyEquipableItemSetDefinition").items():
        sp = []
        for p in d.get("setPerks") or []:
            pd = (perks.get(str(p["sandboxPerkHash"])) or {}).get("displayProperties") or {}
            sp.append({"need": p["requiredSetCount"], "n": pd.get("name") or "",
                       "d": (pd.get("description") or "")[:400], "i": pd.get("icon")})
        sets[h] = {"n": d["displayProperties"].get("name") or "", "perks": sp}
    out["sets"] = sets
    return out


def _save(path, data, tries=10):
    """프로세스마다 다른 임시 파일에 쓰고 바꿔치기한다. 윈도우에서 다른 프로세스가 잡고 있으면 잠깐씩 다시 해 본다."""
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.1 * (i + 1))
    os.remove(tmp)
    return False


def _cleanup_old(log):
    """예전 형식의 슬림 매니페스트·버전 파일을 지운다 (형식마다 9MB 안팎이 쌓인다). 지금 형식보다 높은 번호는 건드리지 않는다."""
    try:
        names = os.listdir(DIR)
    except OSError:
        return
    gone = 0
    for f in names:
        m = _OLD_FILE.fullmatch(f)
        if m and int(m.group(1) or 0) < FORMAT:
            try:
                os.remove(os.path.join(DIR, f))
                gone += 1
            except OSError:
                pass
    if gone:
        log(f"[manifest] 예전 형식 파일 {gone}개 정리")


def load(force=False, log=print):
    """슬림 매니페스트를 돌려준다. 필요하면 내려받아 만든다."""
    global _cache
    with _lock:
        if _cache is not None and not force:
            return _cache
        os.makedirs(DIR, exist_ok=True)
        meta = {}
        if os.path.exists(VER):
            with open(VER, encoding="utf-8") as f:
                meta = json.load(f)
        remote = None
        try:
            m = bungie.platform("/Destiny2/Manifest/")
            remote = m["version"]
        except bungie.BungieError as e:
            if not os.path.exists(SLIM):
                raise
            log(f"[manifest] 버전 확인 실패({e.status}), 저장된 매니페스트 사용")
        gamedata.ensure_w2s(log)      # 워터마크 -> 시즌 번호 표 (7일마다 다시 받는다)
        if _cache is not None and (remote is None or _cache.get("version") == remote):
            _cache["w2s"] = gamedata.load_w2s()
            return _cache             # 버전이 그대로면 다시 읽지 않는다 (같은 매니페스트를 메모리에 두 벌 두지 않기 위해)
        if os.path.exists(SLIM) and meta.get("format") == FORMAT and (remote is None or meta.get("version") == remote):
            with open(SLIM, encoding="utf-8") as f:
                _cache = json.load(f)
        else:
            log("[manifest] 한국어 매니페스트 내려받는 중 (처음 한 번, 1분쯤)...")
            cp = m["jsonWorldComponentContentPaths"]
            _cache = _build(cp["ko"], cp.get("en"), log)
            if _save(SLIM, _cache) and _save(VER, {"version": remote, "format": FORMAT}):
                log(f"[manifest] 저장 완료: 아이템 {len(_cache['items'])}개")
            else:                     # 다른 프로세스가 파일을 잡고 있음: 이번에는 메모리의 것을 쓰고 다음에 켤 때 다시 확인한다
                log("[manifest] 다른 프로세스가 파일을 쓰는 중이라 저장하지 못함 (이번 실행은 그대로 진행)")
        if os.path.exists(SLIM):      # 지금 형식 파일이 자리 잡은 뒤에만 예전 것을 지운다
            _cleanup_old(log)
        _cache["version"] = remote or meta.get("version")
        _cache["w2s"] = gamedata.load_w2s()
        return _cache
