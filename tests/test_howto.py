"""네트워크 없이 도는 단위 시험: 사용법 구조화 (d2/howto.py).

실행:  python -m unittest discover -s destiny/web/tests -v
"""
import json, os, sys, tempfile, unittest

os.environ.setdefault("D2_DATA", tempfile.mkdtemp(prefix="d2test-"))   # d2 모듈을 들여오기 전에 정해야 한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d2 import builds, howto   # noqa: E402

LIST_LOOP = ("{Blade Barrage}를 궁극기로 쓰고, 상은 {Crackshot}·{On Your Mark}입니다. "
             "{Acrobat's Dodge}·{Knife Trick}·{Healing Grenade}으로 능력을 돌립니다. "
             "경이 방어구 {Speedloader Slacks}의 효과를 중심으로 굴립니다. 무기는 {Sunshot}·{Zaouli's Bane}을 씁니다.")
APP_LOOP = ("{Acrobat's Dodge}로 회피하면 {Crackshot}이 표시한 적에게 사격합니다(세 발. 모두 맞혀야 합니다). "
            "{Knife Trick}와 {Healing Grenade}로 버티고 큰 적에는 {Blade Barrage}을 씁니다. "
            "{Blink}는 구성에 없지만 {Hands-On}으로 궁극기를 채웁니다.")
NONE_LOOP = "작성자 설명이 없습니다. 하위 직업 구성·무기·개조 부품은 출처의 로드아웃 그대로이고, 운용법은 따로 적지 않았습니다."


def plug(n, pc, d=None, e=None, **kw):
    o = {"n": n, "pc": pc, "tt": 5, "it": 19, "i": f"/{n}.png"}
    if d:
        o["d"] = d
    if e:
        o["e"] = e
    o.update(kw)
    return o


ITEMS = {
    # 능력·상·조각
    "10": plug("칼날 장전", "hunter.solar.supers", "칼은 폭발하며 대상을 소각합니다.", "Blade Barrage"),
    "11": plug("곡예사의 회피", "hunter.solar.class_abilities", "착지 시 자신과 주위의 아군에게 광채를 부여합니다.", "Acrobat's Dodge"),
    "12": plug("칼 묘기", "hunter.solar.melee", "적중한 대상을 소각시킵니다.", "Knife Trick"),
    "13": plug("치유 수류탄", "shared.solar.grenades", "적중 시 아군을 치료하고 보주를 획득한 아군에게 회복 효과를 부여합니다.", "Healing Grenade"),
    "14": plug("명사수", "hunter.solar.aspects", "표시한 전투원에게 세 발의 소각을 발사합니다.\n\n세 발이 모두 적중하면 치료 효과를 받습니다.", "Crackshot"),
    "15": plug("대기 신호", "hunter.solar.aspects", None, "On Your Mark"),                      # 설명이 없는 상 (옛 매니페스트)
    "16": plug("창공의 불씨", "shared.solar.fragments", "자신에게 부여된 회복 및 광채의 지속 시간이 증가합니다.", "Ember of Empyrean",
               dv=["-10 생명력 ▼"]),
    # 같은 이름의 다른 판본 (프리즘): 설명이 다르다 -> 이름이 아니라 해시로 찾아야 한다
    "17": plug("명사수", "hunter.prism.aspects", "프리즘 판본의 다른 설명입니다.", "Crackshot"),
    # 경이 방어구 + 고유 효과 plug
    "20": {"n": "스피드로더 슬랙스", "e": "Speedloader Slacks", "it": 2, "tt": 6, "c": 1, "i": "/slacks.png", "xp": 21},
    "21": plug("타이트 핏", "intrinsics", "회피 시 즉시 모든 무기를 재장전합니다."),
    "22": {"n": "유아론", "e": "Solipsism", "it": 2, "tt": 6, "c": 1, "i": "/sol.png"},      # 고유 효과를 정할 수 없는 경이 (xp 없음)
    # 경이 무기: 고유 속성 + 고정 특성 하나 + 총열
    "30": {"n": "태양탄", "e": "Sunshot", "it": 3, "tt": 6, "i": "/sunshot.png", "ps": [[[31], 0], [[33], 0], [[32], 0]]},
    "31": plug("태양연소", "intrinsics", "이 무기는 폭발성 탄약을 발사합니다."),
    "32": plug("태양 폭발", "frames", "태양탄으로 처치한 대상이 폭발해 다른 근처 표적을 소각합니다."),
    "33": plug("약실 보정기", "barrels", "안정성을 증가시킵니다"),
    # 전설 무기: 프레임 + 특성 열 (선택지 여럿)
    "40": {"n": "자올리의 파멸", "e": "Zaouli's Bane", "it": 3, "tt": 5, "i": "/zaouli.png", "ps": [[[41], 0], [900, 1]]},
    "41": plug("적응형 프레임", "intrinsics", "균형 잡힌 손잡이. 신뢰도가 높고 튼튼합니다."),
    "42": plug("백열", "frames", "대상을 처치하면 근처 대상을 소각합니다.", "Incandescent"),
    "43": plug("폭발성 탄두", "frames", "충격 시 폭발하는 탄환을 발사합니다.", "Explosive Payload"),
    # 방어구 개조 부품
    "50": plug("육탄전", "enhancements.v2_head", "근접 공격으로 처치하면 궁극기 에너지를 얻습니다.", "Hands-On"),
    "51": plug("점멸", "hunter.void.movement", "짧은 거리를 순간이동합니다.", "Blink"),
}
M = {"version": "t", "items": ITEMS, "plugSets": {"900": [[42, 43]]}}


def part(h, kind, label, **kw):
    d = ITEMS[str(h)]
    return dict({"en": d["e"], "n": d["n"], "i": d["i"], "h": h, "kind": kind, "label": label}, **kw)


def resolved_build(**kw):
    """builds.resolved 가 만드는 모양의 빌드 (필요한 필드만)."""
    b = {
        "id": "t-build", "loop": "한국어로 바뀐 글입니다. 둘째 문장입니다.",
        "exotics": [{"en": "Speedloader Slacks", "n": "스피드로더 슬랙스", "i": "/slacks.png", "h": 20, "exo": True}],
        "exoticWeapons": [{"en": "Sunshot", "n": "태양탄", "i": "/sunshot.png", "h": 30, "exo": True}],
        "weapons": [{"en": "Zaouli's Bane", "n": "자올리의 파멸", "i": "/zaouli.png", "h": 40, "exo": False}],
        "traits": [{"en": "Incandescent", "n": "백열", "i": "/백열.png", "h": 42}],
        "parts": [part(10, "super", "궁극기"), part(11, "class_ability", "직업 능력"), part(12, "melee", "근접 공격"),
                  part(13, "grenade", "수류탄"), part(14, "aspect", "상"), part(15, "aspect", "상"),
                  part(16, "fragment", "조각")],
        "mods": [{"slot": "헬멧", "b": 1, "list": ["육탄전"], "items": [{"n": "육탄전", "i": "/육탄전.png", "h": 50}]}],
    }
    b.update(kw)
    return b


RAW = {"id": "t-build", "loop": APP_LOOP, "mods": {"helmet": ["Hands-On"]}}


def group(out, k):
    return next((g for g in out["groups"] if g["k"] == k), None)


def row(out, k, name):
    return next(r for r in group(out, k)["rows"] if r["n"] == name)


class LoopKind(unittest.TestCase):
    def test_template_only_is_list(self):
        self.assertEqual(howto.loop_kind(LIST_LOOP), "list")

    def test_list_judgement_works_on_korean_text_too(self):
        ko = ("칼날 장전을 궁극기로 쓰고, 상은 명사수·대기 신호입니다. 곡예사의 회피·칼 묘기·치유 수류탄으로 능력을 돌립니다. "
              "경이 방어구 스피드로더 슬랙스의 효과를 중심으로 굴립니다. 무기는 태양탄을 씁니다.")
        self.assertEqual(howto.loop_kind(ko), "list")

    def test_no_description_is_none(self):
        self.assertEqual(howto.loop_kind(NONE_LOOP), "none")
        self.assertEqual(howto.loop_kind(""), "none")
        self.assertEqual(howto.loop_kind(None), "none")

    def test_written_text_is_app(self):
        self.assertEqual(howto.loop_kind(APP_LOOP), "app")

    def test_template_mixed_with_written_text_is_app(self):
        self.assertEqual(howto.loop_kind("상은 {Crackshot}입니다. {Crackshot}으로 표시한 적을 쏴 치료를 받습니다."), "app")

    def test_sentences_keep_periods_inside_brackets(self):
        ss = howto.sentences("첫 문장입니다(9.7.0 패치. 확인 필요). {Mk. 44 Stand Asides}를 씁니다. 끝")
        self.assertEqual(ss, ["첫 문장입니다(9.7.0 패치. 확인 필요).", "{Mk. 44 Stand Asides}를 씁니다.", "끝"])

    def test_creator_memo_is_flagged(self):
        b = resolved_build()
        out = howto.build(b, M, raw=dict(RAW, loop="제작자 메모 기준: {Sunshot}을 주로 씁니다."))
        self.assertEqual(out["kind"], "app")
        self.assertTrue(out.get("creator"))
        self.assertNotIn("creator", howto.build(b, M, raw=RAW))


class Kinds(unittest.TestCase):
    def test_app_gives_steps_and_groups(self):
        out = howto.build(resolved_build(), M, raw=RAW)
        self.assertEqual(out["kind"], "app")
        self.assertEqual(len(out["steps"]), 3)
        self.assertEqual([g["k"] for g in out["groups"]], ["core", "abilities", "aspects", "fragments", "weapons"])

    def test_list_and_none_hide_steps_but_keep_groups(self):
        for loop, kind in ((LIST_LOOP, "list"), (NONE_LOOP, "none")):
            out = howto.build(resolved_build(), M, raw=dict(RAW, loop=loop))
            self.assertEqual(out["kind"], kind)
            self.assertEqual(out["steps"], [])
            self.assertTrue(group(out, "abilities")["rows"])

    def test_catalog_loop_kind_wins(self):
        out = howto.build(resolved_build(), M, raw=dict(RAW, loop_kind="list"))
        self.assertEqual((out["kind"], out["steps"]), ("list", []))
        out = howto.build(resolved_build(), M, raw=dict(RAW, loop=LIST_LOOP, loop_kind="app"))
        self.assertEqual(out["kind"], "app")
        self.assertEqual(len(out["steps"]), 4)

    def test_unknown_loop_kind_falls_back_to_own_judgement(self):
        out = howto.build(resolved_build(), M, raw=dict(RAW, loop=LIST_LOOP, loop_kind="???"))
        self.assertEqual(out["kind"], "list")

    def test_without_catalog_text_uses_resolved_loop(self):
        b = resolved_build(id="no-such-build-in-catalog")
        out = howto.build(b, M)
        self.assertEqual(out["kind"], "app")
        self.assertEqual(out["steps"], [[{"t": "한국어로 바뀐 글입니다."}], [{"t": "둘째 문장입니다."}]])

    def test_empty_build_does_not_crash(self):
        for b in (None, {}, {"id": "x", "parts": None, "exotics": None, "mods": None}):
            out = howto.build(b, {"items": {}}, raw={})
            self.assertEqual(out, {"kind": "none", "steps": [], "groups": []})


class Steps(unittest.TestCase):
    def setUp(self):
        self.out = howto.build(resolved_build(), M, raw=RAW)

    def test_placeholders_become_component_tokens(self):
        s = self.out["steps"][0]
        toks = [x for x in s if "kind" in x]
        self.assertEqual([(x["n"], x["kind"], x["h"]) for x in toks],
                         [("곡예사의 회피", "class_ability", 11), ("명사수", "aspect", 14)])
        self.assertEqual(toks[1]["d"], ITEMS["14"]["d"])
        self.assertEqual(toks[0]["i"], "/곡예사의 회피.png")

    def test_text_is_kept_in_order_and_josa_follows_the_korean_name(self):
        flat = ["".join(x.get("t") or x["n"] for x in s) for s in self.out["steps"]]
        self.assertEqual(flat[0], "곡예사의 회피로 회피하면 명사수가 표시한 적에게 사격합니다(세 발. 모두 맞혀야 합니다).")
        self.assertEqual(flat[1], "칼 묘기와 치유 수류탄으로 버티고 큰 적에는 칼날 장전을 씁니다.")
        self.assertEqual(flat[2], "점멸은 구성에 없지만 육탄전으로 궁극기를 채웁니다.")

    def test_name_outside_the_build_has_no_hash_or_description(self):
        tok = self.out["steps"][2][0]
        self.assertEqual(tok, {"n": "점멸", "i": None, "h": None, "kind": "other", "d": None})

    def test_mod_placeholder_is_paired_by_position(self):
        tok = next(x for x in self.out["steps"][2] if x.get("kind") == "mod")
        self.assertEqual((tok["n"], tok["h"]), ("육탄전", 50))

    def test_unknown_name_stays_as_written(self):
        out = howto.build(resolved_build(), M, raw=dict(RAW, loop="{No Such Thing}을 씁니다."))
        self.assertEqual(out["steps"][0][0]["n"], "No Such Thing")
        self.assertEqual(out["steps"][0][1], {"t": "을 씁니다."})

    def test_token_description_is_cut(self):
        items = dict(ITEMS, **{"14": dict(ITEMS["14"], d="가" * 500)})
        out = howto.build(resolved_build(), dict(M, items=items), raw=RAW)
        tok = out["steps"][0][2]
        self.assertEqual(len(tok["d"]), howto.D_TOKEN)
        self.assertTrue(tok["d"].endswith("…"))
        self.assertEqual(len(row(out, "aspects", "명사수")["d"]), 500)          # 표에는 원문 그대로


class Groups(unittest.TestCase):
    def setUp(self):
        self.out = howto.build(resolved_build(), M, raw=RAW)

    def test_exotic_armor_uses_its_intrinsic_perk_text(self):
        r = row(self.out, "core", "스피드로더 슬랙스")
        self.assertEqual((r["kind"], r["label"], r["h"]), ("exotic", "경이 방어구", 20))
        self.assertEqual(r["d"], "회피 시 즉시 모든 무기를 재장전합니다.")
        self.assertEqual(r["perk"], {"h": 21, "n": "타이트 핏", "i": "/타이트 핏.png"})

    def test_exotic_armor_without_perk_link_has_null_description(self):
        b = resolved_build(exotics=[{"en": "Solipsism", "n": "유아론", "i": "/sol.png", "h": 22, "exo": True}])
        r = row(howto.build(b, M, raw=RAW), "core", "유아론")
        self.assertIsNone(r["d"])
        self.assertEqual((r["chips"], r["dv"]), ([], []))
        self.assertNotIn("perk", r)

    def test_exotic_weapon_intrinsic_and_fixed_trait(self):
        rows = [r for r in group(self.out, "core")["rows"] if r["kind"].startswith("exotic_weapon")]
        self.assertEqual([(r["n"], r["kind"]) for r in rows], [("태양탄", "exotic_weapon"), ("태양 폭발", "exotic_weapon_perk")])
        self.assertEqual(rows[0]["d"], "이 무기는 폭발성 탄약을 발사합니다.")
        self.assertEqual(rows[0]["perk"]["n"], "태양연소")
        self.assertEqual((rows[1]["of"], rows[1]["label"], rows[1]["chips"]), ("태양탄", "경이 무기 특성", ["소각"]))

    def test_legendary_weapon_shows_frame_only(self):
        rows = group(self.out, "weapons")["rows"]
        self.assertEqual([(r["n"], r["kind"]) for r in rows], [("자올리의 파멸", "weapon"), ("백열", "trait")])
        self.assertEqual(rows[0]["perk"]["n"], "적응형 프레임")
        self.assertEqual(rows[1]["d"], "대상을 처치하면 근처 대상을 소각합니다.")

    def test_abilities_aspects_fragments(self):
        self.assertEqual([r["kind"] for r in group(self.out, "abilities")["rows"]], ["super", "class_ability", "melee", "grenade"])
        self.assertEqual([r["label"] for r in group(self.out, "abilities")["rows"]], ["궁극기", "직업 능력", "근접 공격", "수류탄"])
        frag = row(self.out, "fragments", "창공의 불씨")
        self.assertEqual(frag["dv"], ["-10 생명력 ▼"])
        self.assertEqual(frag["chips"], ["광채", "회복"])

    def test_missing_description_is_null_not_guessed(self):
        r = row(self.out, "aspects", "대기 신호")
        self.assertIsNone(r["d"])
        self.assertEqual(r["chips"], [])

    def test_description_comes_from_the_resolved_hash_not_the_name(self):
        b = resolved_build()
        b["parts"][4] = dict(b["parts"][4], h=17)
        self.assertEqual(row(howto.build(b, M, raw=RAW), "aspects", "명사수")["d"], "프리즘 판본의 다른 설명입니다.")

    def test_item_not_in_manifest(self):
        b = resolved_build(parts=[{"en": "Gone Aspect", "n": "Gone Aspect", "miss": 1, "kind": "aspect", "label": "상"}],
                           exotics=[{"en": "Gone Helm", "n": "Gone Helm", "miss": 1}],
                           exoticWeapons=[{"en": "Gone Gun", "n": "Gone Gun", "miss": 1}], weapons=[], traits=[])
        out = howto.build(b, M, raw=RAW)
        for g in out["groups"]:
            for r in g["rows"]:
                self.assertIsNone(r["d"])
                self.assertIsNone(r["h"])
                self.assertEqual(r["miss"], 1)

    def test_old_manifest_falls_back_to_resolved_description(self):
        b = resolved_build()
        b["parts"][0] = dict(b["parts"][0], d="해석된 빌드에 실린 설명")
        out = howto.build(b, {"version": "old", "items": {}}, raw=RAW)
        self.assertEqual(row(out, "abilities", "칼날 장전")["d"], "해석된 빌드에 실린 설명")
        self.assertIsNone(row(out, "core", "스피드로더 슬랙스")["d"])

    def test_equipped_flag_is_passed_through(self):
        b = resolved_build()
        b["parts"][4] = dict(b["parts"][4], on=True)
        b["parts"][6] = dict(b["parts"][6], on=False)
        out = howto.build(b, M, raw=RAW)
        self.assertIs(row(out, "aspects", "명사수")["on"], True)
        self.assertIs(row(out, "fragments", "창공의 불씨")["on"], False)
        self.assertNotIn("on", row(out, "abilities", "칼 묘기"))

    def test_output_is_json(self):
        json.dumps(self.out, ensure_ascii=False)


class Chips(unittest.TestCase):
    def test_only_words_in_the_text(self):
        self.assertEqual(howto.chips("적중한 대상을 소각시키고 자신에게 광채를 부여합니다."), ["소각", "광채"])
        self.assertEqual(howto.chips("재장전 속도가 증가합니다."), [])
        self.assertEqual(howto.chips(None), [])

    def test_other_meanings_are_not_chips(self):
        self.assertEqual(howto.chips("내리쳐 충격파를 발생시킵니다."), [])
        self.assertEqual(howto.chips("근접 공격 에너지가 회복됩니다. 생명력을 회복합니다."), [])
        self.assertEqual(howto.chips("원소 약화 효과가 적용된 대상을 처치하면 폭발합니다."), [])
        self.assertEqual(howto.chips("대혼란의 주먹을 내리칩니다."), [])
        # 착탄(impact) 뜻의 '충격': 전기 상태 효과(jolt)가 아니다 (잿빛 기상의 설명)
        self.assertEqual(howto.chips("수류탄 투척 속도가 증가하고, 충격에 폭발하며 범위가 넓어집니다."), [])

    def test_real_status_next_to_other_meaning_is_kept(self):
        self.assertEqual(howto.chips("충격파가 대상에게 충격을 줍니다."), ["충격"])
        self.assertEqual(howto.chips("충격에 폭발하며, 적중한 대상에게 충격을 줍니다."), ["충격"])
        self.assertEqual(howto.chips("생명력이 회복됩니다. 아군에게 회복 효과를 부여합니다."), ["회복"])
        self.assertEqual(howto.chips("공허 약화 효과를 받은 대상"), ["약화"])


class Catalog(unittest.TestCase):
    """실제 카탈로그 전체를 작은 가짜 매니페스트로 돌린다 (대부분 '매니페스트에 없음'이 되는 방어 경로)."""

    def test_every_build_runs(self):
        data = builds.resolved(M)["builds"]
        self.assertGreater(len(data), 200)
        raw = {b["id"]: b for b in builds._catalog()["builds"]}
        for b in data:
            out = howto.build(b, M)
            self.assertIn(out["kind"], howto.KINDS, b["id"])
            if out["kind"] != "app":
                self.assertEqual(out["steps"], [], b["id"])
            else:
                self.assertTrue(out["steps"], b["id"])
                want = len(howto.sentences(raw[b["id"]]["loop"]))
                self.assertEqual(len(out["steps"]), want, b["id"])
                # 단계를 이어 붙이면 화면 문단(builds 의 ko_text 결과)과 같다: 문장을 고치거나 순서를 바꾸지 않는다
                flat = " ".join("".join(x.get("t") or x["n"] for x in s) for s in out["steps"])
                self.assertEqual(flat.split(), b["loop"].split(), b["id"])
            for g in out["groups"]:
                for r in g["rows"]:
                    self.assertTrue(r["n"], b["id"])
                    self.assertTrue(r["d"] is None or isinstance(r["d"], str), b["id"])
                    self.assertIsInstance(r["chips"], list)
            json.dumps(out, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
