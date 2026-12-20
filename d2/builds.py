"""인기 빌드 카탈로그 (builds/catalog.json) 읽기 + 플레이어 인벤토리에 맞춘 분석.

카탈로그는 사람이 확인할 수 있게 영어 게임 이름과 출처 링크·날짜를 그대로 담는다.
화면에 보이는 이름은 모두 한국어 매니페스트에서 찾아 바꾼다 (찾지 못하면 영어 이름을 그대로 보여 주고 표시한다).
"""
import json, os, re, threading
from collections import OrderedDict
from . import advice, bungie, dimcheck, gamedata, judge, lightgg, sockets, usage
from .model import ARMOR_BUCKETS, WEAPON_BUCKETS, B_SUBCLASS, vrank

PATH = os.path.join(bungie.WEB, "builds", "catalog.json")
CLASS_NUM = {"titan": 0, "hunter": 1, "warlock": 2}
CLASS_KEY = {v: k for k, v in CLASS_NUM.items()}
# 빌드 모드: pve / crucible(시련의 장) / gambit(갬빗) / ironbanner(강철 깃발, 시련의 장 플레이리스트). 예전 카탈로그는 mode 가 없고 good 에 "PvP" 가 있으면 시련의 장으로 본다.
MODES = ("pve", "crucible", "gambit", "ironbanner")
MODE_NAME = {"pve": "PvE", "crucible": "시련의 장", "gambit": "갬빗", "ironbanner": "강철 깃발"}
PVP_MODES = ("crucible", "ironbanner")


def build_mode(b):
    m = (b.get("mode") or "").lower()
    if m in MODES:
        return m
    return "crucible" if any("PvP" in g for g in b.get("good") or []) else "pve"


def roll_mode(b):
    """위시리스트 목표 롤의 PvE/PvP 구분: 시련의 장·강철 깃발은 PvP. 갬빗은 대부분 PvE 처치라 PvE 롤을 쓴다."""
    return "PvP" if b.get("mode") in PVP_MODES else "PvE"


ELEMENT = {"arc": (2, "전기", "arc"), "solar": (3, "태양", "solar"), "void": (4, "공허", "void"),
           "stasis": (6, "시공", "stasis"), "strand": (7, "초월", "strand"), "prismatic": (0, "프리즘", "prism")}
# 확장팩 보유 여부: 프로필의 versionsOwned 비트
JOSA = (("으로", "로"), ("과", "와"), ("을", "를"), ("이", "가"), ("은", "는"))   # (받침 있음, 없음)
EXPANSION = {"final_shape": (1024, "최후의 형체(The Final Shape)"), "edge_of_fate": (2048, "운명의 경계(The Edge of Fate)"),
             "renegades": (4096, "Renegades")}
# 그 밖의 확장팩: 번지 데이터(상인 구매 조건, 레이드·던전 입장 조건)에 근거가 있을 때만 쓴다 (d2/gamedata.py 의 rq)
EXPANSION.update({k: (bit, gamedata.EXPANSION_KO[k]) for k, bit in gamedata.VERSION_BIT.items() if k not in EXPANSION})
EXOTIC = 6
NO_SOURCE = "획득처 정보 없음 — 게임 속 수집품에서 확인"
GOD = 5              # vrank: 위시리스트 갓롤

# 능력 칸: (카탈로그 키, 화면 이름, plug 분류에 반드시 있어야 하는 종류 낱말, 직업 표기가 붙는지)
PART_KINDS = (("super", "궁극기", "supers", True), ("class_ability", "직업 능력", "class_abilities", True),
              ("melee", "근접 공격", "melee", True), ("grenade", "수류탄", "grenades", False))
LOOP_KINDS = ("app", "list", "none")
# DIM 대조(tools/dim_verify.py) 항목 이름
VERIFY_LABEL = {"super": "궁극기", "class_ability": "직업 능력", "melee": "근접 공격", "grenade": "수류탄", "aspects": "상",
                "fragments": "조각", "exotics": "경이 방어구", "exotic_weapons": "경이 무기", "weapons": "무기",
                "mods.helmet": "개조 부품(헬멧)", "mods.arms": "개조 부품(건틀릿)", "mods.chest": "개조 부품(가슴)",
                "mods.legs": "개조 부품(다리)", "mods.class": "개조 부품(직업 아이템)", "artifact": "유물",
                "weapon_traits": "무기 특성"}
STATIC_MAX = 96      # 인벤토리와 무관한 빌드별 계산(파밍 카드·사용법·유물·세트)을 기억해 둘 빌드 수 (메모리: 빌드당 0.2~0.35MB.
                     # 직업 하나의 빌드가 90개 안팎이라 한 직업을 훑는 동안은 다시 계산하지 않는다)
EQUIV_SLOT_MAX = 4   # slots[].top[].equiv 에 싣는 비슷한 무기 수 (전체 목록은 cards 의 대체 그룹에 있다)

_lock = threading.Lock()
_raw = {"mtime": 0, "data": None}
_resolved = {"key": None, "data": None, "names": {}}
_static = {"key": None, "rows": OrderedDict()}


def _catalog():
    with _lock:
        try:
            mt = os.path.getmtime(PATH)
        except OSError:
            return {"builds": [], "updated": None}
        if _raw["data"] is None or _raw["mtime"] != mt:
            with open(PATH, encoding="utf-8") as f:
                _raw.update(mtime=mt, data=json.load(f))
        return _raw["data"]


def _index(M):
    """영어 이름(없으면 한국어 이름) -> [(해시, 정의)]"""
    ix = {}
    for h, d in M["items"].items():
        ix.setdefault((d.get("e") or d.get("n") or "").lower(), []).append((h, d))
    return ix


def resolved(M):
    """카탈로그의 영어 이름을 한국어 이름·아이콘으로 바꾼 빌드 목록 (매니페스트·카탈로그가 바뀔 때만 다시 만든다)."""
    cat = _catalog()
    key = (M.get("version"), _raw["mtime"])
    with _lock:
        if _resolved["key"] == key:
            return _resolved["data"]
    ix = _index(M)

    def item(en, cls=None, kind=None):
        """kind: 'armor' | 'weapon' | 'trait' | plugCategory 에 들어 있어야 할 낱말"""
        best, hits = None, []
        for h, d in ix.get((en or "").lower(), ()):
            pc = d.get("pc") or ""
            if kind == "armor" and not (d["it"] == 2 and d["tt"] == EXOTIC and d.get("c") == cls):
                continue
            if kind == "weapon" and d["it"] != 3:
                continue
            if kind == "trait" and (pc != "frames" or d["tt"] == 3):
                continue
            if kind and kind not in ("armor", "weapon", "trait"):
                if not all(part in pc for part in kind.split("+")):
                    continue
            hits.append((h, d))
            if best is None or (d.get("src") and not best[1].get("src")):
                best = (h, d)
        if not best:
            return {"en": en, "n": en, "miss": 1}
        h, d = best
        o = {"en": en, "n": d["n"], "i": d.get("i"), "h": int(h)}
        if d.get("d"):
            o["d"] = d["d"][:400]
        src = d.get("src") or next((x.get("src") for _, x in ix.get(en.lower(), ()) if x.get("src")), None)
        if src:
            o["src"] = src
        if kind in ("armor", "weapon"):
            # 같은 이름의 판본(재출시판)을 모두 본다: 획득처 문구와 위시리스트는 판본마다 다르다
            o["hs"] = [int(x) for x, _ in hits]
            o["srcs"] = _sources(x for _, x in hits)
            o["exo"] = d["tt"] == EXOTIC
            # 필요한 확장팩: 카탈로그의 item_requires 가 먼저, 없으면 매니페스트 근거(rq). 근거가 없으면 잠겼다고 하지 않는다
            rq = gamedata.req_of([x for _, x in hits])
            req = item_req.get(en) or (rq[0] if rq and rq[0] in EXPANSION else None)
            if req:
                o["req"] = req
            if item_req.get(en):
                o["reqc"] = 1
        return o

    def mod_item(en):
        """방어구 개조 부품: plug 분류가 enhancements.* 인 것을 먼저 찾고, 없으면 이름만으로."""
        x = item(en, kind="enhancements")
        return item(en) if x.get("miss") else x

    def ko_text(text):
        """문장 안의 {영어 이름} 을 한국어 매니페스트 이름으로 바꾸고, 바로 뒤 조사를 받침에 맞춘다."""
        def sub(m):
            hits = ix.get(m.group(1).lower())
            name = hits[0][1]["n"] if hits else m.group(1)
            josa = m.group(2) or ""
            last = ord(name[-1]) - 0xAC00 if name else -1
            if josa and 0 <= last < 11172:
                jong = last % 28
                for with_, without in JOSA:
                    if josa in (with_, without):
                        josa = without if jong == 0 or (with_ == "으로" and jong == 8) else with_
                        break
            return name + josa
        return re.sub(r"\{([^{}]+)\}(?:(으로|로|과|와|을|를|이|가|은|는)(?![가-힣]))?", sub, text or "")

    def ko_name(en):
        hits = ix.get(str(en).lower())
        return hits[0][1]["n"] if hits else str(en)

    def dim_view(v):
        """카탈로그 verify.dim (tools/dim_verify.py 가 적은 DIM 로드아웃 대조 결과) -> 화면용 요약. 이름은 한국어로."""
        if not isinstance(v, dict):
            return None
        lab = lambda k: VERIFY_LABEL.get(k, str(k))
        diff = lambda x: [{"k": d.get("k"), "label": lab(d.get("k")), "catalog": [ko_name(n) for n in d.get("catalog") or []],
                           "dim": [ko_name(n) for n in d.get("dim") or []]} for d in x.get("diff") or [] if isinstance(d, dict)]
        return {"date": v.get("date"), "url": v.get("url"), "ok": [lab(k) for k in v.get("ok") or []], "diff": diff(v),
                "na": [lab(k) for k in v.get("na") or []], "notes": [str(n) for n in v.get("notes") or []],
                "more": [{"url": m.get("url"), "ok": len(m.get("ok") or []), "diff": [lab(d.get("k")) for d in m.get("diff") or []
                                                                                    if isinstance(d, dict)]}
                         for m in v.get("more") or [] if isinstance(m, dict)]}

    out = []
    item_req = {}
    for b in cat.get("builds", []):
        cls = CLASS_NUM.get(b.get("class"))
        el = ELEMENT.get(b.get("element"))
        if cls is None or not el:
            continue
        ck, ek = b["class"], el[2]
        item_req = dict(cat.get("item_requires") or {}, **(b.get("item_requires") or {}))
        r = {k: b.get(k) for k in ("id", "element", "good", "sources", "verified")}
        r["mode"] = build_mode(b)
        r["old"] = bool(b.get("old"))
        r["dim"] = [str(u)[:4000] for u in b.get("dim") or [] if isinstance(u, str)]
        r["unverified"] = [ko_text(x) for x in b.get("unverified") or []]
        r["stats_note"] = ko_text(b.get("stats_note"))
        r["partial"] = bool(b.get("partial"))
        r["artSrc"], r["setSrc"] = b.get("artifact"), b.get("set")     # 출처 작성자의 유물 구성·방어구 세트 (있을 때만)
        # 신뢰도 표시 재료 (tools/catalog_fix.py, tools/dim_verify.py 가 적는다). issues 의 msg 는 이미 한국어 문장이다
        # moved: 도구가 종류에 맞는 칸으로 옮긴 구성 요소(영어 이름) — 화면이 그 항목에 '앱이 칸을 옮김'을 붙인다
        r["issues"] = [dict({"k": str(x.get("k") or ""), "msg": str(x.get("msg") or "")},
                            **({"moved": [str(n) for n in x["moved"]]} if isinstance(x.get("moved"), list) and x["moved"] else {}))
                       for x in b.get("issues") or [] if isinstance(x, dict) and x.get("msg")]
        r["prov"] = {k: v for k, v in (b.get("prov") or {}).items() if isinstance(v, str)} if isinstance(b.get("prov"), dict) else {}
        r["loop_kind"] = b.get("loop_kind") if b.get("loop_kind") in LOOP_KINDS else None
        r["loop_src"] = b.get("loop_src") if isinstance(b.get("loop_src"), str) else None
        r["verify"] = dim_view((b.get("verify") or {}).get("dim")) if isinstance(b.get("verify"), dict) else None
        r["weapon_traits"] = b.get("weapon_traits") if isinstance(b.get("weapon_traits"), dict) else {}   # {무기 영어 이름: [특성 영어 이름]}
        for k in ("name", "summary", "loop"):
            r[k] = ko_text(b.get(k))
        mods = b.get("mods") or {}
        r["mods"] = [{"slot": label, "b": bk, "list": [mod_item(x)["n"] for x in mods.get(key) or []],
                      "items": [{k: v for k, v in mod_item(x).items() if k in ("n", "i", "d", "h", "miss")}
                                for x in mods.get(key) or []]}
                     for (key, label), bk in zip((("helmet", "헬멧"), ("arms", "건틀릿"), ("chest", "가슴"), ("legs", "다리"),
                                                  ("class", "직업 아이템")), ARMOR_BUCKETS)
                     if mods.get(key)]
        r["cls"] = cls
        r["elementName"] = el[1]
        r["requires"] = b.get("requires") or []
        r["stats"] = [k for k in (b.get("stats") or []) if k in judge.STAT_KEYS]
        r["w"] = judge.priority_weights(r["stats"])
        r["exotics"] = [dict(item(x["en"], cls, "armor"), note=x.get("note"), get=x.get("get"))
                        for x in b.get("exotics") or []]
        r["exoticWeapons"] = [item(x, kind="weapon") for x in b.get("exotic_weapons") or []]
        r["weapons"] = [item(x, kind="weapon") for x in b.get("weapons") or []]
        r["traits"] = [item(x, kind="trait") for x in b.get("traits") or []]
        parts = []
        for kind, label, word, by_class in PART_KINDS:
            if b.get(kind):
                x = item(b[kind], kind=f"{ck}+{ek}+{word}" if by_class else f"{ek}+{word}")
                if x.get("miss") and by_class:
                    # 직업 표기가 없는 분류일 수 있다. 종류 낱말은 반드시 맞아야 한다: 속성 이름만으로 다시 찾으면
                    # 상·다른 능력이 이 칸에 들어온다 (카탈로그 감사에서 6개 빌드). 못 찾으면 못 찾았다고 표시한다
                    x = item(b[kind], kind=f"{ek}+{word}")
                parts.append(dict(x, kind=kind, label=label))
        # 시공 하위 직업은 상·조각의 분류 이름이 다르다 (totems, trinkets) -> 원소 이름만으로 다시 찾는다
        for x in b.get("aspects") or []:
            y = item(x, kind=f"{ck}+{ek}+aspects")
            parts.append(dict(item(x, kind=f"{ck}+{ek}") if y.get("miss") else y, kind="aspect", label="상"))
        for x in b.get("fragments") or []:
            y = item(x, kind=f"{ek}+fragments")
            parts.append(dict(item(x, kind=f"shared+{ek}") if y.get("miss") else y, kind="fragment", label="조각"))
        for x in parts:
            need = (b.get("part_requires") or {}).get(x["en"])
            if need:
                x["req"] = need
        r["parts"] = parts
        out.append(r)
    data = {"updated": cat.get("updated"), "note": cat.get("note"), "builds": out}
    names = {}                        # (아이템 종류, 한국어 이름) -> [해시]  (도감 상세에서 같은 이름의 판본을 찾는다)
    for h, d in M["items"].items():
        if d.get("it") in (2, 3) and d.get("n"):
            names.setdefault((d["it"], d["n"]), []).append(int(h))
    with _lock:
        _resolved.update(key=key, data=data, names=names)
    return data


# ---------------------------------------------------------------- 인벤토리와 무관한 빌드별 계산 (메모)
def _usage_mtime():
    try:
        return os.path.getmtime(usage.BUILD_PATH)
    except OSError:
        return None


def static(b, M):
    """빌드 하나의 메모 칸. 매니페스트·카탈로그가 바뀌면 전부 비우고, 최근에 본 STATIC_MAX 개 빌드만 둔다.

    칸에 넣어 둔 값은 여러 요청이 함께 쓴다 -> 받은 쪽에서 고치면 안 된다 (덧붙일 것이 있으면 복사해서).
    """
    key = (M.get("version"), id(M["items"]), _raw["mtime"], gamedata.w2s_key(M))
    with _lock:
        if _static["key"] != key:
            _static["key"] = key
            _static["rows"].clear()
        rows = _static["rows"]
        row = rows.get(b["id"])
        if row is None or row["b"] is not b:
            row = rows[b["id"]] = {"b": b}
        rows.move_to_end(b["id"])
        while len(rows) > STATIC_MAX:
            rows.popitem(last=False)
        return row


def _memo(row, name, make):
    if name not in row:
        row[name] = make()
    return row[name]


def feats_of(b, M):
    return _memo(static(b, M), "feats", lambda: advice.features(b, M))


def set_wants_of(b, M):
    return _memo(static(b, M), "wants", lambda: advice.set_wants(b, M, feats_of(b, M)))


def artifact_of(b, M, cur=None):
    """유물 추천. 지금 낀 유물(cur)과의 비교가 없는 기본 결과는 기억해 둔다 (analyze 와 socket_wants 가 같이 쓴다)."""
    if not M.get("artifacts"):
        return None
    if cur and cur.get("h"):
        return advice.artifact(b, M, feats_of(b, M), cur, b["mode"])
    return _memo(static(b, M), "art", lambda: advice.artifact(b, M, feats_of(b, M), None, b["mode"]))


def cards_of(b, M, wl):
    """무기 파밍 카드 (farmcard.cards). 빌드·매니페스트·위시리스트·사용 통계 파일에만 달려 있어 기억해 둔다."""
    return _cards_row(b, M, wl)[1]          # farmcard·howto 가 이 모듈을 쓰므로 _cards_row 안에서 들여온다


def _cards_row(b, M, wl):
    from . import farmcard
    row = static(b, M)
    key = (id(wl), getattr(wl, "loaded_at", None), _usage_mtime(), lightgg.mtime())
    hit = row.get("cards")
    if hit is None or hit[0] != key:
        targets = {}
        cards = farmcard.cards(b, M, wl, feats_of(b, M), catalog=resolved(M)["builds"], targets=targets)
        hit = row["cards"] = (key, cards, targets)
    return hit


def targets_of(b, M, wl):
    """보유 판정용 목표 조합 {표시 판본 해시: [((3열, 4열), "shown"|"tied")]} (cards_of 와 함께 기억한다. 응답에는 싣지 않는다)."""
    return _cards_row(b, M, wl)[2]


def howto_of(b, M):
    """사용법 구조 (howto.build). 스냅샷과 무관하다 (장착 여부는 parts[].on 에 따로 있다)."""
    from . import howto
    return _memo(static(b, M), "howto", lambda: howto.build(b, M))


def trust(b, M):
    """신뢰도 표시 재료: 무엇을 공략(출처)이 정했고 무엇을 앱이 골랐는지. 점수 하나로 합치지 않는다.

    by_guide: 출처가 정한 항목 / by_app: 앱이 규칙으로 고르거나 쓴 항목 / by_unknown: 출처가 적었는지 앱이 채웠는지 기록이 없는 항목 /
    by_data: 제3의 자료(위시리스트 추천 메모, 실사용 통계)에서 온 항목.
    """
    prov = b.get("prov") or {}
    guide, app, unknown = [], [], []
    data = ["목표 조합(위시리스트 추천 메모)", "실사용 통계 무기"]
    issues = b.get("issues") or []
    # 주 출처가 공략이 아니라 실사용 집계인 빌드(prov.comp/weapons/exotics — tools/catalog_fix.py)는 '공략 지정'이라고 하지 않는다
    if b["exotics"]:
        if prov.get("exotics") == "usage":
            data.insert(0, "경이 방어구(실사용 집계의 조합)")
        else:
            guide.append("경이 방어구")
    if b["parts"]:
        if prov.get("comp") == "app":
            app.append("하위 직업 구성(실사용 집계로 앱이 조립)")
        elif any(x.get("k") == "ability_kind" for x in issues):
            guide.append("하위 직업 구성(일부는 앱이 칸을 옮김)")
        else:
            guide.append("하위 직업 구성")
    weap_app = prov.get("weapons") == "app"
    if b["exoticWeapons"] or b["weapons"]:
        (app if weap_app else guide).append("무기(실사용 집계에서 앱이 고름)" if weap_app else "무기")
    if b["traits"] or b.get("weapon_traits"):
        (app if weap_app else guide).append("무기 특성(실사용 집계에서 앱이 고름)" if weap_app else "무기 특성")
    if b["mods"]:
        {"source": guide, "app": app}.get(prov.get("mods"), unknown).append(
            "방어구 개조 부품(앱이 조합)" if prov.get("mods") == "app" else "방어구 개조 부품")
    if b["stats"]:
        s = prov.get("stats")
        {"source": guide, "app": app, "estimate": app}.get(s, unknown).append(
            {"app": "능력치 우선순위(앱이 정함)", "estimate": "능력치 우선순위(추정)"}.get(s, "능력치 우선순위"))
    if prov.get("mode") == "app":
        app.append("용도 분류(앱이 정함)")
    art = artifact_of(b, M)
    art_src = bool(art and art["list"] and art["list"][0].get("src"))
    # 카탈로그에는 유물이 없는데 출처 작성자의 DIM 로드아웃에는 있다 (tools/dim_verify.py 의 대조 기록): '출처에 유물 없음'이 아니다
    art_dim = not art_src and any(x.get("k") == "artifact" and not x.get("catalog") and x.get("dim")
                                  for x in (b.get("verify") or {}).get("diff") or [])
    if art_src:
        guide.append("유물")
        if prov.get("artifact") == "mixed":
            app.append("유물 일부 칸(앱이 바꿈)")
    elif art:
        app.append("유물(자동 추천 · 출처 DIM 로드아웃의 유물은 옮기지 않음)" if art_dim else "유물(자동 추천)")
    wants = set_wants_of(b, M) if M.get("sets") else []
    if any(w.get("src") for w in wants):
        guide.append("방어구 세트")
    if any(not w.get("src") for w in wants):
        app.append("방어구 세트(자동 추천)")
    kind = howto_of(b, M).get("kind")
    creator = b.get("loop_src") == "creator" or bool(howto_of(b, M).get("creator"))
    if kind == "app":       # 제작자 메모도 원문이 아니라 앱이 한국어로 간추린 글이다 -> 어느 쪽이든 앱이 쓴 글
        app.append("사용법(제작자 메모를 앱이 요약)" if creator else "사용법 글(앱이 정리)")
    app += ["비슷한 무기·대체 무기 후보", "무기 개조 부품·기원 특성"]
    return {"sources": b.get("sources") or [], "verified": b.get("verified"), "old": b["old"], "partial": b["partial"],
            "issues": issues, "prov": prov, "by_guide": guide, "by_app": app, "by_unknown": unknown,
            "by_data": data, "dim": b.get("verify"),
            "loop_kind": kind, "loop_src": "creator" if creator else None, "art_src": art_src, "art_dim": art_dim}


def static_view(b, M, wl):
    """캐릭터·인벤토리가 없어도 보여 줄 수 있는 것: 무기 파밍 카드, 사용법, 신뢰도."""
    return {"cards": cards_of(b, M, wl), "howto": howto_of(b, M), "trust": _memo(static(b, M), "trust", lambda: trust(b, M))}


def _sources(defs):
    """정의들의 획득처 문구 (겹치는 것, '무작위 특성' 안내문은 뺀다. '출처: ' 머리말도 뗀다)."""
    out = []
    for d in defs:
        s = (d.get("src") or "").strip()
        if not s or s.startswith("무작위 특성"):
            continue
        s = re.sub(r"^출처:\s*", "", s)
        if s not in out:
            out.append(s)
    return out


def _lacks(key, ver):
    """보유하지 않은 확장팩이면 그 이름, 아니면 None. 모르는 키는 요구 사항이 없는 것으로 본다."""
    bit, name = EXPANSION.get(key, (0, key))
    return name if bit and not ver & bit else None


def _subclasses(snap, M, cid):
    """그 캐릭터가 가진 하위 직업 아이템: [(아이템, 정의)]"""
    out = []
    for it in snap["items"].values():
        if it["b"] == B_SUBCLASS and it["loc"] == cid:
            d = M["items"].get(str(it["h"]))
            if d:
                out.append((it, d))
    return out


def _sub_for(build, subs):
    enum = ELEMENT[build["element"]][0]
    for it, d in subs:
        if build["element"] == "prismatic":
            if (d.get("e") or "").lower().startswith("prismatic"):
                return it
        elif d.get("dm") == enum:
            return it
    return None


def locks(build, snap, M, cid):
    """이 캐릭터가 이 빌드를 못 쓰는 이유 목록 (쓸 수 있으면 빈 목록)."""
    out = []
    if not cid:
        return ["이 직업 캐릭터가 없음"]
    ver = snap.get("ver") or 0
    for key in build["requires"]:
        name = _lacks(key, ver)
        if name:
            out.append(f"확장팩 {name} 미보유")
    if not snap.get("public") and not _sub_for(build, _subclasses(snap, M, cid)):
        out.append(f"이 캐릭터에 {build['elementName']} 하위 직업이 없음")
    return out


def socket_wants(build_id, snap, M, cid, guard=False):
    """빌드 장착의 소켓 적용에 쓸 목표: 부위별 개조 부품 이름, 하위 직업 구성, 대상 하위 직업 아이템, 추천 1위 유물(art).

    guard: 게임 내 로드아웃에 저장된 방어구의 개조 부품은 바꾸지 않는다 (sockets.guarded).

    이 캐릭터 직업의 빌드가 아니거나 잠긴 빌드면 None. 한국어 이름을 못 찾은 구성(miss)은 뺀다.
    """
    b = next((x for x in resolved(M)["builds"] if x["id"] == build_id), None)
    if not b or (snap["chars"].get(cid) or {}).get("cls") != b["cls"] or locks(b, snap, M, cid):
        return None
    ver = snap.get("ver") or 0
    parts = []
    for p in b["parts"]:
        if p.get("miss"):
            continue
        x = {"kind": p["kind"], "n": p["n"], "h": p.get("h")}
        lacks = _lacks(p.get("req"), ver)
        if lacks:
            x["lock"] = f"확장팩 {lacks} 필요"
        parts.append(x)
    sub = _sub_for(b, _subclasses(snap, M, cid))
    return {"mods": {m["b"]: list(m["list"]) for m in b["mods"]}, "parts": parts, "sub": sub["id"] if sub else None,
            "art": sockets.artifact_want(artifact_of(b, M)), "guard": bool(guard)}


def char_for(snap, cls, prefer=None):
    if prefer and (snap["chars"].get(prefer) or {}).get("cls") == cls:
        return prefer
    return next((c for c in snap["order"] if snap["chars"][c]["cls"] == cls), None)


def moba_favs(b):
    """mobalytics 출처의 즐겨찾기 수 중 가장 큰 것 (mobalytics 출처가 없으면 None)."""
    return max([s.get("favorites") or 0 for s in b.get("sources") or [] if s.get("kind") == "mobalytics"], default=None)


def listing(snap, M, cid):
    """캐릭터 직업의 빌드 목록 (잠금 사유 포함). 다른 직업 빌드는 접어서 볼 수 있게 같이 보낸다.

    xw: 경이 무기 [{"n","i","owned"}] (공략이 적은 순서. 빌드 목록의 '경이 무기별 묶음'은 첫째를 기준으로 묶는다).
    """
    data = resolved(M)
    xw_owned = set()                      # 이 플레이어가 가진 경이 무기 이름 (판본 표시를 뗀 이름)
    for it in snap["items"].values():
        d = M["items"].get(str(it.get("h")))
        if d and d.get("it") == 3 and d.get("tt") == EXOTIC:
            xw_owned.add(usage.base_name(d.get("n")))
    out = []
    for b in data["builds"]:
        c = cid if (snap["chars"].get(cid) or {}).get("cls") == b["cls"] else char_for(snap, b["cls"])
        owned = _owned_exotics(snap, M, b)
        out.append({"id": b["id"], "name": b["name"], "cls": b["cls"], "element": b["element"], "mode": b["mode"], "old": b["old"],
                    "elementName": b["elementName"], "summary": b["summary"], "good": b["good"],
                    "stats": b["stats"], "cid": c, "locks": locks(b, snap, M, c), "partial": b["partial"],
                    "warn": len(b.get("issues") or []),
                    "exotics": [{"n": x["n"], "i": x.get("i"), "owned": x["n"] in owned} for x in b["exotics"]],
                    "xw": [{"n": x["n"], "i": x.get("i"), "owned": usage.base_name(x["n"]) in xw_owned}
                           for x in b["exoticWeapons"] if not x.get("miss")],
                    "sources": len(b.get("sources") or []),
                    "srcKind": ((b.get("sources") or [{}])[0] or {}).get("kind"),
                    "moba": moba_favs(b),
                    "date": max([s.get("date") or "" for s in b.get("sources") or []], default="") or None})
    return {"updated": data["updated"], "note": data["note"], "builds": out}


def _owned_exotics(snap, M, build):
    names = {x["n"] for x in build["exotics"]}
    have = set()
    for it in snap["items"].values():
        d = M["items"].get(str(it["h"]))
        if d and d["it"] == 2 and d["tt"] == EXOTIC and d["n"] in names:
            have.add(d["n"])
    return have


def profiles(snap, M, cid, w_user):
    """방어구 판정에 쓰는 프로필: 내 설정 + 이 캐릭터가 쓸 수 있는 카탈로그 빌드."""
    cls = (snap["chars"].get(cid) or {}).get("cls")
    out = [{"id": "user", "name": "내 설정", "w": w_user, "ex": ()}]
    for b in resolved(M)["builds"]:
        if b["cls"] != cls or not any(b["w"]) or locks(b, snap, M, cid):
            continue
        out.append({"id": b["id"], "name": b["name"], "w": b["w"], "ex": {x["n"] for x in b["exotics"]}})
    return out


def weapon_names(M, cls):
    """카탈로그 빌드가 이름으로 추천하는 무기 (주입 재료에서 빼기 위해)."""
    names = set()
    for b in resolved(M)["builds"]:
        if b["cls"] == cls:
            names.update(x["n"] for x in b["weapons"] + b["exoticWeapons"])
    return names


def _el_dm(build, M):
    """빌드 속성의 피해 유형 해시 (프리즘은 None)."""
    enum = ELEMENT[build["element"]][0]
    return next((int(h) for h, d in M["damage"].items() if d.get("e") == enum), None)


def _copy_key(it):
    """같은 무기의 사본 순서: 판정, 롤 점수(티어·강화·걸작·기원 특성 포함), 전투력."""
    return (-vrank(it["v"]), -it.get("qs", 0), -it.get("pw", 0), it["id"])


PW_GAP = 50   # 후보 중 최고 전투력보다 이만큼 넘게 낮으면 (주입 전엔 못 쓰므로) 뒤로 민다


def _sub_key(it, want, floor=0):
    """대체 무기 순서: 전투력이 쓸 만한가(최고 - PW_GAP 이상) > 속성 일치(분해 판정이면 인정하지 않는다) > 판정 > 전투력."""
    return (it.get("pw", 0) >= floor, it.get("dm") in want and it["v"]["g"] != "trash", vrank(it["v"]), it.get("qs", 0),
            it.get("pw", 0), it["id"])


def _floor(rows):
    return max((r[0].get("pw", 0) for r in rows), default=0) - PW_GAP


def pick_sub(rows, lack, el_dm=None):
    """쓸 수 없는 최고점(lack, 앞에서부터)을 대신할 보유 무기 하나.

    rows: [(아이템, 정의)] 후보. 같은 종류(매니페스트 무기 종류)를 먼저 찾고, 없으면 같은 탄약의 후보 중 가장 좋은 것.
    돌려주는 값: ((아이템, 정의), 대신하는 최고점, 같은 종류인지) 또는 None
    """
    for t in lack:
        same = [r for r in rows if r[1].get("st") == t["st"]]
        if same:
            want = {t["dm"], el_dm} - {None}
            f = _floor(same)
            return max(same, key=lambda r: _sub_key(r[0], want, f)), t, True
    if not rows or not lack:
        return None
    t = lack[0]
    want = {t["dm"], el_dm} - {None}
    rows = [r for r in rows if r[1].get("a") == t["a"]] or rows
    f = _floor(rows)
    return max(rows, key=lambda r: _sub_key(r[0], want, f)), t, False


def key_perks(x_hash, b, M, wl=None, mode=None):
    """출처 추천 무기의 핵심 특성 이름: 빌드 특성 중 그 무기 3·4열에 나오는 것, 없으면 위시리스트 1위 조합."""
    d = M["items"].get(str(x_hash)) or {}
    pool = advice._trait_names(d, M)
    keys = [t["n"] for t in b.get("traits") or [] if not t.get("miss") and t["n"] in pool]
    if not keys and wl:
        rolls = wl.top_rolls(x_hash, mode, 1)
        if rolls:
            keys = [(M["items"].get(str(h)) or {}).get("n") for h in rolls[0]["pair"]]
    return [k for k in keys if k]


def weapon_advice(d, M, feats, plugged=None):
    """무기 하나의 개조 부품·기원 특성 추천 (화면용)."""
    out = {"mod": advice.weapon_mod(d, M)}
    org = advice.origin_advice(d, M, feats, plugged)
    if org and (org["others"] or plugged):
        out["origin"] = {"best": org["best"], "others": [{"h": o["h"], "n": o["n"], "i": o["i"], "score": o["score"]}
                                                         for o in org["others"][:3]], "why": org["why"]}
    return out


def weapon_slots(b, snap, M, cid, fit=(), wl=None, feats=None, cards=None):
    """무기 슬롯별 '최고점'(출처가 추천한 무기)과 '내 보유 대체'(이 앱이 보유 장비에서 고른 것).

    b: resolved() 의 빌드. fit: analyze() 의 슬롯별 어울리는 무기 후보 (출처가 무기를 정하지 않은 슬롯에서만 쓴다).
    - 최고점은 매니페스트의 슬롯에 놓는다. 보유했으면 쓸 수 있고, 없으면 미보유 또는 잠김(확장팩 필요).
    - 경이 무기는 1개: 출처 경이 중 보유한 첫 번째. 하나도 없으면 같은 종류의 보유 경이(속성 일치 > 같은 슬롯 > 전투력)로
      대체하되, 출처가 추천한 전설을 보유한 슬롯은 건드리지 않는다. 그것도 없으면 전설만 쓴다.
    - 나머지 슬롯: 출처 전설 중 보유한 첫 번째. 없으면 같은 종류의 보유 전설(속성 일치 > 판정 > 전투력),
      같은 종류가 없으면 그 슬롯에서 가장 좋은 전설.
    cards: analyze 가 넘기는 무기 파밍 카드. 주면 핵심 특성(keys)과 비슷한 무기(equiv)를 카드의 표시 판본·1순위 목표 조합으로 맞춘다.
    """
    items = M["items"]
    ver = snap.get("ver") or 0
    light = (snap["chars"].get(cid) or {}).get("light") or 0
    el_dm = _el_dm(b, M)
    dm_name = lambda h: (M["damage"].get(str(h)) or {}).get("n") or "속성 없음"
    slot_name = lambda bk: (M.get("buckets") or {}).get(str(bk)) or "다른 슬롯"
    pool = {bk: [] for bk in WEAPON_BUCKETS}
    by_name = {}
    for it in snap["items"].values():
        d = items.get(str(it["h"]))
        if d and d["it"] == 3 and it["b"] in pool and "v" in it:
            pool[it["b"]].append((it, d))
            by_name.setdefault(usage.own_key(d), []).append(it)      # 보유 묶음: 파밍 카드(farmcard.attach_owned)와 같은 키

    tops, seen = [], set()
    for x in b["exoticWeapons"] + b["weapons"]:
        d = items.get(str(x.get("h")))
        if x.get("miss") or not d or x["n"] in seen:
            continue
        seen.add(x["n"])
        copies = sorted(by_name.get(usage.own_key(d), []), key=_copy_key)
        t = {"n": x["n"], "i": x.get("i"), "h": x["h"], "exo": d["tt"] == EXOTIC, "t": d.get("t") or "",
             "dm": d.get("dm"), "st": d.get("st"), "a": d.get("a"),
             "b": copies[0]["b"] if copies else d.get("b"), "owned": [it["id"] for it in copies]}
        if t["b"] not in pool:
            continue
        lacks = None if copies else _lacks(x.get("req"), ver)
        if lacks:
            t["lock"] = f"확장팩 {lacks} 필요"
        tops.append(t)

    # 출처 추천 전설의 지금 동등 무기 (같은 종류·탄약 + 속성·프레임·핵심 특성). 보유한 것은 대체 후보가 된다
    mode = roll_mode(b)
    owned_names = set(by_name)
    for t in tops:
        if t["exo"]:
            continue
        w = _card_weapon(cards, t["n"])
        if w:                                   # 카드와 같은 계산: 표시 판본의 1순위 목표 조합
            from . import farmcard
            keys, top_def = farmcard.keys(w), items.get(str(w["h"])) or items.get(str(t["h"]))
        else:
            keys, top_def = key_perks(t["h"], b, M, wl, mode), items.get(str(t["h"]))
        t["keys"] = keys
        rows = advice.equivalents(top_def, M, keys, owned_names, ver, EQUIV_SLOT_MAX, bucket=t["b"])
        t["equiv"] = [{k: v for k, v in e.items() if k not in ("hs", "cols", "a", "b")} for e in rows]
        for e in t["equiv"]:
            if e["owned"]:
                e["ids"] = [it["id"] for it in sorted(by_name.get(usage.own_key(e), []), key=_copy_key)]   # 전설 사본만 (같은 이름의 경이는 다른 묶음)

    exos = [t for t in tops if t["exo"]]
    legs = {}                              # 슬롯 -> 출처 전설 중 보유한 첫 번째
    for t in tops:
        if not t["exo"] and t["owned"]:
            legs.setdefault(t["b"], t)
    exo_top = next((t for t in exos if t["owned"]), None)
    exo_sub = None                         # (아이템, 정의, 대신하는 최고점)
    if not exo_top:
        for t in exos:
            want = {t["dm"], el_dm} - {None}
            cands = [r for bk in WEAPON_BUCKETS if bk not in legs for r in pool[bk]
                     if r[1]["tt"] == EXOTIC and r[1].get("st") == t["st"]]
            if cands:
                it, d = max(cands, key=lambda r: (r[0].get("dm") in want, r[0]["b"] == t["b"], r[0].get("pw", 0), r[0]["id"]))
                exo_sub = (it, d, t)
                break
    exo_used = bool(exo_top or exo_sub)

    def entry(it, d, t, same):
        want = {t["dm"], el_dm} - {None}
        kind = d.get("t") or "무기"
        why = [f"{t['n']} 자리 — " + (f"같은 종류({kind})" if same else f"같은 종류 보유 없음, 이 슬롯의 {kind}")]
        if want:
            why.append(f"{dm_name(it.get('dm'))} 속성 일치" if it.get("dm") in want else f"속성 다름({dm_name(it.get('dm'))})")
        why.append(it["v"]["r"][0])
        if it.get("pw", 0) < light - 40:
            why.append(f"전투력 {it.get('pw', 0)}, 주입 필요")
        if d["tt"] == EXOTIC:
            why.append("경이 무기 (1개 제한)")
        return {"id": it["id"], "exo": d["tt"] == EXOTIC, "for": t["n"], "why": why}

    slots = []
    for bk in WEAPON_BUCKETS:
        mine = [t for t in tops if t["b"] == bk]
        slot = {"b": bk, "top": mine, "subs": [], "pick": None, "src": None}
        if exo_top and exo_top["b"] == bk:
            slot.update(pick=exo_top["owned"][0], src="top")
        elif exo_sub and exo_sub[0]["b"] == bk:
            slot.update(pick=exo_sub[0]["id"], src="sub")
        elif bk in legs:
            slot.update(pick=legs[bk]["owned"][0], src="top")
        elif mine and _owned_equiv(mine, snap, bk):
            t, e, iid = _owned_equiv(mine, snap, bk)
            it = snap["items"][iid]
            slot.update(pick=it["id"], src="sub")
            why = [f"{t['n']} 자리 — 비슷한 무기 ({e['match']})", it["v"]["r"][0]]
            if it.get("pw", 0) < light - 40:
                why.append(f"전투력 {it.get('pw', 0)}, 주입 필요")
            slot["subs"].append({"id": it["id"], "exo": False, "for": t["n"], "why": why, "equiv": 1})
        elif mine:
            sub = pick_sub([r for r in pool[bk] if r[1]["tt"] != EXOTIC], sorted(mine, key=lambda t: t["exo"]), el_dm)
            if sub:
                (it, d), t, same = sub
                slot.update(pick=it["id"], src="sub")
                slot["subs"].append(entry(it, d, t, same))
            else:
                slot["note"] = "이 슬롯에 보유한 전설 무기 없음"
        else:
            # 출처가 이 슬롯 무기를 정하지 않았다: 빌드 특성·속성에 맞는 보유 무기 (기존 분석 결과)
            cands = next((f["top"] for f in fit if f["b"] == bk), ())
            c = next((c for c in cands if not c["exo"] or not (exos or exo_used)), None)
            if c:
                slot.update(pick=c["id"], src="fit")
                exo_used = exo_used or c["exo"]
        slots.append(slot)

    if exo_sub:
        it, d, t = exo_sub
        e = entry(it, d, t, True)
        for slot in slots:
            if slot["b"] == it["b"]:
                slot["subs"].insert(0, e)
            elif slot["b"] == t["b"]:         # 대체 경이가 다른 슬롯에 들어간다
                slot["subs"].insert(0, dict(e, slot=it["b"], why=e["why"] + [f"{slot_name(it['b'])} 슬롯에 장착"]))
    # 개조 부품·기원 특성 추천: 최고점(정의 기준)과 고른 무기(내 사본 기준)
    for slot in slots:
        adv = {}
        for t in slot["top"]:
            adv[str(t["h"])] = weapon_advice(items.get(str(t["h"])), M, feats)
        for i in [slot["pick"]] + [u["id"] for u in slot["subs"]]:
            it = snap["items"].get(i) if i else None
            if it:
                orig = next((([ph] + list(opts)) for cat, ph, opts in it.get("sk") or []
                             if (items.get(str(ph)) or {}).get("pc") == "origins"), None)
                a = weapon_advice(items.get(str(it["h"])), M, feats, orig)
                if orig and a.get("origin"):
                    a["origin"]["on"] = a["origin"]["best"]["h"] == orig[0] or \
                        (items.get(str(orig[0])) or {}).get("n") == a["origin"]["best"]["n"]
                adv["i" + i] = a
        slot["adv"] = adv
    for slot in slots:
        for t in slot["top"]:
            if t["owned"] and t["owned"][0] == slot["pick"]:
                t["use"] = 1
            elif t["exo"] and t["owned"] and exo_top:
                t["note"] = f"경이 무기는 1개만 장착 — 이 조합은 {exo_top['n']} 사용"
        # 전투력이 가장 높은 보유 무기 (고른 것과 다를 때만)
        rows = pool[slot["b"]]
        picked = snap["items"].get(slot["pick"]) if slot["pick"] else None
        if rows:
            top_pw = max(rows, key=lambda r: (r[0].get("pw", 0), r[0]["id"] == slot["pick"]))[0]
            if top_pw.get("pw", 0) > (picked or {}).get("pw", -1):
                slot["maxpw"] = top_pw["id"]
    return slots


def _card_weapon(cards, name):
    """무기 파밍 카드에서 공략 지정 무기 하나 (없으면 None)."""
    if not cards:
        return None
    from . import farmcard
    return farmcard.find(cards, name)


def _owned_equiv(tops, snap, bk):
    """출처 전설(보유 안 함)들의 동등 무기 중 이 슬롯(bk)에 보유한 가장 비슷한 것: (최고점, 동등 무기, 아이템 id) 또는 None."""
    best = None
    for t in tops:
        if t["exo"] or t["owned"]:
            continue
        for e in t.get("equiv") or []:
            ids = [i for i in e.get("ids") or [] if (snap["items"].get(i) or {}).get("b") == bk]
            if ids and (best is None or e["score"] > best[1]["score"]):
                best = (t, e, ids[0])
    return best


def _roll_target(x, copies, wl, mode, M):
    """전설 무기의 목표 롤 (위시리스트에서 가장 많이 추천된 3·4열 조합).

    보유한 사본의 판본을 먼저 보고, 없으면 같은 이름의 판본 중 큐레이터가 가장 많은 것을 쓴다.
    """
    if not wl:
        return None
    best = None
    for h in ([copies[0]["h"]] if copies else []) + list(x.get("hs") or [x["h"]]):
        rolls = wl.top_rolls(h, mode, 1)
        if rolls and (best is None or rolls[0]["of"] > best["of"]):
            best = dict(rolls[0], h=h)
            if copies and h == copies[0]["h"]:
                break
    if not best:
        return None
    name = lambda h: (M["items"].get(str(h)) or {}).get("n") or str(h)
    roll = {"names": [name(h) for h in best["pair"]], "sup": best["sup"], "of": best["of"], "god": best["god"],
            "tags": best["tags"]}
    if copies:
        have = set()
        for _, ph, opts in copies[0].get("sk") or []:
            have.update(wl.canon(h) for h in [ph] + list(opts))
        if set(best["pair"]) <= have:
            roll["have"] = 1             # 특성 조합은 이미 있다 (총열·탄창이나 끼운 특성만 다름)
    return roll


def _where(x, card=None):
    """획득처 한 줄: 카탈로그의 메모(get) + 매니페스트 획득처 문구. 없으면 없다고 적는다.

    card(무기 파밍 카드의 그 무기)를 주면 카드와 같은 문구를 쓴다: 표시 판본의 문구, 없으면 다른 판본 문구에 판본을 적어서.
    파밍 목록(farm)·슬롯(slots)·없는 것(missing)이 모두 이 함수를 써서 같은 장비의 획득처가 블록마다 달라지지 않는다.
    """
    if card:
        from . import farmcard
        srcs = [farmcard.where_line(card)]
    else:
        srcs = list(x.get("srcs") or [])
    parts = [s for s in [x.get("get")] + srcs if s]
    return " / ".join(parts) or NO_SOURCE


def _card_roll(card, copies, M, targets=None):
    """카드의 1순위 목표 조합을 farm[].roll 모양으로. by: 'guide_trait'(공략이 적은 특성 포함) | 'wishlist', weak: 추천 메모 1개 이하.

    have: 보유 사본 중 목표 조합을 가진 것이 있다 — 파밍 카드의 own.has_target 과 같은 판정(farmcard.owned_target)이다.
    """
    from . import farmcard
    roll = farmcard.legacy_roll(card)
    if not roll:
        return None
    first = card["roll"]["combos"][0]
    roll.update(by=first.get("by"), weak=bool(first.get("weak")))
    if first.get("gsrc"):
        roll["gsrc"] = first["gsrc"]
    if copies and farmcard.owned_target(card, copies, M["items"], targets):
        roll["have"] = 1                 # 특성 조합은 이미 있다 (총열·탄창이나 끼운 특성만 다름)
    return roll


def farm_entry(x, kind, copies, wl, mode, M, lock=None, card=None, targets=None):
    """최고점 장비 하나의 파밍 목표. 이미 충분하면(보유한 경이, 갓롤 전설) None.

    copies: 보유한 사본 (좋은 순). 전설 무기는 보유했더라도 갓롤이 아니면 목표 롤을 적는다.
    card: 무기 파밍 카드의 그 무기. 주면 목표 롤·획득처를 카드와 같은 값으로 쓴다 (sup/of 는 사람 수가 아니라 추천 메모 수).
    """
    legendary = kind == "무기"
    if copies and not legendary:
        return None
    e = {"h": x["h"], "n": x["n"], "i": x.get("i"), "kind": kind, "where": _where(x, card)}
    if lock:
        e["lock"] = lock
    if legendary:
        roll = _card_roll(card, copies, M, targets) if card else _roll_target(x, copies, wl, mode, M)
        if copies:
            v = copies[0]["v"]
            if vrank(v) >= GOD or (roll or {}).get("have") or not (roll or vrank(v) <= 2):
                return None               # 갓롤이거나, 목표 조합을 이미 가졌거나, 더 좋은 롤이 무엇인지 알 근거가 없다
            e["have"] = {"g": v["g"], "est": 1 if v.get("est") else 0, "hold": 1 if v.get("hold") else 0}
        if roll:
            e["roll"] = roll
    return e


def analyze(build_id, snap, M, wl, cid, guard=False):
    """빌드 하나를 이 플레이어 인벤토리에 맞춰 분석한다. guard: 게임 내 로드아웃에 저장된 방어구를 추천에서 뺀다."""
    b = next((x for x in resolved(M)["builds"] if x["id"] == build_id), None)
    if not b:
        return None
    cid = char_for(snap, b["cls"], cid)
    out = dict(b, cid=cid, locks=locks(b, snap, M, cid))
    for k in ("verify", "issues", "prov", "weapon_traits"):       # trust 에 정리해 싣는다 (verify 는 trust.dim)
        out.pop(k, None)
    # 인벤토리와 무관한 것: 무기 파밍 카드·사용법·신뢰도. 이 직업 캐릭터가 없어도 보여 준다
    sv = static_view(b, M, wl)
    cards = sv["cards"]
    out.update(cards=cards, howto=sv["howto"], trust=sv["trust"])
    exo_names = [x["n"] for x in b["exoticWeapons"] if not x.get("miss")]
    if len(exo_names) > 1:                # 공략이 경이 무기를 둘 이상 적었다: 경이는 하나만 낄 수 있으니 화면이 '택1'로 표시한다
        out["exoticOneOf"] = exo_names
    if not cid:
        for key in ("exotics", "weapons", "exoticWeapons"):
            out[key] = [{k: v for k, v in x.items() if k not in ("hs", "srcs")} for x in b[key]]
        return out
    from . import farmcard
    targets = targets_of(b, M, wl)
    out["cards"] = farmcard.attach_owned(cards, snap, cid, M, wl, targets)      # 복사본에 보유 정보(own)를 붙인다
    ch = snap["chars"][cid]
    w = b["w"]
    items = M["items"]
    # 경이 방어구: 보유 사본(능력치 좋은 순) 또는 획득처
    exo_rows = {}
    for it in snap["items"].values():
        d = items.get(str(it["h"]))
        if d and d["it"] == 2 and d["tt"] == EXOTIC and d.get("c") == b["cls"] and "ab" in it:
            exo_rows.setdefault(d["n"], []).append((it, d))
    ver = snap.get("ver") or 0
    mode = roll_mode(b)
    farm = []                 # 파밍 목록: 최고점 중 없는 것, 갓롤이 아닌 전설
    exotics = []
    have_exo = False
    for x in b["exotics"]:
        copies = judge._order(exo_rows.get(x["n"], []), w)
        x = dict(x, owned=[it["id"] for it, _ in copies])
        if not copies and not x.get("miss"):
            x["where"] = _where(x)
            lacks = _lacks(x.get("req"), ver)
            if lacks:
                x["lock"] = f"확장팩 {lacks} 필요"
            if not have_exo:      # 보유한 경이보다 우선순위가 높은 것만 파밍 목표
                farm.append(farm_entry(x, "경이 방어구", [], wl, mode, M, x.get("lock")))
        have_exo = have_exo or bool(copies)
        for k in ("hs", "srcs"):
            x.pop(k, None)
        exotics.append(x)
    out["exotics"] = exotics
    # 빌드 경이가 하나도 없을 때: 같은 속성의 다른 카탈로그 빌드가 쓰는 보유 경이 (출처 추천이 아니다)
    alt = []
    if exotics and not have_exo:
        users = {}
        for o in resolved(M)["builds"]:
            if o["id"] != b["id"] and o["cls"] == b["cls"] and o["element"] == b["element"]:
                for x in o["exotics"]:
                    users.setdefault(x["n"], []).append(o["name"])
        for n, rows in exo_rows.items():
            if n in users:
                alt.append({"id": judge._order(rows, w)[0][0]["id"], "n": n, "builds": users[n]})
        alt.sort(key=lambda a: (-len(a["builds"]), a["n"]))
    out["armorAlt"] = alt
    feats = feats_of(b, M)
    art = artifact_of(b, M, ((snap.get("chars") or {}).get(cid) or {}).get("art"))
    # 출처에 유물 구성이 없으면 1위는 앱이 낱말 규칙으로 고른 것이다 -> 빌드 장착에서 유물 적용은 기본으로 빼 둔다 (artAuto)
    art_auto = bool(art and art["list"] and not art["list"][0].get("src"))
    out["artifact"] = dict(art, auto=art_auto) if art else None
    out["artAuto"] = art_auto
    wants = set_wants_of(b, M)
    out["setWants"] = wants
    chosen, plans = judge.armor_plans(snap, M, cid, w, [x["n"] for x in exotics], wants, guard)
    out["plan"] = plans[chosen]
    # 부위별로 전투력이 가장 높은 방어구 (추천한 것보다 높을 때만)
    armor_max = []
    for s in out["plan"]["slots"]:
        rows = [it for it, d in judge._armor_rows(snap, M, b["cls"]) if it["b"] == s["b"]]
        if rows:
            top_pw = max(rows, key=lambda it: (it.get("pw", 0), it["id"] == s["pick"]))
            if top_pw.get("pw", 0) > (snap["items"].get(s["pick"] or "") or {}).get("pw", -1):
                armor_max.append({"b": s["b"], "id": top_pw["id"]})
    out["armorMax"] = armor_max
    # 하위 직업 구성: 지금 끼워 둔 것과 대조
    subs = _subclasses(snap, M, cid)
    sub = _sub_for(b, subs)
    plugged = {items.get(str(ph), {}).get("n") for _, ph, _ in (sub or {}).get("sk") or []}
    out["subclass"] = {"id": sub["id"] if sub else None, "eq": bool(sub and sub.get("eq")),
                       "n": items[str(sub["h"])]["n"] if sub else None}
    parts = []
    for p in b["parts"]:
        p = dict(p, on=(p["n"] in plugged) if sub else None)
        exp_name = _lacks(p.get("req"), ver)
        if exp_name:
            p["lock"] = f"확장팩 {exp_name} 필요"
        parts.append(p)
    out["parts"] = parts
    # 무기: 이름으로 추천된 것 + 핵심 특성·속성이 맞는 보유 무기
    el_enum = ELEMENT[b["element"]][0]
    el_dm = next((int(h) for h, d in M["damage"].items() if d.get("e") == el_enum), None)
    # 공략 지정 무기의 보유 묶음 키 (판본 표시를 뗀 이름 + 종류 + 경이 여부): 파밍 카드·slots·farm·missing 이 같은 키로 센다
    key_of = lambda x: usage.own_key(items.get(str(x.get("h"))) or {}) if x.get("h") is not None and not x.get("miss") else None
    named = {key_of(x) for x in b["weapons"] + b["exoticWeapons"]} - {None}
    trait_names = {x["n"] for x in b["traits"] if not x.get("miss")}
    light = ch.get("light") or 0
    by_name = {}
    fit = []
    for bucket in WEAPON_BUCKETS:
        cands, cur_id = [], None
        for it in snap["items"].values():
            d = items.get(str(it["h"]))
            if not d or d["it"] != 3 or it["b"] != bucket or "v" not in it:
                continue
            if it.get("eq") and it["loc"] == cid:
                cur_id = it["id"]
            is_named = usage.own_key(d) in named
            if is_named:
                by_name.setdefault(usage.own_key(d), []).append(it)
            have = set()
            for cat, ph, opts in it.get("sk") or []:
                for hsh in [ph] + list(opts):
                    n = (items.get(str(hsh)) or {}).get("n")
                    if n in trait_names:
                        have.add(n)
            el = bool(el_dm and it.get("dm") == el_dm)
            r = vrank(it["v"])
            pts = (100 if is_named else 0) + 20 * len(have) + (10 if el else 0) + 5 * r
            if not (is_named or have or (el and r >= 1.5)):
                continue
            why = []
            if is_named:
                why.append("출처가 추천한 무기")
            if have:
                why.append(", ".join(sorted(have)) + " — 빌드 핵심 특성")
            if el:
                why.append(f"{b['elementName']} 속성 일치")
            why.append(it["v"]["r"][0])
            if it.get("pw", 0) < light - 40:
                why.append(f"전투력 {it.get('pw', 0)}, 주입 필요")
            if d["tt"] == EXOTIC:
                why.append("경이 무기 (1개 제한)")
            cands.append((pts, it.get("pw", 0), it["id"], why, d["tt"] == EXOTIC))
        cands.sort(reverse=True)
        fit.append({"b": bucket, "cur": cur_id, "top": [{"id": c[2], "why": c[3], "exo": c[4]} for c in cands[:3]]})
    out["fit"] = fit
    for key in ("weapons", "exoticWeapons"):
        rows = []
        for x in b[key]:
            y = dict({k: v for k, v in x.items() if k not in ("hs", "srcs")},
                     owned=[it["id"] for it in sorted(by_name.get(key_of(x), []), key=_copy_key)])
            if not y["owned"] and not x.get("miss"):
                y["where"] = _where(x, _card_weapon(cards, x["n"]))
                lacks = _lacks(x.get("req"), ver)
                if lacks:
                    y["lock"] = f"확장팩 {lacks} 필요"
            rows.append(y)
        out[key] = rows
    # 슬롯별 최고점(출처 추천)과 내 보유 대체, 파밍 목표
    slots = weapon_slots(b, snap, M, cid, fit, wl, feats, cards)
    src_of = {x["n"]: x for x in b["exoticWeapons"] + b["weapons"]}
    for slot in slots:
        for t in slot["top"]:
            copies = [snap["items"][i] for i in t["owned"]]
            card = _card_weapon(cards, t["n"])
            e = farm_entry(src_of[t["n"]], "경이 무기" if t["exo"] else "무기", copies, wl, mode, M, t.get("lock"), card, targets)
            t["where"] = _where(src_of[t["n"]], card)
            if e:
                t["farm"] = e
                farm.append(e)
    out["slots"] = slots
    out["farm"] = farm
    # 카탈로그에 출처 작성자의 DIM 로드아웃 주소(dim)가 있으면 빌드와 대조한다 (주소 안의 JSON 만 읽는다, 네트워크 없음)
    checks = []
    for u in b.get("dim") or []:
        try:
            checks.append(dict(dimcheck.compare(b, dimcheck.parse(u), M), url=u if u.startswith("http") else None))
        except dimcheck.DimError as e:
            checks.append({"error": str(e)})
    out["dimChecks"] = checks
    # 없는 것
    missing = []
    if exotics and not any(x["owned"] for x in exotics):
        x = exotics[0]
        if not x.get("miss"):
            missing.append({"n": x["n"], "kind": "경이 방어구", "get": x.get("where") or NO_SOURCE})
    for x in out["exoticWeapons"] + out["weapons"]:
        if not x["owned"] and not x.get("miss"):
            missing.append({"n": x["n"], "kind": "무기", "get": x.get("where") or NO_SOURCE})     # 파밍 목록(farm)과 같은 문구
    out["missing"] = missing
    # 빌드 장착에 쓸 목록: 방어구 5부위 + 슬롯별로 고른 무기 (최고점을 보유했으면 그것, 아니면 대체. 경이 무기는 하나만) + 하위 직업
    equip = [s["pick"] for s in out["plan"]["slots"] if s["pick"]]
    equip += [s["pick"] for s in slots if s["pick"]]
    if sub and not out["locks"]:
        equip.append(sub["id"])
    out["equip"] = equip
    # 실사용 통계 무기: 공략 추천과 따로 보여 주는 참고 자료. 위에서 정한 추천·대체·장착 목록은 건드리지 않는다.
    defs = lambda t: items.get(str(t["h"])) or {}
    out["usage"], listed = usage.for_view(b, [defs(t) for s in slots for t in s["top"]], snap["items"].values(), M)
    for s in slots:
        for t in s["top"]:
            t["inUsage"] = usage.group_key(defs(t)) in listed
    return out


def item_detail(item_hash, snap, M, wl, cid, mode=None):
    """도감 상세(예전 획득 경로 화면): 장비 하나의 획득처, 보유 사본, 목표 롤, 이 장비를 쓰는 빌드. 계정과 무관한 도감 값은 codex.detail.

    획득처는 매니페스트 문구와 카탈로그 메모만 쓴다 (없으면 빈 목록 — 화면에서 없다고 알린다).
    mode: 빌드 화면에서 열었을 때 그 빌드의 용도("PvE"/"PvP"). 주면 특성 풀의 추천 표시와 목표 롤이 그 용도 조합을 앞에 둔다.
    """
    items = M["items"]
    d = items.get(str(item_hash))
    if not d or d.get("it") not in (2, 3) or not d.get("n"):
        return None
    data = resolved(M)
    with _lock:
        names = _resolved["names"]
    armor = d["it"] == 2
    exo = d.get("tt") == EXOTIC
    # 같은 장비의 판본: 이름·종류·등급(+방어구는 직업)이 같은 것. 이름만 같은 경이·전설(길잡이별)은 다른 장비다
    same = lambda x: x.get("it") == d["it"] and x.get("n") == d["n"] and x.get("tt") == d.get("tt") and \
        (not armor or x.get("c") == d.get("c"))
    vers = [(h, items[str(h)]) for h in names.get((d["it"], d["n"]), []) if same(items[str(h)])]
    out = {"h": int(item_hash), "n": d["n"], "en": d.get("e"), "i": d.get("i"), "t": d.get("t") or "", "tt": d.get("tt"),
           "it": d["it"], "cls": d.get("c") if armor else None, "b": d.get("b"), "dm": d.get("dm"), "a": d.get("a"),
           "srcs": _sources(x for _, x in vers)}
    # 카탈로그: 이 장비를 쓰는 빌드, 획득 메모, 필요한 확장팩
    uses, notes, req = [], [], None
    for b in data["builds"]:
        for key, label in (("exotics", "경이 방어구"), ("exoticWeapons", "경이 무기"), ("weapons", "무기")):
            x = next((x for x in b[key] if x["n"] == d["n"] and not x.get("miss")
                      and (key == "exotics" or bool(x.get("exo")) == exo)), None)
            if not x or (key == "exotics") != armor or (armor and b["cls"] != d.get("c")):
                continue
            c = char_for(snap, b["cls"], cid)
            # 목록 행에 쓰는 것: 한 줄 요약·태그·모드·지난 시즌 마크·구성 확인 필요·mobalytics 즐겨찾기 (빌드 목록 응답과 같은 값)
            uses.append({"id": b["id"], "name": b["name"], "cls": b["cls"], "element": b["element"],
                         "elementName": b["elementName"], "as": label, "note": x.get("note"), "cid": c,
                         "locked": bool(locks(b, snap, M, c)), "mode": b["mode"], "summary": b["summary"],
                         "good": b["good"][:6] if b.get("good") else [], "old": b["old"], "partial": b["partial"],
                         "warn": len(b.get("issues") or []), "moba": moba_favs(b)})
            if x.get("get") and x["get"] not in notes:
                notes.append(x["get"])
            req = req or (x.get("req") if x.get("reqc") else None)      # 카탈로그가 직접 적은 것만 (나머지는 아래에서 근거와 함께)
            break                       # 한 빌드는 한 번만 (경이 무기를 weapons 에도 적은 빌드)
    out["uses"], out["notes"] = uses, notes
    own = [it for it in snap["items"].values() if same(items.get(str(it["h"])) or {})]
    own.sort(key=_copy_key if not armor else (lambda it: (-it.get("pw", 0), it["id"])))
    out["owned"] = [it["id"] for it in own]
    # 확장팩 필요 여부 (근거가 있을 때만. 없으면 "확인 불가"), 시즌, 상인, 특성 풀, 기본 능력치
    out["exp"] = gamedata.expansion([x for _, x in vers], snap.get("ver") or 0, M, req)
    lacks = None if own else _lacks(out["exp"].get("key"), snap.get("ver") or 0)
    if lacks:
        out["lock"] = f"확장팩 {lacks} 필요"
    out.update(gamedata.item_extras(item_hash, d, vers, M, wl, [it["h"] for it in own], mode=mode))
    if mode:
        out["mode"] = mode
    if not armor:
        out["advice"] = weapon_advice(d, M, None)
        out["usage"] = usage.weapon(d, M)
        from . import upgrade                    # upgrade 가 이 모듈을 쓰므로 여기서 들여온다
        out["upgrade"] = upgrade.want(d, int(item_hash), M, wl)
    # 목표 롤 (전설 무기만): 판본마다 특성이 달라 판본별로 보여 준다
    if not armor and d.get("tt") != EXOTIC:
        perk = lambda h: {"n": (items.get(str(h)) or {}).get("n") or str(h), "i": (items.get(str(h)) or {}).get("i"),
                          "d": ((items.get(str(h)) or {}).get("d") or "")[:240]}
        versions = []
        for h, x in vers:
            rolls = wl.top_rolls(h, mode, 4) if wl else []
            n_own = sum(1 for it in own if it["h"] == h)
            if not rolls and not n_own:
                continue
            sig = [(r["pair"], r["sup"], r["of"]) for r in rolls]
            twin = next((v for v in versions if v["sig"] == sig), None)
            if twin:                      # 추천 롤이 똑같은 판본은 한 줄로 합친다
                twin["owned"] += n_own
                twin["srcs"] += [s for s in _sources([x]) if s not in twin["srcs"]]
                continue
            versions.append({"h": h, "w": x.get("w"), "srcs": _sources([x]), "owned": n_own, "sig": sig,
                             "season": (gamedata.season(x, M) or {}).get("name"),
                             "of": rolls[0]["of"] if rolls else 0,
                             "rolls": [{"a": perk(r["pair"][0]), "b": perk(r["pair"][1]), "sup": r["sup"], "of": r["of"],
                                        "god": r["god"], "strong": r["strong"], "tags": r["tags"]} for r in rolls]})
        for v in versions:
            del v["sig"]
        versions.sort(key=lambda v: (-v["owned"], -v["of"], v["h"]))
        out["versions"] = versions
    return out
