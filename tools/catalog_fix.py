"""빌드 카탈로그 정합성 정리 (PC 에서 손으로 실행. 서버 기능이 아니다. 네트워크를 쓰지 않는다).

  python destiny/web/tools/catalog_fix.py            고치고 builds/catalog.json 에 쓴다
  python destiny/web/tools/catalog_fix.py --check    바뀔 내용만 보여 준다 (파일을 쓰지 않는다)
  python destiny/web/tools/catalog_fix.py --log 변경기록.json

여러 번 돌려도 결과가 같다. 지어내지 않는다:
- 고치는 것은 분류뿐이다. 출처가 적은 이름은 그대로 두고, 게임 데이터로 종류가 분명한 것만 제 칸으로 옮긴다
  (weapons 에 든 경이 무기 -> exotic_weapons, 능력 칸에 든 상 -> aspects, 프리즘 빌드의 requires, 중복 제거).
- 출처를 다시 봐야 알 수 있는 것(어느 조각을 뺄지, 진짜 궁극기가 무엇인지 등)은 고르지 않고 표시만 한다:
  issues: [{"k": 종류, "msg": 한국어 한 줄}] + partial: true + unverified 에 "구성 확인 필요: …" 한 줄.

issues 종류
  ability_kind     능력 칸에 다른 종류가 적혀 있었다 (옮길 수 있는 것은 옮겼고, 빈 칸은 출처 재확인).
                   moved: 이 도구가 종류에 맞는 칸으로 옮긴 구성 요소(영어 이름) — 화면이 그 항목에 '앱이 칸을 옮김'을 붙인다
  fragments_over   조각 수가 지금 게임에서 상이 주는 칸(또는 조각 소켓 수)보다 많다
  loop_ref         사용법이 빌드 구성에 없는 경이·무기·능력을 쓰라고 한다
  summary_ref      요약이 빌드 구성에 없는 것을 언급한다
  artifact_edited  출처의 유물 구성 일부를 앱이 바꿨다
ability_kind 는 고친 순간에만 알 수 있어 한 번 붙으면 이 도구가 지우지 않는다(출처를 확인해 칸을 채운 뒤 손으로 지운다).
나머지는 돌릴 때마다 다시 계산한다.

그 밖에 붙이는 표시
  loop_kind  "app" | "list" | "none"   (loop_src: "creator" = 제작자 메모를 옮겨 적은 글이라고 밝힌 것)
  prov       {"mods","stats","mode","artifact"} — unverified·stats_note 문장에 근거가 있을 때만.
             {"comp","weapons","exotics"} — 주 출처(sources 의 첫째)가 공략이 아니라 실사용 집계(kind "usage")인 빌드:
             하위 직업 구성·무기는 앱이 집계에서 골라 조립한 것("app"), 경이 방어구는 집계의 조합("usage")
  name       같은 자리표시자가 연달아 두 번 든 이름('프리즘 {X} {X}')은 하나로 줄인다 (잘못 든 능력 칸 값으로 만들어진 이름)
  old        가장 최근 출처 날짜가 LAST_SEASON(시즌 27 시작) 이전이면 true, 아니면 지움 ("지난 시즌" 마크)
  partial    무기·상·조각·개조 부품·궁극기가 비었거나 상이 칸 수보다 적게 적힌 빌드
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog_lib as L   # noqa: E402

STATELESS = ("fragments_over", "loop_ref", "summary_ref", "artifact_edited")     # 돌릴 때마다 다시 계산하는 종류


def uniq(xs):
    seen, out = set(), []
    for x in xs:
        if x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def josa(word, with_final, without):
    """받침에 맞는 조사를 붙인다 (한글로 끝나지 않으면 '은(는)' 꼴)."""
    last = ord(word[-1]) - 0xAC00 if word else -1
    if not 0 <= last < 11172:
        return f"{word}{with_final}({without})"
    return word + (with_final if last % 28 else without)


def names(G, xs):
    return ", ".join(G.ko(x) for x in xs)


def fix_weapons(b, G, log):
    """경이 무기는 exotic_weapons, 전설 무기는 weapons 에만. 같은 무기를 두 번 적지 않는다."""
    exo, leg = list(b.get("exotic_weapons") or []), list(b.get("weapons") or [])
    new_exo = uniq(exo + [w for w in leg if G.weapon_tier(w) == "exotic"])
    new_exo = [w for w in new_exo if G.weapon_tier(w) != "legendary"]
    new_leg = uniq([w for w in leg if G.weapon_tier(w) != "exotic"] + [w for w in exo if G.weapon_tier(w) == "legendary"])
    if new_exo != exo or new_leg != leg:
        log("weapons", f"exotic_weapons {exo} -> {new_exo} / weapons {leg} -> {new_leg}")
        b["exotic_weapons"], b["weapons"] = new_exo, new_leg


def fix_requires(b, G, log):
    if b.get("element") == "prismatic" and "final_shape" not in (b.get("requires") or []):
        b["requires"] = ["final_shape"] + list(b.get("requires") or [])
        log("requires", "프리즘 빌드에 final_shape 추가")


def fix_traits(b, G, log):
    t = b.get("traits") or []
    if uniq(t) != t:
        log("traits", f"중복 제거 {t} -> {uniq(t)}")
        b["traits"] = uniq(t)


def fix_abilities(b, G, log):
    """능력 칸에 다른 종류가 들어 있으면 종류가 분명한 것만 제 칸으로 옮긴다. 진짜 값을 모르는 칸은 비운다.

    돌려주는 값: issue {"k","msg","moved"} (없으면 None). moved 는 제 칸으로 옮긴 것의 영어 이름.
    """
    wrong = L.wrong_abilities(b, G)
    if not wrong:
        return None
    socks = G.sub_sockets(b["class"], b["element"])
    moved, dropped, emptied = [], [], []
    for slot, en, kinds in wrong:
        b[slot] = ""
    for slot, en, kinds in wrong:
        kind = kinds[0] if len(kinds) == 1 else None
        if kind in L.ABILITY_SLOTS and not b.get(kind):
            b[kind] = en
            moved.append((slot, en, kind))
        elif kind == "aspect" and en.lower() in {x.lower() for x in b.get("aspects") or []}:
            moved.append((slot, en, kind))                      # 이미 상 목록에 있다
        elif kind == "aspect" and len(b.get("aspects") or []) < socks["aspect"]["n"]:
            b["aspects"] = list(b.get("aspects") or []) + [en]
            moved.append((slot, en, kind))
        elif kind == "fragment":
            if en.lower() not in {x.lower() for x in b.get("fragments") or []}:
                b["fragments"] = list(b.get("fragments") or []) + [en]
            moved.append((slot, en, kind))
        else:
            dropped.append((slot, en, kinds))
    emptied = [k for k in L.ABILITY_SLOTS if k in {w[0] for w in wrong} and not b.get(k)]
    bits = []
    for slot, en, kind in moved:
        bits.append(f"{L.KIND_KO[slot]} 칸에 적혀 있던 {josa(G.ko(en), '은', '는')} {josa(L.KIND_KO[kind], '이라', '라')} 그 칸으로 옮겼습니다")
    for slot, en, kinds in dropped:
        what = "·".join(L.KIND_KO.get(k, k) for k in kinds) or "다른 종류"
        bits.append(f"{L.KIND_KO[slot]} 칸에 적혀 있던 {josa(G.ko(en), '은', '는')} {josa(what, '이라', '라')} 뺐습니다")
    msg = ABILITY_HEAD + ". ".join(bits) + "."         # 왜 그렇게 적혔는지(원인)는 알 수 없으므로 단정하지 않는다
    if emptied:
        msg += f" {'·'.join(L.KIND_KO[k] for k in emptied)} 칸은 출처에서 다시 확인해야 합니다."
    log("ability_kind", msg)
    issue = {"k": "ability_kind", "msg": msg}
    if moved:
        issue["moved"] = uniq([en for _, en, _ in moved])
    return issue


ABILITY_HEAD = "능력 칸에 다른 종류가 적혀 있었습니다. "
ABILITY_HEAD_OLD = "출처를 옮길 때 능력 칸이 밀렸습니다. "


def migrate_ability_issue(x, b, G, log):
    """이미 붙어 있는 ability_kind 표시를 지금 형식으로: 원인을 단정하던 머리말을 바꾸고, 옮긴 항목(moved)을 문구에서 되찾는다.

    옮긴 순간의 기록은 문구뿐이라, 지금 빌드 구성의 이름 중 '… 칸에 적혀 있던 ○○은(는) …(이)라 그 칸으로 옮겼습니다'에 나오는 것을 찾는다.
    """
    x = dict(x)
    if x["msg"].startswith(ABILITY_HEAD_OLD):
        x["msg"] = ABILITY_HEAD + x["msg"][len(ABILITY_HEAD_OLD):]
        log("ability_kind", "문구에서 원인 단정('출처를 옮길 때 능력 칸이 밀렸습니다') 제거")
    if "moved" not in x:
        cands = [b.get(k) for k in L.ABILITY_SLOTS] + list(b.get("aspects") or []) + list(b.get("fragments") or [])
        moved = uniq([en for en in cands if en and
                      re.search("적혀 있던 " + re.escape(josa(G.ko(en), "은", "는")) + r" [^.]{1,20} 그 칸으로 옮겼습니다", x["msg"])])
        if moved:
            x["moved"] = moved
            log("ability_kind", f"moved = {moved}")
    return x


def fix_name(b, G, log):
    """이름에 같은 자리표시자가 연달아 두 번 들어 있으면 하나로 줄인다 ('프리즘 {X} {X}' -> '프리즘 {X}').

    이름 틀의 둘째 자리는 궁극기인데, 궁극기 칸에 다른 종류가 잘못 들어 있던 빌드는 그 값이 이름에 두 번 남는다.
    """
    name = b.get("name") or ""
    new = re.sub(r"(\{[^{}]+\})(?: \1)+", r"\1", name)
    if new != name:
        b["name"] = new
        log("name", f"이름의 중복 자리표시자 제거: {name} -> {new}")


def fix_loop_text(b, G, log):
    """궁극기가 없는 빌드의 틀 문장에 남은 빈 자리표시자 '{}을 궁극기로 쓰고, ' 를 걷어 낸다."""
    loop = b.get("loop") or ""
    new = re.sub(r"\{\}[을를] 궁극기로 쓰고, (?=상은 )", "", loop)
    if new != loop:
        b["loop"] = new
        log("loop_text", "빈 자리표시자 '{}을 궁극기로 쓰고,' 제거")


def said(b, pattern):
    """unverified 의 한 문장 안에서 그 표현이 나오는가 (문장을 넘나들며 맞추지 않는다. 도구가 넣은 줄은 보지 않는다)."""
    return any(re.search(pattern, s) for u in b.get("unverified") or [] if not u.startswith(L.ISSUE_NOTE)
               for s in L.sentences(u))


ARTIFACT_EDITED = r"유물[^.]*앱이 바꿨"


def stateless_issues(b, G):
    out = []
    fr = L.fragment_room(b, G)
    if fr["over"]:
        if fr["cap"] is not None and fr["n"] > fr["cap"]:
            caps = ", ".join(f"{G.ko(en)} {c}칸" for en, c in fr["caps"])
            room = f"지금 게임에서 적힌 상이 주는 조각 칸은 {fr['cap']}개입니다({caps}" + (", 빠진 상은 최대치로 계산" if fr.get("cap_guess") else "") + ")"
        else:
            room = f"조각 소켓은 {fr['sockets']}칸뿐입니다"
        out.append({"k": "fragments_over",
                    "msg": f"조각이 {fr['n']}개 적혀 있지만 {room}. 어느 조각을 뺄지는 출처에서 다시 확인해야 합니다."})
    refs = L.text_refs(b, G, "loop")
    if refs:
        out.append({"k": "loop_ref", "msg": f"사용법이 빌드 구성에 없는 {josa(names(G, refs), '을', '를')} 언급합니다. 구성에 넣을지는 출처에서 다시 확인해야 합니다."})
    refs = L.text_refs(b, G, "summary")
    if refs:
        out.append({"k": "summary_ref", "msg": f"요약이 빌드 구성에 없는 {josa(names(G, refs), '을', '를')} 언급합니다. 출처에서 다시 확인해야 합니다."})
    if b.get("artifact") and said(b, ARTIFACT_EDITED):
        out.append({"k": "artifact_edited", "msg": "유물 구성의 일부는 출처 그대로가 아니라 앱이 바꾼 것입니다. 아래 '확인하지 못한 점'에 바꾼 칸이 적혀 있습니다."})
    return out


def provenance(b):
    """문장에 근거가 있을 때만 채운다. 모르면 키를 두지 않는다."""
    note = b.get("stats_note") or ""
    p = {}
    dim_ok = set(((b.get("verify") or {}).get("dim") or {}).get("ok") or [])
    if b.get("mods"):
        if said(b, r"개조 부품은 [^.]*조합했습니다"):
            p["mods"] = "app"
        elif said(b, r"개조 부품[^.]*(그대로|옮겼습니다)") or {"mods." + k for k in b["mods"]} <= dim_ok:
            p["mods"] = "source"                  # 출처 구성을 옮겼다고 적혀 있거나 DIM 로드아웃과 부위별로 일치
    if b.get("stats"):
        if re.search(r"추정|확인 필요|직접 판단", note):
            p["stats"] = "estimate"
        elif re.search(r"빌드 페이지의 능력치 우선순위|가이드 기준|제작자 메모 기준|작성자 표기|출처의 능력치 우선순위", note):
            p["stats"] = "source"
        elif re.search(r"개조 부품.*기준", note):
            p["stats"] = "app"                    # 제작자 로드아웃의 능력치 개조 부품 개수에서 앱이 순서를 뽑았다
    if said(b, r"앱이 골라 넣었"):
        p["mode"] = "app"
    if b.get("artifact") and said(b, ARTIFACT_EDITED):
        p["artifact"] = "mixed"
    # 주 출처가 공략·제작자 로드아웃이 아니라 실사용 집계다: 구성은 앱이 집계에서 골라 조립한 것이지 누군가 정한 것이 아니다
    srcs = b.get("sources") or []
    if srcs and srcs[0].get("kind") == "usage":
        if b.get("exotics"):
            p["exotics"] = "usage"
        if any(b.get(k) for k in L.ABILITY_SLOTS) or b.get("aspects") or b.get("fragments"):
            p["comp"] = "app"
        if b.get("exotic_weapons") or b.get("weapons") or b.get("traits"):
            p["weapons"] = "app"
    return p


def lacking(b, G):
    """partial 이어야 하는 이유들 (비어 있는 필수 구성)."""
    why = []
    if not b.get("exotic_weapons") and not b.get("weapons"):
        why.append("무기가 적혀 있지 않습니다")
    for k, label in (("aspects", "상"), ("fragments", "조각"), ("mods", "개조 부품")):
        if not b.get(k):
            why.append(f"{josa(label, '이', '가')} 적혀 있지 않습니다")
    if not b.get("super"):
        why.append("궁극기가 적혀 있지 않습니다")
    socks = G.sub_sockets(b.get("class"), b.get("element"))
    n = len(b.get("aspects") or [])
    if socks.get("aspect") and 0 < n < socks["aspect"]["n"]:
        why.append(f"상이 {n}개만 적혀 있습니다(칸은 {socks['aspect']['n']}개)")
    return why


def set_key(b, key, value, log, what=None):
    """값이 없으면 키를 지우고, 있으면 넣는다 (바뀌었을 때만 기록)."""
    if value in (None, {}, [], False):
        if key in b:
            log(key, f"{key} 제거")
            del b[key]
    elif b.get(key) != value:
        log(key, what or f"{key} = {json.dumps(value, ensure_ascii=False)}")
        b[key] = value


def fix_build(b, G, changes):
    def log(kind, msg):
        changes.append({"id": b["id"], "kind": kind, "msg": msg})

    fix_weapons(b, G, log)
    fix_requires(b, G, log)
    fix_traits(b, G, log)
    ability = fix_abilities(b, G, log)
    fix_loop_text(b, G, log)
    fix_name(b, G, log)

    # 표시: issues
    kept = [x for x in b.get("issues") or [] if x.get("k") not in STATELESS and (x.get("k") != "ability_kind" or not ability)]
    kept = [migrate_ability_issue(x, b, G, log) if x.get("k") == "ability_kind" else x for x in kept]
    issues = kept + ([ability] if ability else []) + stateless_issues(b, G)
    order = ("ability_kind",) + STATELESS
    issues.sort(key=lambda x: order.index(x["k"]) if x["k"] in order else len(order))
    set_key(b, "issues", issues, log, f"issues = {[x['k'] for x in issues]}")

    # unverified: 도구가 넣은 줄은 지우고 지금 issues 로 다시 만든다
    unv = [x for x in b.get("unverified") or [] if not x.startswith(L.ISSUE_NOTE)]
    lack = lacking(b, G)
    if lack and not b.get("partial"):
        b["partial"] = True
        log("partial", "partial = true (" + ", ".join(lack) + ")")
        text = " ".join(unv)
        for w in lack:                              # 이미 같은 뜻의 줄이 있으면 덧붙이지 않는다
            key = re.match(r"^(무기|상|조각|개조 부품|궁극기)", w).group(1)
            if not re.search(r"(?<![가-힣])" + key + r"[은는이가,·]?[^.]{0,30}(없|않|비워|하나만|1개만)", text):
                unv.append(w + ".")
    if issues and not b.get("partial"):
        b["partial"] = True
        log("partial", "partial = true (issues)")
    if L.is_old(b):
        if not b.get("old"):
            b["old"] = True
            log("old", "old = true (지난 시즌 빌드)")
    elif b.get("old"):
        del b["old"]
        log("old", "old 지움 (최근 3시즌 안의 빌드)")
    unv = [x for x in unv if x not in L.OLD_NOTES]       # "구버전" 안내 문장은 쓰지 않는다 (마크만)
    unv += [L.ISSUE_NOTE + x["msg"] for x in issues]
    if unv != (b.get("unverified") or []):
        b["unverified"] = unv

    # 표시: 사용법 종류, 필드별 출처
    set_key(b, "loop_kind", L.loop_kind(b), log)
    set_key(b, "loop_src", "creator" if L.loop_from_creator(b) else None, log)
    set_key(b, "prov", provenance(b), log)


def run(cat, G):
    changes = []
    for b in cat.get("builds") or []:
        fix_build(b, G, changes)
    return changes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 바뀔 내용만 보여 준다")
    ap.add_argument("--catalog", default=L.CATALOG)
    ap.add_argument("--log", help="변경 기록(JSON)을 쓸 경로")
    a = ap.parse_args()
    M = L.load_manifest()
    if not M:
        sys.exit("슬림 매니페스트(data/manifest/web-ko-*.json)가 없습니다. 서버를 한 번 띄워 만든 뒤 다시 하세요.")
    cat = L.read_catalog(a.catalog)
    before = L.dump_catalog(cat)
    changes = run(cat, L.Game(M))
    by = {}
    for c in changes:
        by.setdefault(c["kind"], set()).add(c["id"])
    for k in sorted(by):
        print(f"{k:16s} {len(by[k]):4d}개 빌드")
    flagged = [b["id"] for b in cat["builds"] if b.get("issues")]
    print(f"issues 가 붙은 빌드 {len(flagged)}개")
    if a.log:
        with open(a.log, "w", encoding="utf-8") as f:
            json.dump({"changes": changes, "flagged": flagged}, f, ensure_ascii=False, indent=1)
    if L.dump_catalog(cat) == before:
        print("바뀐 것이 없습니다.")
    elif a.check:
        print("--check: 파일은 쓰지 않았습니다.")
    else:
        L.write_catalog(cat, a.catalog)
        print("저장:", a.catalog)


if __name__ == "__main__":
    main()
