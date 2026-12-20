"""빌드 카탈로그 점검 공용 함수 (tools/catalog_fix.py, tools/dim_verify.py, tests/test_catalog.py 가 함께 쓴다).

네트워크를 쓰지 않는다. 매니페스트는 이미 만들어 둔 슬림 파일(data/manifest/web-ko-<형식>.json)을 읽기만 한다
(manifest.load() 는 번지에 접속하고 파일을 다시 쓸 수 있어 여기서는 쓰지 않는다).

판단 근거
- 하위 직업 칸: 하위 직업 아이템(it=16)의 sl -> M["sockLayouts"] = [[소켓 번호, [허용 plug 분류], 빈 plug]].
  구성 항목의 pc(plugCategoryIdentifier)가 그 직업·속성 하위 직업의 해당 종류 소켓 허용 분류에 있어야 한다.
- 상이 주는 조각 칸: 상 plug 의 cap. 로컬 매니페스트 값이라, 출처가 쓰인 때와 다를 수 있다.
"""
import glob, json, os, re, sys

WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WEB not in sys.path:
    sys.path.insert(0, WEB)

CATALOG = os.path.join(WEB, "builds", "catalog.json")
MANIFEST_DIR = os.path.join(WEB, "data", "manifest")
MONUMENT = "2026-06-09"                    # 업적의 기념비 (현재 샌드박스). tests/test_catalog.py 와 같은 값
CLASS_NUM = {"titan": 0, "hunter": 1, "warlock": 2}
ELEMENT_ENUM = {"arc": 2, "solar": 3, "void": 4, "stasis": 6, "strand": 7}     # DestinyDamageType
ABILITY_SLOTS = ("super", "class_ability", "melee", "grenade")
TAIL_KIND = {"supers": "super", "class_abilities": "class_ability", "melee": "melee", "grenades": "grenade",
             "aspects": "aspect", "totems": "aspect", "fragments": "fragment", "trinkets": "fragment",
             "movement": "movement", "transcendence": "transcendence", "prism_grenade": "prism_grenade"}
KIND_KO = {"super": "궁극기", "class_ability": "직업 능력", "melee": "근접 공격", "grenade": "수류탄", "aspect": "상",
           "fragment": "조각", "movement": "이동 능력", "transcendence": "초월", "prism_grenade": "프리즘 수류탄"}
LOOP_KINDS = ("app", "list", "none")
ISSUE_NOTE = "구성 확인 필요: "            # unverified 에 덧붙이는 줄의 머리말 (도구가 넣은 줄을 알아보는 표시)
# "지난 시즌" 표시 기준 (주인 결정 2026-12-19): 현재 시즌 29 기준 3시즌 전(시즌 26) 이하 = 시즌 27(운명의 경계) 시작 전에 마지막으로
# 갱신된 빌드. "구버전"이라고 적지 않고 화면에 "지난 시즌" 마크만 단다. tests/test_catalog.py 의 LAST_SEASON 과 같은 값
LAST_SEASON = "2025-07-15"
OLD_NOTES = ("업적의 기념비(2026-06-09) 이전 자료입니다.",                     # 예전 도구가 unverified 에 넣던 줄 (지운다)
             "업적의 기념비(2026-06-09) 이전에 마지막으로 갱신된 PvP 빌드라 지금 샌드박스와 다를 수 있습니다.")


# ---------------------------------------------------------------- 파일
def manifest_path(folder=MANIFEST_DIR):
    """가장 최근 형식의 슬림 매니페스트 파일. 없으면 None."""
    best = None
    for p in glob.glob(os.path.join(folder, "web-ko-*.json")):
        m = re.search(r"web-ko-(\d+)\.json$", p)
        if m and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p)
    return best[1] if best else None


def load_manifest(folder=MANIFEST_DIR):
    p = manifest_path(folder)
    if not p:
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_catalog(path=CATALOG):
    with open(path, encoding="utf-8", newline="") as f:
        return json.loads(f.read())


def dump_catalog(cat):
    """카탈로그 파일 모양 그대로: 들여쓰기 1칸, 한글 그대로, CRLF, 끝 줄바꿈 없음."""
    return json.dumps(cat, ensure_ascii=False, indent=1).replace("\n", "\r\n")


def write_catalog(cat, path=CATALOG):
    text = dump_catalog(cat)
    with open(path, encoding="utf-8", newline="") as f:
        if f.read() == text:
            return False
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)
    return True


# ---------------------------------------------------------------- 게임 데이터
def cat_kind(pc):
    return TAIL_KIND.get((pc or "").rsplit(".", 1)[-1])


class Game:
    """슬림 매니페스트에서 카탈로그 점검에 필요한 것만 찾는다."""

    def __init__(self, M):
        self.M = M
        self.items = M["items"]
        self.ix = {}
        for h, d in self.items.items():
            self.ix.setdefault((d.get("e") or d.get("n") or "").lower(), []).append((h, d))
        self._sub = {}

    def hits(self, en):
        return self.ix.get((en or "").lower(), [])

    def ko(self, en):
        """화면에 나가는 한국어 이름 (builds.ko_text 와 같이 첫 번째 것)."""
        hs = self.hits(en)
        return hs[0][1].get("n") or en if hs else en

    def name_of(self, h):
        d = self.items.get(str(h))
        return (d.get("e") or d.get("n")) if d else None

    # -- 하위 직업
    def subclass_def(self, cls, element):
        for h, d in self.items.items():
            if d.get("it") == 16 and d.get("sl") is not None and d.get("c") == cls:
                if element == "prismatic":
                    if (d.get("e") or "").lower().startswith("prismatic"):
                        return h, d
                elif d.get("dm") == ELEMENT_ENUM.get(element):
                    return h, d
        return None, None

    def sub_sockets(self, cls_key, element):
        """{kind: {"cats": 허용 분류 집합, "n": 소켓 수}}. 정의를 못 찾으면 {}."""
        key = (cls_key, element)
        if key not in self._sub:
            _, d = self.subclass_def(CLASS_NUM.get(cls_key), element)
            out = {}
            if d:
                for e in self.M["sockLayouts"][d["sl"]]:
                    for k in {cat_kind(c) for c in e[1]} - {None}:
                        o = out.setdefault(k, {"cats": set(), "n": 0})
                        o["cats"].update(e[1])
                        o["n"] += 1
            self._sub[key] = out
        return self._sub[key]

    def kinds_in(self, en, socks):
        """그 이름이 이 하위 직업에서 들어갈 수 있는 칸 종류들."""
        pcs = {d.get("pc") for _, d in self.hits(en)}
        return sorted(k for k, o in socks.items() if pcs & o["cats"])

    def aspect_cap(self, en, socks):
        """그 상이 주는 조각 칸 수 (이 하위 직업 판본 중 최댓값). 이 하위 직업의 상이 아니면 None."""
        if "aspect" not in socks:
            return None
        caps = [d.get("cap") or 0 for _, d in self.hits(en) if d.get("pc") in socks["aspect"]["cats"]]
        return max(caps) if caps else None

    def max_aspect_cap(self, socks, skip=()):
        skip = {x.lower() for x in skip}
        return max((d.get("cap") or 0 for d in self.items.values()
                    if d.get("pc") in socks["aspect"]["cats"] and (d.get("e") or d.get("n") or "").lower() not in skip), default=0)

    # -- 무기
    def weapon_tier(self, en):
        """"exotic" / "legendary" / None(무기가 아니거나 이름을 못 찾음). 판본 가운데 하나라도 경이면 경이."""
        ws = [d for _, d in self.hits(en) if d.get("it") == 3]
        if not ws:
            return None
        return "exotic" if any(d.get("tt") == 6 for d in ws) else "legendary"

    def text_kinds(self, en):
        """문장 속 {이름}이 무엇인지: "gear"(경이 방어구·무기) / "part"(능력·상·조각) / None."""
        out = set()
        for _, d in self.hits(en):
            pc = d.get("pc") or ""
            if re.match(r"^(hunter|titan|warlock|shared)\.", pc) and cat_kind(pc) in ABILITY_SLOTS + ("aspect", "fragment"):
                out.add("part")
            elif d.get("it") == 3 or (d.get("it") == 2 and d.get("tt") == 6):
                out.add("gear")
        return out


# ---------------------------------------------------------------- 빌드 점검 (읽기만)
def wrong_abilities(b, G):
    """[(칸, 영어 이름, 이 하위 직업에서 실제로 들어갈 수 있는 칸 종류들)] — 능력 칸에 다른 종류가 들어간 것."""
    socks = G.sub_sockets(b.get("class"), b.get("element"))
    out = []
    if not socks:
        return out
    for k in ABILITY_SLOTS:
        en = b.get(k)
        if en and k in socks and k not in G.kinds_in(en, socks):
            out.append((k, en, G.kinds_in(en, socks)))
    return out


def fragment_room(b, G):
    """조각 수와 칸: {"n": 조각 수, "cap": 상이 주는 칸 합(모르면 None), "caps": [(상, 칸)], "sockets": 조각 소켓 수, "over": bool}.

    상이 소켓 수보다 적게 적혀 있으면 빠진 상이 줄 수 있는 최대 칸을 더해 넉넉하게 본다(그래도 넘칠 때만 over).
    """
    socks = G.sub_sockets(b.get("class"), b.get("element"))
    frg, asp = b.get("fragments") or [], b.get("aspects") or []
    out = {"n": len(frg), "cap": None, "caps": [], "sockets": None, "over": False}
    if "aspect" not in socks or "fragment" not in socks:
        return out
    out["sockets"] = socks["fragment"]["n"]
    caps = [(en, G.aspect_cap(en, socks)) for en in asp]
    out["caps"] = caps
    if len(frg) > out["sockets"]:
        out["over"] = True
    if asp and all(c is not None for _, c in caps):
        cap = sum(c for _, c in caps)
        missing = socks["aspect"]["n"] - len(asp)
        if missing > 0:
            cap += missing * G.max_aspect_cap(socks, asp)
            out["cap_guess"] = True
        out["cap"] = cap
        if len(frg) > cap:
            out["over"] = True
    return out


def composition(b):
    """빌드 구성에 든 영어 이름(소문자) 집합."""
    names = {b[k].lower() for k in ABILITY_SLOTS if b.get(k)}
    for k in ("aspects", "fragments", "exotic_weapons", "weapons", "traits"):
        names.update(x.lower() for x in b.get(k) or [])
    names.update(x["en"].lower() for x in b.get("exotics") or [] if x.get("en"))
    for v in (b.get("mods") or {}).values():
        names.update(x.lower() for x in v)
    art = b.get("artifact")
    if isinstance(art, dict):
        names.update(str(x).lower() for x in art.get("perks") or [])
    return names


PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


def text_refs(b, G, field):
    """summary·loop 이 언급하지만 구성에 없는 경이·무기·능력·상·조각 이름들."""
    comp = composition(b)
    out = []
    for en in PLACEHOLDER.findall(b.get(field) or ""):
        if en.lower() not in comp and G.text_kinds(en) and en not in out:
            out.append(en)
    return out


# ---------------------------------------------------------------- 사용법(loop) 종류
T_SUPER = re.compile(r"^\{[^{}]*\}[을를] 궁극기로 쓰고, 상은 .+입니다\.$|^\{[^{}]*\}[을를] 궁극기로 씁니다\.$|^상은 .+입니다\.$")
T_ABIL = re.compile(r"^.+(?:으로|로) 능력을 돌립니다\.$")
T_EXO = re.compile(r"^경이 방어구 \{[^{}]+\}의 효과를 중심으로 굴립니다\.$")
T_WEAP = re.compile(r"^무기는 .+[을를] 씁니다\.$")
TEMPLATES = (T_SUPER, T_ABIL, T_EXO, T_WEAP)


def sentences(text):
    """문장 나누기: 마침표 + 공백 기준 (괄호 안 마침표는 나누지 않는다)."""
    out, buf, depth = [], "", 0
    for i, ch in enumerate(text):
        buf += ch
        if ch in "(（{":          # 괄호·이름 자리표시자 안의 마침표(예: {Snipehunt Mk. 47})에서는 나누지 않는다
            depth += 1
        elif ch in ")）}":
            depth = max(0, depth - 1)
        elif ch == "." and depth == 0 and (i + 1 == len(text) or text[i + 1] == " "):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def loop_kind(b):
    """"list": 구성 요소 이름을 틀 문장에 끼운 나열뿐 / "none": 운용 설명 없음 / "app": 앱이 풀어 쓴 운용 설명."""
    loop = (b.get("loop") or "").strip()
    if not loop or loop.startswith("작성자 설명이 없습니다"):
        return "none"
    if all(any(t.match(s) for t in TEMPLATES) for s in sentences(loop)):
        return "list"
    return "app"


def loop_from_creator(b):
    """앱이 정리한 글이 제작자 메모를 옮긴 것이라고 스스로 밝힌 경우."""
    return (b.get("loop") or "").startswith(("작성자 설명:", "제작자 메모", "작성자 메모"))


# ---------------------------------------------------------------- 출처
def dim_share_ids(b):
    """sources 의 DIM 공유 주소 -> [(shareId, 주소)]."""
    out = []
    for s in b.get("sources") or []:
        m = re.match(r"^https://dim\.gg/([A-Za-z0-9]+)(?:/|$)", s.get("url") or "")
        if m and (m.group(1), s["url"]) not in out:
            out.append((m.group(1), s["url"]))
    return out


def last_date(b):
    """빌드 출처 중 가장 최근 날짜 (없으면 "")."""
    return max([s.get("date") or "" for s in b.get("sources") or []], default="")


def is_old(b):
    """지난 시즌 빌드: 가장 최근 출처가 LAST_SEASON 이전."""
    d = last_date(b)
    return bool(d) and d < LAST_SEASON
