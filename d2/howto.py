"""빌드 사용법을 화면이 그릴 수 있는 구조로 바꾼다 (SPEC 4절).

두 층이다.
- steps: 카탈로그의 loop(앱이 정리한 운용 설명)를 문장 단위로 나누고, {영어 이름} 자리표시자를 구성 요소 토큰으로 바꾼 것.
  문장의 순서·내용은 건드리지 않는다. 구성 요소 이름을 틀 문장에 끼운 나열("list")이나 설명 없음("none")이면 비운다.
- groups: 구성 요소의 **게임 속 설명 원문**을 역할별로 묶은 것. 설명은 builds 가 해석한 해시로만 찾고(이름으로 찾지 않는다),
  없으면 d 를 None 으로 둔다. chips 는 설명에 실제로 나오는 상태 효과 낱말일 뿐, 요소 사이의 연계를 주장하지 않는다.

스냅샷이 필요 없는 순수 계산이다. 메모는 부르는 쪽이 한다.
"""
import re

from . import advice, builds

KINDS = ("app", "list", "none")
D_ROW = 1200          # 역할별 표의 설명 원문 (매니페스트가 이미 이 길이로 자른다)
D_TOKEN = 200         # 문장 속 토큰에 싣는 설명 (표와 겹치므로 짧게)

GROUPS = (("core", "핵심"), ("abilities", "능력"), ("aspects", "상"), ("fragments", "조각"), ("weapons", "무기"))
PART_GROUP = {"super": "abilities", "class_ability": "abilities", "melee": "abilities", "grenade": "abilities",
              "aspect": "aspects", "fragment": "fragments"}

# ---------------------------------------------------------------- loop 종류 (카탈로그에 loop_kind 가 없을 때)
# 나열 틀 문장 4종. 자리표시자({Name})가 그대로인 원문에도, 한국어 이름으로 바뀐 글에도 맞는다.
_TEMPLATES = (
    re.compile(r"^.+[을를] 궁극기로 쓰고, 상은 .+입니다\.$|^.+[을를] 궁극기로 씁니다\.$|^상은 .+입니다\.$"),
    re.compile(r"^.+(?:으로|로) 능력을 돌립니다\.$"),
    re.compile(r"^경이 방어구 .+의 효과를 중심으로 굴립니다\.$"),
    re.compile(r"^무기는 .+[을를] 씁니다\.$"),
)
_NODESC = "작성자 설명이 없습니다"
_CREATOR = ("작성자 설명:", "제작자 메모", "작성자 메모")


def sentences(text):
    """문장 나누기: 마침표 + 공백(또는 글 끝) 기준. 괄호·자리표시자 안의 마침표에서는 나누지 않는다."""
    out, buf, depth, brace = [], "", 0, 0
    text = text or ""
    for i, ch in enumerate(text):
        buf += ch
        if ch in "(（{":          # 괄호·이름 자리표시자 안의 마침표(예: {Snipehunt Mk. 47})에서는 나누지 않는다
            depth += 1
        elif ch in ")）}":
            depth = max(0, depth - 1)
        elif ch == "{":
            brace += 1
        elif ch == "}":
            brace = max(0, brace - 1)
        elif ch == "." and depth == 0 and brace == 0 and (i + 1 == len(text) or text[i + 1] == " "):
            if buf.strip():
                out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return out


def is_template(sentence):
    """구성 요소 이름을 끼워 넣기만 한 틀 문장인가."""
    return any(p.match(sentence) for p in _TEMPLATES)


def loop_kind(loop):
    """loop 글의 종류를 스스로 판정한다: 'app'(풀어 쓴 운용 설명) / 'list'(틀 문장 나열뿐) / 'none'(설명 없음)."""
    loop = (loop or "").strip()
    if not loop or loop.startswith(_NODESC):
        return "none"
    ss = sentences(loop)
    if ss and all(is_template(s) for s in ss):
        return "list"
    return "app"


def is_creator(loop):
    """제작자 메모를 옮겼다고 스스로 밝힌 글인가 (앱이 정리한 글과 구분해 표시할 수 있게)."""
    return (loop or "").strip().startswith(_CREATOR)


# ---------------------------------------------------------------- 효과 낱말 (chips)
# advice.VERBS 의 낱말이 설명에 있어도 다른 뜻으로 쓰인 자리는 뺀다 (보고서 backend-advice '낱말 오탐').
_CHIP_NOT = {
    "충격": re.compile(r"충격파|충격 시|충격에 폭발|충격 폭발"),                # 충격파, '충격 시 폭발'·'충격에 폭발하며'(착탄)
    "회복": re.compile(r"(?:생명력|보호막|에너지|체력)[이가을를]? ?회복|회복(?:됩|합|되|하|량|력|할|한|시킵|시키|속도| 에너지)|일부 회복|빠르게 회복"),
    # '원소 약화 효과', '강화 또는 약화 효과'처럼 해로운 효과를 통틀어 이르는 말은 공허의 약화 상태가 아니다
    "약화": re.compile(r"(?:원소|어둠|빛|초월|전기|태양|시공|또는) 약화 ?효과"),
    "증폭": re.compile(r"속도 증폭기|[이가] 증폭됩|[을를] 증폭(?:시|합)"),
    "혼란": re.compile(r"대혼란"),
}


def chips(desc):
    """설명 원문에 실제로 나오는 상태 효과 낱말 (advice.VERBS 순서). 연계를 뜻하지 않는다."""
    if not desc:
        return []
    out = []
    for v in advice.VERBS:
        if v not in desc:
            continue
        bad = _CHIP_NOT.get(v)
        if bad and v not in bad.sub(" ", desc):
            continue
        out.append(v)
    return out


# ---------------------------------------------------------------- 설명 찾기 (해시로만)
def _def(h, M):
    return (M.get("items") or {}).get(str(h)) if h else None


def _text(d, cap):
    """설명 글. 없으면 None. cap 을 넘으면 자르고 말줄임표."""
    t = ((d or {}).get("d") or "").strip()
    if not t:
        return None
    return t if len(t) <= cap else t[:cap - 1].rstrip() + "…"


def _plug_brief(h, d):
    return {"h": int(h), "n": d.get("n"), "i": d.get("i")}


def _columns(d, M):
    """무기 정의의 열마다 가능한 plug 해시 목록."""
    for ref, _ in (d or {}).get("ps") or []:
        if isinstance(ref, list):
            yield ref
        else:
            yield ((M.get("plugSets") or {}).get(str(ref)) or [[]])[0] or []


def _intrinsic(d, M):
    """무기의 고유 속성(프레임) plug: (해시, 정의). 첫 열이 고유 속성일 때만."""
    for hs in _columns(d, M):
        if hs:
            pd = _def(hs[0], M) or {}
            if pd.get("pc") == "intrinsics" and pd.get("n"):
                return hs[0], pd
        break
    return None, None


def _fixed_traits(d, M):
    """경이 무기의 고정 특성: 선택지가 하나뿐인 특성 열의 plug [(해시, 정의)]."""
    out = []
    for hs in _columns(d, M):
        if len(hs) == 1:
            pd = _def(hs[0], M) or {}
            if pd.get("pc") == "frames" and pd.get("n"):
                out.append((hs[0], pd))
    return out


def _row(x, kind, label, d_def, cap=D_ROW, perk=None):
    """표 한 줄. x 는 builds 가 해석한 구성 요소, d_def 는 설명을 읽을 매니페스트 정의(없으면 None)."""
    desc = _text(d_def, cap)
    row = {"n": x.get("n") or x.get("en"), "i": x.get("i"), "h": x.get("h"), "kind": kind, "label": label,
           "d": desc, "dv": list((d_def or {}).get("dv") or []), "chips": chips(desc)}
    if perk:
        row["perk"] = perk
    if "on" in x:
        row["on"] = bool(x["on"])
    if x.get("miss"):
        row["miss"] = 1
    return row


def _exotic_armor_row(x, M):
    d = _def(x.get("h"), M) or {}
    xp = d.get("xp")
    pd = _def(xp, M) if xp else None
    return _row(x, "exotic", "경이 방어구", pd, perk=_plug_brief(xp, pd) if pd else None)


def _weapon_rows(x, M, exotic):
    """무기 한 자루: 고유 속성 줄 + (경이면) 고정 특성 줄들."""
    d = _def(x.get("h"), M) or {}
    ih, idef = _intrinsic(d, M)
    kind = "exotic_weapon" if exotic else "weapon"
    rows = [_row(x, kind, "경이 무기" if exotic else "무기", idef, perk=_plug_brief(ih, idef) if idef else None)]
    if exotic:
        for h, pd in _fixed_traits(d, M):
            r = _row({"n": pd.get("n"), "i": pd.get("i"), "h": int(h)}, "exotic_weapon_perk", "경이 무기 특성", pd)
            r["of"] = x.get("n") or x.get("en")
            rows.append(r)
    return rows


def groups(b, M):
    """역할별 묶음: 핵심(경이) / 능력 / 상 / 조각 / 무기. 빈 묶음은 싣지 않는다."""
    by = {k: [] for k, _ in GROUPS}
    for x in b.get("exotics") or []:
        by["core"].append(_exotic_armor_row(x, M))
    for x in b.get("exoticWeapons") or []:
        by["core"].extend(_weapon_rows(x, M, True))
    for p in b.get("parts") or []:
        g = PART_GROUP.get(p.get("kind"))
        if g:
            by[g].append(_row(p, p["kind"], p.get("label") or "", _def(p.get("h"), M) or ({"d": p["d"]} if p.get("d") else None)))
    for x in b.get("weapons") or []:
        by["weapons"].extend(_weapon_rows(x, M, bool(x.get("exo"))))
    for x in b.get("traits") or []:
        by["weapons"].append(_row(x, "trait", "무기 특성", _def(x.get("h"), M)))
    return [{"k": k, "label": label, "rows": by[k]} for k, label in GROUPS if by[k]]


# ---------------------------------------------------------------- loop 문장 -> 단계
_PH = re.compile(r"\{([^{}]+)\}(?:(으로|로|과|와|을|를|이|가|은|는)(?![가-힣]))?")   # builds.ko_text 와 같은 식
_raw_memo = {"key": None, "by_id": {}}
_ix_memo = {"key": None, "ix": None}


def _raw_build(build_id):
    """카탈로그 원문(자리표시자가 그대로인 loop). 없으면 None."""
    try:
        cat = builds._catalog()
        key = builds._raw.get("mtime")
    except Exception:
        return None
    if _raw_memo["key"] != key or not _raw_memo["by_id"]:
        _raw_memo.update(key=key, by_id={x.get("id"): x for x in cat.get("builds") or []})
    return _raw_memo["by_id"].get(build_id)


def _josa(name, josa):
    """builds.ko_text 와 같은 받침 맞추기."""
    last = ord(name[-1]) - 0xAC00 if name else -1
    if josa and 0 <= last < 11172:
        jong = last % 28
        for with_, without in builds.JOSA:
            if josa in (with_, without):
                return without if jong == 0 or (with_ == "으로" and jong == 8) else with_
    return josa or ""


def _token(x, kind, d_def):
    return {"n": x.get("n") or x.get("en"), "i": x.get("i"), "h": x.get("h"), "kind": kind, "d": _text(d_def, D_TOKEN)}


def components(b, M, raw=None):
    """영어 이름(소문자) -> 토큰. 빌드 구성에 실제로 있는 것만 (먼저 나온 역할이 이긴다)."""
    out = {}

    def put(x, kind, d_def):
        en = (x.get("en") or "").lower()
        if en and en not in out:
            out[en] = _token(x, kind, d_def)

    for x in b.get("exotics") or []:
        d = _def(x.get("h"), M) or {}
        put(x, "exotic", _def(d.get("xp"), M) if d.get("xp") else None)
    for x in b.get("exoticWeapons") or []:
        put(x, "exotic_weapon", _intrinsic(_def(x.get("h"), M) or {}, M)[1])
    for p in b.get("parts") or []:
        put(p, p.get("kind") or "part", _def(p.get("h"), M) or ({"d": p["d"]} if p.get("d") else None))
    for x in b.get("weapons") or []:
        put(x, "exotic_weapon" if x.get("exo") else "weapon",
            _intrinsic(_def(x.get("h"), M) or {}, M)[1] if x.get("exo") else None)
    for x in b.get("traits") or []:
        put(x, "trait", _def(x.get("h"), M))
    # 개조 부품: 해석된 빌드에는 영어 이름이 없어 카탈로그 원문의 같은 자리와 짝짓는다
    raw_mods = (raw or {}).get("mods") or {}
    keys = dict(zip(("헬멧", "건틀릿", "가슴", "다리", "직업 아이템"), ("helmet", "arms", "chest", "legs", "class")))
    for row in b.get("mods") or []:
        names = raw_mods.get(keys.get(row.get("slot"))) or []
        for en, it in zip(names, row.get("items") or []):
            if not it.get("miss"):
                put(dict(it, en=en), "mod", _def(it.get("h"), M))
    return out


def _ko_name(en, M):
    """빌드 구성 밖의 이름: 화면 글과 같은 한국어 이름만 돌려준다 (설명·해시는 붙이지 않는다)."""
    key = (M.get("version"), id(M.get("items")))
    if _ix_memo["key"] != key:
        ix = {}
        for d in (M.get("items") or {}).values():
            ix.setdefault((d.get("e") or d.get("n") or "").lower(), d.get("n"))
        _ix_memo.update(key=key, ix=ix)
    return _ix_memo["ix"].get(en.lower()) or en


def _segments(sentence, comps, M):
    """문장 하나 -> [{"t": 글} | 토큰 …]. 자리표시자 뒤 조사는 받침에 맞춰 다음 글 앞에 붙인다."""
    out, pos, carry = [], 0, ""
    for m in _PH.finditer(sentence):
        text = carry + sentence[pos:m.start()]
        if text:
            out.append({"t": text})
        en = m.group(1)
        tok = comps.get(en.lower())
        tok = dict(tok) if tok else {"n": _ko_name(en, M), "i": None, "h": None, "kind": "other", "d": None}
        out.append(tok)
        carry = _josa(tok["n"] or "", m.group(2))
        pos = m.end()
    text = carry + sentence[pos:]
    if text:
        out.append({"t": text})
    return out


def steps(b, M, raw=None):
    """loop 를 문장 단위 단계로. 순서를 바꾸거나 문장을 고치지 않는다."""
    raw_loop = (raw or {}).get("loop")
    if not raw_loop:                                     # 원문이 없으면 이미 한국어로 바뀐 글을 문장으로만 나눈다
        return [[{"t": s}] for s in sentences(b.get("loop"))]
    comps = components(b, M, raw)
    return [_segments(s, comps, M) for s in sentences(raw_loop)]


def build(b, M, raw=None):
    """빌드 하나(builds.resolved 의 빌드)의 사용법 구조.

    raw: 카탈로그 원문 빌드(자리표시자가 남아 있는 것). 주지 않으면 b["id"] 로 카탈로그에서 찾는다.
    """
    b = b or {}
    if raw is None:
        raw = _raw_build(b.get("id"))
    loop = (raw or {}).get("loop") or b.get("loop") or ""
    kind = (raw or {}).get("loop_kind") or b.get("loop_kind")
    if kind not in KINDS:
        kind = loop_kind(loop)
    out = {"kind": kind, "steps": steps(b, M, raw) if kind == "app" else [], "groups": groups(b, M)}
    if kind == "app" and is_creator(loop):
        out["creator"] = True                            # 제작자 메모를 옮긴 글 (앱이 정리한 글이 아님)
    return out
