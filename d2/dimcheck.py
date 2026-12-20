"""DIM 로드아웃 링크로 빌드 검증.

DIM(Destiny Item Manager)의 로드아웃 주소 `https://app.destinyitemmanager.com/loadouts?loadout=<JSON>` 은
로드아웃 전체(장비 해시, 소켓 덮어쓰기, 개조 부품)를 주소 안에 담고 있다. 이 모듈은 그 주소를 **네트워크 없이** 풀어서
카탈로그 빌드와 비교한다. (DIM 소스 src/app/loadout/loadout-share/loadout-import.ts 의 decodeUrlLoadout 과 같은 방식)

dim.gg/<id> 짧은 공유 링크는 DIM API(api.destinyitemmanager.com/loadout_share)에서 받아야 하는데,
그 API 는 DIM 팀이 발급하는 앱 키가 필요하다. 이 앱은 가입·키 발급을 하지 않으므로 짧은 링크는 풀지 않고 안내만 한다.
"""
import json, re, urllib.parse

MAX_LEN = 16000
DIM_GG = re.compile(r"^(?:https?://)?(?:www\.)?dim\.gg(?:/|$)", re.I)


class DimError(ValueError):
    pass


def parse(text):
    """DIM 로드아웃 주소 또는 JSON 문자열 -> 로드아웃 dict. 못 풀면 DimError(한국어 이유)."""
    text = (text or "").strip()
    if not text:
        raise DimError("DIM 로드아웃 주소를 붙여 넣으세요")
    if len(text) > MAX_LEN:
        raise DimError("주소가 너무 깁니다")
    if DIM_GG.match(text):
        raise DimError("dim.gg 짧은 링크는 DIM API 키가 있어야 열 수 있어 지원하지 않습니다. DIM에서 로드아웃을 연 뒤 "
                       "주소창의 app.destinyitemmanager.com/loadouts?loadout=… 주소(또는 로드아웃 JSON)를 붙여 넣으세요.")
    if text.startswith("{"):
        raw = text
    else:
        try:
            u = urllib.parse.urlsplit(text)
        except ValueError:
            raise DimError("주소 모양이 아닙니다")
        if not u.path.endswith("/loadouts"):
            raise DimError("DIM 로드아웃 주소(…/loadouts?loadout=…)가 아닙니다")
        raw = (urllib.parse.parse_qs(u.query).get("loadout") or [""])[0]
        if not raw:
            raise DimError("주소에 loadout= 값이 없습니다")
    try:
        lo = json.loads(raw)
    except ValueError:
        raise DimError("loadout 값이 JSON 이 아닙니다")
    if not isinstance(lo, dict):
        raise DimError("loadout 값의 모양이 다릅니다")
    return lo


def _hashes(entries):
    out = []
    for e in entries or []:
        if isinstance(e, dict):
            try:
                out.append((int(e.get("hash")), {int(k): int(v) for k, v in (e.get("socketOverrides") or {}).items()}))
            except (TypeError, ValueError):
                continue
    return out


def contents(lo, M):
    """로드아웃 -> 이름 집합들: 장비, 경이 방어구, 하위 직업 구성(소켓 덮어쓰기), 개조 부품."""
    items = M["items"]
    name = lambda h: (items.get(str(h)) or {}).get("n")
    gear, exo_armor, weapons, parts, mods = set(), set(), set(), set(), set()
    cls = lo.get("classType")
    for h, over in _hashes(lo.get("equipped")) + _hashes(lo.get("unequipped")):
        d = items.get(str(h)) or {}
        if d.get("it") == 16:
            parts.update(n for n in (name(p) for p in over.values()) if n)
            continue
        if not d.get("n"):
            continue
        gear.add(d["n"])
        if d.get("it") == 2 and d.get("tt") == 6:
            exo_armor.add(d["n"])
        if d.get("it") == 3:
            weapons.add(d["n"])
    params = lo.get("parameters") or {}
    raw_mods = list(params.get("mods") or [])
    for v in (params.get("modsByBucket") or {}).values():
        raw_mods += list(v or [])
    for m in raw_mods:
        try:
            n = name(int(m))
        except (TypeError, ValueError):
            n = None
        if n:
            mods.add(n)
    return {"name": str(lo.get("name") or "")[:80], "cls": cls, "gear": gear, "exo": exo_armor, "weapons": weapons,
            "parts": parts, "mods": mods}


def compare(build, lo, M):
    """카탈로그 빌드(builds.resolved 의 한 항목)와 DIM 로드아웃 비교.

    돌려주는 값: {"name","cls_ok","rows":[{"k": 항목, "want": [...], "hit": [...], "miss": [...]}], "hit","of","extra":{...}}
      - 경이 방어구: 빌드 경이 목록 중 하나라도 로드아웃에 있으면 일치 (빌드는 대안을 여러 개 적는다)
      - 하위 직업 구성 / 개조 부품 / 무기: 이름 단위로 몇 개가 로드아웃에 있는지
    """
    c = contents(lo, M)
    rows = []

    def row(k, want, have, any_one=False):
        want = [w for w in want if w]
        if not want:
            return
        hit = [w for w in want if w in have]
        rows.append({"k": k, "want": want, "hit": hit, "miss": [w for w in want if w not in have], "any": any_one,
                     "ok": bool(hit) if any_one else len(hit) == len(want)})

    row("경이 방어구", [x["n"] for x in build.get("exotics") or [] if not x.get("miss")], c["exo"], True)
    row("하위 직업 구성", [p["n"] for p in build.get("parts") or [] if not p.get("miss")], c["parts"])
    row("개조 부품", sorted({n for m in build.get("mods") or [] for n in m.get("list") or []}), c["mods"])
    row("무기", [x["n"] for x in (build.get("exoticWeapons") or []) + (build.get("weapons") or []) if not x.get("miss")],
        c["weapons"], True)
    wanted = {n for r in rows for n in r["want"]}
    extra = {"parts": sorted(c["parts"] - wanted)[:12], "mods": sorted(c["mods"] - wanted)[:12],
             "weapons": sorted(c["weapons"] - wanted)[:6], "exo": sorted(c["exo"] - wanted)[:3]}
    return {"name": c["name"], "cls_ok": c["cls"] in (None, 3, build.get("cls")), "rows": rows,
            "hit": sum(1 for r in rows if r["ok"]), "of": len(rows), "extra": extra}
